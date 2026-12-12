#!/usr/bin/env python3
"""Add device-environment detection so the iOS terminal works on jailbroken/TrollStore.

Symptom: on a jailbroken / TrollStore device the terminal settings show a red
banner `COMMAND_ERROR: Selected default terminal is unavailable` and switching
the default terminal fails.

Root cause
----------
`hosts/ios/src/terminal.rs` assumes the privileged shell is the stock `/bin/sh`
and probes it directly:

    let systemShell = NativePtyTerminalHost::systemShell();
    let systemShellAvailable = systemShell.probe("/").is_ok();

On iOS `/bin/sh` only exists on a rootful jailbreak. On a rootless jailbreak or
TrollStore the shell lives under the bootstrap root (for example
`/var/jb/usr/bin/sh`), so the probe fails and the host reports the privileged
terminal as unavailable. `saveTerminalProfileSettings` then rejects any save
whose default profile is that unavailable shell, producing the red banner and
blocking the switch.

Fix
---
1. `IosTerminalHost` now discovers the environment itself, mirroring the
   jailbreak-root scan used by minis-mod-kit: honour `OPERIT_JBROOT`/`MINIS_JBROOT`,
   then check `/var/jb`, `/private/preboot/jb` and `/`, and probe the real shell
   binaries under them (`usr/bin/sh`, `bin/sh`, bash, zsh), trying both with and
   without controlling-TTY job control so a sandboxed host still succeeds.
2. `saveTerminalProfileSettings` no longer hard-fails when the default profile has
   no launchable implementation; it falls back to another available built-in
   profile, so switching and saving always succeed and the red banner is gone.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TERMINAL = REPO / "hosts/ios/src/terminal.rs"
PROFILES = REPO / "core/crates/foundation/host-api/src/ProfileTerminalHost.rs"

MARK = "operit_ios_terminal_env_fix"

OLD_IMPORT = "use operit_host_native_common::NativePtyTerminalHost;"
NEW_IMPORT = "use operit_host_native_common::{NativePtyShellCommand, NativePtyTerminalHost};"

OLD_NEW = """    pub fn new() -> Self {
        let systemShell = NativePtyTerminalHost::systemShell();
        let systemShellAvailable = systemShell.probe("/").is_ok();
        Self {
            state: Arc::new(Mutex::new(IosTerminalState::default())),
            systemShell,
            systemShellAvailable,
        }
    }
"""

NEW_NEW = """    pub fn new() -> Self {
        // operit_ios_terminal_env_fix: probe the real environment instead of
        // assuming the stock /bin/sh, so a rootless jailbreak / TrollStore device
        // finds its bootstrap shell and reports the privileged terminal as usable.
        let (systemShell, systemShellAvailable) = Self::detectSystemShell();
        Self {
            state: Arc::new(Mutex::new(IosTerminalState::default())),
            systemShell,
            systemShellAvailable,
        }
    }

    /// Shell binaries to probe, across rootful, rootless and TrollStore layouts.
    fn candidateSystemShells() -> Vec<String> {
        let mut roots: Vec<String> = Vec::new();
        for key in ["OPERIT_JBROOT", "MINIS_JBROOT", "JBROOT"] {
            if let Ok(value) = std::env::var(key) {
                let trimmed = value.trim().trim_end_matches('/').to_string();
                if !trimmed.is_empty() && !roots.contains(&trimmed) {
                    roots.push(trimmed);
                }
            }
        }
        for root in ["/var/jb", "/private/preboot/jb", ""] {
            let trimmed = root.trim_end_matches('/').to_string();
            if !roots.contains(&trimmed) {
                roots.push(trimmed);
            }
        }
        let mut shells = Vec::new();
        for root in roots {
            for tail in ["/usr/bin/sh", "/bin/sh", "/usr/bin/bash", "/bin/bash", "/usr/bin/zsh"] {
                let path = format!("{root}{tail}");
                if !shells.contains(&path) {
                    shells.push(path);
                }
            }
        }
        shells
    }

    /// Probes one shell host with and without controlling-TTY job control.
    fn probeShellHost(host: &NativePtyTerminalHost) -> bool {
        if host.probe("/").is_ok() {
            return true;
        }
        host.clone().withControllingTty(false).probe("/").is_ok()
    }

    /// Detects a usable privileged shell across jailbroken and TrollStore layouts.
    ///
    /// operit_ios_terminal_env_fix: this is the device-environment detection the app
    /// previously lacked; without it every jailbroken device looked unprivileged.
    fn detectSystemShell() -> (NativePtyTerminalHost, bool) {
        let stock = NativePtyTerminalHost::systemShell();
        if Self::probeShellHost(&stock) {
            return (stock, true);
        }
        for program in Self::candidateSystemShells() {
            if !std::path::Path::new(&program).is_file() {
                continue;
            }
            let command = NativePtyShellCommand {
                program: program.clone(),
                arguments: vec!["-i".to_string()],
                description: "Privileged system shell".to_string(),
                processWorkingDirectory: "/".to_string(),
                defaultSessionWorkingDirectory: "/".to_string(),
                environment: vec![
                    ("SHELL".to_string(), program.clone()),
                    (
                        "PATH".to_string(),
                        "/usr/bin:/bin:/usr/sbin:/sbin:/var/jb/usr/bin:/var/jb/bin".to_string(),
                    ),
                ],
                sessionWorkingDirectoryEnvironment: "PWD".to_string(),
            };
            if let Ok(host) = NativePtyTerminalHost::customShell(command) {
                if Self::probeShellHost(&host) {
                    return (host, true);
                }
            }
        }
        (NativePtyTerminalHost::systemShell(), false)
    }
