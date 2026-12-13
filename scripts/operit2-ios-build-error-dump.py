#!/usr/bin/env python3
"""Surface the tail of the iOS build log when the app build fails.

The existing guard only forwards lines matching a few keywords, which can miss the
actual compiler diagnostic. This adds an unconditional tail of the last 60 lines as
annotations, so the failing file and message are always visible.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
BUILD = REPO / "tools/build_scripts/build_flutter_ios.py"

MARK = "operit_ios_build_error_dump"

ANCHOR = '                text = log.read_text(errors="replace")\n'
INJECT = (
    '                for tail_line in text.splitlines()[-60:]:\n'
    '                    print(f"::error file=diagnostics/ios.log::tail {tail_line.strip()[:400]}")\n'
)


def main() -> int:
    if not BUILD.is_file():
        raise SystemExit(f"missing {BUILD}")
    source = BUILD.read_text()
    if MARK in source or 'tail {tail_line' in source:
        print("build error tail dump already installed")
        return 0
    if ANCHOR not in source:
        raise SystemExit("build_flutter_ios.py: failure log anchor not found")
    source = source.replace(ANCHOR, ANCHOR + INJECT, 1)
    source = source.replace(
        "if __name__ == \"__main__\":",
        "# operit_ios_build_error_dump\nif __name__ == \"__main__\":",
        1,
    )
    BUILD.write_text(source)
    print("build failure tail is now reported as annotations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())