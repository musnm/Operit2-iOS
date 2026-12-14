import 'package:flutter/foundation.dart';

/// Semantic category of a tool invocation. Drives both the icon and the
/// friendly display name, so the UI never shows a raw `package_proxy` /
/// `通用 API` label.
enum ToolKind {
  shell,
  fileRead,
  fileWrite,
  fileEdit,
  fileDelete,
  fileList,
  browser,
  image,
  memory,
  delegate,
  thinking,
  package,
  generic,
}

/// A single rendered block inside a tool's live detail body.
///
/// The sheet renders one of these per chunk: plain streamed text (shell/logs),
/// a coloured diff (file writes/edits), remote image URLs (image reads) or a
/// directory listing. Keeping them structured lets the sheet pick a viewer.
@immutable
class ToolOutputBlock {
  const ToolOutputBlock.text(this.text)
      : kind = 'text',
        path = '',
        diff = '',
        urls = const <String>[];

  const ToolOutputBlock.diff(this.path, this.diff)
      : kind = 'diff',
        text = '',
        urls = const <String>[];

  const ToolOutputBlock.image(this.urls)
      : kind = 'image',
        text = '',
        path = '',
        diff = '';

  const ToolOutputBlock.directory(this.path, this.text)
      : kind = 'directory',
        diff = '',
        urls = const <String>[];

  /// text | diff | image | directory
  final String kind;
  final String text;
  final String path;
  final String diff;
  final List<String> urls;

  bool get isEmpty {
    switch (kind) {
      case 'image':
        return urls.isEmpty;
      case 'diff':
        return diff.trim().isEmpty;
      default:
        return text.trim().isEmpty;
    }
  }
}

/// One tool invocation surfaced to the chat UI (Minis ToolLiveSheet equivalent).
@immutable
class ToolCallItem {
  const ToolCallItem({
    required this.id,
    required this.kind,
    required this.rawName,
    required this.label,
    required this.status,
    required this.startedAt,
    this.argsSummary = '',
    this.target = '',
    this.output = '',
    this.data,
    this.duration,
    this.subSessionId,
  });

  final String id;

  /// Semantic category (shell / file read / write / edit / browser / image /
  /// memory / delegate / thinking / …).
  final ToolKind kind;

  /// Raw tool identifier as it appeared in the transcript (e.g. `read_file`
  /// or a resolved package target name).
  final String rawName;

  /// Friendly display label (e.g. `读取文件`, `执行命令`).
  final String label;

  /// running | success | failed | cancelled
  final String status;

  final DateTime startedAt;

  /// Compact human summary of the parameters (already truncated).
  final String argsSummary;

  /// Primary target of the call (path / url / command), used in the capsule
  /// and as the detail title suffix.
  final String target;

  /// Full captured output text for the detail body.
  final String output;

  /// Raw structured metadata (diff / directory / image URLs) if the tool
  /// provided any; decoded lazily into [ToolOutputBlock]s by the sheet.
  final Map<String, dynamic>? data;

  final Duration? duration;

  /// Child session id for sub-agent (delegate) calls, when known.
  final String? subSessionId;

  bool get isRunning => status == 'running';
  bool get isDone => !isRunning;

  ToolCallItem copyWith({
    String? status,
    Duration? duration,
    String? output,
    Map<String, dynamic>? data,
  }) {
    return ToolCallItem(
      id: id,
      kind: kind,
      rawName: rawName,
      label: label,
      status: status ?? this.status,
      startedAt: startedAt,
      argsSummary: argsSummary,
      target: target,
      output: output ?? this.output,
      data: data ?? this.data,
      duration: duration ?? this.duration,
      subSessionId: subSessionId,
    );
  }
}

/// Agent-level detail shown at the top of the live sheet. Fields that the
/// bridge cannot observe stay empty and render as `—` in the header.
@immutable
class ToolRunDetail {
  const ToolRunDetail({
    this.agentName = '',
    this.task = '',
    this.modelPolicy = '',
    this.actualModel = '',
    this.delivery = '',
    this.tools = const <String>[],
    this.rounds,
    this.tokens,
    this.result = '',
  });

