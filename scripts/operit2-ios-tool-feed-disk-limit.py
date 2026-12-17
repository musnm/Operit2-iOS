#!/usr/bin/env python3
"""Raise the persisted per-call output limit from 800 to 200k characters.

800 was far too small (a 1000-char output lost its head). 200k keeps essentially
any real tool output intact while still bounding a pathological log.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
TARGET = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolFeedPersistence.dart"
MARK = "operit_ios_tool_feed_disk_limit"

OLD = "  static const int _maxOutput = 800;"
NEW = "  static const int _maxOutput = 200000;  // operit_ios_tool_feed_disk_limit (was 800)"


def main() -> int:
    if not TARGET.is_file():
        print("tool-feed-disk-limit: target missing, skipped")
        return 0
    src = TARGET.read_text()
    if MARK in src:
        print("tool-feed-disk-limit: already applied")
        return 0
    if OLD not in src:
        print("tool-feed-disk-limit: constant not found, skipped")
        return 0
    TARGET.write_text(src.replace(OLD, NEW, 1))
    print("tool-feed-disk-limit: _maxOutput 800 -> 200000")
    return 0


if __name__ == "__main__":
    sys.exit(main())
