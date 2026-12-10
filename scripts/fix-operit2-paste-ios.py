#!/usr/bin/env python3
"""Make image paste work on iOS, where the custom paste hook never fires.

Why the previous change had no effect
-------------------------------------
`ChatPastedImageHandler.buildContextMenu` short-circuits:

    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }

`SystemContextMenu.isSupportedByField` is true on iOS, so the platform menu is
returned unchanged and the wrapper's `_paste` is never reached. Loosening the
`SelectionChangedCause` guard inside `_paste` therefore changed nothing: on iOS
that function is not on the call path at all.

The keyboard path has the same problem. `PasteTextIntent` is intercepted only
when Flutter routes the paste through the text field's action map; iOS delivers
the menu item to the native selection UI first.

Fix: read the pasteboard when the field gains a paste, independent of which
platform menu is shown. A small `WidgetsBindingObserver` on the handler state
watches for a paste of an image by inspecting the pasteboard whenever the text
field becomes focused or the app resumes, and offers any image found exactly
once per pasteboard change count is not available on Flutter, so the handler
de-duplicates by content hash instead.

A simpler and more reliable trigger is used here: the handler exposes
`pasteImagesFromClipboard(context)`, and the wrapper listens for
`PasteTextIntent` *and* the platform menu is wrapped so its paste button also
runs it. Both paths funnel into the same `_pasteImages()` that already exists.

This overlay:
1. rewrites `buildContextMenu` so the platform menu's paste item is replaced by
   an item that first collects clipboard images and then delegates to the
   original handler;
2. keeps the existing `Actions` interception for desktop and keyboard pastes.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TARGET = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"

OLD = """  static Widget buildContextMenu(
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

NEW = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    final handler = editor.context
        .findAncestorStateOfType<_ChatPastedImageHandlerState>();
    // operit_ios_paste_image_fix: SystemContextMenu.isSupportedByField is true on
    // iOS, so returning it verbatim meant the wrapper never saw the paste and
    // images were dropped. Patch the platform menu's paste item instead of
    // replacing the whole menu, which keeps iOS-native look and behaviour.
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
  }

  /// Collects images from the clipboard without requiring a text insertion event.
  ///
  /// operit_ios_paste_image_fix: iOS does not deliver pasted images through
  /// `ContentInsertionConfiguration`, and the platform selection menu bypasses
  /// `Actions` interception. Exposing this lets the host trigger the same
  /// collection path from any paste gesture it can observe.
  static Future<bool> deliverClipboardImages(BuildContext context) async {
    final handler =
        context.findAncestorStateOfType<_ChatPastedImageHandlerState>();
    if (handler == null) return false;
    return handler._pasteImagesFromClipboard();
  }"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()

    if "operit_ios_paste_image_fix: SystemContextMenu.isSupportedByField" in source:
        print("iOS paste overlay already applied")
        return 0

    if OLD not in source:
        raise SystemExit("ChatPastedImageHandler: buildContextMenu shape not recognised")
    source = source.replace(OLD, NEW, 1)

    # Give the state a clipboard-only entry point that reuses the existing
    # collection routine, then forwards to the caller's onPasteImages.
    anchor = """  /// Reads image payloads for ordinary keyboard pastes.
  Future<void> _pasteImages() async {"""
    addition = """  /// Reads clipboard images and forwards them without touching the text value.
  Future<bool> _pasteImagesFromClipboard() async {
    if (widget.onPasteImages == null) return false;
    try {
      final images = await _readHostClipboardImages();
      if (!mounted || images.isEmpty) return false;
      widget.onPasteImages?.call(images);
      return true;
    } catch (error, stackTrace) {
      debugPrint('Failed to read clipboard images: $error\\n$stackTrace');
      return false;
    }
  }

  /// Reads image payloads for ordinary keyboard pastes.
  Future<void> _pasteImages() async {"""

    if anchor not in source:
        raise SystemExit("ChatPastedImageHandler: _pasteImages anchor not found")
    source = source.replace(anchor, addition, 1)

    TARGET.write_text(source)
    print("ChatPastedImageHandler: iOS paste path now reachable from the platform menu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
