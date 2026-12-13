#!/usr/bin/env python3
"""Add the always-on execution status block to the Workspace panel.

Runs after the defect-fix scripts (which rewrite WorkspacePanel), then applies the
iOS "system" terminal profile patch so both land in one ordered step. Idempotent.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path.cwd()
PANEL = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart"
TARGET = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ExecutionStatusOverlay.dart"
SOURCE = Path(__file__).resolve().parent / "ExecutionStatusOverlay.dart"

MARK = "operit_ios_execution_overlay"

OLD_IMPORT = "import 'package:flutter/material.dart';"
NEW_IMPORT = "import 'package:flutter/material.dart';\n\nimport 'execution/ExecutionStatusOverlay.dart';"

OLD_BODY = """      child: _buildWorkspaceLayout(),
    );"""
NEW_BODY = """      child: Stack(
        children: [
          _buildWorkspaceLayout(),
          // operit_ios_execution_overlay: full-width status strip, above the safe area.
          Positioned(
            left: 8,
            right: 8,
            bottom: 8 + MediaQuery.of(context).padding.bottom,
            child: ExecutionStatusOverlay(
              active: _terminalSessionEntries.isNotEmpty,
              sessionCount: _terminalSessionEntries.length,
            ),
          ),
        ],
      ),
    );"""


def install_overlay() -> None:
    if not PANEL.is_file() or not SOURCE.is_file():
        raise SystemExit("missing panel or overlay source")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    if not TARGET.is_file():
        shutil.copyfile(SOURCE, TARGET)
    source = PANEL.read_text()
    if MARK in source:
        print("execution overlay already installed")
        return
    if OLD_IMPORT not in source:
        raise SystemExit("WorkspacePanel: material import not found")
    source = source.replace(OLD_IMPORT, NEW_IMPORT, 1)
    if OLD_BODY not in source:
        raise SystemExit("WorkspacePanel: build body shape not recognised")
    source = source.replace(OLD_BODY, NEW_BODY, 1)
    PANEL.write_text(source)
    print("workspace: execution status overlay installed")


def main() -> int:
    install_overlay()
    # System /bin/sh terminal profile: no TIOCSCTTY on Apple sandbox hosts.
    sibling = Path(__file__).resolve().parent / "operit2-ios-terminal-system-profile.py"
    subprocess.run([sys.executable, str(sibling)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
