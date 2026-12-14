#!/usr/bin/env python3
"""Neutralise the recursive script chains in the legacy clipboard/terminal patches.

- clipboard-button.py used to glob-run every operit2-ios-*.py (double-apply, anchor wars).
- terminal-env.py used to call clipboard-button.py (propagating its failure).

Both are now restricted; the workflow applies the real patches explicitly in order.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
BK = ROOT / ".buildkit/scripts"
CLIP = BK / "fix-operit2-clipboard-button.py"
TERM = BK / "fix-operit2-terminal-env.py"

OLD_GLOB = """    here = Path(__file__).resolve().parent
    for tool in sorted(glob.glob(str(here / "operit2-ios-*.py"))):
        subprocess.run([_sys.executable, tool], check=True)"""
NEW_GLOB = """    # operit_ios_globguard: only run the two real companions.
    here = Path(__file__).resolve().parent
    for _name in ("operit2-ios-guest-memory.py", "operit2-ios-browser-safe-js.py"):
        _tool = here / _name
        if _tool.is_file():
            subprocess.run([_sys.executable, str(_tool)], check=True)"""

OLD_CALL = """    subprocess.run(
        [_sys.executable, str(Path(__file__).resolve().with_name("fix-operit2-clipboard-button.py"))],
        check=True,
    )"""
NEW_CALL = """    # operit_ios_globguard: clipboard-button is applied explicitly by the workflow.
    pass"""


def patch(path: Path, old: str, new: str, label: str) -> None:
    if not path.is_file():
        print(f"globguard: missing {path}, skip {label}")
        return
    src = path.read_text()
    if old not in src:
        print(f"globguard: {label} anchor absent, skip")
        return
    path.write_text(src.replace(old, new, 1))
    print(f"globguard: {label} patched")


def main() -> int:
    patch(CLIP, OLD_GLOB, NEW_GLOB, "clipboard glob")
    patch(TERM, OLD_CALL, NEW_CALL, "terminal-env clipboard call")
    print("globguard: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
