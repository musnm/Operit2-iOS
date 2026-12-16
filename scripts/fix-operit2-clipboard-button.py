#!/usr/bin/env python3
"""Add an explicit clipboard-image paste action and surface build failures.

Two things:

1. The iOS system edit menu never offers an image paste entry for a Flutter text
   field, so any fix that waits for that menu cannot work. This adds a
   deterministic `粘贴图片` item to the composer's attach menu that reads
   UIPasteboard directly and attaches the images through the existing
   `onPasteImages` path.
2. On build failure, print the real compiler error lines from
   `diagnostics/ios.log` as `::error::` annotations so a failing build is
   diagnosable without downloading artifacts.
3. Run every `operit2-ios-*.py` patch in this directory (guest memory, browser
   hardening, direct paste, ...), so new iOS patches are picked up automatically.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
HANDLER = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
MENU = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatAttachmentMenuPopup.dart"
CLASSIC = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/classic/ClassicChatInputSection.dart"
AGENT = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/agent/AgentChatInputSection.dart"
BUILD = REPO / "tools/build_scripts/build_flutter_ios.py"

MARK = "operit_ios_clipboard_button_fix"

OLD_HANDLER_READER = "Future<List<PastedImageAttachmentPayload>> _readHostClipboardImages() async {"
NEW_HANDLER_READER = """/// Reads clipboard images for an explicit attach-menu action.
///
/// operit_ios_clipboard_button_fix: the iOS text menu never offers image paste,
/// so the attach menu reads the pasteboard directly and reliably.
Future<List<PastedImageAttachmentPayload>> readClipboardImagesFromHost() =>
    _readHostClipboardImages();

