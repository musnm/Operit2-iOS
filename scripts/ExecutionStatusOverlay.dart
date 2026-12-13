import 'dart:async';

import 'package:flutter/material.dart';

/// Always-on execution status block for the Workspace panel.
///
/// Mirrors the Minis tool block: a full-width strip pinned to the bottom while
/// anything runs, header row with spinner + session count + elapsed time, and it
/// disappears by itself when nothing is executing. It never intercepts touches.
class ExecutionStatusOverlay extends StatefulWidget {
  const ExecutionStatusOverlay({
    super.key,
    required this.active,
    this.sessionCount = 0,
  });

  final bool active;
  final int sessionCount;

  @override
  State<ExecutionStatusOverlay> createState() => _ExecutionStatusOverlayState();
}

class _ExecutionStatusOverlayState extends State<ExecutionStatusOverlay> {
  Timer? _ticker;
  Duration _elapsed = Duration.zero;

  @override
  void initState() {
    super.initState();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (!mounted) return;
      setState(() => _elapsed += const Duration(seconds: 1));
    });
  }

  @override
  void didUpdateWidget(covariant ExecutionStatusOverlay oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.active && !widget.active) {
      _elapsed = Duration.zero;
    }
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  String get _elapsedText {
    final s = _elapsed.inSeconds;
    if (s < 60) return '${s}s';
    return '${s ~/ 60}m${s % 60}s';
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.active) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final width = MediaQuery.of(context).size.width - 16;
    return IgnorePointer(
      child: SizedBox(
        width: width < 0 ? 0 : width,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          decoration: BoxDecoration(
            color: colors.surface,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: theme.dividerColor),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const SizedBox(
                    width: 12,
                    height: 12,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '执行中 · 终端会话 ${widget.sessionCount}',
                      style: const TextStyle(
                          fontSize: 12, fontWeight: FontWeight.w600),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  Text(_elapsedText, style: const TextStyle(fontSize: 11)),
                ],
              ),
              const SizedBox(height: 4),
              Text('已运行：$_elapsedText', style: const TextStyle(fontSize: 11)),
            ],
          ),
        ),
      ),
    );
  }
}