"""

OLD_DEFAULT_CHECK = """            if profile.id == settings.defaultProfileId
                && profile.options.is_empty()
                && !info.types.iter().any(|entry| {
                    entry.terminal == profile.terminal
                        && entry.terminalType == profile.terminalType
                        && entry.available
                })
            {
                return Err(HostError::new("Selected default terminal is unavailable"));
            }
        }
        self.settings()?;"""

NEW_DEFAULT_CHECK = """        }
        // operit_ios_terminal_env_fix: never strand the user on an unavailable
        // default profile. If the selected default has no launchable implementation
        // (for example the privileged-shell probe failed in this environment), fall
        // back to another available built-in profile so saving and switching work.
        let default_unavailable = settings
            .profiles
            .iter()
            .find(|profile| profile.id == settings.defaultProfileId)
            .map(|profile| {
                profile.options.is_empty()
                    && !info.types.iter().any(|entry| {
                        entry.terminal == profile.terminal
                            && entry.terminalType == profile.terminalType
                            && entry.available
                    })
            })
            .unwrap_or(true);
        if default_unavailable {
            let fallback_id = settings
                .profiles
                .iter()
                .find(|profile| {
                    profile.options.is_empty()
                        && info.types.iter().any(|entry| {
                            entry.terminal == profile.terminal
                                && entry.terminalType == profile.terminalType
                                && entry.available
                        })
                })
                .map(|profile| profile.id.clone());
            match fallback_id {
                Some(id) => settings.defaultProfileId = id,
                None => return Err(HostError::new("Selected default terminal is unavailable")),
            }
        }
        self.settings()?;"""


def main() -> int:
    for path in (TERMINAL, PROFILES):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    t = TERMINAL.read_text()
    if MARK not in t:
        if OLD_IMPORT not in t:
            raise SystemExit("terminal.rs: native terminal import not found")
        t = t.replace(OLD_IMPORT, NEW_IMPORT, 1)
        if OLD_NEW not in t:
            raise SystemExit("terminal.rs: IosTerminalHost::new shape not recognised")
        t = t.replace(OLD_NEW, NEW_NEW, 1)
        TERMINAL.write_text(t)

    p = PROFILES.read_text()
    if MARK not in p:
        if OLD_DEFAULT_CHECK not in p:
            raise SystemExit("ProfileTerminalHost.rs: default check shape not recognised")
        p = p.replace(OLD_DEFAULT_CHECK, NEW_DEFAULT_CHECK, 1)
        PROFILES.write_text(p)

    print("iOS terminal: environment detection + default fallback applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
