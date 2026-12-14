import 'package:flutter/foundation.dart';

/// One tool invocation surfaced to the chat UI (Minis ToolLiveSheet equivalent).
@immutable
class ToolCallItem {
  const ToolCallItem({
    required this.id,
    required this.name,
    required this.status,
    required this.startedAt,
    this.argsSummary = '',
    this.outputTail = '',
    this.duration,
  });

  final String id;
  final String name;
  final String status; // running | success | failed | cancelled
  final DateTime startedAt;
  final String argsSummary;
  final String outputTail;
  final Duration? duration;

  bool get isRunning => status == 'running';
}

/// Per-conversation aggregator of tool calls. Chat screens feed it their own
/// chatId only, so another conversation's run never shows up here.
class ToolCallFeed extends ChangeNotifier {
  ToolCallFeed(this.chatId);

  final String chatId;
  final List<ToolCallItem> _items = <ToolCallItem>[];
  List<ToolCallItem> get items => List<ToolCallItem>.unmodifiable(_items);

  bool get hasRunning => _items.any((e) => e.isRunning);
  int get runningCount => _items.where((e) => e.isRunning).length;
  Duration get longestRunning {
    Duration d = Duration.zero;
    for (final e in _items.where((e) => e.isRunning)) {
      final delta = DateTime.now().difference(e.startedAt);
      if (delta > d) d = delta;
    }
    return d;
  }

  void upsert(ToolCallItem item) {
    final index = _items.indexWhere((e) => e.id == item.id);
    if (index == -1) {
      _items.add(item);
    } else {
      _items[index] = item;
    }
    notifyListeners();
  }

  void clear() {
    _items.clear();
    notifyListeners();
  }
}
