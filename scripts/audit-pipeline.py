#!/usr/bin/env python3
"""Guard against silently dropping patches from the build pipeline.

Every scripts/*.py patch must either appear in run-defect-fixes.sh SCRIPTS or be
listed in SKIP with a reason. Unknown ones are reported loudly (warning) so a
rewrite of the shell script cannot quietly lose an optimisation; flip FATAL to
True once the list is confirmed clean.
"""
from __future__ import annotations

import sys
from pathlib import Path

FATAL = False

ROOT = Path.cwd()
SCRIPTS_DIR = ROOT / ".buildkit/scripts"
SH = SCRIPTS_DIR / "run-defect-fixes.sh"

SKIP = {
    "patch-ios-ish-link.py": "independent conditional workflow step: ish_engine=build",
    "integrate-selective-minis.py": "one-shot build-kit integration, not an app patch",
    "test-selective-minis.py": "workflow regression-test step",
    "prepare-operit2-ios16.py": "workflow step: compatibility overlay",
    "validate-operit2-ios16.py": "workflow step: compatibility gate",
    "sign-operit2-appgroup.py": "workflow step: signing",
    "patch-ios-ish-link.py": "workflow step: iSH link; conditional on ish_engine=build",
    "operit2-ios-terminal-system-profile.py": "invoked by operit2-ios-execution-overlay.py",
    "operit2-ios-build-error-dump.py": "diagnostics helper, not a patch",
    "add-operit2-pasteboard-reader.py": "superseded by paste-native swizzle",
    "operit2-ios-terminal-paste-direct.py": "superseded by paste-native swizzle",
    # spec 2.4 (stage2-ish): retired with the self-written ARM64 interpreter;
    # the stage2 engine is OpenMinis/ish-arm64 (see scripts/build-ish-xcframework.sh)
    "operit2-ios-guest-memory-lite.py": "spec 2.4 retired: old ARM64 interpreter replaced by OpenMinis/ish-arm64",
    "operit2-ios-guest-rlimit.py": "spec 2.4 retired: old ARM64 interpreter replaced by OpenMinis/ish-arm64",
    "operit2-ios-guest-fork.py": "spec 2.4 retired: old ARM64 interpreter replaced by OpenMinis/ish-arm64",
    "operit2-ios-guest-pump.py": "spec 2.4 retired: old ARM64 interpreter replaced by OpenMinis/ish-arm64",
}


def main() -> int:
    if not SH.is_file():
        raise SystemExit(f"missing {SH}")
    body = SH.read_text()
    unknown = []
    for path in sorted(SCRIPTS_DIR.glob("*.py")):
        name = path.name
        if name == "audit-pipeline.py" or name in SKIP:
            continue
        if name not in body:
            unknown.append(name)
    if unknown:
        for name in unknown:
            print(f"::warning::patch not wired into build: {name}")
        if FATAL:
            print("::error::add it to SCRIPTS in run-defect-fixes.sh or to SKIP in audit-pipeline.py")
            return 1
        print("pipeline audit: warnings only (FATAL=False)")
        return 0
    print(f"pipeline audit: all {len(list(SCRIPTS_DIR.glob('*.py')))} scripts accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
