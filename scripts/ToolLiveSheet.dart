import 'package:flutter/material.dart';

import 'ToolCallFeed.dart';

/// Non-full-screen live sheet for the current agent run.
///
/// Per the product spec this is **not** a record list: the body is the *single*
/// current tool call's live detail (name + params + streamed output / diff /
/// image / directory), scrollable and zoomable. The ‹ N/总 › control in the
/// header only moves between calls of the same run. Above the body sits a
/// compact “Agent 任务详情” card (agent name, task, model policy, actual model,
/// delivery, tools, rounds, tokens, result).
class ToolLiveSheet extends StatefulWidget {
  const ToolLiveSheet({
    super.key,
    required this.feed,
    this.onStop,
    this.initialIndex,
  });

  final ToolCallFeed feed;

  /// Cancels the run (wired to the composer's `onCancelMessage`).
  final VoidCallback? onStop;

  /// Optional starting index; defaults to the latest call.
  final int? initialIndex;

  @override
  State<ToolLiveSheet> createState() => _ToolLiveSheetState();
}

class _ToolLiveSheetState extends State<ToolLiveSheet> {
  /// When true the sheet follows the newest call; when the user pages it stops
  /// following so the view under their finger does not slide away.
  bool _follow = true;
  int _pickedIndex = 0;
  bool _showParams = false;
  bool _showAgentCard = true;

  int _displayedIndex(int length) {
    if (length == 0) return 0;
    if (_follow) return length - 1;
    return _pickedIndex.clamp(0, length - 1);
  }

  void _move(int target, int length) {
    if (length == 0) return;
    final clamped = target.clamp(0, length - 1);
    setState(() {
      _follow = false;
      _pickedIndex = clamped;
    });
  }

