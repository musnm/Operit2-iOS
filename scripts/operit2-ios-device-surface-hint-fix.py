#!/usr/bin/env python3
"""Fix device-surface hint inserted into a picker that has no `screens` flag.

v2.0.0-preview.53's `_DeviceSurfacePicker` (device-space picker) has no `screens`
field; the device-surface patch's generic hint used `widget.screens` there and
broke the Dart build with:
  Error: The getter 'screens' isn't defined for the type '_DeviceSurfacePicker'
Replace that block with a single static platform hint.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
PICKER = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfacePicker.dart"
MARK = "operit_ios_device_surface_hint_fix"

OLD = """            unsupportedHint: widget.screens
                ? '这台设备不提供屏幕列表，请直接从相册或文件选择。'
                : '这台设备不提供窗口列表，无法列举其他应用窗口。',"""

NEW = """            // operit_ios_device_surface_hint_fix: this device-space picker has
            // no `screens` field; a single platform hint covers both cases.
            unsupportedHint: '这台设备不提供屏幕或窗口列表，请改用相册、文件或剪贴板。',"""


def main() -> int:
    if not PICKER.is_file():
        print("device-surface hint fix: picker missing, skipped")
        return 0
    src = PICKER.read_text()
    if MARK in src:
        print("device-surface hint fix: already applied")
        return 0
    if OLD not in src:
        print("device-surface hint fix: anchor not found, skipped")
        return 0
    PICKER.write_text(src.replace(OLD, NEW, 1))
    print("device-surface hint fix: static unsupportedHint applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
