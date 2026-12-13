#!/usr/bin/env python3
"""Add the bottom-left execution pill to the Workspace panel.

The overlay is anchored above the bottom safe area inside the workspace, collapsed
by default, tap to expand, and hidden while nothing runs. Only the pill accepts
touches, so nothing else in the workspace is blocked.
"""
from __future__ import annotations

import shutil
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
          // operit_ios_execution_overlay: bottom-left, above the safe area only.
          Positioned(
            left: 8,
            bottom: 8 + MediaQuery.of(context).padding.bottom,
            child: ExecutionStatusOverlay(
              active: _terminalSessionEntries.isNotEmpty,
              sessionCount: _terminalSessionEntries.length,
            ),
          ),
        ],
      ),
    );"""


def main() -> int:
    if not PANEL.is_file() or not SOURCE.is_file():
        raise SystemExit("missing panel or overlay source")
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    if not TARGET.is_file():
        shutil.copyfile(SOURCE, TARGET)
    source = PANEL.read_text()
    if MARK in source:
        print("execution overlay already installed")
        return 0
    if OLD_IMPORT not in source:
        raise SystemExit("WorkspacePanel: material import not found")
    source = source.replace(OLD_IMPORT, NEW_IMPORT, 1)
    if OLD_BODY not in source:
        raise SystemExit("WorkspacePanel: build body shape not recognised")
    source = source.replace(OLD_BODY, NEW_BODY, 1)
    PANEL.write_text(source)
    print("workspace: bottom-left execution overlay installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())