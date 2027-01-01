#!/usr/bin/env python3
"""Install the bundled chat appearance as a built-in ToolPkg theme template.

Copies `builtin_theme/` from this kit into the checked-out upstream tree at
`plugins/packages/buildin/stepback_theme/`. The upstream build then packs that
folder to `stepback_theme.toolpkg`, embeds it as a bundled resource, and the
app lists the template through `ThemeTemplateService.listTemplates()`.

Re-running is a no-op; a missing kit directory fails loudly.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "builtin_theme"
TARGET = Path.cwd() / "plugins/packages/buildin/stepback_theme"
MARKER_ID = "app.operit.theme.stepbackstyle"


def main() -> int:
    if not (KIT / "manifest.json").is_file():
        raise SystemExit(f"builtin theme sources missing: {KIT}")
    manifest = json.loads((KIT / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("toolpkg_id") != MARKER_ID:
        raise SystemExit("builtin theme manifest id drifted")
    for decl in manifest["themes"]:
        base = (KIT / decl["path"]).parent
        for entry in decl["files"]:
            if not base.joinpath(entry["path"]).is_file():
                raise SystemExit(f"missing theme resource: {entry['path']}")
    if TARGET.is_dir() and (TARGET / "manifest.json").is_file():
        existing = json.loads((TARGET / "manifest.json").read_text(encoding="utf-8"))
        if existing.get("toolpkg_id") == MARKER_ID:
            print("builtin theme already present, skip")
            return 0
    shutil.copytree(KIT, TARGET, dirs_exist_ok=True)
    print("builtin theme installed:", MARKER_ID)
    return 0


if __name__ == "__main__":
    sys.exit(main())
