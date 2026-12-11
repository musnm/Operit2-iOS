#!/usr/bin/env python3
"""Deliver long pasted text when the attachment record never reaches the turn.

Field evidence (build 73 device log, `operit-diagnostics-1796930990072.log`):

    I/ChatServiceCore: send accepted chatId=9d250299-... attachments=0

The composer clearly displayed a `pasted_text.txt` chip, yet the turn was
started with zero attachments, so the model only received the short typed
text and never saw the pasted body. Ordinary file attachments do reach turns
(`attachments=1` appears for real files), so the shared pipeline itself works;
the inline `pasted_text` record is what gets lost.

`ChatServiceCore.attachPastedText` pushes an in-memory record whose `content`
holds the whole pasted body and whose `filePath` starts with `pasted_text_`.
`AIMessageManager::buildAttachmentTag` already serialises that record as
`<attachment ...>body</attachment>`. Nothing in Dart clears the composer
before the send and Core forwards `attachments` unchanged, so the record is
lost before it reaches the turn.

Two guards, so the pasted body cannot be silently dropped again:

1. Core: when a turn starts with no attachments but the composer still holds
   pending attachments for that chat, adopt the composer snapshot. This
   repairs delivery regardless of which Dart caller lost the list, including
   queued sends and rewind-resend.
2. Core: a `pasted_text` record whose body is empty is reported in the log,
   so a truncated host round-trip is visible instead of silent.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
CHAT_CORE = REPO / "core/crates/runtime/application/src/services/ChatServiceCore.rs"

OLD_START_HEAD = """    async fn start(mut self, promptFunctionType: PromptFunctionType, participantId: Option<String>,
        mut messageText: String, proxySenderNameOverride: Option<String>, chatProviderIdOverride: Option<String>,
        chatModelIdOverride: Option<String>, attachments: Vec<AttachmentInfo>, replyToMessage: Option<ChatMessage>,
        turnOptions: ChatTurnOptions, admittedLease: Option<operit_store::ChatExecutionLease::ChatExecutionLease>,
    ) -> Result<ChatTurnSubmission, String> {
        let hookChatId = self.chatId.clone();"""

NEW_START_HEAD = """    async fn start(mut self, promptFunctionType: PromptFunctionType, participantId: Option<String>,
        mut messageText: String, proxySenderNameOverride: Option<String>, chatProviderIdOverride: Option<String>,
        chatModelIdOverride: Option<String>, mut attachments: Vec<AttachmentInfo>, replyToMessage: Option<ChatMessage>,
        turnOptions: ChatTurnOptions, admittedLease: Option<operit_store::ChatExecutionLease::ChatExecutionLease>,
    ) -> Result<ChatTurnSubmission, String> {
        let hookChatId = self.chatId.clone();
        // operit_ios_pasted_text_send_fix: the composer can hold a `pasted_text`
        // record that never reaches this call. A device log shows a visible
        // pasted_text.txt chip together with `send accepted ... attachments=0`,
        // so the turn started without the pasted body. Adopt the composer
        // snapshot instead of sending an empty attachment list.
        if attachments.is_empty() {
            let pending = self.composerAttachmentsFor(&hookChatId);
            if !pending.is_empty() {
                AppLogger::w(
                    "ChatServiceCore",
                    &format!(
                        "pasted text delivery repaired chatId={} attachments={}",
                        hookChatId,
                        pending.len()
                    ),
                );
                attachments = pending;
            }
        }
        // A truncated body must be visible in the log instead of silently lost.
        for attachment in &attachments {
            if attachment.vfsPath.is_none()
                && attachment.nodeId.is_none()
                && attachment.filePath.starts_with(PASTED_TEXT_ATTACHMENT_RECORD_PREFIX)
                && attachment.mimeType == "text/plain"
                && attachment.content.trim().is_empty()
            {
                AppLogger::w(
                    "ChatServiceCore",
                    &format!("pasted text body missing filePath={}", attachment.filePath),
                );
            }
        }"""

NEW_HELPER = """    /// Returns the composer attachments that belong to the conversation being started.
    ///
    /// operit_ios_pasted_text_send_fix: a turn may be started with an empty
    /// attachment list while the composer still shows a `pasted_text` chip. The
    /// composer list is shared by the active conversation, so it is adopted only
    /// when the started chat is the composer's active conversation.
    fn composerAttachmentsFor(&self, chatId: &str) -> Vec<AttachmentInfo> {
        let active = self.chatHistoryDelegate.currentChatIdFlow.value();
        match active {
            Some(activeChatId) if activeChatId == chatId => self.attachments.clone(),
            _ => Vec::new(),
        }
    }

"""


def main() -> int:
    if not CHAT_CORE.is_file():
        raise SystemExit(f"missing {CHAT_CORE}")

    source = CHAT_CORE.read_text()
    if "operit_ios_pasted_text_send_fix" in source:
        print("pasted-text send overlay already applied")
        return 0

    if OLD_START_HEAD not in source:
        raise SystemExit("ChatServiceCore.rs: start() shape not recognised")
    source = source.replace(OLD_START_HEAD, NEW_START_HEAD, 1)

    anchor = 'const PASTED_TEXT_ATTACHMENT_PREFIX: &str = "pasted_text:";'
    if anchor not in source:
        raise SystemExit("ChatServiceCore.rs: pasted text prefix constant not found")
    source = source.replace(
        anchor,
        anchor
        + '\n/// operit_ios_pasted_text_send_fix: stored filePath prefix of an inline pasted body.\nconst PASTED_TEXT_ATTACHMENT_RECORD_PREFIX: &str = "pasted_text_";',
        1,
    )

    helper_anchor = "    /// Returns a snapshot of pending input attachments.\n    pub fn attachments(&self) -> Vec<AttachmentInfo> {"
    if helper_anchor not in source:
        raise SystemExit("ChatServiceCore.rs: attachments() accessor not found")
    source = source.replace(helper_anchor, NEW_HELPER + helper_anchor, 1)

    CHAT_CORE.write_text(source)
    print("ChatServiceCore.rs: turns adopt the composer attachment snapshot")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
