#!/usr/bin/env python3
"""Native image paste: swizzle the Flutter text input view's `paste:`.

iOS renders its own edit menu for a Flutter text field and never routes an image
paste back through Flutter. This script:

  1. appends an `OperitPasteboardPaste` helper to AppDelegate.swift that swizzles
     `paste:` on the Flutter text input view (class probed at runtime, e.g.
     `FlutterTextInputView`) using class_getInstanceMethod +
     method_exchangeImplementations. When the pasteboard holds an image it sends
     `pasteboardImagesPasted` (PNG bytes) over an `operit/pasteboard`
     FlutterMethodChannel; with no image it calls the original implementation so
     ordinary text paste is untouched.
  2. registers that channel listener in ChatPastedImageHandler.dart and forwards
     received images to `onPasteImages`.
  3. removes the hand-rolled "paste image" entry points: the clipboard quick-input
     in ChatAttachmentMenuPopup and the `粘贴图片` ContextMenuButtonItem in
     ChatPastedImageHandler.

Tolerant / idempotent: marker `operit_ios_paste_native`; any missing anchor is
skipped with a printed reason and never aborts the pipeline.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
APPDEL = ROOT / "apps/flutter/app/ios/Runner/AppDelegate.swift"
HANDLER = ROOT / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
MENU = ROOT / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatAttachmentMenuPopup.dart"

MARK = "operit_ios_paste_native"

# --------------------------------------------------------------------------- #
# 1. AppDelegate.swift
# --------------------------------------------------------------------------- #
INSTALL_ANCHOR = (
    "    AppleIncomingFileChannel.register(binaryMessenger: engineBridge.applicationRegistrar.messenger())\n"
)
INSTALL_ADD = (
    "    // operit_ios_paste_native: bridge native paste: so image pastes reach Dart.\n"
    "    OperitPasteboardPaste.install(binaryMessenger: engineBridge.applicationRegistrar.messenger())\n"
)

SWIFT_CLASS = r'''
// operit_ios_paste_native: forward native image paste to Dart.
//
// The Flutter text input view's paste: is swizzled so an image copied anywhere
// (Photos, Safari, Files) is delivered to the composer even though UIKit's edit
// menu never routes image paste back through Flutter. With no image the original
// paste: runs unchanged, so plain text paste is not affected.
final class OperitPasteboardPaste {
  private static var installed = false
  private static var channel: FlutterMethodChannel?

  /// Installs the pasteboard -> Dart bridge. Idempotent across engine restarts.
  static func install(binaryMessenger: FlutterBinaryMessenger) {
    channel = FlutterMethodChannel(name: "operit/pasteboard", binaryMessenger: binaryMessenger)
    guard !installed else { return }
    installed = true

    // The text input view class name drifts across engine versions; probe them.
    let candidates = ["FlutterTextInputView", "FlutterTextView", "FlutterTextInputPluginView"]
    guard let cls = candidates.lazy.compactMap({ NSClassFromString($0) }).first else {
      NSLog("operit_paste_native: text input view class not found; swizzle skipped")
      return
    }
    let sel = NSSelectorFromString("paste:")
    let altSel = NSSelectorFromString("_operit_pasteNative:")
    guard let found = class_getInstanceMethod(cls, sel) else {
      NSLog("operit_paste_native: paste: not found on \(cls); swizzle skipped")
      return
    }
    let types = method_getTypeEncoding(found)
    // Own the method on this class first, so swapping never rewrites UIResponder.
    class_addMethod(cls, sel, method_getImplementation(found), types)
    guard let method = class_getInstanceMethod(cls, sel) else {
      NSLog("operit_paste_native: could not own paste: on \(cls); swizzle skipped")
      return
    }

    let replacement: @convention(block) (AnyObject, AnyObject?) -> Void = { view, sender in
      if OperitPasteboardPaste.deliverPasteboardImage() {
        return
      }
      typealias PasteFn = @convention(c) (AnyObject, Selector, AnyObject?) -> Void
      if let origMethod = class_getInstanceMethod(cls, altSel) {
        let imp = method_getImplementation(origMethod)
        unsafeBitCast(imp, to: PasteFn.self)(view, altSel, sender)
      }
    }
    let newIMP = imp_implementationWithBlock(replacement)
    if class_addMethod(cls, altSel, newIMP, types) {
      if let altMethod = class_getInstanceMethod(cls, altSel) {
        method_exchangeImplementations(method, altMethod)
        NSLog("operit_paste_native: swizzled paste: on \(cls)")
      }
    } else {
      method_setImplementation(method, newIMP)
      NSLog("operit_paste_native: setImplementation paste: on \(cls)")
    }

    // [req-I] Make a tappable “粘贴” appear in the edit menu when the clipboard
    // holds an image. Flutter derives the menu from a text-only `canPaste`, so an
    // image-only clipboard otherwise offers no Paste item at all. The swizzled
    // paste: above then delivers the image when the item is tapped.
    installPasteMenu(cls: cls)
  }

  /// Swizzles `canPerformAction:withSender:` so `paste:` is enabled while the
  /// pasteboard has images; every other action is delegated to the original IMP.
  private static func installPasteMenu(cls: AnyClass) {
    let canSel = NSSelectorFromString("canPerformAction:withSender:")
    let canAlt = NSSelectorFromString("_operit_canPerformAction:withSender:")
    guard let canMethod = class_getInstanceMethod(cls, canSel) else {
      NSLog("operit_paste_native: canPerformAction: not found; paste menu skipped")
      return
    }
    let canTypes = method_getTypeEncoding(canMethod)
    class_addMethod(cls, canSel, method_getImplementation(canMethod), canTypes)
    guard let ownedCan = class_getInstanceMethod(cls, canSel) else { return }

    let canBlock: @convention(block) (AnyObject, Selector, AnyObject?) -> Bool = { view, action, sender in
      if action == NSSelectorFromString("paste:"), UIPasteboard.general.hasImages {
        return true
      }
      typealias CanFn = @convention(c) (AnyObject, Selector, Selector, AnyObject?) -> Bool
      if let alt = class_getInstanceMethod(cls, canAlt) {
        return unsafeBitCast(method_getImplementation(alt), to: CanFn.self)(view, canAlt, action, sender)
      }
      return false
    }
    let canIMP = imp_implementationWithBlock(canBlock)
    if class_addMethod(cls, canAlt, canIMP, canTypes) {
      if let altMethod = class_getInstanceMethod(cls, canAlt) {
        method_exchangeImplementations(ownedCan, altMethod)
        NSLog("operit_paste_native: swizzled canPerformAction: on \(cls)")
      }
    } else {
      method_setImplementation(ownedCan, canIMP)
      NSLog("operit_paste_native: setImplementation canPerformAction: on \(cls)")
    }
  }

  /// Sends any pasteboard image to Dart. Returns true when an image was handled.
  private static func deliverPasteboardImage() -> Bool {
    guard let image = UIPasteboard.general.image,
          let data = image.pngData(), !data.isEmpty else {
      return false
    }
    guard let channel = channel else { return false }
    let payload: [[String: Any]] = [[
      "mimeType": "image/png",
      "bytes": FlutterStandardTypedData(bytes: data),
    ]]
    channel.invokeMethod("pasteboardImagesPasted", arguments: payload)
    return true
  }
}
'''

# --------------------------------------------------------------------------- #
# 2. ChatPastedImageHandler.dart
# --------------------------------------------------------------------------- #
DART_CONST_ANCHOR = (
    "const OptionalMethodChannel _richClipboardChannel = OptionalMethodChannel(\n"
    "  'operit/runtime',\n"
    ");\n"
)
DART_CONST_ADD = (
    "\n// operit_ios_paste_native: native -> Dart channel for swizzled paste: images.\n"
    "const MethodChannel _pasteboardChannel = MethodChannel('operit/pasteboard');\n"
)

DART_FIELDS_ANCHOR = "  /// Overrides the keyboard paste action for this editor.\n"
DART_FIELDS_BLOCK = (
    "  // operit_ios_paste_native: single binding for the native pasteboard channel.\n"
    "  bool _pasteboardPasteBound = false;\n"
    "\n"
    "  /// Registers the native pasteboard channel listener exactly once.\n"
    "  void _bindPasteboardPaste() {\n"
    "    if (_pasteboardPasteBound) return;\n"
    "    _pasteboardPasteBound = true;\n"
    "    _pasteboardChannel.setMethodCallHandler(_handlePasteboardPasted);\n"
    "  }\n"
    "\n"
    "  /// Receives images forwarded from the swizzled native paste: handler.\n"
    "  Future<Object?> _handlePasteboardPasted(MethodCall call) async {\n"
    "    if (call.method != 'pasteboardImagesPasted') {\n"
    "      return null;\n"
    "    }\n"
    "    if (!mounted || widget.onPasteImages == null) {\n"
    "      return null;\n"
    "    }\n"
    "    final payload = call.arguments;\n"
    "    if (payload is! List<Object?>) {\n"
    "      return null;\n"
    "    }\n"
    "    final images = <PastedImageAttachmentPayload>[];\n"
    "    for (var index = 0; index < payload.length; index += 1) {\n"
    "      final item = payload[index];\n"
    "      if (item is! Map<Object?, Object?>) {\n"
    "        continue;\n"
    "      }\n"
    "      try {\n"
    "        images.add(_pastedImagePayloadFromHostItem(item, index));\n"
    "      } catch (error) {\n"
    "        debugPrint('Skipped native pasted image: $error');\n"
    "      }\n"
    "    }\n"
    "    if (images.isEmpty) {\n"
    "      return null;\n"
    "    }\n"
    "    widget.onPasteImages?.call(images);\n"
    "    return null;\n"
    "  }\n"
    "\n"
)

DART_BIND_ANCHOR = "  Widget build(BuildContext context) {\n    return Actions(\n"
DART_BIND_ADD = (
    "  Widget build(BuildContext context) {\n"
    "    _bindPasteboardPaste(); // operit_ios_paste_native\n"
    "    return Actions(\n"
)

# The '粘贴图片' ContextMenuButtonItem added by an earlier paste overlay.
PASTE_BUTTON_BLOCK = (
    "        ContextMenuButtonItem(\n"
    "          label: '粘贴图片',\n"
    "          onPressed: () => handler._paste(editor, SelectionChangedCause.toolbar),\n"
    "        ),\n"
)

# --------------------------------------------------------------------------- #
# 3. ChatAttachmentMenuPopup.dart — drop the clipboard quick-input item.
# --------------------------------------------------------------------------- #
CLIPBOARD_MENU_BLOCK = (
    "        if (widget.onPasteClipboardImages != null)\n"
    "          _QuickInputOption(\n"
    "            kind: _QuickInputKind.clipboard,\n"
    "            label: _isZh(l10n) ? '粘贴图片' : 'Paste image',\n"
    "            onTap: () => _pasteClipboard(),\n"
    "          ),\n"
)
CLIPBOARD_MENU_REPLACE = (
    "        // operit_ios_paste_native: clipboard attach entry removed; native paste delivers images.\n"
)


def patch_appdelegate() -> None:
    if not APPDEL.is_file():
        print(f"paste-native: {APPDEL.name} not found, skipped")
        return
    src = APPDEL.read_text()
    if MARK in src:
        print("paste-native: AppDelegate.swift already patched")
        return
    if "import ObjectiveC" not in src:
        if "import UIKit\n" in src:
            src = src.replace("import UIKit\n", "import UIKit\nimport ObjectiveC\n", 1)
        else:
            print("paste-native: AppDelegate.swift UIKit import absent, skipped import")
    if INSTALL_ANCHOR in src:
        src = src.replace(INSTALL_ANCHOR, INSTALL_ANCHOR + INSTALL_ADD, 1)
    else:
        print("paste-native: AppDelegate.swift install anchor absent, install call skipped")
    src = src.rstrip() + "\n" + SWIFT_CLASS + "\n"
    APPDEL.write_text(src)
    print("paste-native: AppDelegate.swift swizzle installed")


def patch_handler() -> None:
    if not HANDLER.is_file():
        print(f"paste-native: {HANDLER.name} not found, skipped")
        return
    src = HANDLER.read_text()
    if MARK in src:
        print("paste-native: ChatPastedImageHandler already patched")
        return
    changed = False
    if "operit/pasteboard" not in src:
        if DART_CONST_ANCHOR in src:
            src = src.replace(DART_CONST_ANCHOR, DART_CONST_ANCHOR + DART_CONST_ADD, 1)
            changed = True
        else:
            print("paste-native: channel const anchor absent, skipped const")
    if DART_FIELDS_ANCHOR in src:
        src = src.replace(DART_FIELDS_ANCHOR, DART_FIELDS_BLOCK + DART_FIELDS_ANCHOR, 1)
        changed = True
    else:
        print("paste-native: state fields anchor absent, skipped listener")
    if DART_BIND_ANCHOR in src:
        src = src.replace(DART_BIND_ANCHOR, DART_BIND_ADD, 1)
        changed = True
    else:
        print("paste-native: build bind anchor absent, skipped bind call")
    if PASTE_BUTTON_BLOCK in src:
        src = src.replace(PASTE_BUTTON_BLOCK, "", 1)
        changed = True
        print("paste-native: removed 粘贴图片 context-menu button")
    else:
        print("paste-native: 粘贴图片 button absent, nothing to remove")
    if changed:
        HANDLER.write_text(src)
        print("paste-native: ChatPastedImageHandler wired for native paste")


def patch_menu() -> None:
    if not MENU.is_file():
        print(f"paste-native: {MENU.name} not found, skipped")
        return
    src = MENU.read_text()
    if MARK in src:
        print("paste-native: ChatAttachmentMenuPopup already patched")
        return
    if CLIPBOARD_MENU_BLOCK in src:
        src = src.replace(CLIPBOARD_MENU_BLOCK, CLIPBOARD_MENU_REPLACE, 1)
        MENU.write_text(src)
        print("paste-native: removed clipboard quick-input from attach menu")
    else:
        print("paste-native: clipboard quick-input absent, nothing to remove")


def main() -> int:
    patch_appdelegate()
    patch_handler()
    patch_menu()
    print("paste-native: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