  final String agentName;
  final String task;
  final String modelPolicy;
  final String actualModel;
  final String delivery;
  final List<String> tools;
  final int? rounds;
  final int? tokens;
  final String result;

  ToolRunDetail merge({
    String? agentName,
    String? task,
    String? modelPolicy,
    String? actualModel,
    String? delivery,
    List<String>? tools,
    int? rounds,
    int? tokens,
    String? result,
  }) {
    return ToolRunDetail(
      agentName: agentName ?? this.agentName,
      task: task ?? this.task,
      modelPolicy: modelPolicy ?? this.modelPolicy,
      actualModel: actualModel ?? this.actualModel,
      delivery: delivery ?? this.delivery,
      tools: tools ?? this.tools,
      rounds: rounds ?? this.rounds,
      tokens: tokens ?? this.tokens,
      result: result ?? this.result,
    );
  }
}

/// Per-conversation aggregator of tool calls. Chat screens feed it their own
/// chatId only, so another conversation's run never shows up here.
///
/// The feed also owns the *run lifecycle*: [beginRun] fires when a chat starts
/// processing and [endRun] when it stops. The bar stays visible for the whole
/// run (not just while an individual tool is in flight), which is what removes
/// the flicker between two consecutive tool calls.
class ToolCallFeed extends ChangeNotifier {
  ToolCallFeed(this.chatId);

  final String chatId;
  final List<ToolCallItem> _items = <ToolCallItem>[];

  List<ToolCallItem> get items => List<ToolCallItem>.unmodifiable(_items);

  bool runActive = false;
  DateTime? runStartedAt;
  ToolRunDetail runDetail = const ToolRunDetail();

  bool get hasRunning => _items.any((e) => e.isRunning);
  int get runningCount => _items.where((e) => e.isRunning).length;
  int get callCount => _items.length;

  ToolCallItem? get latest => _items.isEmpty ? null : _items.last;

  Duration get elapsed {
    final start = runStartedAt;
    if (start == null) return Duration.zero;
    final d = DateTime.now().difference(start);
    return d.isNegative ? Duration.zero : d;
  }

  Duration get longestRunning {
    Duration d = Duration.zero;
    for (final e in _items.where((e) => e.isRunning)) {
      final delta = DateTime.now().difference(e.startedAt);
      if (delta > d) d = delta;
    }
    return d;
  }

  /// True while the bar should be painted: an active run that has produced at
  /// least one tool call. Once a tool exists the bar persists for the whole run
  /// even through model-thinking gaps (no flicker).
  bool get visible => runActive && _items.isNotEmpty;

  /// Opens a fresh run: clears the previous run's calls so records never bleed
  /// across turns, stamps the start time and (re)activates visibility.
  void beginRun() {
    runActive = true;
    runStartedAt = DateTime.now();
    _items.clear();
    runDetail = const ToolRunDetail();
    notifyListeners();
  }

  /// Closes the run. Any call still marked running is flushed to a terminal
  /// state so the UI never keeps showing “正在执行” after the turn finished,
  /// even when a virtualised row never rebuilt to deliver its completion.
  void endRun({String terminal = 'success'}) {
    runActive = false;
    final now = DateTime.now();
    for (var i = 0; i < _items.length; i++) {
      final item = _items[i];
      if (item.isRunning) {
        _items[i] = item.copyWith(
          status: terminal,
          duration: now.difference(item.startedAt),
        );
      }
    }
    notifyListeners();
  }

  void upsert(ToolCallItem item) {
    final index = _items.indexWhere((e) => e.id == item.id);
    if (index == -1) {
      _items.add(item);
    } else {
      _items[index] = item;
    }
    notifyListeners();
  }

  void setRunDetail(ToolRunDetail detail) {
    runDetail = detail;
    notifyListeners();
  }

