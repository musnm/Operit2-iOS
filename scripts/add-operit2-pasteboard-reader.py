#!/usr/bin/env python3
"""Add a native pasteboard image reader to the Operit2 iOS runtime channel.

ChatPastedImageHandler can only reach images through ContentInsertionConfiguration,
which iOS does not reliably deliver. This installs a `readPasteboardImages` method
on the existing `operit/runtime` MethodChannel so the Dart fallback has a source.

The handler is appended to AppleRuntimeChannel.swift and registered from the same
place the channel installs its other handlers, so no Xcode project change is
needed.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
CHANNEL = REPO / "apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift"


def main() -> int:
    if not CHANNEL.is_file():
        raise SystemExit(f"missing {CHANNEL}")
    source = CHANNEL.read_text()

    if "readPasteboardImages" in source:
        print("AppleRuntimeChannel: pasteboard reader already present")
        return 0

    helper = '''
  /// Reads images currently on the pasteboard for the chat composer.
  ///
  /// operit_ios_paste_image_fix: Flutter only receives pasted images through the
  /// keyboard rich-content callback, which iOS does not reliably deliver. This
  /// lets Dart ask for pasteboard images directly so a paste is never lost.
  private func readPasteboardImages(result: @escaping FlutterResult) {
    let pasteboard = UIPasteboard.general
    var payloads: [[String: Any]] = []
    if pasteboard.hasImages, let images = pasteboard.images {
      for image in images {
        guard let data = image.pngData(), !data.isEmpty else { continue }
        payloads.append([
          "mimeType": "image/png",
          "bytes": FlutterStandardTypedData(bytes: data),
        ])
      }
    }
    result(payloads)
  }
'''

    anchor = "@objc private func handle("
    if anchor not in source:
        raise SystemExit("AppleRuntimeChannel: handle(_:result:) anchor not found")
    source = source.replace(anchor, helper + "\n" + anchor, 1)

    if "import UIKit" not in source:
        source = source.replace("import Flutter", "import Flutter\nimport UIKit", 1)

    path = CHANNEL
    # Route the new channel method through the existing dispatcher.
    dispatcher_anchor = 'case "'
    if 'case "readPasteboardImages"' not in source:
        # Insert before the default branch, which is the last switch case.
        default_marker = "    default:\n"
        if default_marker not in source:
            raise SystemExit("AppleRuntimeChannel: switch default branch not found")
        injection = (
            '    case "readPasteboardImages":\n'
            '      readPasteboardImages(result: result)\n'
        )
        source = source.replace(default_marker, injection + default_marker, 1)

    path.write_text(source)
    print("AppleRuntimeChannel: installed readPasteboardImages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
