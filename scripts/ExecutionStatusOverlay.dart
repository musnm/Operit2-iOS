// ignore_for_file: file_names
import 'dart:async';

import 'package:flutter/material.dart';

/// Bottom-left execution pill that never covers the status bar or the composer.
///
/// operit_ios_execution_overlay: anchored inside the workspace, above the bottom
/// safe area, collapsed by default, tap to expand, hidden while idle. Only the
/// pill itself accepts touches; the rest of the overlay ignores the pointer.
class ExecutionStatusOverlay extends StatefulWidget {
  const ExecutionStatusOverlay({
    super.key,
    required this.active,
    required this.sessionCount,
  });

  /// Whether anything is currently executing in this workspace.
  final bool active;

  /// Number of live terminal sessions backing the indicator.
  final int sessionCount;

  @override
  State<ExecutionStatusOverlay> createState() => _ExecutionStatusOverlayState();
}

class _ExecutionStatusOverlayState extends State<ExecutionStatusOverlay> {
  bool _expanded = false;
  DateTime? _startedAt;
  Timer? _ticker;
  Duration _elapsed = Duration.zero;

  @override
  void initState() {
    super.initState();
    if (widget.active) {
      _begin();
    }
  }

  @override
  void didUpdateWidget(ExecutionStatusOverlay oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.active && !oldWidget.active) {
      _begin();
    } else if (!widget.active && oldWidget.active) {
      _stop();
    }
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  void _begin() {
    _startedAt = DateTime.now();
    _ticker?.cancel();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted) {
        return;
      }
      setState(() {
        _elapsed = DateTime.now().difference(_startedAt!);
      });
    });
  }

  void _stop() {
    _ticker?.cancel();
    _ticker = null;
    _startedAt = null;
    _elapsed = Duration.zero;
    _expanded = false;
  }

  String get _elapsedText {
    final seconds = _elapsed.inSeconds;
    if (seconds < 60) {
      return '${seconds}s';
    }
    return '${seconds ~/ 60}m${seconds % 60}s';
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.active) {
      return const SizedBox.shrink();
    }
    final colors = Theme.of(context).colorScheme;
    final count = widget.sessionCount;
    return IgnorePointer(
      ignoring: false,
      child: Material(
        elevation: 3,
        borderRadius: BorderRadius.circular(16),
        color: colors.surfaceContainerHighest,
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: () => setState(() => _expanded = !_expanded),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            child: _expanded
                ? _expandedBody(colors, count)
                : Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      SizedBox(
                        width: 12,
                        height: 12,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: colors.primary,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Text(
                        '执行中 · $count · $_elapsedText',
                        style: const TextStyle(fontSize: 12),
                      ),
                    ],
                  ),
          ),
        ),
      ),
    );
  }

  Widget _expandedBody(ColorScheme colors, int count) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('执行中', style: TextStyle(fontSize: 12, color: colors.primary)),
        const SizedBox(height: 4),
        Text('终端会话：$count', style: const TextStyle(fontSize: 12)),
        Text('已运行：$_elapsedText', style: const TextStyle(fontSize: 12)),
        const SizedBox(height: 2),
        Text(
          '点按收起',
          style: TextStyle(fontSize: 10, color: colors.onSurfaceVariant),
        ),
      ],
    );
  }
}