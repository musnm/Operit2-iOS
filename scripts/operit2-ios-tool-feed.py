#!/usr/bin/env python3
"""Install the per-conversation tool feed widgets (Minis ToolLiveSheet port).

Stage 1 (this commit): ship ToolCallFeed + ToolLiveBar/ToolLiveSheetView into the
app lib so they compile. Wiring into the chat input section is done separately.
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
    for name in ("ToolCallFeed.dart", "ToolLiveBar.dart"):
        src = SRC / name
        if not src.is_file():
            raise SystemExit(f"missing source {src}")
        shutil.copyfile(src, DEST / name)
        print(f"tool feed: installed {name}")


def main() -> int:
    install()
    return 0


if __name__ == "__main__":
    sys.exit(main())