  void updateRunDetail({
    String? agentName,
    String? task,
    String? modelPolicy,
    String? actualModel,
    String? delivery,
    List<String>? tools,
    int? rounds,
    int? tokens,
    String? result,
  }) {
    runDetail = runDetail.merge(
      agentName: agentName,
      task: task,
      modelPolicy: modelPolicy,
      actualModel: actualModel,
      delivery: delivery,
      tools: tools,
      rounds: rounds,
      tokens: tokens,
      result: result,
    );
    notifyListeners();
  }

  void clear() {
    _items.clear();
    runActive = false;
    runStartedAt = null;
    runDetail = const ToolRunDetail();
    notifyListeners();
  }
}

/// Maps a raw tool identifier to a [ToolKind] and a friendly Chinese label.
/// This is the single place that decides “what icon / what name” a call gets,
/// so raw identifiers such as `package_proxy` or `use_package` never leak into
/// the UI as “通用 API”.
class ToolKindCatalog {
  const ToolKindCatalog._();

  static const Set<String> _proxyNames = <String>{
    'proxy',
    'package_proxy',
  };

  /// Resolves a proxy envelope to the real target tool name carried in the
  /// `tool_name` parameter. Non-proxy calls pass through unchanged.
  static String resolveProxyTarget(String rawName, Map<String, String> params) {
    final name = rawName.trim();
    if (!_proxyNames.contains(name)) return name;
    final target = params['tool_name']?.trim();
    if (target != null && target.isNotEmpty) return target;
    return name;
  }

  static ToolKindInfo classify(String rawName, {String? displayLabel}) {
    final name = rawName.trim().toLowerCase();
    ToolKind kind;
    String label;

    if (_in(name, const <String>[
      'shell',
      'terminal',
      'exec',
      'run_command',
      'run_shell',
      'bash',
      'sh',
      'execute',
    ])) {
      kind = ToolKind.shell;
      label = '执行命令';
    } else if (_in(name, const <String>[
      'read_file',
      'read_file_part',
      'read_file_full',
      'cat',
      'file_info',
      'open_file',
      'view_file',
    ])) {
      kind = ToolKind.fileRead;
      label = '读取文件';
    } else if (_in(name, const <String>[
      'list_files',
      'list_directory',
      'ls',
      'find_files',
      'grep_code',
      'grep',
      'search_files',
      'list_core_nodes',
      'tree',
      'glob',
    ])) {
      kind = ToolKind.fileList;
      label = '浏览文件';
    } else if (_in(name, const <String>[
      'write_file',
      'append',
      'download_file',
      'make_directory',
      'mkdir',
      'touch',
      'create_file',
      'copy_file',
      'move_file',
      'rename',
      'cp',
      'mv',
    ])) {
      kind = ToolKind.fileWrite;
      label = name == 'download_file'
          ? '下载文件'
          : (name == 'copy_file' || name == 'cp' || name == 'move_file' || name == 'mv' || name == 'rename')
              ? '移动文件'
              : '写入文件';
    } else if (_in(name, const <String>[
      'edit_file',
      'patch',
      'apply_patch',
      'replace',
      'str_replace',
      'edit',
    ])) {
      kind = ToolKind.fileEdit;
      label = '修改文件';
    } else if (_in(name, const <String>[
      'delete_file',
      'remove_file',
      'rm',
      'unlink',
    ])) {
      kind = ToolKind.fileDelete;
      label = '删除文件';
    } else if (name.startsWith('browser_') ||
        _in(name, const <String>[
          'visit_web',
          'web_search',
          'search_web',
          'open_url',
          'fetch_url',
          'playwright',
        ])) {
      kind = ToolKind.browser;
      label = name == 'web_search' || name == 'search_web' ? '搜索网页' : '浏览网页';
    } else if (name.contains('screenshot') ||
        _in(name, const <String>[
          'read_image',
          'recognize_image',
          'view_image',
          'describe_image',
          'ocr',
          'take_screenshot',
          'image_analyze',
          'image_number',
        ])) {
      kind = ToolKind.image;
      label = name.contains('screenshot') || name == 'take_screenshot' ? '截图' : '查看图片';
    } else if (name == 'memory' ||
        name.startsWith('memory_') ||
        _in(name, const <String>[
          'remember',
          'recall',
          'note',
          'notes',
          'save_memory',
          'search_memory',
        ])) {
      kind = ToolKind.memory;
      label = '记忆';
    } else if (_in(name, const <String>[
      'delegate',
      'delegate_task',
      'spawn_agent',
      'sub_agent',
      'subagent',
      'start_sub_agent',
      'agent',
      'agent_task',
      'task',
      'spawn',
    ])) {
      kind = ToolKind.delegate;
      label = '子代理';
    } else if (_in(name, const <String>[
      'think',
      'thinking',
      'reasoning',
      'reason',
      'plan',
    ])) {
      kind = ToolKind.thinking;
      label = '思考';
    } else if (_in(name, const <String>[
      'use_package',
      'package_proxy',
      'proxy',
      'package_wait',
      'call_tool',
      'invoke_tool',
    ])) {
      kind = ToolKind.package;
      label = '调用工具';
    } else {
      kind = ToolKind.generic;
      label = _humanize(name);
    }

    final resolved =
        (displayLabel != null && displayLabel.trim().isNotEmpty) ? displayLabel.trim() : label;
    return ToolKindInfo(kind: kind, label: resolved);
  }

