#!/usr/bin/env python3
"""Add the always-on execution feed to the Workspace panel (Minis-style rows)."""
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
          // operit_ios_execution_overlay: always-on execution feed, above safe area.
          Positioned(
            left: 8,
            right: 8,
            bottom: 8 + MediaQuery.of(context).padding.bottom,
            child: ExecutionStatusOverlay(
              active: _terminalSessionEntries.isNotEmpty,
              sessionCount: _terminalSessionEntries.length,
              titles: _terminalSessionEntries
                  .map((session) => session.sessionName)
                  .toList(growable: false),
              running: _terminalSessionEntries
                  .map((session) => session.commandRunning)
                  .toList(growable: false),
            ),
          ),
        ],
      ),
    );"""


def install_overlay() -> None:
    if not PANEL.is_file() or not SOURCE.is_file():
        raise SystemExit("missing panel or overlay source")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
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
    print("workspace: execution feed installed")


def main() -> int:
    install_overlay()
    sibling = Path(__file__).resolve().parent / "operit2-ios-terminal-system-profile.py"
    subprocess.run([sys.executable, str(sibling)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
