#!/usr/bin/env python3
"""iOS terminal environment detection, including roothide, plus profile pruning.

Symptom: on a jailbroken / roothide / TrollStore device the privileged terminal is
reported unavailable, so the red banner appears and switching the default terminal
does not stick.

Root cause
----------
`hosts/ios/src/terminal.rs` assumed the privileged shell was the stock `/bin/sh`.
roothide keeps its bootstrap under a randomised `.jbroot-<hash>` path, rootless
jailbreaks use `/var/jb`, so the probe failed and the privileged profile was
unavailable. Because that unavailable profile stayed in the list, selecting it was
rejected (or silently reverted), which is exactly "switching does not work".

Fix
---
1. Discover the bootstrap root from `JBROOT`/`MINIS_JBROOT`, from the injected
   loader list (`DYLD_INSERT_LIBRARIES` contains `<jbroot>/usr/lib/...`), and by
   scanning container parents for `.jbroot*` directories; probe `usr/bin/sh`,
   `bin/sh`, bash and zsh with and without controlling-TTY, exporting the
   bootstrap library path for the spawned shell.
2. Prune built-in profiles whose implementation cannot launch here, so the list
   only offers working terminals and a switch always sticks.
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
        // assuming the stock /bin/sh. Rootless and roothide bootstraps keep the
        // shell under a random prefix, so without discovery every such device
        // looked unprivileged and terminal switching could not work.
        let (systemShell, systemShellAvailable) = Self::detectSystemShell();
        Self {
            state: Arc::new(Mutex::new(IosTerminalState::default())),
            systemShell,
            systemShellAvailable,
        }
    }

    /// Bootstrap roots to search, including roothide's randomised `.jbroot` paths.
    fn candidateRoots() -> Vec<String> {
        let mut roots: Vec<String> = Vec::new();
        let mut push = |root: &str| {
            let trimmed = root.trim().trim_end_matches('/');
            if !trimmed.is_empty() && !roots.iter().any(|entry| entry == trimmed) {
                roots.push(trimmed.to_string());
            }
        };
        for key in ["OPERIT_JBROOT", "MINIS_JBROOT", "JBROOT"] {
            if let Ok(value) = std::env::var(key) {
                push(&value);
            }
        }
        // roothide injects its loader from the randomised bootstrap root.
        if let Ok(injected) = std::env::var("DYLD_INSERT_LIBRARIES") {
            for entry in injected.split(':') {
                if let Some(index) = entry.find(".jbroot") {
                    let end = entry[index..]
                        .find('/')
                        .map(|offset| index + offset)
                        .unwrap_or(entry.len());
                    push(&entry[..end]);
                }
            }
        }
        // Scan the container parents where roothide parks its hidden bootstrap.
        for parent in [
            "/var/containers/Bundle/Application",
            "/private/var/containers/Bundle/Application",
            "/var/mobile/Containers/Shared/AppGroup",
            "/var/mobile/Library",
        ] {
            if let Ok(entries) = std::fs::read_dir(parent) {
                for entry in entries.flatten() {
                    let name = entry.file_name().to_string_lossy().to_string();
                    if name.contains(".jbroot") {
                        if let Some(text) = entry.path().to_str() {
                            push(text);
                        }
                    }
                }
            }
        }
        for fixed in ["/var/jb", "/private/preboot/jb"] {
            push(fixed);
        }
        roots.push(String::new());
        roots
    }

    /// Shell binaries to probe, across rootful, rootless, roothide and stock layouts.
    fn candidateSystemShells() -> Vec<String> {
        let mut shells = Vec::new();
        for root in Self::candidateRoots() {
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

    /// Builds the environment for a shell inside a discovered bootstrap root.
    fn shellEnvironment(program: &str) -> Vec<(String, String)> {
        let mut environment = vec![
            ("SHELL".to_string(), program.to_string()),
            (
                "PATH".to_string(),
                "/usr/bin:/bin:/usr/sbin:/sbin:/var/jb/usr/bin:/var/jb/bin".to_string(),
            ),
        ];
        for marker in ["/usr/bin/", "/bin/"] {
            if let Some(position) = program.find(marker) {
                let root = &program[..position];
                environment.push((
                    "DYLD_LIBRARY_PATH".to_string(),
                    format!("{root}/usr/lib"),
                ));
                break;
            }
        }
        environment
    }

    /// Detects a usable privileged shell across jailbroken, roothide and TrollStore hosts.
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
                environment: Self::shellEnvironment(&program),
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

OLD_LET = "        let settings = if self.storage.exists(TERMINAL_PROFILES_PATH)? {"
NEW_LET = "        let mut settings = if self.storage.exists(TERMINAL_PROFILES_PATH)? {"

OLD_TAIL_SETTINGS = """        };
        settings.validate()?;
        state.settings = Some(settings.clone());
        Ok(settings)"""

NEW_TAIL_SETTINGS = """        };
        // operit_ios_terminal_env_fix: only keep terminals this device can launch.
        // A persisted privileged profile that the sandbox cannot start used to make
        // the default unrunnable, so a switch silently reverted or was rejected.
        let available_types: Vec<(String, String)> = match self.base.terminalInfo() {
            Ok(info) => info
                .types
                .iter()
                .filter(|entry| entry.available)
                .map(|entry| (entry.terminal.clone(), entry.terminalType.clone()))
                .collect(),
            Err(_) => Vec::new(),
        };
        if !available_types.is_empty() {
            let before = settings.profiles.len();
            settings.profiles.retain(|profile| {
                if !profile.options.is_empty() {
                    return true;
                }
                available_types.iter().any(|(terminal, kind)| {
                    *terminal == profile.terminal && *kind == profile.terminalType
                })
            });
            if !settings
                .profiles
                .iter()
                .any(|profile| profile.id == settings.defaultProfileId)
            {
                let fallback = settings.profiles.first().map(|profile| profile.id.clone());
                if let Some(id) = fallback {
                    settings.defaultProfileId = id;
                }
            }
            if settings.profiles.len() != before {
                settings.revision = settings.revision.saturating_add(1);
                self.storage
                    .writeBytesAtomically(TERMINAL_PROFILES_PATH, &settings.toBytes()?)?;
            }
        }
        settings.validate()?;
        state.settings = Some(settings.clone());
        Ok(settings)"""


def main() -> int:
    for path in (TERMINAL, PROFILES):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    terminal = TERMINAL.read_text()
    if MARK not in terminal:
        if OLD_IMPORT not in terminal:
            raise SystemExit("terminal.rs: import not found")
        terminal = terminal.replace(OLD_IMPORT, NEW_IMPORT, 1)
        if OLD_NEW not in terminal:
            raise SystemExit("terminal.rs: IosTerminalHost::new not recognised")
        terminal = terminal.replace(OLD_NEW, NEW_NEW, 1)
        TERMINAL.write_text(terminal)

    profiles = PROFILES.read_text()
    if MARK not in profiles:
        source = profiles.replace(OLD_LET, NEW_LET, 1)
        if OLD_TAIL_SETTINGS not in source:
            raise SystemExit("ProfileTerminalHost.rs: settings tail not recognised")
        source = source.replace(OLD_TAIL_SETTINGS, NEW_TAIL_SETTINGS, 1)
        PROFILES.write_text(source)

    # The clipboard paste button ships as its own patch; run it from here so the
    # existing workflow applies both without a new step.
    import subprocess
    import sys as _sys
    subprocess.run(
        [_sys.executable, str(Path(__file__).resolve().with_name("fix-operit2-clipboard-button.py"))],
        check=True,
    )
    print("iOS: roothide-aware terminal detection + launchable-profile pruning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())