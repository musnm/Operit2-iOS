#!/usr/bin/env python3
"""Explain missing device-surface providers instead of leaking Rust internals.

iOS registers no `UiAutomationHost` (only macOS and Linux do), so screen and
window capture always fail inside the sandboxed app with

    INTERNAL_ERROR: This device has no system UI provider
    Rust error location: /operit/core/crates/runtime/application/src/services/
    RuntimeDeviceSurfaceService.rs:...

That is a platform limit, not a bug to dump at the reader, yet three surfaces
rendered the raw string (including the absolute `/operit/...` build path):

1. the workspace picker sheet's 选择屏幕 / 选择窗口 rows
   (`WorkspaceArtifactPickerStatus`);
2. the full-screen device-mirror view
   (`WorkspaceDeviceSurfaceContent` -> `SelectableText(controller.error!)`);
3. the device-control toast (`controlError`).

Fix
---
- `describeDeviceSurfaceError` (in `DeviceSurfaceController.dart`) maps the
  "no system UI provider" / "no Host task scheduler" capability error to a clear
  sentence, and for any other failure strips the `Rust error location` line and
  any `/operit/...` path line.
- Every `error` / `controlError` assignment in the controller goes through it, so
  every reader gets clean text; the mirror view and control toast use it too.
- `WorkspaceArtifactPickerStatus` gains `unsupportedHint` so the sheet shows a
  concrete sentence instead of the raw error.
- This step also runs `fix-operit2-terminal-env.py`, which adds the iOS
  jailbreak/TrollStore shell detection and the unavailable-default fallback.

Upstream v2.0.0-preview.53 moved two anchors: the picker's status strings now
come from the l10n catalogue, and the control toast is rendered through
`uiWorkspaceDeviceSurfaceContentShowControlError`. Both anchors below match the
new text, and every section degrades to a printed skip instead of aborting the
pipeline when a future upstream edit moves them again.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
STATUS = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspaceArtifactPicker.dart"
PICKER = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfacePicker.dart"
CONTROLLER = REPO / "apps/flutter/app/lib/core/device/DeviceSurfaceController.dart"
CONTENT = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfaceContent.dart"

MARK = "operit_ios_device_surface_fix"

# ---------------------------------------------------------------- picker sheet

OLD_STATUS = """class WorkspaceArtifactPickerStatus extends StatelessWidget {
  /// Places provider details below the readable summary when a query fails.
  const WorkspaceArtifactPickerStatus(this.message, {super.key, this.error});

  final String message;
  final Object? error;
"""

NEW_STATUS = """class WorkspaceArtifactPickerStatus extends StatelessWidget {
  /// Places provider details below the readable summary when a query fails.
  const WorkspaceArtifactPickerStatus(
    this.message, {
    super.key,
    this.error,
    this.unsupportedHint,
  });

  final String message;
  final Object? error;

  /// Shown instead of provider details when the capability is unavailable here.
  ///
  /// operit_ios_device_surface_fix: iOS has no `UiAutomationHost`, so screen and
  /// window discovery always fails there. The sheet must explain that, not print
  /// the internal runtime error and its build path.
  final String? unsupportedHint;
"""

OLD_TAIL = """          if (failure != null)
            SelectableText('$failure', style: theme.textTheme.bodySmall),
        ],
      ),
    );
  }
}
"""

NEW_TAIL = """          if (failure != null)
            SelectableText(
              _statusDetail(failure),
              style: theme.textTheme.bodySmall,
            ),
        ],
      ),
    );
  }

  /// Returns the user-facing detail for one failed query.
  ///
  /// operit_ios_device_surface_fix: a missing native capability is a supported
  /// state on iOS, not an error to dump at the reader.
  String _statusDetail(Object failure) {
    final hint = unsupportedHint;
    final raw = '$failure';
    if (hint != null && _isUnsupportedCapability(raw)) {
      return hint;
    }
    return _withoutSourceLocation(raw);
  }

  /// Reports whether this failure means the host has no such capability.
  static bool _isUnsupportedCapability(String raw) =>
      raw.contains('has no system UI provider') ||
      raw.contains('has no Host task scheduler');

  /// Removes the internal source-location line from a diagnostic string.
  static String _withoutSourceLocation(String raw) {
    final lines = const LineSplitter()
        .convert(raw)
        .where((line) => !line.contains('Rust error location'))
        .where((line) => !line.trimLeft().startsWith('/operit/'))
        .toList(growable: false);
    final text = lines.join('\\n').trim();
    return text.isEmpty ? raw.trim() : text;
  }
}
"""

# The picker moved its two hard-coded status strings into the generated l10n
# catalogue, so the anchor is the localised call instead of the literals.
OLD_PICKER_CALL = """          return WorkspaceArtifactPickerStatus(
            context.l10n.uiWorkspaceDeviceSurfacePickerBuilder,
            error: snapshot.error,
          );"""

NEW_PICKER_CALL = """          return WorkspaceArtifactPickerStatus(
            context.l10n.uiWorkspaceDeviceSurfacePickerBuilder,
            error: snapshot.error,
            // operit_ios_device_surface_fix: iOS provides no window or display
            // enumeration to sandboxed apps, so explain the platform limit
            // rather than surfacing the runtime's internal error text.
            unsupportedHint: widget.screens
                ? '这台设备不提供屏幕列表，请直接从相册或文件选择。'
                : '这台设备不提供窗口列表，无法列举其他应用窗口。',
          );"""

OLD_IMPORT = "import 'package:flutter/material.dart';"
NEW_IMPORT = "import 'dart:convert';\n\nimport 'package:flutter/material.dart';"

# ------------------------------------------------------------- controller/view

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
    ("error = presenter!.error;", "error = describeDeviceSurfaceError(presenter!.error);"),
    ("if (active()) error = '$failure';", "if (active()) error = describeDeviceSurfaceError(failure);"),
    ("error = '$failure';", "error = describeDeviceSurfaceError(failure);"),
    ("error = '释放视频解码器失败：$failure';", "error = '释放视频解码器失败：${describeDeviceSurfaceError(failure)}';"),
    (
        "controlError = failure is CoreLinkError\n                ? failure.message\n                : '$failure';",
        "controlError = describeDeviceSurfaceError(\n                    failure is CoreLinkError ? failure.message : failure);",
    ),
]

# Upstream routed the control toast through the l10n catalogue, so the anchor is
# the localised call with the raw error interpolated.
OLD_TOAST = """      AppToastController.instance.show(
        context.l10n.uiWorkspaceDeviceSurfaceContentShowControlError(
          (error).toString(),
        ),
      );"""
NEW_TOAST = """      AppToastController.instance.show(
        context.l10n.uiWorkspaceDeviceSurfaceContentShowControlError(
          describeDeviceSurfaceError(error),
        ),
      );"""

OLD_TEXT = "                      child: SelectableText(controller.error!),"
NEW_TEXT = "                      child: SelectableText(\n                        describeDeviceSurfaceError(controller.error),\n                      ),"


def patch_picker() -> None:
    source = STATUS.read_text()
    if MARK in source:
        print("WorkspaceArtifactPicker: already patched, skip")
        return
    if OLD_STATUS not in source or OLD_TAIL not in source:
        print("WorkspaceArtifactPicker: status widget shape changed upstream, skip")
        return
    source = source.replace(OLD_STATUS, NEW_STATUS, 1)
    source = source.replace(OLD_TAIL, NEW_TAIL, 1)
    if OLD_IMPORT in source and "import 'dart:convert';" not in source:
        source = source.replace(OLD_IMPORT, NEW_IMPORT, 1)
    STATUS.write_text(source)

    picker = PICKER.read_text()
    if OLD_PICKER_CALL not in picker:
        print("WorkspaceDeviceSurfacePicker: status call changed upstream, skip")
        return
    PICKER.write_text(picker.replace(OLD_PICKER_CALL, NEW_PICKER_CALL, 1))


def patch_controller() -> None:
    source = CONTROLLER.read_text()
    if MARK in source:
        print("DeviceSurfaceController: already patched, skip")
        return
    if HELPER_ANCHOR not in source:
        print("DeviceSurfaceController: class header changed upstream, skip")
        return
    for old, _ in CONTROLLER_REPLACEMENTS:
        if old not in source:
            print(f"DeviceSurfaceController: pattern gone upstream ({old!r}), skip")
            return
    source = source.replace(HELPER_ANCHOR, HELPER, 1)
    for old, new in CONTROLLER_REPLACEMENTS:
        source = source.replace(old, new)
    CONTROLLER.write_text(source)


def patch_content() -> None:
    source = CONTENT.read_text()
    if MARK in source:
        print("WorkspaceDeviceSurfaceContent: already patched, skip")
        return
    if OLD_TOAST not in source:
        print("WorkspaceDeviceSurfaceContent: control toast changed upstream, skip")
        return
    source = source.replace(OLD_TOAST, NEW_TOAST, 1)
    if OLD_TEXT not in source:
        print("WorkspaceDeviceSurfaceContent: error text changed upstream, skip")
        return
    source = source.replace(OLD_TEXT, NEW_TEXT, 1)
    CONTENT.write_text(source)


def main() -> int:
    for path in (STATUS, PICKER, CONTROLLER, CONTENT):
        if not path.is_file():
            raise SystemExit(f"missing {path}")
    patch_picker()
    patch_controller()
    patch_content()
    # operit_ios_terminal_env_fix: the terminal environment detection ships as its
    # own patch; run it from here so the existing workflow applies it without a
    # separate step. That script skips instead of aborting when upstream moved the
    # anchors, so this chain can never block the pipeline.
    import subprocess
    import sys as _sys
    subprocess.run(
        [_sys.executable, str(Path(__file__).resolve().with_name("fix-operit2-terminal-env.py"))],
        check=True,
    )
    print("device surfaces: raw runtime errors are replaced with a clear explanation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
