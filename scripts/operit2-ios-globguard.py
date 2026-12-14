#!/usr/bin/env python3
"""Stop fix-operit2-clipboard-button.py from glob-running every iOS patch.

It used to run every operit2-ios-*.py beside it, which made unrelated patches run
twice and fight over the same anchors (terminal vs terminal-env, paste vs
terminal-paste-direct). Restrict it to its two real companions; the workflow runs
the rest explicitly.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
TARGET = ROOT / ".buildkit/scripts/fix-operit2-clipboard-button.py"

OLD = """    here = Path(__file__).resolve().parent
    for tool in sorted(glob.glob(str(here / "operit2-ios-*.py"))):
        subprocess.run([_sys.executable, tool], check=True)"""

NEW = """    # operit_ios_globguard: only run the two real companions; the workflow applies
    # the other operit2-ios-* patches explicitly in a fixed order.
    here = Path(__file__).resolve().parent
    for _name in ("operit2-ios-guest-memory.py", "operit2-ios-browser-safe-js.py"):
        _tool = here / _name
        if _tool.is_file():
            subprocess.run([_sys.executable, str(_tool)], check=True)"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    src = TARGET.read_text()
    if "operit_ios_globguard" in src:
        print("globguard: already applied")
        return 0
    if OLD not in src:
        print("globguard: glob block not found (upstream changed); skipping")
        return 0
    TARGET.write_text(src.replace(OLD, NEW, 1))
    print("globguard: clipboard-button now runs only its companions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
