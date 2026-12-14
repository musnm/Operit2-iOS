import 'dart:async';

import 'package:flutter/material.dart';

import 'ToolCallFeed.dart';
import 'ToolLiveSheet.dart';

/// Floating capsule above the composer, inside the current chat only.
///
/// Visibility is driven by the *run lifecycle* (see [active]) rather than by a
/// single tool being in flight, so the capsule stays put for the whole agent
/// turn and never flickers between two consecutive tool calls. Tapping it opens
/// [ToolLiveSheet] — a non-full-screen sheet showing the live detail of one
/// tool call with ‹ N/总 › paging between calls.
class ToolLiveBar extends StatefulWidget {
  const ToolLiveBar({
    super.key,
    required this.feed,
    this.active = false,
    this.onOpen,
    this.onStop,
  });

  final ToolCallFeed feed;

  /// Whether the current chat has an active run (i.e. `processing`). The bar is
  /// shown only while this is true and at least one tool call exists.
  final bool active;

  final VoidCallback? onOpen;

  /// Cancels the run; forwarded to the sheet's stop button.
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
      if (mounted && widget.feed.visible) setState(() {});
    });
  }

  @override
  void didUpdateWidget(covariant ToolLiveBar oldWidget) {
    super.didUpdateWidget(oldWidget);
    // Drive the feed's run lifecycle from the chat's processing flag: open a
    // fresh run on 0->1 and flush leftovers on 1->0. This is what makes the bar
    // persist across thinking gaps but disappear exactly when the turn ends.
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
        if (!feed.visible) return const SizedBox.shrink();
        final theme = Theme.of(context);
        final activity = feed.latest;
        final activityText = activity == null
            ? '准备中'
            : (activity.target.isNotEmpty ? activity.target : activity.label);
        final n = feed.callCount;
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
                    child: feed.hasRunning
                        ? const CircularProgressIndicator(strokeWidth: 2)
                        : Icon(_kindIcon(activity?.kind),
                            size: 16, color: theme.colorScheme.primary),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '正在使用 Agent · $activityText · ${_fmt(feed.elapsed)} · $n 次调用',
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
