import 'dart:async';

import 'package:flutter/material.dart';

/// Always-visible execution status strip for the Workspace panel.
///
/// 常显版：无论是否有终端会话都会显示。忙碌时显示 spinner + 会话数 + 计时；
/// 空闲时显示“终端空闲 · 就绪”。Never intercepts touches.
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
      if (!mounted || !widget.active) return;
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
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final width = MediaQuery.of(context).size.width - 16;
    final active = widget.active;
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
                  if (active)
                    const SizedBox(
                      width: 12,
                      height: 12,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  else
                    Icon(Icons.terminal, size: 14, color: colors.primary),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      active
                          ? '执行中 · 终端会话 ${widget.sessionCount}'
                          : '终端空闲 · 就绪',
                      style: const TextStyle(
                          fontSize: 12, fontWeight: FontWeight.w600),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  if (active)
                    Text(_elapsedText, style: const TextStyle(fontSize: 11)),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                active ? '已运行：$_elapsedText' : '系统 /bin/sh 与 ARM64 沙盒可用',
                style: const TextStyle(fontSize: 11),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
