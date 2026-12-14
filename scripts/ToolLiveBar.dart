import 'dart:async';

import 'package:flutter/material.dart';

import 'ToolCallFeed.dart';

/// Floating bar above the composer, inside the current chat only.
class ToolLiveBar extends StatefulWidget {
  const ToolLiveBar({super.key, required this.feed, this.onOpen});

  final ToolCallFeed feed;
  final VoidCallback? onOpen;

  @override
  State<ToolLiveBar> createState() => _ToolLiveBarState();
}

class _ToolLiveBarState extends State<ToolLiveBar> {
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  String _fmt(Duration d) {
    if (d.inSeconds < 60) return '${d.inSeconds}s';
    return '${d.inMinutes}m${d.inSeconds % 60}s';
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.feed,
      builder: (context, _) {
        if (!widget.feed.hasRunning) return const SizedBox.shrink();
        final theme = Theme.of(context);
        final n = widget.feed.runningCount;
        return Padding(
          padding: const EdgeInsets.fromLTRB(12, 4, 12, 4),
          child: InkWell(
            onTap: widget.onOpen,
            borderRadius: BorderRadius.circular(10),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: theme.colorScheme.surface,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: theme.dividerColor),
              ),
              child: Row(
                children: [
                  const SizedBox(
                    width: 12,
                    height: 12,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '正在执行 (${_fmt(widget.feed.longestRunning)}) · $n 次调用',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const Icon(Icons.keyboard_arrow_up, size: 18),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

/// Full-screen history sheet for this conversation's tool calls.
class ToolLiveSheetView extends StatelessWidget {
  const ToolLiveSheetView({super.key, required this.feed});

  final ToolCallFeed feed;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: feed,
      builder: (context, _) {
        final items = feed.items.reversed.toList(growable: false);
        return SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('工具调用历史',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                const SizedBox(height: 8),
                Expanded(
                  child: items.isEmpty
                      ? const Center(child: Text('暂无工具调用'))
                      : ListView.separated(
                          itemCount: items.length,
                          separatorBuilder: (_, __) => const Divider(height: 1),
                          itemBuilder: (context, i) {
                            final e = items[i];
                            return ExpansionTile(
                              leading: Icon(
                                e.isRunning
                                    ? Icons.autorenew
                                    : (e.status == 'failed'
                                        ? Icons.error_outline
                                        : Icons.check),
                                size: 18,
                              ),
                              title: Text('${e.name} ${e.argsSummary}',
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(fontSize: 13)),
                              subtitle: Text(
                                  e.isRunning
                                      ? '执行中'
                                      : '${e.status}${e.duration != null ? ' · ${e.duration!.inMilliseconds}ms' : ''}',
                                  style: const TextStyle(fontSize: 11)),
                              childrenPadding: const EdgeInsets.all(12),
                              children: [
                                SelectableText(
                                  e.outputTail.isEmpty ? '(无输出)' : e.outputTail,
                                  style: const TextStyle(fontSize: 11),
                                ),
                              ],
                            );
                          },
                        ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}
