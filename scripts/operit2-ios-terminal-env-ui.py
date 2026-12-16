#!/usr/bin/env python3
"""Show the actual iOS terminal environment in the terminal settings page.

The environment detection added to the host was invisible: it only affected which
profile could start. This adds an `环境探测` section that calls the existing
`terminalInfo` route and lists every registered terminal implementation with its
live availability, so a roothide/rootless user can see what was found.

Upstream v2.0.0-preview.53 reworded the `build` doc comment in
`TerminalProfilesSettings` (satin selection cards, header add action), so the
anchor below matches that text. A moved anchor prints a skip instead of aborting
the pipeline.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
SETTINGS = REPO / "apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart"

MARK = "operit_ios_terminal_env_ui"

OLD_FIELDS = "  bool _storageBusy = false;"
NEW_FIELDS = """  bool _storageBusy = false;
  RuntimeTerminalInfo? _environment;
  Object? _environmentError;
  bool _environmentLoading = false;"""

OLD_INIT = """    unawaited(_load());
    unawaited(_loadStorage());"""
NEW_INIT = """    unawaited(_load());
    unawaited(_loadStorage());
    unawaited(_loadEnvironment());"""

ENV_METHOD = """  /// Reads the host's registered terminal implementations and their availability.
  ///
  /// operit_ios_terminal_env_ui: environment detection is otherwise invisible.
  Future<void> _loadEnvironment() async {
    if (_environmentLoading) {
      return;
    }
    setState(() => _environmentLoading = true);
    try {
      final info = await widget.clients.servicesRuntimeTerminalService
          .terminalInfo(targetNodeId: null);
      if (!mounted) {
        return;
      }
      setState(() {
        _environment = info;
        _environmentError = null;
      });
    } catch (error) {
      if (mounted) {
        setState(() => _environmentError = error);
      }
    } finally {
      if (mounted) {
        setState(() => _environmentLoading = false);
      }
    }
  }

  /// Builds the environment probe card shown above the profile list.
  Widget _environmentSection(AppLocalizations l10n, ColorScheme colors) {
    final info = _environment;
    return WorkspaceSettingsSection(
      title: '环境探测',
      description: '读取本机终端后端与原生 shell 的实际可用性。',
      children: [
        if (_environmentError != null) ...[
          SelectableText(
            '$_environmentError',
            style: TextStyle(color: colors.error),
          ),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton(
              onPressed: _loadEnvironment,
              child: Text(l10n.retry),
            ),
          ),
        ] else if (info == null)
          const Center(child: M3LoadingIndicator())
        else ...[
          SelectableText(
            '平台：${info.platform}    默认：${info.terminal}/${info.terminalType}',
          ),
          const SizedBox(height: 6),
          for (final entry in info.types)
            ListTile(
              dense: true,
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                entry.available ? Icons.check_circle_outline : Icons.block,
                color: entry.available ? Colors.green : colors.error,
              ),
              title: Text(
                entry.description.isNotEmpty
                    ? entry.description
                    : '${entry.terminal}/${entry.terminalType}',
              ),
              subtitle: Text('${entry.terminal}/${entry.terminalType}'),
              trailing: Text(
                entry.available ? '可用' : '不可用',
                style: TextStyle(
                  color: entry.available ? Colors.green : colors.error,
                ),
              ),
            ),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton(
              onPressed: _loadEnvironment,
              child: const Text('重新探测'),
            ),
          ),
        ],
      ],
    );
  }

  /// Shows saved profiles with satin selection cards, header add action, and inline edit/delete.
  @override
  Widget build(BuildContext context) {"""

OLD_SHOWS = "  /// Shows saved profiles with satin selection cards, header add action, and inline edit/delete.\n  @override\n  Widget build(BuildContext context) {"

OLD_INSERT = """        ),
        if (_storage != null || _storageError != null) _storageSection(l10n),"""
NEW_INSERT = """        ),
        _environmentSection(l10n, colors),
        if (_storage != null || _storageError != null) _storageSection(l10n),"""


def main() -> int:
    if not SETTINGS.is_file():
        raise SystemExit(f"missing {SETTINGS}")
    source = SETTINGS.read_text()
    if MARK in source:
        print("terminal environment UI already applied")
        return 0
    for old, new in [(OLD_FIELDS, NEW_FIELDS), (OLD_INIT, NEW_INIT), (OLD_SHOWS, ENV_METHOD), (OLD_INSERT, NEW_INSERT)]:
        if old not in source:
            print(f"TerminalProfilesSettings: pattern gone upstream ({old[:50]!r}), skip")
            return 0
        source = source.replace(old, new, 1)
    SETTINGS.write_text(source)
    print("terminal settings: environment probe section added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
