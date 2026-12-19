#!/usr/bin/env python3
"""Fix the safepoint line left by operit2-ios-sandbox-stage1.py.

Stage 1 replaced the expression without the trailing `;`, leaving
`...batch.size())  // operit_ios_sandbox_stage1;` (semicolon commented out).
Restore the semicolon after the call.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
PAR = ROOT / "hosts/common/operit-linux-runtime/backends/arm64/src/runtime/parallel.cpp"
BROKEN = "std::min<uint64_t>(4096, budget / batch.size())  // operit_ios_sandbox_stage1;"
FIXED = "std::min<uint64_t>(4096, budget / batch.size());"


def main() -> int:
    if not PAR.is_file():
        print("stage1-fix: parallel.cpp missing, skipped")
        return 0
    src = PAR.read_text()
    if BROKEN not in src:
        print("stage1-fix: pattern not present (already ok or stage1 skipped)")
        return 0
    PAR.write_text(src.replace(BROKEN, FIXED, 1))
    print("stage1-fix: restored semicolon on safepoint line")
    return 0


if __name__ == "__main__":
    sys.exit(main())
