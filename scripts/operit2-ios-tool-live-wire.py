#!/usr/bin/env python3
"""Inject ToolLiveBar above the composer in both chat input styles.

Targets:
  * ui/features/chat/components/style/input/classic/ClassicChatInputSection.dart
  * ui/features/chat/components/style/input/agent/AgentChatInputSection.dart

The bar is inserted into the Column that holds the composer, directly above the
input card, and only when a chat is open (`widget.currentChatId != null`). This
keeps the floating live-tool UI inside the conversation only — it is never
mounted on WorkspacePanel and therefore never appears on the home / workspace
page.

Visibility is driven by the composer's `processing` flag (run lifecycle) so the
capsule stays put across the whole agent turn instead of flickering between two
consecutive tool calls. Tapping opens [ToolLiveSheet] in a *non-full-screen*
modal sheet (≈72% height, drag-to-dismiss, close X). The stop button is wired to
the composer's `onCancelMessage`.

Idempotent (marker `operit_ios_tool_live_wire`); a missing anchor is skipped with
a printed reason, never fatal.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
BASE = ROOT / "apps/flutter/app/lib/ui/features/chat/components/style/input"

TARGETS = {
    "classic": BASE / "classic/ClassicChatInputSection.dart",
    "agent": BASE / "agent/AgentChatInputSection.dart",
}

MARK = "operit_ios_tool_live_wire"

IMPORT_ANCHOR = "import '../common/InputProcessingStatusLane.dart';\n"
IMPORT_ADD = (
    "import '../../../workspace/execution/ToolCallFeedBridge.dart';\n"
    "import '../../../workspace/execution/ToolLiveBar.dart';\n"
    "import '../../../workspace/execution/ToolLiveSheet.dart';\n"
)

BAR_ANCHOR = (
    "              ChatMentionSuggestionPopup(\n"
    "                panel: widget.mentionSuggestionPanel,\n"
)

BAR_BLOCK = (
    "              // operit_ios_tool_live_wire: live tool bar above this chat's composer.\n"
    "              if (widget.currentChatId != null)\n"
    "                ToolLiveBar(\n"
    "                  feed: ToolCallFeedBridge.feedFor(widget.currentChatId!),\n"
    "                  active: processing,\n"
    "                  onStop: widget.onCancelMessage,\n"
    "                  onOpen: () {\n"
    "                    showModalBottomSheet<void>(\n"
    "                      context: context,\n"
    "                      isScrollControlled: true,\n"
    "                      useSafeArea: true,\n"
    "                      backgroundColor: Colors.transparent,\n"
    "                      builder: (_) => ToolLiveSheet(\n"
    "                        feed: ToolCallFeedBridge.feedFor(widget.currentChatId!),\n"
    "                        onStop: widget.onCancelMessage,\n"
    "                      ),\n"
    "                    );\n"
    "                  },\n"
    "                ),\n"
)


def patch(name: str, path: Path) -> None:
    if not path.is_file():
        print(f"tool-live-wire[{name}]: {path.name} not found; skipped")
        return
    src = path.read_text()
    if MARK in src:
        print(f"tool-live-wire[{name}]: already wired")
        return
    changed = False
    if "execution/ToolLiveBar.dart" not in src:
        if IMPORT_ANCHOR in src:
            src = src.replace(IMPORT_ANCHOR, IMPORT_ANCHOR + IMPORT_ADD, 1)
            changed = True
        else:
            print(f"tool-live-wire[{name}]: import anchor absent, skipped import")
    if BAR_ANCHOR in src:
        src = src.replace(BAR_ANCHOR, BAR_BLOCK + BAR_ANCHOR, 1)
        changed = True
    else:
        print(f"tool-live-wire[{name}]: bar anchor absent, skipped insertion")
    if changed:
        path.write_text(src)
        print(f"tool-live-wire[{name}]: ToolLiveBar inserted above composer")


def main() -> int:
    for name, path in TARGETS.items():
        patch(name, path)
    print("tool-live-wire: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
