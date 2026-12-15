#!/usr/bin/env python3
"""Guard against silently dropping patches from the build pipeline.

Every scripts/*.py patch must either appear in run-defect-fixes.sh SCRIPTS or be
listed in SKIP with a reason. Unknown ones fail the build, so a rewrite of the
shell script can never quietly lose an optimisation again.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
SCRIPTS_DIR = ROOT / ".buildkit/scripts"
SH = SCRIPTS_DIR / "run-defect-fixes.sh"

SKIP = {
    # invoked by other patches / separate workflow steps
    "prepare-operit2-ios16.py": "workflow step: compatibility overlay",
    "validate-operit2-ios16.py": "workflow step: compatibility gate",
    "sign-operit2-appgroup.py": "workflow step: signing",
    "operit2-ios-terminal-system-profile.py": "invoked by operit2-ios-execution-overlay.py",
    "operit2-ios-guest-memory.py": "deprecated: broke runtime build (superseded by -lite)",
    "operit2-ios-guest-memory-anchor.py": "deprecated with guest-memory",
    "operit2-ios-guest-memory-lite.py": "listed in SCRIPTS (kept for clarity)",
    "operit2-ios-build-error-dump.py": "diagnostics helper, not a patch",
    "add-operit2-pasteboard-reader.py": "superseded by paste-native swizzle",
    "operit2-ios-terminal-paste-direct.py": "superseded by paste-native swizzle",
    # helper used by other patches
    "operit2-ios-globguard.py": "listed in SCRIPTS",
}


def main() -> int:
    if not SH.is_file():
        raise SystemExit(f"missing {SH}")
    body = SH.read_text()
    unknown = []
    for path in sorted(SCRIPTS_DIR.glob("*.py")):
        name = path.name
        if name == "audit-pipeline.py":
            continue
        if name in SKIP:
            continue
        if name in body:
            continue
        unknown.append(name)
    if unknown:
        for name in unknown:
            print(f"::error::patch not wired into build: {name}")
        print("Add it to SCRIPTS in run-defect-fixes.sh or to SKIP in audit-pipeline.py")
        return 1
    print(f"pipeline audit: all {len(list(SCRIPTS_DIR.glob('*.py')))} scripts accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
