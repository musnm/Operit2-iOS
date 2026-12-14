#!/usr/bin/env python3
"""Install the tool-call -> feed bridge and wire it into the tool renderers.

Ships `ToolCallFeedBridge.dart`, plus a *minimal* wiring patch that makes the
existing tool-call rendering component feed real status + rich detail into the
per-chat feed, and makes ChatArea announce the active chat.

Tolerant / idempotent by design:
  * the bridge file is copied into the app lib;
  * each wiring anchor is applied only when found, otherwise skipped with a
    printed reason (never fatal);
  * marker `operit_ios_tool_feed_bridge` keeps reruns cheap.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
SRC = Path(__file__).resolve().parent
DEST = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution"

MERGE = ROOT / "apps/flutter/app/lib/ui/features/chat/components/part/ToolCallResultMergeRender.dart"
CHAT_AREA = ROOT / "apps/flutter/app/lib/ui/features/chat/components/ChatArea.dart"

MARK = "operit_ios_tool_feed_bridge"

BRIDGE_IMPORT = "import '../workspace/execution/ToolCallFeedBridge.dart';\n"

WIRE_ANCHOR = (
    "      final row = MergedToolCallResultRow(\n"
    "        key: ValueKey<String>(rowKey),\n"
)

WIRE_BLOCK = (
    "      // operit_ios_tool_feed_bridge: mirror this rendered tool call into the\n"
    "      // live feed so the composer's ToolLiveBar reflects real status + detail.\n"
    "      {\n"
    "        final bridgeId = call.node.callId ?? rowKey;\n"
    "        final bridgeLabel = call.node.display?.labelFor(\n"
    "          Localizations.localeOf(context),\n"
    "          call.node.toolName,\n"
    "        );\n"
    "        final streamingNow = resultSource == null ||\n"
    "            (resultSource.isStreaming && resultSource.xmlIsClosed != true);\n"
    "        if (streamingNow || result == null) {\n"
    "          ToolCallFeedBridge.register(\n"
    "            id: bridgeId,\n"
    "            rawName: call.node.toolName,\n"
    "            argsSummary: call.node.parameterMarkup,\n"
    "            displayLabel: bridgeLabel,\n"
    "            displayIcon: call.node.display?.icon,\n"
    "            targetParameter: call.node.display?.targetParameter,\n"
    "            resultData: result?.node.resultData,\n"
    "          );\n"
    "        } else {\n"
    "          ToolCallFeedBridge.complete(\n"
    "            id: bridgeId,\n"
    "            rawName: call.node.toolName,\n"
    "            displayLabel: bridgeLabel,\n"
    "            displayIcon: call.node.display?.icon,\n"
    "            targetParameter: call.node.display?.targetParameter,\n"
    "            success: result.node.isSuccess,\n"
    "            output: result.node.resultText,\n"
    "            resultData: result.node.resultData,\n"
    "          );\n"
    "        }\n"
    "      }\n"
)

CHATAREA_IMPORT_ANCHOR = "import 'TransformedChatMessage.dart';\n"
CHATAREA_IMPORT = "import 'workspace/execution/ToolCallFeedBridge.dart';\n"

CHATAREA_BUILD_ANCHOR = (
    "  Widget build(BuildContext context) {\n"
    "    return _buildTranscript(context);\n"
    "  }\n"
)

CHATAREA_BUILD_NEW = (
    "  Widget build(BuildContext context) {\n"
    "    // operit_ios_tool_feed_bridge: announce which chat's rows are building so\n"
    "    // the live feed stays scoped to the open conversation.\n"
    "    ToolCallFeedBridge.setActiveChat(widget.currentChatId);\n"
    "    return _buildTranscript(context);\n"
    "  }\n"
)


def copy_bridge() -> None:
    src = SRC / "ToolCallFeedBridge.dart"
    if not src.is_file():
        print(f"tool-feed-bridge: missing source {src}; bridge copy skipped")
        return
    DEST.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, DEST / "ToolCallFeedBridge.dart")
    print("tool-feed-bridge: installed ToolCallFeedBridge.dart")


def patch_merge() -> None:
    if not MERGE.is_file():
        print(f"tool-feed-bridge: {MERGE.name} not found; wiring skipped")
        return
    src = MERGE.read_text()
    if MARK in src:
        print("tool-feed-bridge: ToolCallResultMergeRender already wired")
        return
    changed = False
    if "execution/ToolCallFeedBridge.dart" not in src:
        anchor = "import 'ToolDisplayComponents.dart';\n"
        if anchor in src:
            src = src.replace(anchor, anchor + BRIDGE_IMPORT, 1)
            changed = True
        else:
            print("tool-feed-bridge: merge import anchor absent, skipped")
    if WIRE_ANCHOR in src:
        src = src.replace(WIRE_ANCHOR, WIRE_BLOCK + WIRE_ANCHOR, 1)
        changed = True
    else:
        print("tool-feed-bridge: merge wiring anchor absent, skipped")
    if changed:
        MERGE.write_text(src)
        print("tool-feed-bridge: wired ToolCallResultMergeRender")


def patch_chat_area() -> None:
    if not CHAT_AREA.is_file():
        print(f"tool-feed-bridge: {CHAT_AREA.name} not found; active-chat hook skipped")
        return
    src = CHAT_AREA.read_text()
    if MARK in src:
        print("tool-feed-bridge: ChatArea already announces active chat")
        return
    changed = False
    if "execution/ToolCallFeedBridge.dart" not in src:
        if CHATAREA_IMPORT_ANCHOR in src:
            src = src.replace(CHATAREA_IMPORT_ANCHOR, CHATAREA_IMPORT_ANCHOR + CHATAREA_IMPORT, 1)
            changed = True
        else:
            print("tool-feed-bridge: ChatArea import anchor absent, skipped")
    if CHATAREA_BUILD_ANCHOR in src:
        src = src.replace(CHATAREA_BUILD_ANCHOR, CHATAREA_BUILD_NEW, 1)
        changed = True
    else:
        print("tool-feed-bridge: ChatArea build anchor absent, skipped")
    if changed:
        CHAT_AREA.write_text(src)
        print("tool-feed-bridge: ChatArea announces active chat")


def main() -> int:
    copy_bridge()
    patch_merge()
    patch_chat_area()
    print("tool-feed-bridge: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