  String _fmtDuration(Duration? d, {bool running = false}) {
    final secs = ((d?.inSeconds ?? 0).clamp(0, 1 << 30)).toInt();
    String base;
    if (secs < 60) {
      base = '${secs}s';
    } else if (secs < 3600) {
      final m = secs ~/ 60;
      final s = secs % 60;
      base = s == 0 ? '${m}m' : '${m}m${s}s';
    } else {
      final h = secs ~/ 3600;
      final m = (secs % 3600) ~/ 60;
      base = m == 0 ? '${h}h' : '${h}h${m}m';
    }
    return running ? '$base…' : base;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return FractionallySizedBox(
      heightFactor: 0.72,
      child: Container(
        decoration: BoxDecoration(
          color: theme.colorScheme.surface,
          borderRadius: const BorderRadius.vertical(top: Radius.circular(18)),
        ),
        child: SafeArea(
          top: false,
          child: ListenableBuilder(
            listenable: widget.feed,
            builder: (context, _) {
              final items = widget.feed.items;
              final length = items.length;
              final idx = _displayedIndex(length);
              final current = length == 0 ? null : items[idx];
              return Column(
                mainAxisSize: MainAxisSize.max,
                children: <Widget>[
                  _dragHandle(theme),
                  _header(theme, idx, length),
                  const Divider(height: 1),
                  Expanded(
                    child: ListView(
                      padding: const EdgeInsets.fromLTRB(14, 10, 14, 20),
                      children: <Widget>[
                        _agentCard(theme, items),
                        const SizedBox(height: 12),
                        if (current == null)
                          _emptyBody(theme)
                        else
                          _callDetail(theme, current),
                      ],
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }

  Widget _dragHandle(ThemeData theme) {
    return Padding(
      padding: const EdgeInsets.only(top: 8, bottom: 4),
      child: Center(
        child: Container(
          width: 40,
          height: 4,
          decoration: BoxDecoration(
            color: theme.dividerColor,
            borderRadius: BorderRadius.circular(2),
          ),
        ),
      ),
    );
  }

  Widget _header(ThemeData theme, int idx, int length) {
    final total = length == 0 ? 0 : idx + 1;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 2, 8, 8),
      child: Row(
        children: <Widget>[
          const Icon(Icons.bolt, size: 18),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              'Agent 实时详情',
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w700,
                color: theme.colorScheme.onSurface,
              ),
            ),
          ),
          _pager(theme, idx, length, total),
          const SizedBox(width: 4),
          IconButton(
            tooltip: '关闭',
            icon: const Icon(Icons.close, size: 20),
            onPressed: () => Navigator.of(context).maybePop(),
          ),
        ],
      ),
    );
  }

  Widget _pager(ThemeData theme, int idx, int length, int total) {
    final canPrev = length > 0 && idx > 0;
    final canNext = length > 0 && idx < length - 1;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: <Widget>[
        IconButton(
          visualDensity: VisualDensity.compact,
          iconSize: 18,
          icon: const Icon(Icons.chevron_left),
          onPressed: canPrev ? () => _move(idx - 1, length) : null,
        ),
        Text(
          '$total/$length',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            fontFeatures: const <FontFeature>[FontFeature.tabularFigures()],
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
        IconButton(
          visualDensity: VisualDensity.compact,
          iconSize: 18,
          icon: const Icon(Icons.chevron_right),
          onPressed: canNext ? () => _move(idx + 1, length) : null,
        ),
      ],
    );
  }

  Widget _agentCard(ThemeData theme, List<ToolCallItem> items) {
    final detail = widget.feed.runDetail;
    final tools = items.map((e) => e.label).toSet().toList(growable: false);
    final toolText = tools.isEmpty ? '—' : tools.join('、');
    final roundText = detail.rounds?.toString() ?? '—';
    final tokenText = detail.tokens?.toString() ?? '—';
    return Container(
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.4),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: theme.dividerColor),
      ),
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          InkWell(
            onTap: () => setState(() => _showAgentCard = !_showAgentCard),
            child: Row(
              children: <Widget>[
                Icon(Icons.smart_toy_outlined,
                    size: 16, color: theme.colorScheme.primary),
                const SizedBox(width: 6),
                const Expanded(
                  child: Text('Agent 任务详情',
                      style: TextStyle(
                          fontSize: 13, fontWeight: FontWeight.w700)),
                ),
                Icon(_showAgentCard ? Icons.expand_less : Icons.expand_more,
                    size: 18, color: theme.colorScheme.onSurfaceVariant),
              ],
            ),
          ),
          if (_showAgentCard) ...<Widget>[
            const SizedBox(height: 6),
            _kv(theme, '代理名', detail.agentName.isEmpty ? 'Agent' : detail.agentName),
            _kv(theme, '任务', detail.task.isEmpty ? (items.isEmpty ? '—' : (items.last.target.isEmpty ? items.last.label : items.last.target)) : detail.task),
            _kv(theme, '模型策略', detail.modelPolicy.isEmpty ? '—' : detail.modelPolicy),
            _kv(theme, '实际模型', detail.actualModel.isEmpty ? '—' : detail.actualModel),
            _kv(theme, '送达方式', detail.delivery.isEmpty ? '—' : detail.delivery),
            _kv(theme, '工具', toolText),
            _kv(theme, '轮次', roundText),
            _kv(theme, 'Token', tokenText),
            _kv(theme, '结果', detail.result.isEmpty ? (items.isEmpty ? '—' : _resultTail(items)) : detail.result),
          ],
        ],
      ),
    );
  }

  String _resultTail(List<ToolCallItem> items) {
    for (var i = items.length - 1; i >= 0; i--) {
      final item = items[i];
      if (!item.isRunning && item.output.trim().isNotEmpty) {
        final text = item.output.trim();
        return text.length <= 120 ? text : '…${text.substring(text.length - 120)}';
      }
    }
    return items.last.isRunning ? '执行中…' : '—';
  }

  Widget _kv(ThemeData theme, String key, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 1.5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          SizedBox(
            width: 64,
            child: Text(key,
                style: TextStyle(
                    fontSize: 12,
                    color: theme.colorScheme.onSurfaceVariant)),
          ),
          Expanded(
            child: Text(value,
                style: const TextStyle(fontSize: 12),
                maxLines: 3,
                overflow: TextOverflow.ellipsis),
          ),
        ],
      ),
    );
  }

  Widget _emptyBody(ThemeData theme) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 40),
      child: Center(
        child: Text('本次运行暂无工具调用',
            style: TextStyle(
                fontSize: 13, color: theme.colorScheme.onSurfaceVariant)),
      ),
    );
  }

  Widget _callDetail(ThemeData theme, ToolCallItem item) {
    final running = item.isRunning;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: <Widget>[
        Row(
          children: <Widget>[
            Icon(_iconFor(item.kind), size: 18, color: theme.colorScheme.primary),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                item.label,
                style: const TextStyle(
                    fontSize: 15, fontWeight: FontWeight.w700),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            _statusChip(theme, item, running),
          ],
        ),
        if (item.target.isNotEmpty) ...<Widget>[
          const SizedBox(height: 6),
          SelectableText(
            item.target,
            style: TextStyle(
                fontSize: 12,
                color: theme.colorScheme.onSurfaceVariant,
                fontFamily: 'monospace'),
          ),
        ],
        const SizedBox(height: 8),
        Row(
          children: <Widget>[
            TextButton.icon(
              style: TextButton.styleFrom(
                visualDensity: VisualDensity.compact,
                padding: const EdgeInsets.symmetric(horizontal: 8),
              ),
              icon: Icon(
                  _showParams ? Icons.unfold_less : Icons.unfold_more,
                  size: 16),
              label: Text(_showParams ? '收起参数' : '展开参数'),
              onPressed: () => setState(() => _showParams = !_showParams),
            ),
            const Spacer(),
            if (item.duration != null)
              Text('耗时 ${_fmtDuration(item.duration, running: running)}',
                  style: TextStyle(
                      fontSize: 11,
                      color: theme.colorScheme.onSurfaceVariant)),
          ],
        ),
        if (_showParams)
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(top: 4, bottom: 4),
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: theme.colorScheme.surfaceContainerHighest
                  .withValues(alpha: 0.4),
              borderRadius: BorderRadius.circular(8),
            ),
            child: SelectableText(
              item.argsSummary.isEmpty ? '(无参数)' : item.argsSummary,
              style: const TextStyle(fontSize: 12, fontFamily: 'monospace'),
            ),
          ),
        const SizedBox(height: 6),
        _outputSection(theme, item),
        const SizedBox(height: 12),
        _actions(theme, item),
      ],
    );
  }

  Widget _statusChip(ThemeData theme, ToolCallItem item, bool running) {
    late final IconData icon;
    late final Color color;
    late final String text;
    if (running) {
      icon = Icons.autorenew;
      color = theme.colorScheme.primary;
      text = '执行中';
    } else if (item.status == 'failed') {
      icon = Icons.error_outline;
      color = theme.colorScheme.error;
      text = '失败';
    } else if (item.status == 'cancelled') {
      icon = Icons.stop_circle_outlined;
      color = Colors.orange;
      text = '已取消';
    } else {
      icon = Icons.check_circle_outline;
      color = Colors.green;
      text = '成功';
    }
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: <Widget>[
        Icon(icon, size: 14, color: color),
        const SizedBox(width: 4),
        Text(text, style: TextStyle(fontSize: 11, color: color)),
      ],
    );
  }

  Widget _outputSection(ThemeData theme, ToolCallItem item) {
    final blocks = buildOutputBlocks(item);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: blocks.map((block) => _renderBlock(theme, block)).toList(),
    );
  }

  Widget _renderBlock(ThemeData theme, ToolOutputBlock block) {
    return switch (block.kind) {
      'diff' => _diffView(theme, block),
      'image' => _imageView(theme, block),
      'directory' => _directoryView(theme, block),
      _ => _textView(theme, block.text),
    };
  }

  Widget _textView(ThemeData theme, String text) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(8),
      ),
      child: SelectableText(
        text.isEmpty ? '(无输出)' : text,
        style: const TextStyle(fontSize: 12, fontFamily: 'monospace', height: 1.35),
      ),
    );
  }

  Widget _diffView(ThemeData theme, ToolOutputBlock block) {
    final lines = block.diff.split('\n');
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          if (block.path.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Text(block.path,
                  style: TextStyle(
                      fontSize: 11,
                      fontFamily: 'monospace',
                      color: theme.colorScheme.onSurfaceVariant)),
            ),
          for (final line in lines)
            Text(
              line,
              style: TextStyle(
                fontSize: 11,
                fontFamily: 'monospace',
                height: 1.3,
                color: line.startsWith('+')
                    ? Colors.green
                    : line.startsWith('-')
                        ? theme.colorScheme.error
                        : theme.colorScheme.onSurface,
              ),
            ),
        ],
      ),
    );
  }

  Widget _imageView(ThemeData theme, ToolOutputBlock block) {
    return Column(
      children: block.urls.map((url) {
        return Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: InteractiveViewer(
              maxScale: 4,
              child: Image.network(
                url,
                fit: BoxFit.contain,
                errorBuilder: (context, error, stack) => Container(
                  padding: const EdgeInsets.all(10),
                  color: theme.colorScheme.surfaceContainerHighest
                      .withValues(alpha: 0.3),
                  child: SelectableText(url,
                      style: const TextStyle(
                          fontSize: 11, fontFamily: 'monospace')),
                ),
              ),
            ),
          ),
        );
      }).toList(),
    );
  }

  Widget _directoryView(ThemeData theme, ToolOutputBlock block) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.3),
        borderRadius: BorderRadius.circular(8),
      ),
      child: SelectableText(block.text,
          style: const TextStyle(fontSize: 12, fontFamily: 'monospace')),
    );
  }

  Widget _actions(ThemeData theme, ToolCallItem item) {
    final buttons = <Widget>[];
    if (item.isRunning && widget.onStop != null) {
      buttons.add(OutlinedButton.icon(
        onPressed: () {
          widget.onStop?.call();
          Navigator.of(context).maybePop();
        },
        icon: const Icon(Icons.stop_circle_outlined, size: 16),
        label: const Text('停止'),
      ));
    }
    if (item.kind == ToolKind.delegate) {
      // [sub-agent] Steer / cancel / resume entry points. The app does not yet
      // expose a public Dart API for child-agent control, so these are wired as
      // placeholders: swap the body for the real call once it exists.
      buttons.add(const SizedBox(width: 8));
      buttons.add(OutlinedButton.icon(
        onPressed: () => _subAgentAction(item, '指挥'),
        icon: const Icon(Icons.alt_route, size: 16),
        label: const Text('指挥'),
      ));
      buttons.add(const SizedBox(width: 8));
      buttons.add(OutlinedButton.icon(
        onPressed: () => _subAgentAction(item, '取消'),
        icon: const Icon(Icons.cancel_outlined, size: 16),
        label: const Text('取消'),
      ));
      buttons.add(const SizedBox(width: 8));
      buttons.add(OutlinedButton.icon(
        onPressed: () => _subAgentAction(item, '恢复'),
        icon: const Icon(Icons.play_circle_outline, size: 16),
        label: const Text('恢复'),
      ));
    }
    if (buttons.isEmpty) return const SizedBox.shrink();
    return Wrap(spacing: 0, children: buttons);
  }

  void _subAgentAction(ToolCallItem item, String action) {
    // TODO(sub-agent): route to the real steer/cancel/resume API when available.
    // `item.subSessionId` carries the child session id when the delegate call
    // provided one; leave the UI entry in place until the API lands.
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('子代理$action：接口未接线（占位）')),
    );
  }

  IconData _iconFor(ToolKind kind) {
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
      ToolKind.generic => Icons.build_outlined,
    };
  }
}

