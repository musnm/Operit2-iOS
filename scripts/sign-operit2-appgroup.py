#!/usr/bin/env python3
"""Embed the App Group and the sandbox-spec 1.4a entitlements into Operit2 and
its share extension.

The App Group is what FileManager.containerURL(forSecurityApplicationGroupIdentifier:)
needs to resolve. On top of it, sandbox spec 1.4a requires these platform-level
entitlements on an unrestricted install:

    platform-application
    com.apple.private.security.no-sandbox
    com.apple.private.security.no-container
    com.apple.private.skip-library-validation

get-task-allow, dynamic-codesigning and run-unsigned-code stay rejected by
verify(): they change how the process is launched.

Usage: sign-operit2-appgroup.py <Runner.app> [--mode adhoc|bare] [--team TEAMID]
"""
from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

APP_GROUP = "group.app.operit.incoming"


def log(msg: str) -> None:
    print(f"[ent] {msg}", flush=True)


def find_ldid() -> str | None:
    for name in ("ldid", "ldid2"):
        found = shutil.which(name)
        if found:
            return found
    return None


def entitlements_for(bundle_id: str, team: str) -> dict:
    return {
        "application-identifier": f"{team}.{bundle_id}",
        "com.apple.developer.team-identifier": team,
        "com.apple.security.application-groups": [APP_GROUP],
        "platform-application": True,
        "com.apple.private.security.no-sandbox": True,
        "com.apple.private.security.no-container": True,
        "com.apple.private.skip-library-validation": True,
    }


def sign(ldid: str, binary: Path, entitlements: Path) -> None:
    log(f"ldid -S {binary}")
    proc = subprocess.run([ldid, f"-S{entitlements}", str(binary)],
                          capture_output=True, text=True)
    if proc.stderr.strip():
        log(f"  stderr: {proc.stderr.strip()[:800]}")
    if proc.returncode != 0:
        raise SystemExit(f"ldid failed on {binary} ({proc.returncode})")


def verify(ldid: str, binary: Path) -> None:
    proc = subprocess.run([ldid, "-e", str(binary)], capture_output=True, text=True)
    text = proc.stdout
    if APP_GROUP not in text:
        raise SystemExit(f"{APP_GROUP} missing from {binary}; dumped={text[:400]!r}")
    for banned in ("get-task-allow",
                   "dynamic-codesigning", "run-unsigned-code"):
        if banned in text:
            raise SystemExit(f"{banned} must never be present (rejected at launch)")
    log(f"verified {binary.name}: {APP_GROUP} + platform entitlements")


def main() -> int:
    if len(sys.argv) < 2:
        raise SystemExit(
            "usage: sign-operit2-appgroup.py <Runner.app> [--mode adhoc|bare] [--team TEAMID]")
    app = Path(sys.argv[1]).resolve()
    mode = "adhoc"
    team = "8KLRN8Q2NA"
    args = sys.argv[2:]
    for i, a in enumerate(args):
        if a == "--mode" and i + 1 < len(args):
            mode = args[i + 1]
        if a == "--team" and i + 1 < len(args):
            team = args[i + 1]

    if not app.is_dir():
        raise SystemExit(f"not a bundle: {app}")

    work = app.parent / "_appgroup"
    work.mkdir(parents=True, exist_ok=True)

    main_info = plistlib.loads((app / "Info.plist").read_bytes())
    main_id = main_info.get("CFBundleIdentifier", "app.operit")
    runner = app / main_info.get("CFBundleExecutable", "Runner")
    extension = app / "PlugIns" / "ShareExtension.appex" / "ShareExtension"

    targets = [(runner, main_id)]
    if extension.is_file():
        # The extension must carry the same group or the container is unusable.
        targets.append((extension, f"{main_id}.ShareExtension"))
    else:
        log(f"warning: no extension at {extension}")

    ldid = find_ldid()
    log(f"mode={mode} ldid={ldid} team={team}")

    for binary, bundle_id in targets:
        ent_path = work / f"{bundle_id}.entitlements"
        ent_path.write_bytes(plistlib.dumps(entitlements_for(bundle_id, team),
                                            fmt=plistlib.FMT_XML))
        log(f"entitlements for {bundle_id}: {ent_path}")
        if mode == "adhoc":
            if not ldid:
                raise SystemExit("ldid required for adhoc mode")
            sign(ldid, binary, ent_path)
            verify(ldid, binary)
        else:
            log("bare mode: entitlements written, signing left to the installer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
