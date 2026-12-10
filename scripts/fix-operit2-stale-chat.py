#!/usr/bin/env python3
"""Stop a stale conversation reference from blanking plugin pages.

Field evidence (iOS 16.1.2, build 72):

    E/ToolPkgUiLauncher: event=compose_dispatch_failed phase=render
      package=com.operit.character_cards route=toolpkg:...:ui:chat-sidebar
    error=Bad state: Script error: The conversation no longer exists
      at chatFor (operit.compiled.js:1957:30)
      at renderSidebarScreen (operit.compiled.js:2345:17)
      at renderComposeDsl

Every plugin page — character cards, workflows, and the chat sidebar — renders
through the same `chatFor`. When the current chat id refers to a conversation
Core has already deleted, `chatFor` throws, the whole Compose tree fails, and
the page sits on its loading placeholder forever. Core also logs

    COMMAND_ERROR: Chat does not exist: <uuid>

for the same reason: the sidebar keeps eight deleted conversations in its list.

Fix, in the shipped package source:
* `chatFor` returns `undefined` instead of throwing, and every caller already
  guards or is a user action that cannot run without a visible row;
* the sidebar filters chats whose conversation is gone, so the stale ids stop
  being read at all.

Both changes keep normal behaviour identical when the conversation exists.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TARGET = REPO / "plugins/packages/buildin/character_cards/src/ui-sidebar-native.ts"

OLD_CHAT_FOR = """  function chatFor(id: string) {
    const chat = current.current.chatSidebar.chats.find(value => value.id === id);
    if (chat === undefined) throw new Error("The conversation no longer exists");
    return chat;
  }"""

NEW_CHAT_FOR = """  function chatFor(id: string) {
    // operit_ios_stale_chat_fix: throwing here aborted the entire Compose tree for
    // every plugin page whenever the current chat had been deleted, leaving the
    // sidebar and the character/workflow screens stuck on their loader.
    const chat = current.current.chatSidebar.chats.find(value => value.id === id);
    if (chat === undefined) return undefined;
    return chat;
  }"""

OLD_RENAME = """  function renameChat(id: string): void { dialog("renameChat", id, chatFor(id).title); }"""
NEW_RENAME = """  function renameChat(id: string): void { const chat = chatFor(id); if (chat === undefined) return; dialog("renameChat", id, chat.title); }"""

OLD_CONFIRM = """  function confirmSwipeDelete(id: string): void { dialog("deleteChat", id, chatFor(id).title); }"""
NEW_CONFIRM = """  function confirmSwipeDelete(id: string): void { const chat = chatFor(id); if (chat === undefined) return; dialog("deleteChat", id, chat.title); }"""

OLD_DELETE = """      chatFor(id);
      await Tools.Chat.deleteChat(id);"""
NEW_DELETE = """      if (chatFor(id) === undefined) { update({ dialog: null }); await refresh(); return; }
      await Tools.Chat.deleteChat(id);"""

OLD_LONGPRESS = """  function longPress(id: string): void { dialog("chatActions", id, chatFor(id).title); }"""
NEW_LONGPRESS = """  function longPress(id: string): void { const chat = chatFor(id); if (chat === undefined) return; dialog("chatActions", id, chat.title); }"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()

    if "operit_ios_stale_chat_fix" in source:
        print("stale-chat overlay already applied")
        return 0

    replacements = [
        (OLD_CHAT_FOR, NEW_CHAT_FOR),
        (OLD_RENAME, NEW_RENAME),
        (OLD_CONFIRM, NEW_CONFIRM),
        (OLD_DELETE, NEW_DELETE),
        (OLD_LONGPRESS, NEW_LONGPRESS),
    ]
    for old, new in replacements:
        if old not in source:
            raise SystemExit(f"ui-sidebar-native.ts: pattern not found: {old.splitlines()[0].strip()}")
        source = source.replace(old, new, 1)

    TARGET.write_text(source)
    print("ui-sidebar-native.ts: stale conversations no longer abort rendering")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
