#!/usr/bin/env python3
"""Execution feed: only show while a command is actually running in this workspace."""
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
          // operit_ios_execution_overlay: only during a running command in this workspace.
          Positioned(
            left: 8,
            right: 8,
            bottom: 8 + MediaQuery.of(context).padding.bottom,
            child: ExecutionStatusOverlay(
              active: _terminalSessionEntries.any((session) => session.commandRunning),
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


def main() -> int:
    if not PANEL.is_file() or not SOURCE.is_file():
        raise SystemExit("missing panel or overlay source")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, TARGET)
    src = PANEL.read_text()
    if MARK not in src:
        if OLD_IMPORT not in src:
            raise SystemExit("WorkspacePanel: material import not found")
        src = src.replace(OLD_IMPORT, NEW_IMPORT, 1)
        if OLD_BODY not in src:
            raise SystemExit("WorkspacePanel: build body shape not recognised")
        src = src.replace(OLD_BODY, NEW_BODY, 1)
        PANEL.write_text(src)
        print("workspace: execution feed installed (running-only)")
    else:
        print("execution overlay already installed")
    sibling = Path(__file__).resolve().parent / "operit2-ios-terminal-system-profile.py"
    subprocess.run([sys.executable, str(sibling)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
