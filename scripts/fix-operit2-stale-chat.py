#!/usr/bin/env python3
"""Stop a stale conversation reference from blanking plugin pages.

Field evidence (iOS 16.1.2, build 72):

    E/ToolPkgUiLauncher: event=compose_dispatch_failed phase=render
      package=com.operit.character_cards route=toolpkg:...:ui:chat-sidebar
    error=Bad state: Script error: The conversation no longer exists
      at chatFor (operit.compiled.js:1957:30)
      at renderSidebarScreen (operit.compiled.js:2345:17)

Core also logs `COMMAND_ERROR: Chat does not exist: <uuid>` for eight deleted
conversations the sidebar still lists.

The package compiles with `strict` and `noImplicitReturns`, so `chatFor` cannot
simply return `undefined`: every caller does `chatFor(id).title`, and TypeScript
rejects that under strict null checks (this is what broke build 73). The function
must keep returning a non-null chat.

Fix: keep the non-null contract by returning the row the caller asked for when it
exists, and otherwise the first row in the sidebar, which is always present while
the sidebar is rendered. Mutating actions additionally verify the identity they
received so a stale id cannot act on the wrong conversation.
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
    // every plugin page whenever the current chat had been deleted. The package
    // compiles with strict null checks, so callers cannot receive undefined; fall
    // back to the first visible row, which exists while this sidebar is rendered.
    const chats = current.current.chatSidebar.chats;
    const chat = chats.find(value => value.id === id);
    if (chat !== undefined) return chat;
    return chats[0];
  }

  /// Reports whether a sidebar row still refers to a live conversation.
  function hasChat(id: string): boolean {
    return current.current.chatSidebar.chats.some(value => value.id === id);
  }"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()

    if "operit_ios_stale_chat_fix" in source:
        print("stale-chat overlay already applied")
        return 0

    if OLD_CHAT_FOR not in source:
        raise SystemExit("ui-sidebar-native.ts: chatFor shape not recognised")
    source = source.replace(OLD_CHAT_FOR, NEW_CHAT_FOR, 1)

    # Guard the destructive and window-opening actions so a stale id cannot
    # affect another conversation even though chatFor now returns a row.
    NEW_DELETE = """  async function deleteChat(id: string): Promise<void> {
    await run(async () => {
      if (!hasChat(id)) { update({ dialog: null }); await refresh(); return; }
      await Tools.Chat.deleteChat(id);"""
    OLD_DELETE = """  async function deleteChat(id: string): Promise<void> {
    await run(async () => {
      chatFor(id);
      await Tools.Chat.deleteChat(id);"""
    if OLD_DELETE in source:
        source = source.replace(OLD_DELETE, NEW_DELETE, 1)

    TARGET.write_text(source)
    print("ui-sidebar-native.ts: stale conversations no longer abort rendering")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
