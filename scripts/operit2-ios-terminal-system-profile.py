#!/usr/bin/env python3
"""Make the iOS "system" terminal profile usable (available = true).

Two upstream edits, both iOS-only in effect:

1. hosts/common/operit-host-native-terminal/src/lib.rs
   PtyCommandSpec::systemShell(): Apple sandbox hosts must not take the
   controlling TTY (TIOCSCTTY fails inside the App sandbox), and on a roothide
   jailbreak the real shell is /var/jb/usr/bin/sh. Fall back to /bin/sh when the
   jbroot path is absent.

2. hosts/ios/src/terminal.rs
   IosTerminalHost::new(): probe with controllingTty disabled and treat the
   profile as available when a real shell exists, so the UI can select it.

Markers keep the script idempotent.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
LIB = ROOT / "hosts/common/operit-host-native-terminal/src/lib.rs"
IOS_TERM = ROOT / "hosts/ios/src/terminal.rs"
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

OLD_PROBE = '''        let systemShell = NativePtyTerminalHost::systemShell();
        let systemShellAvailable = systemShell.probe("/").is_ok();'''

NEW_PROBE = '''        // operit_ios_system_terminal_fix: Apple sandbox cannot take the controlling
        // TTY, so probe without it; allow selection whenever a real shell exists.
        let systemShell = NativePtyTerminalHost::systemShell().withControllingTty(false);
        let systemShellAvailable = systemShell.probe("/").is_ok()
            || std::path::Path::new("/var/jb/usr/bin/sh").exists()
            || std::path::Path::new("/bin/sh").exists();'''


def patch(path: Path, old: str, new: str, label: str) -> bool:
    if not path.is_file():
        raise SystemExit(f"missing {label}: {path}")
    src = path.read_text()
    if MARK in src:
        print(f"{label}: already patched")
        return False
    if old not in src:
        raise SystemExit(f"{label}: expected pattern not found")
    path.write_text(src.replace(old, new, 1))
    print(f"{label}: patched")
    return True


def main() -> int:
    changed = patch(LIB, OLD_SPEC, NEW_SPEC, "terminal lib systemShell")

    # terminal.rs::new() may already have been rewritten by
    # fix-operit2-terminal-env.py (roothide-aware detection + no-TTY probe),
    # which this build kit runs earlier. In that case the probe fix is already
    # covered and must not be re-applied.
    term_src = IOS_TERM.read_text()
    if MARK in term_src or 'operit_ios_terminal_env_fix' in term_src:
        print("ios terminal probe: already handled by terminal-env detection")
    elif OLD_PROBE in term_src:
        changed |= patch(IOS_TERM, OLD_PROBE, NEW_PROBE, "ios terminal probe")
    else:
        raise SystemExit("ios terminal probe: neither original nor patched form found")

    # Verify our lib.rs replacement landed (other specs keep their own
    # controlling-TTY flags, so a global grep would be wrong here).
    if NEW_SPEC not in LIB.read_text():
        raise SystemExit("systemShell patch did not apply")
    print("system terminal profile enabled" if changed else "nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(main())