Future<List<PastedImageAttachmentPayload>> _readHostClipboardImages() async {"""

OLD_ENUM = "enum _QuickInputKind { file, photo, camera }"
NEW_ENUM = "enum _QuickInputKind { file, photo, camera, clipboard }"

OLD_PARAMS_TAIL = """    this.transitionAnimation,
  });"""
NEW_PARAMS_TAIL = """    this.onPasteClipboardImages,
    this.transitionAnimation,
  });"""

OLD_FIELD_TAIL = "  final Animation<double>? transitionAnimation;"
NEW_FIELD_TAIL = """  final Animation<double>? transitionAnimation;

  /// Reads clipboard images for the explicit paste action.
  ///
  /// operit_ios_clipboard_button_fix: iOS text fields never expose image paste in
  /// the system edit menu, so the attach menu carries its own entry point.
  final ValueChanged<List<PastedImageAttachmentPayload>>? onPasteClipboardImages;"""

OLD_MENU_IMPORT = "import '../../../../viewmodel/ChatViewModel.dart';"
NEW_MENU_IMPORT = "import '../../../../viewmodel/ChatViewModel.dart';\nimport 'ChatPastedImageHandler.dart';"

OLD_QUICK_HEAD = """      <_QuickInputOption>[
        if (widget.onAttachFile != null)"""
NEW_QUICK_HEAD = """      <_QuickInputOption>[
        if (widget.onPasteClipboardImages != null)
          _QuickInputOption(
            kind: _QuickInputKind.clipboard,
            label: _isZh(l10n) ? '粘贴图片' : 'Paste image',
            onTap: () => _pasteClipboard(),
          ),
        if (widget.onAttachFile != null)"""

OLD_QUICK_FN = "  List<_QuickInputOption> _availableQuickInputs(AppLocalizations l10n) =>"
NEW_QUICK_FN = """  /// Reads clipboard images and forwards them for attachment.
  ///
  /// operit_ios_clipboard_button_fix: deterministic paste that does not depend on
  /// the system edit menu, which omits image paste for Flutter text fields.
  Future<void> _pasteClipboard() async {
    final callback = widget.onPasteClipboardImages;
    if (callback == null) return;
    try {
      final images = await readClipboardImagesFromHost();
      if (!mounted || images.isEmpty) return;
      widget.onDismiss();
      callback(images);
    } catch (error, stackTrace) {
      debugPrint('Failed to read clipboard images: $error\\n$stackTrace');
    }
  }

  List<_QuickInputOption> _availableQuickInputs(AppLocalizations l10n) =>"""

OLD_PAINTER = """      case _QuickInputKind.camera:
        _paintCamera(canvas);
    }"""
NEW_PAINTER = """      case _QuickInputKind.camera:
        _paintCamera(canvas);
      case _QuickInputKind.clipboard:
        _paintFile(canvas);
    }"""

OLD_CLASSIC_CALL = "            onAttachFile: _runAttachmentAction(widget.onAttachFile),"
NEW_CLASSIC_CALL = """            onAttachFile: _runAttachmentAction(widget.onAttachFile),
            onPasteClipboardImages: widget.onPasteImages,"""

OLD_AGENT_CALL = "        onAttachFile: _runAttachmentAction(widget.onAttachFile),"
NEW_AGENT_CALL = """        onAttachFile: _runAttachmentAction(widget.onAttachFile),
        onPasteClipboardImages: widget.onPasteImages,"""

OLD_MAIN_GUARD = """if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)"""

NEW_MAIN_GUARD = """if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BaseException as error:  # operit_ios_clipboard_button_fix: surface the real failure
        code = error.code if isinstance(error, SystemExit) else 1
        if isinstance(error, SystemExit) and (code in (0, None)):
            raise
        print(f"error: {error}", file=sys.stderr)
        try:
            import pathlib
            log = pathlib.Path("diagnostics/ios.log")
            if log.is_file():
                text = log.read_text(errors="replace")
                for line in text.splitlines()[-800:]:
                    stripped = line.strip()
                    if any(key in stripped for key in ("Error:", "error:", "not found", "Exception", "FAILED", "Failed to")):
                        print(f"::error file=diagnostics/ios.log::{stripped[:400]}")
        except Exception:
            pass
        raise SystemExit(code if isinstance(code, int) else 1)"""


def main() -> int:
    for path in (HANDLER, MENU, CLASSIC, AGENT, BUILD):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    handler = HANDLER.read_text()
    if MARK not in handler:
        if OLD_HANDLER_READER not in handler:
            raise SystemExit("ChatPastedImageHandler: clipboard reader not found")
        handler = handler.replace(OLD_HANDLER_READER, NEW_HANDLER_READER, 1)
        HANDLER.write_text(handler)

    menu = MENU.read_text()
    if MARK not in menu:
        for old, new in [
            (OLD_ENUM, NEW_ENUM),
            (OLD_PARAMS_TAIL, NEW_PARAMS_TAIL),
            (OLD_FIELD_TAIL, NEW_FIELD_TAIL),
            (OLD_MENU_IMPORT, NEW_MENU_IMPORT),
            (OLD_QUICK_HEAD, NEW_QUICK_HEAD),
            (OLD_QUICK_FN, NEW_QUICK_FN),
            (OLD_PAINTER, NEW_PAINTER),
        ]:
            if old not in menu:
                raise SystemExit(f"ChatAttachmentMenuPopup: pattern not found: {old!r}")
            menu = menu.replace(old, new, 1)
        MENU.write_text(menu)

    for path, old, new in [
        (CLASSIC, OLD_CLASSIC_CALL, NEW_CLASSIC_CALL),
        (AGENT, OLD_AGENT_CALL, NEW_AGENT_CALL),
    ]:
        source = path.read_text()
        if MARK in source:
            continue
        if new in source:
            # The call site carries no marker of its own, so a second run on an
            # already-patched tree must not append the argument twice.
            continue
        if old not in source:
            raise SystemExit(f"{path.name}: attach-menu call not recognised")
        path.write_text(source.replace(old, new, 1))

    build = BUILD.read_text()
    if MARK not in build:
        if OLD_MAIN_GUARD not in build:
            raise SystemExit("build_flutter_ios.py: main guard not recognised")
        BUILD.write_text(build.replace(OLD_MAIN_GUARD, NEW_MAIN_GUARD, 1))

    # Run every iOS patch placed beside this script, so new ones need no chain edit.
    import glob
    import subprocess
    import sys as _sys
    here = Path(__file__).resolve().parent
    for tool in sorted(glob.glob(str(here / "operit2-ios-*.py"))):
        subprocess.run([_sys.executable, tool], check=True)

    print("composer: explicit 粘贴图片 action reads the pasteboard directly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
