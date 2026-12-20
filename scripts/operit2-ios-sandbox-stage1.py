#!/usr/bin/env python3
"""Sandbox stage 1 (no engine swap): 1.1 threads=1, 1.2 safepoint 4096,
1.3 run budget 250k, 1.4a entitlements, 1.4b CFFIXED_USER_HOME jbroot,
1.4c keep unavailable profiles + fallback default.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path.cwd()
MARK = "operit_ios_sandbox_stage1"

BRIDGE = ROOT / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"
ENT = ROOT / "apps/flutter/app/ios/Runner/Runner.entitlements"
PAR = ROOT / "hosts/common/operit-linux-runtime/backends/arm64/src/runtime/parallel.cpp"
TERM = ROOT / "hosts/ios/src/terminal.rs"
PROF = ROOT / "core/crates/foundation/host-api/src/ProfileTerminalHost.rs"
PBX = ROOT / "apps/flutter/app/ios/Runner.xcodeproj/project.pbxproj"


def subst(path: Path, old: str, new: str, label: str) -> None:
    if not path.is_file():
        print(f"stage1: {label} missing, skipped")
        return
    src = path.read_text()
    if old not in src:
        print(f"stage1: {label} anchor not found, skipped")
        return
    path.write_text(src.replace(old, new, 1))
    print(f"stage1: {label} patched")


def patch_pbx_libsearch() -> None:
    """Add build-ish/lib/ios-arm64 to LIBRARY_SEARCH_PATHS for all Runner configs.

    The Xcode link step resolves the libishcore library passed by the stage2
    link patch via -lishcore; without this path the linker fails with
    "Library not found for -lishcore".
    """
    if not PBX.is_file():
        print("stage1: project.pbxproj missing, libsearch skipped")
        return
    src = PBX.read_text()
    marker = "$(SRCROOT)/../../../../build-ish/lib/ios-arm64"
    if marker in src:
        print("stage1: LIBRARY_SEARCH_PATHS already has build-ish")
        return
    pat = re.compile(r'^(\s*)"\$\(DERIVED_FILE_DIR\)/Arm64Runtime",\s*$', re.M)

    def repl(m: re.Match[str]) -> str:
        return m.group(0) + "\n" + m.group(1) + '"' + marker + '",'

    new, n = pat.subn(repl, src)
    if n == 0:
        print("stage1: LIBRARY_SEARCH_PATHS anchor not found, skipped")
        return
    PBX.write_text(new)
    print(f"stage1: LIBRARY_SEARCH_PATHS += build-ish lib ({n} configs)")


def main() -> int:
    # 1.1 execution_threads = 1 (iOS) + 1.3 run budget 250k
    if BRIDGE.is_file():
        src = BRIDGE.read_text()
        if MARK not in src:
            src = src.replace(
                "  config.enable_fixed_acceleration = 1;",
                "  config.enable_fixed_acceleration = 1;\n"
                f"  config.execution_threads = 1;  // {MARK}: single-thread exec on iOS",
                1,
            )
            src = re.sub(
                r"static const uint64_t ORTRunBudget = \d+;",
                f"static const uint64_t ORTRunBudget = 250000;  // {MARK}: slice for UI",
                src,
                count=1,
            )
            BRIDGE.write_text(src)
            print("stage1: bridge threads=1, budget=250000")

    # Entitlements (1.4a)
    if ENT.is_file():
        src = ENT.read_text()
        if "platform-application" not in src:
            add = (
                "  <key>platform-application</key><true/>\n"
                "  <key>com.apple.private.security.no-sandbox</key><true/>\n"
                "  <key>com.apple.private.security.no-container</key><true/>\n"
                "  <key>com.apple.private.skip-library-validation</key><true/>\n"
            )
            src = src.replace("</dict>", add + "</dict>", 1)
            ENT.write_text(src)
            print("stage1: entitlements added")

    # 1.2 safepoint quantum
    subst(
        PAR,
        "std::min<uint64_t>(32768, budget / batch.size())",
        "std::min<uint64_t>(4096, budget / batch.size())  // operit_ios_sandbox_stage1",
        "safepoint 4096",
    )

    # 1.4b CFFIXED_USER_HOME -> jbroot candidate
    if TERM.is_file():
        src = TERM.read_text()
        if "CFFIXED_USER_HOME" not in src:
            anchor = "        // roothide injects its loader from the randomised bootstrap root."
            if anchor in src:
                ins = (
                    "        // operit_ios_sandbox_stage1: roothide sets CFFIXED_USER_HOME to\n"
                    "        // <jbroot>/var/root; strip the suffix to get the bootstrap root.\n"
                    "        if let Ok(home) = std::env::var(\"CFFIXED_USER_HOME\") {\n"
                    "            let trimmed = home.trim_end_matches('/');\n"
                    "            let jb = trimmed.strip_suffix(\"/var/root\").unwrap_or(trimmed);\n"
                    "            push(jb);\n"
                    "        }\n"
                )
                src = src.replace(anchor, ins + anchor, 1)
                TERM.write_text(src)
                print("stage1: CFFIXED_USER_HOME jbroot candidate added")
            else:
                print("stage1: CFFIXED anchor not found, skipped")

    # 1.4c keep profiles; fallback default to an available one
    if PROF.is_file():
        src = PROF.read_text()
        old_start = "            let before = settings.profiles.len();"
        if "operit_ios_sandbox_stage1_profiles" not in src and old_start in src:
            start = src.find(old_start)
            end_marker = "            if settings.profiles.len() != before {"
            end = src.find(end_marker, start)
            if start != -1 and end != -1:
                end = src.find("            }\n", end) + len("            }\n")
                new_block = (
                    "            // operit_ios_sandbox_stage1_profiles: keep unavailable profiles\n"
                    "            // (do not prune); fall back the default to a launchable one.\n"
                    "            let default_ok = settings\n"
                    "                .profiles\n"
                    "                .iter()\n"
                    "                .find(|profile| profile.id == settings.defaultProfileId)\n"
                    "                .map(|profile| {\n"
                    "                    profile.options.is_empty()\n"
                    "                        && available_types.iter().any(|(terminal, kind)| {\n"
                    "                            *terminal == profile.terminal && *kind == profile.terminalType\n"
                    "                        })\n"
                    "                })\n"
                    "                .unwrap_or(false);\n"
                    "            if !default_ok {\n"
                    "                if let Some(fallback) = settings.profiles.iter().find(|profile| {\n"
                    "                    profile.options.is_empty()\n"
                    "                        && available_types.iter().any(|(terminal, kind)| {\n"
                    "                            *terminal == profile.terminal && *kind == profile.terminalType\n"
                    "                        })\n"
                    "                }) {\n"
                    "                    settings.defaultProfileId = fallback.id.clone();\n"
                    "                    settings.revision = settings.revision.saturating_add(1);\n"
                    "                    self.storage\n"
                    "                        .writeBytesAtomically(TERMINAL_PROFILES_PATH, &settings.toBytes()?)?;\n"
                    "                }\n"
                    "            }\n"
                )
                src = src[:start] + new_block + src[end:]
                PROF.write_text(src)
                print("stage1: profiles kept, default falls back to an available profile")
            else:
                print("stage1: profile retain block not recognised, skipped")

    # stage2: make -lishcore resolvable
    patch_pbx_libsearch()

    print("stage1: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
