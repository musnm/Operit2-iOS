#!/usr/bin/env python3
"""Apply Operit2 defect fixes found on an iOS 16.1.2 device.

1. Chat stuck on "处理中" (processing) forever.
   MessageProcessingDelegate only publishes InputProcessingState::Error when
   cleanupRuntimeAfterTurn returns true. When it returns false the turn ends
   without a terminal state, and ChatViewModel.isProcessing treats any tag other
   than Idle/Completed/Error as still running, so the composer never unlocks.

2. Terminal default profile cannot be switched.
   TerminalProfilesSettings._selectDefault bails out while `_busy` is true. That
   getter is `_saving || _storageBusy`, so a save that threw before resetting
   `_saving` leaves the page permanently deaf to taps.

3. Pasting an image into the composer does nothing on iOS.
   ChatPastedImageHandler only reads pasted images when
   `cause == SelectionChangedCause.keyboard`. A long-press paste on iOS reports
   `toolbar` (or `drag`), so the image branch never ran and only text was
   inserted. The host channel `readClipboardImages` already exists, so the fix is
   to accept every paste cause.

Each patch asserts on exact source text so an upstream change fails loudly.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()


def patch_delegate() -> None:
    path = REPO / "core/crates/runtime/application/src/services/core/MessageProcessingDelegate.rs"
    source = path.read_text()

    broken = """                if self.cleanupRuntimeAfterTurn(chatId.clone(), turnId) {
                    self.finishChatExecutionForTurn(
                        chatId.clone(),
                        turnId,
                        InputProcessingState::Error {
                            message: error.to_string(),
                        },
                    );
                }
                return Err(error);"""

    fixed = """                // operit_ios_terminal_state_fix: publish the error state even when
                // cleanup reports nothing to release. Without a terminal state the
                // composer stays locked on "processing" forever.
                let cleaned = self.cleanupRuntimeAfterTurn(chatId.clone(), turnId);
                self.finishChatExecutionForTurn(
                    chatId.clone(),
                    turnId,
                    InputProcessingState::Error {
                        message: error.to_string(),
                    },
                );
                if !cleaned {
                    ChainLogger::error(
                        SEND_CHAIN,
                        "turn.error.cleanup.skipped",
                        &[("chatId", chatId.clone())],
                    );
                }
                return Err(error);"""

    count = source.count(broken)
    if count == 0:
        raise SystemExit("MessageProcessingDelegate: expected error block not found")
    path.write_text(source.replace(broken, fixed))
    print(f"MessageProcessingDelegate: patched {count} error branch(es)")


def patch_terminal_profiles() -> None:
    path = REPO / "apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart"
    source = path.read_text()

    broken = """  /// Saves a different default without modifying any launch profiles.
  void _selectDefault(TerminalProfileSettings settings, String? id) {
    if (id == null || id == settings.defaultProfileId || _busy) return;
    unawaited(
      _save(
        TerminalProfileSettings(
          schemaVersion: settings.schemaVersion,
          revision: settings.revision,
          defaultProfileId: id,
          profiles: settings.profiles,
        ),
      ),
    );
  }"""

    fixed = """  /// Saves a different default without modifying any launch profiles.
  ///
  /// operit_ios_default_terminal_fix: `_busy` is `_saving || _storageBusy`, so a
  /// save that threw before resetting `_saving` left this page unable to accept
  /// any tap. Clear the latch first and surface the failure instead of returning
  /// silently.
  Future<void> _selectDefault(TerminalProfileSettings settings, String? id) async {
    if (id == null || id == settings.defaultProfileId) return;
    if (_busy) {
      if (mounted) {
        setState(() {
          _saving = false;
          _storageBusy = false;
        });
      }
    }
    try {
      await _save(
        TerminalProfileSettings(
          schemaVersion: settings.schemaVersion,
          revision: settings.revision,
          defaultProfileId: id,
          profiles: settings.profiles,
        ),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() => _error = error);
    } finally {
      if (mounted && _saving) setState(() => _saving = false);
    }
  }"""

    if broken not in source:
        raise SystemExit("TerminalProfilesSettings: _selectDefault not found")
    source = source.replace(broken, fixed)
    source = source.replace(
        "onChanged: (id) => _selectDefault(settings, id),",
        "onChanged: (id) => unawaited(_selectDefault(settings, id)),",
    )
    source = source.replace(
        "onTap: () => _selectDefault(settings, profile.id),",
        "onTap: () => unawaited(_selectDefault(settings, profile.id)),",
    )
    source = source.replace(
        ": () => _selectDefault(settings, profile.id),",
        ": () => unawaited(_selectDefault(settings, profile.id)),",
    )
    path.write_text(source)
    print("TerminalProfilesSettings: patched _selectDefault and call sites")


def patch_paste_image() -> None:
    path = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
    source = path.read_text()

    broken = """    if (widget.onPasteImages != null &&
        cause == SelectionChangedCause.keyboard) {
      unawaited(_pasteImages());
    }"""

    fixed = """    // operit_ios_paste_image_fix: accepting only SelectionChangedCause.keyboard
    // meant a long-press paste on iOS (cause == toolbar or drag) never read the
    // image branch, so images were silently dropped and only text appeared.
    if (widget.onPasteImages != null) {
      unawaited(_pasteImages());
    }"""

    if broken not in source:
        raise SystemExit("ChatPastedImageHandler: paste cause guard not found")
    path.write_text(source.replace(broken, fixed))
    print("ChatPastedImageHandler: image paste now accepts every paste cause")


def main() -> int:
    patch_delegate()
    patch_terminal_profiles()
    patch_paste_image()
    print("All Operit2 defect fixes applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
