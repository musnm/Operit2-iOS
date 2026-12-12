#!/usr/bin/env python3
"""Explain the missing device-surface provider instead of leaking Rust internals.

Symptom (iOS 16.1.2, build 75): opening the workspace "选择设备界面" sheet and
expanding 选择屏幕 / 选择窗口 shows

    无法读取屏幕列表
    INTERNAL_ERROR: This device has no system UI provider
    Rust error location: /operit/core/crates/runtime/application/src/services/
    RuntimeDeviceSurfaceService.rs:517:5

Two separate defects:

1. `hosts/ios/src/lib.rs` never registers a `UiAutomationHost`. Only macOS and
   Linux do. `RuntimeDeviceSurfaceService.execute` therefore fails every call
   with `This device has no system UI provider`, which is *expected* on iOS: a
   sandboxed app cannot enumerate other apps' windows. The UI must say so in
   user terms instead of printing the internal error.
2. `WorkspaceArtifactPickerStatus` renders `SelectableText('$failure')`, so the
   full internal string, including the absolute `/operit/...` build path, lands
   in the UI.

Fix
---
- `WorkspaceArtifactPickerStatus` gains `unsupportedHint`. For a recognised
  missing-capability error it shows that hint and never the raw error text.
  Unrecognised errors keep their detail, but any `/operit/...` source location
  line is stripped.
- The screen and window lists pass a concrete hint; the independent primary
  screen action keeps working.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
STATUS = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspaceArtifactPicker.dart"
PICKER = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfacePicker.dart"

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
              _statusDetail(context, failure),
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
  String _statusDetail(BuildContext context, Object failure) {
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

OLD_PICKER_CALL = """            return WorkspaceArtifactPickerStatus(
              widget.screens ? '无法读取屏幕列表' : '无法读取窗口列表',
              error: snapshot.error,
            );"""

NEW_PICKER_CALL = """            return WorkspaceArtifactPickerStatus(
              widget.screens ? '无法读取屏幕列表' : '无法读取窗口列表',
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


def main() -> int:
    if not STATUS.is_file():
        raise SystemExit(f"missing {STATUS}")

    source = STATUS.read_text()
    if "operit_ios_device_surface_fix" in source:
        print("device surface overlay already applied")
        return 0

    if OLD_STATUS not in source:
        raise SystemExit("WorkspaceArtifactPicker: status widget shape not recognised")
    source = source.replace(OLD_STATUS, NEW_STATUS, 1)

    if OLD_TAIL not in source:
        raise SystemExit("WorkspaceArtifactPicker: status widget tail not recognised")
    source = source.replace(OLD_TAIL, NEW_TAIL, 1)

    if OLD_IMPORT in source and "import 'dart:convert';" not in source:
        source = source.replace(OLD_IMPORT, NEW_IMPORT, 1)

    STATUS.write_text(source)

    if not PICKER.is_file():
        raise SystemExit(f"missing {PICKER}")
    picker = PICKER.read_text()
    if OLD_PICKER_CALL not in picker:
        raise SystemExit("WorkspaceDeviceSurfacePicker: status call not recognised")
    PICKER.write_text(picker.replace(OLD_PICKER_CALL, NEW_PICKER_CALL, 1))

    print("WorkspaceArtifactPicker: unsupported device-surface capabilities are explained")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
