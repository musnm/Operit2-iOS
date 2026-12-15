import 'dart:async';

import 'package:flutter/material.dart';

import 'ToolCallFeed.dart';
import 'ToolLiveSheet.dart';

/// Floating capsule above the composer, inside the current chat only.
///
/// Like Minis, once this conversation has produced tool/agent blocks the capsule
/// stays visible (including after the run finishes), showing the last task and
/// total call count; tapping it opens [ToolLiveSheet] with ‹ N/总 › paging.
class ToolLiveBar extends StatefulWidget {
  const ToolLiveBar({
    super.key,
    required this.feed,
    this.active = false,
    this.onOpen,
    this.onStop,
  });

  final ToolCallFeed feed;

  /// Whether the current chat has an active run (i.e. `processing`).
  final bool active;

  final VoidCallback? onOpen;
  final VoidCallback? onStop;

  @override
  State<ToolLiveBar> createState() => _ToolLiveBarState();
}

class _ToolLiveBarState extends State<ToolLiveBar> {
  Timer? _tick;
  bool _wasActive = false;

  @override
  void initState() {
    super.initState();
    _wasActive = widget.active;
    if (_wasActive) widget.feed.beginRun();
    _tick = Timer.periodic(const Duration(milliseconds: 500), (_) {
      if (mounted && widget.feed.hasRunning) setState(() {});
    });
  }

  @override
  void didUpdateWidget(covariant ToolLiveBar oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.active && !_wasActive) {
      widget.feed.beginRun();
    } else if (!widget.active && _wasActive) {
      widget.feed.endRun();
    }
    _wasActive = widget.active;
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  String _fmt(Duration d) {
    final s = d.inSeconds;
    if (s < 60) return '${s}s';
    if (s < 3600) {
      final m = s ~/ 60;
      final sec = s % 60;
      return sec == 0 ? '${m}m' : '${m}m${sec}s';
    }
    final h = s ~/ 3600;
    final m = (s % 3600) ~/ 60;
    return m == 0 ? '${h}h' : '${h}h${m}m';
  }

  IconData _kindIcon(ToolKind? kind) {
    return switch (kind) {
      ToolKind.shell => Icons.terminal,
      ToolKind.fileRead => Icons.description_outlined,
      ToolKind.fileWrite => Icons.save_outlined,
      ToolKind.fileEdit => Icons.edit_outlined,
      ToolKind.fileDelete => Icons.delete_outline,
      ToolKind.fileList => Icons.folder_outlined,
      ToolKind.browser => Icons.language,
      ToolKind.image => Icons.image_outlined,
      ToolKind.memory => Icons.psychology_outlined,
      ToolKind.delegate => Icons.hub_outlined,
      ToolKind.thinking => Icons.lightbulb_outline,
      ToolKind.package => Icons.extension_outlined,
      ToolKind.generic || null => Icons.build_outlined,
    };
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.feed,
      builder: (context, _) {
        final feed = widget.feed;
        // Minis rule: once this chat has any tool/agent blocks, keep showing it.
        final hasHistory = feed.items.isNotEmpty;
        if (!hasHistory && !feed.visible) return const SizedBox.shrink();
        final theme = Theme.of(context);
        final activity = feed.latest;
        final activityText = activity == null
            ? '准备中'
            : (activity.target.isNotEmpty ? activity.target : activity.label);
        final n = feed.callCount;
        final running = feed.hasRunning;
        final anyFailed = feed.items.any((e) => e.status == 'failed');
        final text = running
            ? '正在使用 Agent · $activityText · ${_fmt(feed.elapsed)} · $n 次调用'
            : '上次任务 · ${anyFailed ? '有失败' : '完成'} · ${_fmt(feed.elapsed)} · $n 次调用';
        return Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: InkWell(
            onTap: widget.onOpen,
            borderRadius: BorderRadius.circular(12),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: theme.colorScheme.surface,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: theme.dividerColor),
                boxShadow: <BoxShadow>[
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.06),
                    blurRadius: 8,
                    offset: const Offset(0, 2),
                  ),
                ],
              ),
              child: Row(
                children: <Widget>[
                  SizedBox(
                    width: 16,
                    height: 16,
                    child: running
                        ? const CircularProgressIndicator(strokeWidth: 2)
                        : Icon(
                            anyFailed ? Icons.error_outline : Icons.check_circle,
                            size: 16,
                            color: anyFailed
                                ? theme.colorScheme.error
                                : theme.colorScheme.primary,
                          ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      text,
                      style: const TextStyle(
                          fontSize: 12, fontWeight: FontWeight.w600),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Icon(Icons.keyboard_arrow_up,
                      size: 18, color: theme.colorScheme.onSurfaceVariant),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}
