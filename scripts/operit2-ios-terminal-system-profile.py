#!/usr/bin/env python3
"""Enable the iOS "system" terminal profile (available = true).

Only one upstream edit is needed here:

hosts/common/operit-host-native-terminal/src/lib.rs
  PtyCommandSpec::systemShell(): Apple sandbox hosts must not take the controlling
  TTY (TIOCSCTTY is denied inside the App sandbox). roothide keeps its shell under
  /var/jb, so prefer /var/jb/usr/bin/sh and fall back to /bin/sh.

terminal.rs::new() is left to fix-operit2-terminal-env.py, which already installs a
roothide-aware detector; touching it here would conflict with that script and with
its ordering. Idempotent via marker.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
LIB = ROOT / "hosts/common/operit-host-native-terminal/src/lib.rs"
MARK = "operit_ios_system_terminal_fix"

OLD_SPEC = '''            program: "/bin/sh".to_string(),
            controllingTty: !cfg!(target_os = "macos"),'''

NEW_SPEC = '''            // operit_ios_system_terminal_fix: roothide jbroot shell; Apple sandbox
            // hosts must not take the controlling TTY (TIOCSCTTY is denied).
            program: {
                if cfg!(target_os = "ios") {
                    let jb = "/var/jb/usr/bin/sh";
                    if std::path::Path::new(jb).exists() {
                        jb.to_string()
                    } else {
                        "/bin/sh".to_string()
                    }
                } else {
                    "/bin/sh".to_string()
                }
            },
            controllingTty: false,'''


def main() -> int:
    if not LIB.is_file():
        raise SystemExit(f"missing {LIB}")
    src = LIB.read_text()
    if MARK in src:
        print("terminal lib systemShell: already patched")
        return 0
    if OLD_SPEC not in src:
        raise SystemExit("terminal lib systemShell: expected pattern not found")
    LIB.write_text(src.replace(OLD_SPEC, NEW_SPEC, 1))
    print("terminal lib systemShell: patched (controllingTty=false, jbroot shell)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
