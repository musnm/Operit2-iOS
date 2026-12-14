#!/usr/bin/env python3
"""Make the composer Paste action handle images as well as text.

Tolerant/idempotent: other paste patches may already have rewritten these anchors,
so a missing pattern is skipped (not fatal). Marker keeps reruns cheap.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
HANDLER = ROOT / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
MARK = "operit_ios_paste_any_fix"

PATCHES = [
    (
        "context menu",
        """    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }
    final handler""",
        """    // operit_ios_paste_any_fix: always use our toolbar so Paste handles images.
    final handler""",
    ),
    (
        "image button",
        """            )
          else
            item,
      ],
    );""",
        """            )
          else
            item,
        ContextMenuButtonItem(
          label: '粘贴图片',
          onPressed: () => handler._paste(editor, SelectionChangedCause.toolbar),
        ),
      ],
    );""",
    ),
    (
        "paste causes",
        """    if (widget.onPasteImages != null &&
        cause == SelectionChangedCause.keyboard) {
      unawaited(_pasteImages());
    }""",
        """    // operit_ios_paste_any_fix: attach clipboard images for every paste cause.
    if (widget.onPasteImages != null) {
      unawaited(_pasteImages());
    }""",
    ),
]


def main() -> int:
    if not HANDLER.is_file():
        raise SystemExit(f"missing {HANDLER}")
    src = HANDLER.read_text()
    if MARK in src:
        print("paste-any: already patched")
        return 0
    for label, old, new in PATCHES:
        src = HANDLER.read_text()
        if old in src:
            HANDLER.write_text(src.replace(old, new, 1))
            print(f"paste-any: {label} patched")
        elif new.strip() and new.splitlines()[-1] in src:
            print(f"paste-any: {label} already present")
        else:
            print(f"paste-any: {label} anchor absent, skipped (handled elsewhere)")
    print("paste-any: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