/// Builds the structured output blocks for a call, decoding diff / directory /
/// image metadata when present and otherwise falling back to streamed text.
List<ToolOutputBlock> buildOutputBlocks(ToolCallItem item) {
  final blocks = <ToolOutputBlock>[];
  final data = item.data;

  final operation = data?['operation'];
  final diff = data?['diffContent'];
  if (operation is Map &&
      operation['path'] is String &&
      diff is String &&
      diff.isNotEmpty) {
    blocks.add(ToolOutputBlock.diff(operation['path'] as String, diff));
  }

  final entries = data?['entries'];
  if (entries is List && entries.isNotEmpty) {
    final buffer = StringBuffer();
    for (final entry in entries) {
      if (entry is Map && entry['name'] is String) {
        final isDir = entry['isDirectory'] == true;
        buffer.writeln('${isDir ? '📁' : '📄'} ${entry['name']}');
      }
    }
    if (buffer.length > 0) {
      blocks.add(ToolOutputBlock.directory(
          (data?['path'] as String?) ?? '', buffer.toString().trimRight()));
    }
  }

  if (item.kind == ToolKind.image) {
    final urls = _extractImageUrls(item.output, data);
    if (urls.isNotEmpty) blocks.add(ToolOutputBlock.image(urls));
  }

  if (item.output.trim().isNotEmpty) {
    blocks.add(ToolOutputBlock.text(item.output));
  }

  if (blocks.isEmpty) {
    blocks.add(const ToolOutputBlock.text('(无输出)'));
  }
  return blocks;
}

List<String> _extractImageUrls(String text, Map<String, dynamic>? data) {
  final urls = <String>{};
  final candidates = <String>[];
  if (data != null) {
    for (final value in data.values) {
      if (value is String) candidates.add(value);
    }
  }
  candidates.add(text);
  final urlRe = RegExp(r'https?://[^\s"\)\]]+');
  final imgTagRe = RegExp(r'<(?:image_url|image)>\s*(https?://[^<]+?)\s*</');
  for (final m in imgTagRe.allMatches(text)) {
    urls.add(m.group(1)!.trim());
  }
  for (final source in candidates) {
    for (final m in urlRe.allMatches(source)) {
      final url = m.group(0)!;
      final lower = url.toLowerCase();
      if (lower.contains('.png') ||
          lower.contains('.jpg') ||
          lower.contains('.jpeg') ||
          lower.contains('.gif') ||
          lower.contains('.webp') ||
          lower.contains('image')) {
        urls.add(url);
      }
    }
  }
  return urls.toList(growable: false);
}
