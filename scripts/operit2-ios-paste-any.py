#!/usr/bin/env python3
"""Make the composer Paste action handle images as well as text.

Two upstream limits:
1) buildContextMenu short-circuits to the native SystemContextMenu on iOS, so our
   Dart paste handling never runs; and the native menu often shows no Paste when
   the clipboard only has an image.
2) _paste() only reads images when cause == keyboard, so toolbar pastes drop them.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
HANDLER = ROOT / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
MARK = "operit_ios_paste_any_fix"

OLD_SYS = """    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }
    final handler"""

NEW_SYS = """    // operit_ios_paste_any_fix: always use our toolbar so Paste handles images.
    final handler"""

OLD_ITEMS = """            )
          else
            item,
      ],
    );"""

NEW_ITEMS = """            )
          else
            item,
        ContextMenuButtonItem(
          label: '粘贴图片',
          onPressed: () => handler._paste(editor, SelectionChangedCause.toolbar),
        ),
      ],
    );"""

OLD_CAUSE = """    if (widget.onPasteImages != null &&
        cause == SelectionChangedCause.keyboard) {
      unawaited(_pasteImages());
    }"""

NEW_CAUSE = """    // operit_ios_paste_any_fix: attach clipboard images for every paste cause.
    if (widget.onPasteImages != null) {
      unawaited(_pasteImages());
    }"""


def apply(old: str, new: str, label: str) -> None:
    src = HANDLER.read_text()
    if old not in src:
        raise SystemExit(f"{label}: pattern not found")
    HANDLER.write_text(src.replace(old, new, 1))
    print(f"{label}: patched")


def main() -> int:
    if not HANDLER.is_file():
        raise SystemExit(f"missing {HANDLER}")
    if MARK in HANDLER.read_text():
        print("paste: already patched")
        return 0
    apply(OLD_SYS, NEW_SYS, "context menu")
    apply(OLD_ITEMS, NEW_ITEMS, "image button")
    apply(OLD_CAUSE, NEW_CAUSE, "paste causes")
    print("paste: images handled on toolbar and keyboard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
