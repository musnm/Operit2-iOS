import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

import 'ToolCallFeed.dart';

/// On-disk cache of per-conversation tool feeds so the composer capsule and the
/// history sheet survive an app restart (Minis keeps tool blocks in history).
///
/// One JSON file per chat under <appSupport>/tool_feed/<chatId>.json.
/// - keeps at most [_maxItems] most recent calls per chat (1000)
/// - keeps each output up to [_maxOutput] chars (200k: whole real outputs)
/// - the file is removed when the conversation is deleted
/// - files untouched for 30+ days are pruned on startup (orphans)
class ToolFeedPersistence {
  ToolFeedPersistence._();

  static const int _maxItems = 1000;
  static const int _maxOutput = 200000;  // operit_ios_tool_feed_disk_limit
  static final Map<String, Timer> _pending = <String, Timer>{};
  static bool _pruned = false;

  static Future<Directory?> _dir() async {
    try {
      final base = await getApplicationSupportDirectory();
      final dir = Directory('${base.path}/tool_feed');
      if (!await dir.exists()) await dir.create(recursive: true);
      return dir;
    } catch (_) {
      return null;
    }
  }

  static String _name(String chatId) =>
      chatId.replaceAll(RegExp(r'[^A-Za-z0-9_.-]'), '_');

  /// Debounced save; call from ToolCallFeed after mutations.
  static void schedule(String chatId, List<ToolCallItem> items) {
    _pending[chatId]?.cancel();
    final snapshot = List<ToolCallItem>.from(items);
    _pending[chatId] = Timer(const Duration(milliseconds: 400), () {
      _pending.remove(chatId);
      save(chatId, snapshot);
    });
  }

  static Future<void> save(String chatId, List<ToolCallItem> items) async {
    final dir = await _dir();
    if (dir == null) return;
    try {
      final start = items.length > _maxItems ? items.length - _maxItems : 0;
      final list = items.sublist(start).map(_toJson).toList(growable: false);
      final file = File('${dir.path}/${_name(chatId)}.json');
      await file.writeAsString(jsonEncode(list));
    } catch (_) {
      // Persistence is best-effort; UI state stays in memory.
    }
  }

  static Map<String, Object?> _toJson(ToolCallItem item) {
    final out = item.output.length > _maxOutput
        ? item.output.substring(item.output.length - _maxOutput)
        : item.output;
    return <String, Object?>{
      'id': item.id,
      'kind': item.kind.name,
      'rawName': item.rawName,
      'label': item.label,
      'status': item.status,
      'startedAtMs': item.startedAt.millisecondsSinceEpoch,
      'argsSummary': item.argsSummary,
      'target': item.target,
      'output': out,
      'durationMs': item.duration?.inMilliseconds,
      'subSessionId': item.subSessionId,
    };
  }

  static ToolCallItem? _fromJson(Object? raw) {
    if (raw is! Map) return null;
    final m = Map<String, Object?>.from(raw);
    final kindName = (m['kind'] as String?) ?? 'generic';
    final kind = ToolKind.values.firstWhere(
      (k) => k.name == kindName,
      orElse: () => ToolKind.generic,
    );
    final startedMs = (m['startedAtMs'] as num?)?.toInt() ?? 0;
    final durationMs = (m['durationMs'] as num?)?.toInt();
    return ToolCallItem(
      id: (m['id'] as String?) ?? '',
      kind: kind,
      rawName: (m['rawName'] as String?) ?? '',
      label: (m['label'] as String?) ?? '',
      status: (m['status'] as String?) ?? 'success',
      startedAt: DateTime.fromMillisecondsSinceEpoch(startedMs),
      argsSummary: (m['argsSummary'] as String?) ?? '',
      target: (m['target'] as String?) ?? '',
      output: (m['output'] as String?) ?? '',
      duration: durationMs == null ? null : Duration(milliseconds: durationMs),
      subSessionId: m['subSessionId'] as String?,
    );
  }

  static Future<List<ToolCallItem>> load(String chatId) async {
    final dir = await _dir();
    if (dir == null) return const <ToolCallItem>[];
    try {
      final file = File('${dir.path}/${_name(chatId)}.json');
      if (!await file.exists()) return const <ToolCallItem>[];
      final decoded = jsonDecode(await file.readAsString());
      if (decoded is! List) return const <ToolCallItem>[];
      final items = <ToolCallItem>[];
      for (final e in decoded) {
        final item = _fromJson(e);
        if (item != null) items.add(item);
      }
      return items;
    } catch (_) {
      return const <ToolCallItem>[];
    }
  }

  /// Deletes the stored feed for a conversation (called when it is removed).
  static Future<void> remove(String chatId) async {
    _pending.remove(chatId)?.cancel();
    final dir = await _dir();
    if (dir == null) return;
    try {
      final file = File('${dir.path}/${_name(chatId)}.json');
      if (await file.exists()) await file.delete();
    } catch (_) {}
  }

  /// Removes feed files untouched for 30+ days (orphans of deleted chats).
  static Future<void> prune() async {
    if (_pruned) return;
    _pruned = true;
    final dir = await _dir();
    if (dir == null) return;
    try {
      final cutoff = DateTime.now().subtract(const Duration(days: 30));
      await for (final e in dir.list()) {
        if (e is File && e.path.endsWith('.json')) {
          final st = await e.stat();
          if (st.modified.isBefore(cutoff)) await e.delete();
        }
      }
    } catch (_) {}
  }
}
