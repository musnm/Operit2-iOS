import 'dart:async';

import 'package:flutter/material.dart';

/// Always-visible execution feed for the Workspace panel (Minis-style rows):
/// one row per terminal session with a state dot, name and running flag; idle
/// shows a single "就绪" line. Never intercepts touches.
class ExecutionStatusOverlay extends StatefulWidget {
  const ExecutionStatusOverlay({
    super.key,
    required this.active,
    this.sessionCount = 0,
    this.titles = const <String>[],
    this.running = const <bool>[],
  });

  final bool active;
  final int sessionCount;
  final List<String> titles;
  final List<bool> running;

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
    if (oldWidget.active && !widget.active) _elapsed = Duration.zero;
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
    final count = widget.titles.isEmpty
        ? widget.sessionCount
        : widget.titles.length;
    final rows = <Widget>[];
    if (widget.titles.isEmpty) {
      rows.add(_row(
        context,
        running: widget.active,
        label: widget.active ? '终端执行中' : '终端空闲 · 就绪',
        detail: widget.active ? '已运行 $_elapsedText' : '系统 /bin/sh 与 ARM64 沙盒可用',
      ));
    } else {
      for (var i = 0; i < widget.titles.length; i++) {
        final isRunning = i < widget.running.length && widget.running[i];
        rows.add(_row(
          context,
          running: isRunning,
          label: widget.titles[i],
          detail: isRunning ? '执行中' : '空闲',
        ));
        if (i != widget.titles.length - 1) {
          rows.add(Divider(height: 6, color: theme.dividerColor));
        }
      }
    }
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
              Row(children: [
                Expanded(
                  child: Text(
                    '执行 · 终端会话 $count',
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (widget.active)
                  Text(_elapsedText, style: const TextStyle(fontSize: 11)),
              ]),
              if (widget.titles.length > 4)
                Text('仅显示前 4 项，共 ${widget.titles.length} 项',
                    style: const TextStyle(fontSize: 10)),
              ...rows.take(9),
            ],
          ),
        ),
      ),
    );
  }

  Widget _row(BuildContext context, {
    required bool running,
    required String label,
    required String detail,
  }) {
    final colors = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 1),
      child: Row(children: [
        if (running)
          const SizedBox(
            width: 10, height: 10,
            child: CircularProgressIndicator(strokeWidth: 2),
          )
        else
          Icon(Icons.check_circle, size: 12, color: colors.primary),
        const SizedBox(width: 6),
        Expanded(
          child: Text(label,
              style: const TextStyle(fontSize: 12),
              overflow: TextOverflow.ellipsis),
        ),
        Text(detail, style: const TextStyle(fontSize: 10)),
      ]),
    );
  }
}
