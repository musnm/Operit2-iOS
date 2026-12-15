#!/usr/bin/env python3
"""Make the tool feed persist per conversation (Minis rule).

Fixes build 97 behaviour: beginRun() cleared the list and visible required
runActive, so the capsule vanished when a turn ended. Now records persist for the
chat, the capsule stays visible, and elapsed freezes at the last run duration.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
TARGET = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart"
MARK = "operit_ios_tool_feed_persist"


def main() -> int:
    if not TARGET.is_file():
        print("tool feed persist: target missing, skipped")
        return 0
    src = TARGET.read_text()
    if MARK in src:
        print("tool feed persist: already patched")
        return 0
    src = src.replace(
        "bool get visible => runActive && _items.isNotEmpty;",
        "bool get visible => _items.isNotEmpty;  // operit_ios_tool_feed_persist",
        1,
    )
    src = src.replace(
        """  bool runActive = false;
  DateTime? runStartedAt;""",
        """  bool runActive = false;
  DateTime? runStartedAt;
  Duration lastRunDuration = Duration.zero;  // operit_ios_tool_feed_persist""",
        1,
    )
    src = src.replace(
        """  Duration get elapsed {
    final start = runStartedAt;
    if (start == null) return Duration.zero;
    final d = DateTime.now().difference(start);
    return d.isNegative ? Duration.zero : d;
  }""",
        """  Duration get elapsed {
    if (!runActive) return lastRunDuration;  // operit_ios_tool_feed_persist
    final start = runStartedAt;
    if (start == null) return Duration.zero;
    final d = DateTime.now().difference(start);
    return d.isNegative ? Duration.zero : d;
  }""",
        1,
    )
    src = src.replace(
        """  void beginRun() {
    runActive = true;
    runStartedAt = DateTime.now();
    _items.clear();
    runDetail = const ToolRunDetail();""",
        """  void beginRun() {
    runActive = true;
    runStartedAt = DateTime.now();
    // operit_ios_tool_feed_persist: keep this chat's history (Minis keeps blocks).
    runDetail = const ToolRunDetail();""",
        1,
    )
    src = src.replace(
        """  void endRun({String terminal = 'success'}) {
    runActive = false;""",
        """  void endRun({String terminal = 'success'}) {
    final _start = runStartedAt;
    if (_start != null) {
      lastRunDuration = DateTime.now().difference(_start);  // operit_ios_tool_feed_persist
    }
    runActive = false;""",
        1,
    )
    TARGET.write_text(src)
    print("tool feed persist: history retained, capsule always visible per chat")
    return 0


if __name__ == "__main__":
    sys.exit(main())
