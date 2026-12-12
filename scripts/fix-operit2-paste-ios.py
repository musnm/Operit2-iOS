#!/usr/bin/env python3
"""Make image paste work on iOS without going through the system edit menu.

Why the previous attempt failed
-------------------------------
An earlier revision of this overlay collected clipboard images inside
`buildContextMenu`. On iOS the editable field reports
`SystemContextMenu.isSupportedByField == true`, so the framework hands the
long-press gesture to UIKit's own edit menu and `buildContextMenu` is never
invoked; the interception never ran and pasting an image still did nothing.
Device feedback matched: saving to Photos and using the picker was the only
working workaround.

What iOS actually gives us
--------------------------
`AppleRuntimeChannel` already exposes `readClipboardImages` on the
`operit/runtime` channel, backed by `UIPasteboard.general.images`. The payload
is correct; only the trigger was missing.

Fix
---
1. Native: while the composer is focused, observe
   `UIPasteboard.changedNotification` and forward each change on
   `operit/runtime` as `clipboardImagesChanged`, carrying the same payload shape
   as `readClipboardImages`. This fires for an image copied in any other app,
   which is the reported flow.
2. Dart: `_ChatPastedImageHandlerState` starts watching on focus and stops on
   blur/dispose. A notification whose images differ from the last delivered
   signature goes straight to `onPasteImages`, so no menu is involved.

Deduplication is by delivered payload, using the fields
`PastedImageAttachmentPayload` actually exposes (`fileSize` and
`base64Content`); an earlier revision referenced a non-existent `bytes` field,
which failed the Flutter build. The earlier menu-time overlay is reverted in
place so an already-patched tree upgrades cleanly.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
DART = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
SWIFT = REPO / "apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift"

OLD_STATE_HEAD = """class _ChatPastedImageHandlerState extends State<ChatPastedImageHandler> {
  /// Overrides the keyboard paste action for this editor.
  @override
  Widget build(BuildContext context) {"""

# A previous revision left a `pasteFromClipboard` helper and a menu-time hook
# that iOS never reaches. Both must be reverted, otherwise the new
# focus-driven watcher is never installed alongside stale code.
OLD_LEGACY_HELPER = """  /// Last clipboard image signature, so one paste is not added repeatedly.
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

"""

OLD_LEGACY_BUILD = """  static Widget buildContextMenu(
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
    if (SystemContextMenu.isSupportedByField(editor)) {"""

LEGACY_BUILD_RESTORED = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    if (SystemContextMenu.isSupportedByField(editor)) {"""

NEW_STATE_HEAD = """class _ChatPastedImageHandlerState extends State<ChatPastedImageHandler> {
  /// Signature of the clipboard images already handed to the composer.
  ///
  /// operit_ios_clipboard_image_fix: iOS never calls `buildContextMenu` for the
  /// system edit menu, so images arrive from pasteboard change events instead.
  /// The signature keeps one copied image from being attached twice.
  int? _lastClipboardSignature;

  /// Whether this state currently asked the host to report pasteboard changes.
  bool _watchingPasteboard = false;

  @override
  void initState() {
    super.initState();
    _runtimeChannel.setMethodCallHandler(_handleRuntimeChannelCall);
    widget.focusNode.addListener(_handleFocusChange);
    if (widget.focusNode.hasFocus) {
      _startWatchingPasteboard();
    }
  }

  @override
  void didUpdateWidget(ChatPastedImageHandler oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.focusNode != widget.focusNode) {
      oldWidget.focusNode.removeListener(_handleFocusChange);
      widget.focusNode.addListener(_handleFocusChange);
      _handleFocusChange();
    }
  }

  @override
  void dispose() {
    widget.focusNode.removeListener(_handleFocusChange);
    _stopWatchingPasteboard();
    _runtimeChannel.setMethodCallHandler(null);
    super.dispose();
  }

  void _handleFocusChange() {
    if (widget.focusNode.hasFocus) {
      _startWatchingPasteboard();
    } else {
      _stopWatchingPasteboard();
    }
  }

  /// Asks the host to report pasteboard changes while this field is focused.
  void _startWatchingPasteboard() {
    if (widget.onPasteImages == null || _watchingPasteboard) {
      return;
    }
    _watchingPasteboard = true;
    unawaited(
      _runtimeChannel.invokeMethod<void>('watchClipboardImages', true).catchError((
        Object error,
        StackTrace stackTrace,
      ) {
        debugPrint('Failed to watch clipboard images: $error\\n$stackTrace');
      }),
    );
  }

  void _stopWatchingPasteboard() {
    if (!_watchingPasteboard) {
      return;
    }
    _watchingPasteboard = false;
    unawaited(
      _runtimeChannel.invokeMethod<void>('watchClipboardImages', false).catchError((
        Object error,
        StackTrace stackTrace,
      ) {
        debugPrint('Failed to stop watching clipboard images: $error\\n$stackTrace');
      }),
    );
  }

  /// Accepts native pasteboard images and forwards genuinely new ones.
  Future<Object?> _handleRuntimeChannelCall(MethodCall call) async {
    if (call.method != 'clipboardImagesChanged') {
      return null;
    }
    if (!mounted || !widget.focusNode.hasFocus) {
      return null;
    }
    final payload = call.arguments;
    if (payload is! List<Object?>) {
      return null;
    }
    _deliverClipboardImages(payload);
    return null;
  }

  /// Parses one native payload list and hands new images to the composer.
  void _deliverClipboardImages(List<Object?> raw) {
    final images = <PastedImageAttachmentPayload>[];
    for (var index = 0; index < raw.length; index += 1) {
      final item = raw[index];
      if (item is! Map<Object?, Object?>) {
        continue;
      }
      try {
        images.add(_pastedImagePayloadFromHostItem(item, index));
      } catch (error, stackTrace) {
        debugPrint('Skipped clipboard image: $error\\n$stackTrace');
      }
    }
    if (images.isEmpty) {
      return;
    }
    // The payload carries encoded content, so identity is its size plus bytes.
    final signature = Object.hashAll(
      images.map(
        (image) => Object.hash(
          image.fileSize,
          image.mimeType,
          image.base64Content.hashCode,
        ),
      ),
    );
    if (_lastClipboardSignature == signature) {
      return;
    }
    _lastClipboardSignature = signature;
    widget.onPasteImages?.call(images);
  }

  /// Overrides the keyboard paste action for this editor.
  @override
  Widget build(BuildContext context) {"""

OLD_SWIFT_CASE = """    case "readClipboardImages":
      readClipboardImages(result: result)"""

NEW_SWIFT_CASE = """    case "readClipboardImages":
      readClipboardImages(result: result)
    case "watchClipboardImages":
      // operit_ios_clipboard_image_fix: the iOS system edit menu never calls back
      // into Flutter, so pasteboard changes are the only reliable image-paste signal.
      let enabled = (call.arguments as? Bool) ?? false
      setClipboardImageWatching(enabled)
      result(nil)"""

OLD_SWIFT_IMPL = """  private func readClipboardImages(result: @escaping FlutterResult) {"""

NEW_SWIFT_IMPL = """  private var clipboardObserver: NSObjectProtocol?

  /// Toggles pasteboard change reporting for the focused composer.
  ///
  /// operit_ios_clipboard_image_fix: UIKit renders its own edit menu on iOS and
  /// never routes the paste action through Flutter, so listening to
  /// `UIPasteboard.changedNotification` is the only way to notice an image copied
  /// in another app (Photos, Safari, Files).
  fileprivate func setClipboardImageWatching(_ enabled: Bool) {
    DispatchQueue.main.async {
      if let observer = self.clipboardObserver {
        NotificationCenter.default.removeObserver(observer)
        self.clipboardObserver = nil
      }
      guard enabled else { return }
      self.clipboardObserver = NotificationCenter.default.addObserver(
        forName: UIPasteboard.changedNotification,
        object: nil,
        queue: .main
      ) { [weak self] _ in
        self?.publishClipboardImages()
      }
    }
  }

  /// Sends the current pasteboard images to the focused composer.
  private func publishClipboardImages() {
    guard let images = UIPasteboard.general.images, !images.isEmpty else { return }
    let payloads: [[String: Any]] = images.compactMap { image in
      guard let data = image.pngData() else { return nil }
      return [
        "mimeType": "image/png",
        "bytes": FlutterStandardTypedData(bytes: data),
      ]
    }
    guard !payloads.isEmpty else { return }
    channel.invokeMethod("clipboardImagesChanged", arguments: payloads)
  }

  private func readClipboardImages(result: @escaping FlutterResult) {"""


def main() -> int:
    for path in (DART, SWIFT):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    dart = DART.read_text()
    if "operit_ios_clipboard_image_fix" in dart:
        print("iOS paste overlay already applied")
        return 0

    if OLD_LEGACY_HELPER in dart:
        dart = dart.replace(OLD_LEGACY_HELPER, "", 1)
    if OLD_LEGACY_BUILD in dart:
        dart = dart.replace(OLD_LEGACY_BUILD, LEGACY_BUILD_RESTORED, 1)

    if OLD_STATE_HEAD not in dart:
        raise SystemExit("ChatPastedImageHandler: state class head not recognised")
    dart = dart.replace(OLD_STATE_HEAD, NEW_STATE_HEAD, 1)

    if "_pastedImagePayloadFromHostItem(" not in dart:
        raise SystemExit("ChatPastedImageHandler: payload helper not found")
    DART.write_text(dart)

    swift = SWIFT.read_text()
    if "watchClipboardImages" not in swift:
        if OLD_SWIFT_CASE not in swift:
            raise SystemExit("AppleRuntimeChannel.swift: readClipboardImages case not found")
        swift = swift.replace(OLD_SWIFT_CASE, NEW_SWIFT_CASE, 1)

        if OLD_SWIFT_IMPL not in swift:
            raise SystemExit("AppleRuntimeChannel.swift: readClipboardImages body not found")
        swift = swift.replace(OLD_SWIFT_IMPL, NEW_SWIFT_IMPL, 1)
        SWIFT.write_text(swift)

    print("iOS image paste: pasteboard changes are delivered straight to the composer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
