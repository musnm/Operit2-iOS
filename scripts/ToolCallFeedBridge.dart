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
///
/// Rich fields (display label, semantic icon, proxy target, structured result
/// metadata) are carried through so the sheet can render a per-kind detail
/// (shell text, file diff, image, directory) instead of a raw tool name.
class ToolCallFeedBridge {
  ToolCallFeedBridge._();

  static final Map<String, ToolCallFeed> _feeds = <String, ToolCallFeed>{};
  static final Map<String, DateTime> _startedAt = <String, DateTime>{};
  static String? _activeChatId;
  static int _seq = 0;

  /// Longest args summary kept for one call; the rest is truncated.
  static const int _argsLimit = 600;

  /// Longest output kept for one completed call (guards against a runaway log).
  static const int _outputLimit = 40000;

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
  /// [rawName] is the raw tool identifier from the transcript; proxy envelopes
  /// are resolved to their real target via the `tool_name` parameter before the
  /// kind / label are computed. [argsSummary] is the raw `<param>` markup.
  static String register({
    required String rawName,
    String? id,
    String argsSummary = '',
    String? displayLabel,
    String? displayIcon,
    String? targetParameter,
    Map<String, dynamic>? resultData,
    DateTime? startedAt,
    String? chatId,
  }) {
    final key = chatId ?? _activeChatId;
    final itemId = id ?? '$rawName#${_seq++}';
    if (key == null || key.isEmpty) {
      return itemId;
    }
    final feed = feedFor(key);
    final startKey = '${feed.chatId}::$itemId';
    final at = startedAt ?? _startedAt.putIfAbsent(startKey, () => DateTime.now());
    _startedAt[startKey] = at;

    final params = ToolParamParser.parse(argsSummary);
    final resolved = ToolKindCatalog.resolveProxyTarget(rawName, params);
    final kindInfo =
        ToolKindCatalog.classify(resolved, displayLabel: displayLabel);
    final summary = params.isEmpty
        ? ToolParamParser.clamp(argsSummary.trim(), _argsLimit)
        : ToolParamParser.summarize(params, limit: _argsLimit);
    final target = targetParameter != null && params[targetParameter] != null
        ? params[targetParameter]!.trim()
        : ToolParamParser.target(params);

    _defer(() {
      final existing = _find(feed, itemId);
      feed.upsert(
        ToolCallItem(
          id: itemId,
          kind: kindInfo.kind,
          rawName: resolved,
          label: kindInfo.label,
          status: 'running',
          startedAt: at,
          argsSummary: summary,
          target: target,
          output: existing?.output ?? '',
          data: resultData ?? existing?.data,
          subSessionId: existing?.subSessionId,
        ),
      );
    });
    return itemId;
  }

  /// Marks a call terminal. Idempotent: a second call for an already finished
  /// item keeps the first status/duration instead of extending it every rebuild.
  /// Matching is strictly by [id].
  static void complete({
    required String id,
    String? rawName,
    String? displayLabel,
    String? displayIcon,
    String? targetParameter,
    bool success = true,
    String output = '',
    String? status,
    Map<String, dynamic>? resultData,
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
    final resolvedStatus = status ?? (success ? 'success' : 'failed');

    _defer(() {
      final existing = _find(feed, id);
      if (existing != null && !existing.isRunning) {
        return; // already terminal; keep the first completion
      }
      // Ignore rows for historical (already-finished) turns: only create an item
      // from a completion when we either saw it running or a run is active.
      if (existing == null && at == null && !feed.runActive) {
        return;
      }
      final params = ToolParamParser.parse('');
      final baseName = rawName ?? existing?.rawName ?? 'tool';
      final resolved = ToolKindCatalog.resolveProxyTarget(baseName, params);
      final kindInfo = existing != null
          ? ToolKindInfo(kind: existing.kind, label: existing.label)
          : ToolKindCatalog.classify(resolved, displayLabel: displayLabel);
      feed.upsert(
        ToolCallItem(
          id: id,
          kind: kindInfo.kind,
          rawName: resolved,
          label: kindInfo.label,
          status: resolvedStatus,
          startedAt: at ?? existing?.startedAt ?? now,
          argsSummary: existing?.argsSummary ?? '',
          target: existing?.target ?? '',
          output: ToolParamParser.clamp(output.trim(), _outputLimit),
          data: resultData ?? existing?.data,
          duration: at != null ? now.difference(at) : existing?.duration,
          subSessionId: existing?.subSessionId,
        ),
      );
      _startedAt.remove(startKey);
    });
  }

  /// Flushes any still-running call to a terminal state. Called when a run ends
  /// so the UI never keeps showing “正在执行” after the turn finished (covers
  /// rows that were virtualised away and never delivered their completion).
  static void finishRun({String? chatId, String terminal = 'success'}) {
    final key = chatId ?? _activeChatId;
    if (key == null || key.isEmpty) return;
    _defer(() => feedFor(key).endRun(terminal: terminal));
  }

  /// Forgets the in-flight start time of one call (e.g. a cancelled turn).
  static void forget(String id, {String? chatId}) {
    final key = chatId ?? _activeChatId;
    if (key == null) return;
    _startedAt.remove('$key::$id');
  }

  static ToolCallItem? _find(ToolCallFeed feed, String id) {
    for (final item in feed.items) {
      if (item.id == id) return item;
    }
    return null;
  }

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
