#!/usr/bin/env python3
"""Keep “执行中” from outliving the reply/run.

Fixes two stale-state paths:
  1. A persisted tool row saved with status=running is loaded after an app
     restart and no run is active, so the capsule/sheet forever thinks a tool
     is still running.
  2. A late history/tool row can call upsert() after endRun() already closed the
     turn; without a run-active gate the row reintroduces a running status.

The feed's hasRunning now requires runActive, upsert normalizes running rows
when idle, and the detail sheet only renders an active call as 执行中.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path.cwd()
EXEC = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution"
MARK = "operit_ios_tool_feed_stale_running"


def patch(path: Path, replacements: list[tuple[str, str]]) -> None:
    if not path.is_file():
        print(f"stale-running: {path.name} missing, skipped")
        return
    src = path.read_text()
    if MARK in src:
        print(f"stale-running: {path.name} already patched")
        return
    for old, new in replacements:
        if old not in src:
            raise SystemExit(f"stale-running: anchor not found in {path.name}: {old[:60]!r}")
        src = src.replace(old, new, 1)
    path.write_text(src)
    print(f"stale-running: {path.name} patched")


def main() -> int:
    patch(EXEC / "ToolCallFeed.dart", [
        (
            "  bool get hasRunning => _items.any((e) => e.isRunning);",
            "  // operit_ios_tool_feed_stale_running: only an active run can be running.\n"
            "  bool get hasRunning => runActive && _items.any((e) => e.isRunning);",
        ),
        (
            "  void upsert(ToolCallItem item) {\n    final index = _items.indexWhere((e) => e.id == item.id);",
            "  void upsert(ToolCallItem item) {\n"
            "    // operit_ios_tool_feed_stale_running: a late row after endRun is not running.\n"
            "    if (!runActive && item.isRunning) {\n"
            "      item = item.copyWith(status: 'cancelled');\n"
            "    }\n"
            "    final index = _items.indexWhere((e) => e.id == item.id);",
        ),
    ])
    patch(EXEC / "ToolFeedPersistence.dart", [
        (
            "      status: (m['status'] as String?) ?? 'success',",
            "      // operit_ios_tool_feed_stale_running: reloaded running rows are stale.\n"
            "      status: ((m['status'] as String?) ?? 'success') == 'running'\n"
            "          ? 'cancelled'\n"
            "          : ((m['status'] as String?) ?? 'success'),",
        ),
    ])
    patch(EXEC / "ToolLiveSheet.dart", [
        (
            "    return items.last.isRunning ? '执行中…' : '—';",
            "    // operit_ios_tool_feed_stale_running\n"
            "    return (widget.feed.runActive && items.last.isRunning) ? '执行中…' : '—';",
        ),
        (
            "  Widget _callDetail(ThemeData theme, ToolCallItem item) {\n    final running = item.isRunning;",
            "  Widget _callDetail(ThemeData theme, ToolCallItem item) {\n"
            "    final running = widget.feed.runActive && item.isRunning;",
        ),
        (
            "    if (running) {\n      icon = Icons.autorenew;\n      color = theme.colorScheme.primary;\n      text = '执行中';\n    } else if (item.status == 'failed') {",
            "    final staleRunning = !running && item.status == 'running';\n"
            "    if (running) {\n"
            "      icon = Icons.autorenew;\n"
            "      color = theme.colorScheme.primary;\n"
            "      text = '执行中';\n"
            "    } else if (staleRunning) {\n"
            "      icon = Icons.stop_circle_outlined;\n"
            "      color = Colors.orange;\n"
            "      text = '已结束';\n"
            "    } else if (item.status == 'failed') {",
        ),
    ])
    print("stale-running: feed/sheet idle-state reset installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
