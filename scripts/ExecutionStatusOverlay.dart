import 'dart:async';

import 'package:flutter/material.dart';

/// Execution feed shown only while THIS workspace actually has a running command.
/// Hidden entirely when idle, so unrelated chats never show it.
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
    if (!widget.active) return const SizedBox.shrink();
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final width = MediaQuery.of(context).size.width - 16;
    final runningTitles = <String>[];
    for (var i = 0; i < widget.titles.length; i++) {
      if (i < widget.running.length && widget.running[i]) {
        runningTitles.add(widget.titles[i]);
      }
    }
    final rows = <Widget>[];
    if (runningTitles.isEmpty) {
      rows.add(_row(context, label: '执行中', detail: _elapsedText));
    } else {
      for (var i = 0; i < runningTitles.length && i < 4; i++) {
        rows.add(_row(context, label: runningTitles[i], detail: _elapsedText));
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
            children: rows,
          ),
        ),
      ),
    );
  }

  Widget _row(BuildContext context, {required String label, required String detail}) {
    final colors = Theme.of(context).colorScheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 1),
      child: Row(children: [
        const SizedBox(
          width: 10,
          height: 10,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 8),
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
