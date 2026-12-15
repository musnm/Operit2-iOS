#!/usr/bin/env python3
"""Rehydrate the tool feed from chat history after an app restart.

Build 98 only created items for calls seen running, so killing the app lost the
capsule. Allow completed history rows to be imported into the per-chat feed, so
reopening a conversation repopulates it (Minis keeps blocks in history).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
TARGET = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart"
MARK = "operit_ios_tool_feed_history"

OLD = """      // Ignore rows for historical (already-finished) turns: only create an item
      // from a completion when we either saw it running or a run is active.
      if (existing == null && at == null && !feed.runActive) {
        return;
      }"""

NEW = """      // operit_ios_tool_feed_history: import completed history rows too, so the
      // capsule and detail sheet survive an app restart (Minis keeps blocks)."""


def main() -> int:
    if not TARGET.is_file():
        print("tool feed history: target missing, skipped")
        return 0
    src = TARGET.read_text()
    if MARK in src:
        print("tool feed history: already patched")
        return 0
    if OLD not in src:
        print("tool feed history: skip block not found, skipped")
        return 0
    TARGET.write_text(src.replace(OLD, NEW, 1))
    print("tool feed history: completed history rows now rehydrate the feed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
