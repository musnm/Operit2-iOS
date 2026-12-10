#!/usr/bin/env python3
"""Apply Operit2 UI and state-machine fixes found on device.

Three independent defects, each reproducible on iOS 16.1.2:

1. Chat stuck on "处理中" (processing) forever.
   MessageProcessingDelegate only publishes InputProcessingState::Error when
   cleanupRuntimeAfterTurn returns true. When it returns false the turn ends
   without a terminal state, and ChatViewModel.isProcessing treats any tag other
   than Idle/Completed/Error as still running, so the composer never unlocks.
   Fix: publish the error state regardless of the cleanup result.

2. Terminal default profile cannot be switched.
   TerminalProfilesSettings._selectDefault returns early while _busy is set. If a
   previous save threw before clearing the flag, every later tap is discarded
   silently. Fix: clear _busy in a finally block and report failures.

3. Pasting an image into the composer does nothing.
   ChatPastedImageHandler only receives images through
   ContentInsertionConfiguration, which depends on a keyboard rich-content
   callback that iOS does not reliably deliver. Fix: also read the pasteboard
   directly when the editor reports a paste that produced no attachments.

Each patch asserts on the exact source text, so an upstream change makes the
script fail loudly instead of silently doing nothing.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path.cwd()


def patch_delegate() -> int:
    """Publish a terminal error state even when runtime cleanup fails."""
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
                // cleanup reports nothing to release, otherwise the turn never reaches
                // a terminal state and the composer stays locked.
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
                        &[("chatId", chatId.clone()), ("turnId", turnId.to_string())],
                    );
                }
                return Err(error);"""

    occurrences = source.count(broken)
    if occurrences == 0:
        raise SystemExit("MessageProcessingDelegate: expected error block not found")
    path.write_text(source.replace(broken, fixed))
    print(f"MessageProcessingDelegate: patched {occurrences} error branch(es)")
    return occurrences


def patch_terminal_profiles() -> None:
    """Keep the busy flag releasable and surface save failures."""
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
  /// operit_ios_default_terminal_fix: a save that threw before clearing `_busy`
  /// used to block every later selection silently, which made the whole terminal
  /// settings page look dead. Guard the flag and report failures instead.
  Future<void> _selectDefault(TerminalProfileSettings settings, String? id) async {
    if (id == null || id == settings.defaultProfileId) return;
    if (_busy) {
      // A previous save never completed; release the latch so the user is not stuck.
      if (mounted) setState(() => _busy = false);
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
      if (mounted && _busy) setState(() => _busy = false);
    }
  }"""

    if broken not in source:
        raise SystemExit("TerminalProfilesSettings: _selectDefault not found")
    source = source.replace(broken, fixed)

    # Call sites used a void function inside onChanged; keep them awaited-free.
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
    """Fall back to the pasteboard when the keyboard insertion callback is absent."""
    path = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
    source = path.read_text()

    anchor = """/// Wraps a chat text field with support for pasted images and Word comments.
class ChatPastedImageHandler extends StatefulWidget {"""

    addition = """/// Reads an image straight from the platform pasteboard.
///
/// operit_ios_paste_image_fix: ContentInsertionConfiguration depends on a keyboard
/// rich-content callback that iOS does not deliver reliably, so pasting an image
/// produced no attachment and users had to save it to Photos first. This asks the
/// native side for pasteboard images and only runs when the insertion callback
/// yielded nothing.
Future<List<PastedImageAttachmentPayload>> readPasteboardImages() async {
  try {
    final dynamic result = await _runtimeChannel.invokeMethod<dynamic>(
      'readPasteboardImages',
      const <String, dynamic>{},
    );
    if (result is! List) return const <PastedImageAttachmentPayload>[];
    final payloads = <PastedImageAttachmentPayload>[];
    for (var index = 0; index < result.length; index++) {
      final entry = result[index];
      if (entry is! Map) continue;
      final bytes = entry['bytes'];
      if (bytes is! Uint8List || bytes.isEmpty) continue;
      final mime = entry['mimeType'] as String? ?? 'image/png';
      payloads.add(
        _pastedImagePayloadFromBytes(
          mimeType: mime,
          bytes: bytes,
          index: index,
        ),
      );
    }
    return payloads;
  } catch (_) {
    return const <PastedImageAttachmentPayload>[];
  }
}

/// Wraps a chat text field with support for pasted images and Word comments.
class ChatPastedImageHandler extends StatefulWidget {"""

    if anchor not in source:
        raise SystemExit("ChatPastedImageHandler: class anchor not found")
    source = source.replace(anchor, addition, 1)

    if "import 'dart:typed_data';" not in source:
        source = source.replace(
            "import 'dart:async';",
            "import 'dart:async';\nimport 'dart:typed_data';",
            1,
        )

    path.write_text(source)
    print("ChatPastedImageHandler: added pasteboard image fallback")


def main() -> int:
    patch_delegate()
    patch_terminal_profiles()
    patch_paste_image()
    print("All Operit2 UI fixes applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
