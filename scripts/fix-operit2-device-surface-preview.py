#!/usr/bin/env python3
"""Stop the device-mirror view from dumping raw runtime errors on iOS.

Symptom (iOS 16.1.2, build 76): opening the "主屏幕 · ios-ios" device tab shows a
full-screen message and a 重试 button:

    INTERNAL_ERROR: This device has no system UI provider
    Rust error location: /operit/core/crates/runtime/application/src/services/
    RuntimeDeviceSurfaceService.rs:459:5

The workspace picker sheet was covered by `fix-operit2-device-surface.py`, but the
full-screen mirror/detach view reads the error straight off
`DeviceSurfaceController` (`SelectableText(controller.error!)`) and the control
toast prints `controlError`. Both carry the raw runtime string, including the
absolute `/operit/...` build path.

Why the error exists: iOS registers no `UiAutomationHost`, so screen and window
capture cannot work inside a sandboxed app. That is a platform limit, and the UI
must say so in user terms.

Fix
---
- Add `describeDeviceSurfaceError` in `DeviceSurfaceController.dart`: it maps the
  "no system UI provider" / "no Host task scheduler" capability error to a clear
  sentence, and for any other failure strips the `Rust error location` line and
  any `/operit/...` path line.
- Route every `error` / `controlError` assignment in the controller through it,
  so every reader gets clean text.
- Render the mirror view's error text and control toast through it too.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
CONTROLLER = REPO / "apps/flutter/app/lib/core/device/DeviceSurfaceController.dart"
CONTENT = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfaceContent.dart"

HELPER_ANCHOR = "/// Owns the video and manual input for one explicit target at a time.\nclass DeviceSurfaceController extends ChangeNotifier {"

HELPER = """/// Turns a device-surface failure into text that never leaks internal paths.
///
/// operit_ios_device_surface_fix: iOS has no UiAutomationHost, so screen and
/// window capture cannot work inside a sandboxed app. That platform limit must
/// be explained in user terms, never shown as a copy of the build path.
String describeDeviceSurfaceError(Object? failure) {
  final raw = '$failure';
  if (raw.contains('has no system UI provider') ||
      raw.contains('has no Host task scheduler')) {
    return '这台设备不提供屏幕捕获或窗口列表。iOS 在应用内无法接管或镜像系统屏幕，'
        '请改用相册、文件或剪贴板。';
  }
  final cleaned = raw
      .split('\\n')
      .where((line) => !line.contains('Rust error location'))
      .where((line) => !line.trimLeft().startsWith('/operit/'))
      .join('\\n')
      .trim();
  return cleaned.isEmpty ? raw.trim() : cleaned;
}

/// Owns the video and manual input for one explicit target at a time.
class DeviceSurfaceController extends ChangeNotifier {"""

CONTROLLER_REPLACEMENTS = [
    (
        "error = presenter!.error;",
        "error = describeDeviceSurfaceError(presenter!.error);",
    ),
    (
        "if (active()) error = '$failure';",
        "if (active()) error = describeDeviceSurfaceError(failure);",
    ),
    (
        "error = '$failure';",
        "error = describeDeviceSurfaceError(failure);",
    ),
    (
        "error = '释放视频解码器失败：$failure';",
        "error = '释放视频解码器失败：${describeDeviceSurfaceError(failure)}';",
    ),
    (
        "controlError = failure is CoreLinkError\n                ? failure.message\n                : '$failure';",
        "controlError = describeDeviceSurfaceError(\n                    failure is CoreLinkError ? failure.message : failure);",
    ),
]

OLD_TOAST = "      AppToastController.instance.show('设备控制失败 · $error');"
NEW_TOAST = "      AppToastController.instance.show(\n        '设备控制失败 · ${describeDeviceSurfaceError(error)}',\n      );"

OLD_TEXT = "                      child: SelectableText(controller.error!),"
NEW_TEXT = "                      child: SelectableText(\n                        describeDeviceSurfaceError(controller.error),\n                      ),"


def main() -> int:
    for path in (CONTROLLER, CONTENT):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    controller = CONTROLLER.read_text()
    if "operit_ios_device_surface_fix" not in controller:
        if HELPER_ANCHOR not in controller:
            raise SystemExit("DeviceSurfaceController: class header not recognised")
        controller = controller.replace(HELPER_ANCHOR, HELPER, 1)
        for old, new in CONTROLLER_REPLACEMENTS:
            if old not in controller:
                raise SystemExit(f"DeviceSurfaceController: pattern not found: {old!r}")
            controller = controller.replace(old, new)
        CONTROLLER.write_text(controller)

    content = CONTENT.read_text()
    if "operit_ios_device_surface_fix" not in content:
        if OLD_TOAST not in content:
            raise SystemExit("WorkspaceDeviceSurfaceContent: control toast not found")
        content = content.replace(OLD_TOAST, NEW_TOAST, 1)
        if OLD_TEXT not in content:
            raise SystemExit("WorkspaceDeviceSurfaceContent: error text not found")
        content = content.replace(OLD_TEXT, NEW_TEXT, 1)
        CONTENT.write_text(content)

    print("device mirror: raw runtime errors are replaced with a clear explanation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
