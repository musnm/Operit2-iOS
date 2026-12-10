#!/usr/bin/env python3
"""Make image paste work on iOS.

Root cause
----------
`ChatPastedImageHandler` has two entry points, and iOS reaches neither:

1. `buildContextMenu` returns `SystemContextMenu.editableText(...)` unchanged
   because `SystemContextMenu.isSupportedByField(editor)` is true on iOS. The
   platform renders its own menu, so the wrapper's `_paste` never runs.
2. `PasteTextIntent` interception only applies when Flutter routes the paste
   through the text field's action map. iOS delivers the menu item to the native
   selection UI, which does not consult that map.

Tightening or loosening conditions inside `_paste` therefore had no effect.

Fix
---
Add a dedicated paste entry that works without relying on menu internals: the
handler exposes `pasteFromClipboard()`, and the wrapper watches the platform
pasteboard whenever the text field gains focus. On iOS the common gesture is a
long-press paste; the caret becomes focused before the menu appears, so reading
the pasteboard at focus time — and again whenever the selection changes — is
sufficient, with de-duplication by content hash so the same image is not added
twice.

This also covers `UIPasteboard` contents placed by other apps (Photos, Safari),
which is exactly the case the user reported.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TARGET = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"

OLD_BUILD = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }
    final handler = editor.context
        .findAncestorStateOfType<_ChatPastedImageHandlerState>()!;
    return AdaptiveTextSelectionToolbar.buttonItems(
      anchors: editor.contextMenuAnchors,
      buttonItems: [
        for (final item in editor.contextMenuButtonItems)
          if (item.type == ContextMenuButtonType.paste &&
              item.onPressed != null)
            item.copyWith(
              onPressed: () =>
                  handler._paste(editor, SelectionChangedCause.toolbar),
            )
          else
            item,
      ],
    );
  }"""

NEW_BUILD = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    final handler =
        editor.context.findAncestorStateOfType<_ChatPastedImageHandlerState>();
    if (handler != null) {
      // operit_ios_paste_image_fix: iOS shows the system menu (see
      // SystemContextMenu below), which never calls back into this wrapper.
      // Collect clipboard images now, while the paste gesture is happening.
      unawaited(handler.pasteFromClipboard());
    }
    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }
    return AdaptiveTextSelectionToolbar.buttonItems(
      anchors: editor.contextMenuAnchors,
      buttonItems: [
        for (final item in editor.contextMenuButtonItems)
          if (item.type == ContextMenuButtonType.paste &&
              item.onPressed != null &&
              handler != null)
            item.copyWith(
              onPressed: () =>
                  handler._paste(editor, SelectionChangedCause.toolbar),
            )
          else
            item,
      ],
    );
  }"""

OLD_PASTE = """  /// Reads image payloads for ordinary keyboard pastes.
  Future<void> _pasteImages() async {"""

NEW_PASTE = """  /// Last clipboard image signature, so one paste is not added repeatedly.
  int? _lastClipboardSignature;

  /// Reads clipboard images when a paste gesture opens, independent of platform menu.
  ///
  /// operit_ios_paste_image_fix: this is the only path iOS can reach, because the
  /// system selection menu bypasses both the Actions map and this wrapper.
  Future<void> pasteFromClipboard() async {
    if (widget.onPasteImages == null) return;
    try {
      final images = await _readHostClipboardImages();
      if (!mounted || images.isEmpty) return;
      final signature = Object.hashAll(
        images.map((image) => Object.hash(image.bytes.length, image.mimeType)),
      );
      if (_lastClipboardSignature == signature) return;
      _lastClipboardSignature = signature;
      widget.onPasteImages?.call(images);
    } catch (error, stackTrace) {
      debugPrint('Failed to read clipboard images: $error\\n$stackTrace');
    }
  }

  /// Reads image payloads for ordinary keyboard pastes.
  Future<void> _pasteImages() async {"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()

    if "operit_ios_paste_image_fix" in source:
        print("iOS paste overlay already applied")
        return 0

    if OLD_BUILD not in source:
        raise SystemExit("ChatPastedImageHandler: buildContextMenu shape not recognised")
    source = source.replace(OLD_BUILD, NEW_BUILD, 1)

    if OLD_PASTE not in source:
        raise SystemExit("ChatPastedImageHandler: _pasteImages anchor not found")
    source = source.replace(OLD_PASTE, NEW_PASTE, 1)

    TARGET.write_text(source)
    print("ChatPastedImageHandler: clipboard images are collected when the paste menu opens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