  static bool _in(String value, List<String> set) => set.contains(value);

  /// Fallback label for an unknown tool id: replace separators with spaces and
  /// keep it readable. Never returns “通用 API”.
  static String _humanize(String name) {
    if (name.isEmpty) return '工具调用';
    return name.replaceAll('_', ' ').replaceAll('-', ' ').trim();
  }
}

@immutable
class ToolKindInfo {
  const ToolKindInfo({required this.kind, required this.label});
  final ToolKind kind;
  final String label;
}

/// Parses `<param name="...">value</param>` markup into a map and builds the
/// compact summaries shown in the capsule and detail title.
class ToolParamParser {
  const ToolParamParser._();

  static final RegExp _paramRe =
      RegExp(r'<param\s+name="([^"]+)">([\s\S]*?)</param>');

  static Map<String, String> parse(String markup) {
    final out = <String, String>{};
    if (markup.trim().isEmpty) return out;
    for (final m in _paramRe.allMatches(markup)) {
      final key = unescape(m.group(1)!).trim();
      final value = unescape(m.group(2)!).trim();
      if (key.isNotEmpty) out[key] = value;
    }
    return out;
  }

  static String unescape(String s) => s
      .replaceAll('&lt;', '<')
      .replaceAll('&gt;', '>')
      .replaceAll('&quot;', '"')
      .replaceAll('&#39;', "'")
      .replaceAll('&amp;', '&');

  static const List<String> _targetKeys = <String>[
    'path',
    'file_path',
    'filepath',
    'url',
    'command',
    'cmd',
    'query',
    'pattern',
    'tool_name',
    'name',
    'message',
  ];

  static String target(Map<String, String> params) {
    for (final key in _targetKeys) {
      final value = params[key];
      if (value != null && value.trim().isNotEmpty) return value.trim();
    }
    return params.isEmpty ? '' : params.values.first.trim();
  }

  static String summarize(Map<String, String> params, {int limit = 140}) {
    if (params.isEmpty) return '';
    final parts = params.entries
        .map((e) => '${e.key}: ${_oneLine(e.value)}')
        .toList(growable: false);
    return clamp(parts.join(' · '), limit);
  }

  static String _oneLine(String value) =>
      value.replaceAll(RegExp(r'\s+'), ' ').trim();

  static String clamp(String value, int limit) =>
      value.length <= limit ? value : '${value.substring(0, limit)}…';
}
