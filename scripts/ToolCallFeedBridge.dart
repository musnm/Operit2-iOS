import 'package:flutter/foundation.dart';
import 'package:flutter/scheduler.dart';

import 'ToolCallFeed.dart';

/// operit_ios_tool_feed_bridge: connects the rendered tool-call markup to the
/// per-conversation [ToolCallFeed] that the composer's ToolLiveBar listens to.
///
/// The chat transcript already parses every `<tool>` / `<tool_result>` block into
/// rows. Instead of re-parsing that markup a second time, the render layer calls
/// [register] while a call is still streaming and [complete] once its result
/// arrives. Feeds are keyed by chat id, so another conversation's run never shows
/// up in the current one. The active chat id is announced by ChatArea while it
/// builds the transcript (the same subtree that renders the tool rows).
class ToolCallFeedBridge {
  ToolCallFeedBridge._();

  static final Map<String, ToolCallFeed> _feeds = <String, ToolCallFeed>{};
  static final Map<String, DateTime> _startedAt = <String, DateTime>{};
  static String? _activeChatId;
  static int _seq = 0;

  /// Longest args summary kept for one call; the rest is truncated.
  static const int _argsLimit = 160;

  /// Longest output tail kept for one completed call.
  static const int _outputTailLimit = 800;

  /// Announced by ChatArea before its tool rows build.
  static void setActiveChat(String? chatId) {
    _activeChatId = chatId;
  }

  /// Returns the (stable) feed for [chatId], creating it on first use.
  static ToolCallFeed feedFor(String chatId) {
    return _feeds.putIfAbsent(chatId, () => ToolCallFeed(chatId));
  }

  /// Feed for the chat currently being rendered, if any.
  static ToolCallFeed? get activeFeed {
    final chatId = _activeChatId;
    return chatId == null ? null : feedFor(chatId);
  }

  /// Registers (or refreshes) a running tool call. Returns the item id to pass
  /// back to [complete].
  ///
  /// [chatId] defaults to the active chat announced by ChatArea.
  static String register({
    required String name,
    String? id,
    String argsSummary = '',
    DateTime? startedAt,
    String? chatId,
  }) {
    final key = chatId ?? _activeChatId;
    final itemId = id ?? '$name#${_seq++}';
    if (key == null || key.isEmpty) {
      return itemId;
    }
    final feed = feedFor(key);
    final startKey = '${feed.chatId}::$itemId';
    final at = startedAt ??
        _startedAt.putIfAbsent(startKey, () => DateTime.now());
    _startedAt[startKey] = at;
    final summary = _clamp(argsSummary.trim(), _argsLimit);
    _defer(() {
      feed.upsert(
        ToolCallItem(
          id: itemId,
          name: name,
          status: 'running',
          startedAt: at,
          argsSummary: summary,
        ),
      );
    });
    return itemId;
  }

  /// Marks a call terminal. Idempotent: a second call for an already finished
  /// item keeps the first status/duration instead of extending it every rebuild.
  static void complete({
    required String id,
    String? name,
    bool success = true,
    String output = '',
    String? status,
    String? chatId,
  }) {
    final key = chatId ?? _activeChatId;
    if (key == null || key.isEmpty) {
      return;
    }
    final feed = feedFor(key);
    final startKey = '${feed.chatId}::$id';
    final now = DateTime.now();
    final at = _startedAt[startKey];
    final resolved = status ?? (success ? 'success' : 'failed');
    _defer(() {
      ToolCallItem? existing;
      for (final item in feed.items) {
        if (item.id == id) {
          existing = item;
          break;
        }
      }
      if (existing != null && !existing.isRunning) {
        return; // already terminal; keep the first completion
      }
      if (existing == null && at == null) {
        return; // never observed running here; ignore historical completed rows
      }
      feed.upsert(
        ToolCallItem(
          id: id,
          name: name ?? existing?.name ?? 'tool',
          status: resolved,
          startedAt: at ?? existing?.startedAt ?? now,
          argsSummary: existing?.argsSummary ?? '',
          outputTail: _tail(output.trim(), _outputTailLimit),
          duration:
              at != null ? now.difference(at) : existing?.duration,
        ),
      );
    });
  }

  /// Forgets the in-flight start time of one call (e.g. a cancelled turn).
  static void forget(String id, {String? chatId}) {
    final key = chatId ?? _activeChatId;
    if (key == null) return;
    _startedAt.remove('$key::$id');
  }

  static String _clamp(String value, int limit) =>
      value.length <= limit ? value : '${value.substring(0, limit)}…';

  static String _tail(String value, int limit) =>
      value.length <= limit ? value : '…${value.substring(value.length - limit)}';

  /// Runs [fn] now unless a frame is mid-build; then defers to after the frame so
  /// mutating a feed never calls markNeedsBuild during build.
  static void _defer(VoidCallback fn) {
    final phase = SchedulerBinding.instance.schedulerPhase;
    if (phase == SchedulerPhase.persistentCallbacks ||
        phase == SchedulerPhase.midFrameMicrotasks) {
      SchedulerBinding.instance.addPostFrameCallback((_) => fn());
    } else {
      fn();
    }
  }
}
