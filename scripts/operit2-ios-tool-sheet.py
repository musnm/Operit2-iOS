#!/usr/bin/env python3
"""Install the live tool *detail sheet* (`ToolLiveSheet.dart`) into the app lib.

Split out from `operit2-ios-tool-feed.py` so the growing widget set stays tidy:
that script ships the data model (`ToolCallFeed.dart`) and the floating capsule
(`ToolLiveBar.dart`); this one ships the non-full-screen detail sheet that the
capsule opens. The sheet shows a single tool call's live detail with ‹ N/总 ›
paging, the Agent task-detail header and the stop / sub-agent controls.

Idempotent and tolerant: a missing source is skipped with a printed reason,
never fatal.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
DEST = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution"
SRC = Path(__file__).resolve().parent


def install() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    name = "ToolLiveSheet.dart"
    src = SRC / name
    if not src.is_file():
        print(f"tool-sheet: missing source {src}; skipped (non-fatal)")
        return
    shutil.copyfile(src, DEST / name)
    print(f"tool-sheet: installed {name}")


def main() -> int:
    install()
    print("tool-sheet: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
