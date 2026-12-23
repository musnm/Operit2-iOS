#!/usr/bin/env python3
"""Prefer discovered jailbreak shells and retain the actually probed PTY spec."""
from pathlib import Path
import argparse
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());a=p.parse_args()
f=a.root/'hosts/ios/src/terminal.rs';s=f.read_text(); marker='operit_ios_native_shell_probe_v2'
if marker in s:
 print('native shell probe already fixed');raise SystemExit(0)
old='''    /// Probes one shell host with and without controlling-TTY job control.
    fn probeShellHost(host: &NativePtyTerminalHost) -> bool {
        if host.probe("/").is_ok() {
            return true;
        }
        host.clone().withControllingTty(false).probe("/").is_ok()
    }
'''
new='''    /// Returns the exact PTY configuration that passed probing.
    fn probeShellHost(host: &NativePtyTerminalHost) -> Option<NativePtyTerminalHost> {
        if host.probe("/").is_ok() { return Some(host.clone()); }
        // operit_ios_native_shell_probe_v2: preserve the no-ctty fallback;
        // using the original host after a successful fallback broke launch.
        let fallback = host.clone().withControllingTty(false);
        if fallback.probe("/").is_ok() { Some(fallback) } else { None }
    }
'''
assert s.count(old)==1,'probe anchor mismatch'
s=s.replace(old,new,1)
start='''    /// Builds the environment for a shell inside a discovered bootstrap root.
    fn shellEnvironment(program: &str) -> Vec<(String, String)> {
'''
end='''    /// Detects a usable privileged shell across jailbroken, roothide and TrollStore hosts.
'''
i=s.index(start);j=s.index(end,i)
newenv='''    /// Builds PATH and library lookup from the exact discovered bootstrap prefix.
    fn shellEnvironment(program: &str) -> Vec<(String, String)> {
        let mut root = "";
        for suffix in ["/usr/bin/sh", "/bin/sh", "/usr/bin/bash", "/bin/bash", "/usr/bin/zsh"] {
            if let Some(prefix) = program.strip_suffix(suffix) {
                root = prefix;
                break;
            }
        }
        let mut paths = Vec::new();
        if !root.is_empty() {
            for item in ["/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin"] {
                paths.push(format!("{root}{item}"));
            }
        }
        for item in ["/usr/bin", "/bin", "/usr/sbin", "/sbin", "/var/jb/usr/bin", "/var/jb/bin"] {
            if !paths.iter().any(|path| path == item) { paths.push(item.to_string()); }
        }
        let mut environment = vec![("SHELL".to_string(), program.to_string()), ("PATH".to_string(), paths.join(":"))];
        if !root.is_empty() { environment.push(("DYLD_LIBRARY_PATH".to_string(), format!("{root}/usr/lib"))); }
        environment
    }

'''
s=s[:i]+newenv+s[j:]
old='''        let stock = NativePtyTerminalHost::systemShell();
        if Self::probeShellHost(&stock) {
            return (stock, true);
        }
'''
assert s.count(old)==1,'stock probe anchor mismatch'
s=s.replace(old,'''        // Search discovered bootstrap roots before Apple's sandbox /bin/sh.
        // Otherwise the stock shell may probe successfully first and mask the
        // actual privileged shell on rootless/roothide devices.
''',1)
old='''                if Self::probeShellHost(&host) {
                    return (host, true);
                }
'''
assert s.count(old)==1,'candidate probe anchor mismatch'
s=s.replace(old,'''                if let Some(usable) = Self::probeShellHost(&host) {
                    return (usable, true);
                }
''',1)
anchor='''        (NativePtyTerminalHost::systemShell(), false)
    }
'''
assert s.count(anchor)==1
s=s.replace(anchor,'''        let stock = NativePtyTerminalHost::systemShell();
        if let Some(usable) = Self::probeShellHost(&stock) { return (usable, true); }
        (stock, false)
    }
''',1)
f.write_text(s)
print('patched: dynamic root preference, bootstrap PATH, retained no-ctty PTY fallback')
