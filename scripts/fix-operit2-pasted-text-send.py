#!/usr/bin/env python3
"""Send the attachment records the composer is actually showing.

Symptom: a long paste is turned into a `pasted_text.txt` chip, but the sent
turn carries no pasted body; the model only sees the short typed text.

`_attachments` in `AIChatScreen` is the UI snapshot that backs the visible
chip. The direct-send path (`_sendMessageAfterNextFrame`) did not pass it on;
it re-read the core composer via `_chat.attachments()` inside
`ChatViewModel.sendUserMessage`. That second read races the composer state and
can return an already-cleared list while the chip is still on screen, so the
turn starts with `attachments=0` and the inline pasted-text record is dropped
(the queued-send path already avoids this by passing `attachmentsOverride`).

Fix: capture the visible `_attachments` and pass it as `attachmentsOverride`,
so what the user sees is exactly what is sent, and clear the composer once the
send is accepted.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
SCREEN = REPO / "apps/flutter/app/lib/ui/features/chat/screens/AIChatScreen.dart"
CORE = REPO / "core/crates/runtime/application/src/services/ChatServiceCore.rs"

OLD = """  /// Sends the submitted text after layout has accepted the optimistic UI state.
  void _sendMessageAfterNextFrame(String text, String chatId) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) {
        return;
      }
      _viewModel
          .sendUserMessage(
            text,
            replyToMessage: _replyToMessage,
            chatIdOverride: chatId,
          )
          .then((_) async {
            if (!mounted || _currentChatId != chatId) {
              return null;
            }
            _replyToMessage = null;
            await _refreshAttachments();
            return null;
          })"""

NEW = """  /// Sends the submitted text after layout has accepted the optimistic UI state.
  void _sendMessageAfterNextFrame(String text, String chatId) {
    // operit_ios_pasted_text_send_fix: send the attachment records the composer
    // is actually showing. `_attachments` is the UI snapshot backing the visible
    // `pasted_text.txt` chip; re-reading the core composer at send time can return
    // an already-cleared list, which silently drops an inline pasted-text body
    // and sends only the short typed message.
    final pendingAttachments = List<AttachmentInfo>.of(_attachments);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) {
        return;
      }
      _viewModel
          .sendUserMessage(
            text,
            replyToMessage: _replyToMessage,
            chatIdOverride: chatId,
            attachmentsOverride: pendingAttachments,
          )
          .then((_) async {
            if (!mounted || _currentChatId != chatId) {
              return null;
            }
            _replyToMessage = null;
            if (pendingAttachments.isNotEmpty) {
              await _viewModel.clearAttachments();
            }
            await _refreshAttachments();
            return null;
          })"""

MARKER = "// operit_ios_pasted_text_send_fix: pasted-text delivery is fixed on the Dart direct-send path.\n"


def stamp_core_marker() -> None:
    """Leave a harmless, build-visible marker so the workflow guard can confirm the overlay ran."""
    if not CORE.is_file():
        return
    text = CORE.read_text()
    if "operit_ios_pasted_text_send_fix" not in text:
        CORE.write_text(text + "\n" + MARKER)


def main() -> int:
    if not SCREEN.is_file():
        raise SystemExit(f"missing {SCREEN}")

    source = SCREEN.read_text()
    if "operit_ios_pasted_text_send_fix" in source:
        print("pasted-text send overlay already applied")
        stamp_core_marker()
        return 0

    if OLD not in source:
        raise SystemExit("AIChatScreen.dart: _sendMessageAfterNextFrame shape not recognised")
    source = source.replace(OLD, NEW, 1)

    SCREEN.write_text(source)
    stamp_core_marker()
    print("AIChatScreen.dart: direct send now transmits the visible attachments")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
