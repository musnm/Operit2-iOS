#!/usr/bin/env python3
"""Feed the live tool capsule from the structured message renderer.

v2.0.0-preview.53 renders tool calls through StructuredMessagePartRenderer
(MessagePartKind.toolCall -> ToolCallRow) instead of the legacy
ToolCallResultMergeRender path, so ToolCallFeedBridge never received items and
the composer capsule disappeared. Mirror structured tool calls into the same
per-chat feed here too.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
TARGET = ROOT / "apps/flutter/app/lib/ui/features/chat/components/part/StructuredMessagePartRenderer.dart"
MARK = "operit_ios_tool_feed_structured"

IMPORT_ANCHOR = "import 'ToolDisplayComponents.dart';"
IMPORT_NEW = (
    "import 'ToolDisplayComponents.dart';\n"
    "import 'package:operit2/core/proxy/ToolArguments.dart';  // operit_ios_tool_feed_structured\n"
    "import '../workspace/execution/ToolCallFeedBridge.dart';  // operit_ios_tool_feed_structured"
)

ANCHOR = """        return ToolCallRow(
          key: key,
          presentation: presentation,
          isStreaming: view.streaming,
        );
      case core_proxy.MessagePartKind.toolResult:"""

HOOK = """        // operit_ios_tool_feed_structured: mirror structured tool calls into the live feed.
        {
          final bridgeId = (part.toolCallId?.isNotEmpty ?? false)
              ? part.toolCallId!
              : part.partId;
          final bridgeArgs = part.arguments == null
              ? ''
              : part.arguments!.values.entries
                    .map(
                      (e) =>
                          '<param name="${e.key}">${e.value.toDisplayText()}</param>',
                    )
                    .join();
          final bridgeLabel = display?.labelFor(
            Localizations.localeOf(context),
            part.toolName ?? '',
          );
          if (view.streaming || result == null) {
            ToolCallFeedBridge.register(
              id: bridgeId,
              rawName: part.toolName ?? '',
              argsSummary: bridgeArgs,
              displayLabel: bridgeLabel,
              displayIcon: display?.icon,
              targetParameter: display?.targetParameter,
            );
          } else {
            ToolCallFeedBridge.complete(
              id: bridgeId,
              rawName: part.toolName ?? '',
              displayLabel: bridgeLabel,
              displayIcon: display?.icon,
              targetParameter: display?.targetParameter,
              success: _toolResultSuccess(result),
              output: result.content ?? '',
            );
          }
        }
        return ToolCallRow(
          key: key,
          presentation: presentation,
          isStreaming: view.streaming,
        );
      case core_proxy.MessagePartKind.toolResult:"""


def main() -> int:
    if not TARGET.is_file():
        print("tool-feed-structured: renderer missing, skipped")
        return 0
    src = TARGET.read_text()
    if MARK in src:
        print("tool-feed-structured: already patched")
        return 0
    if IMPORT_ANCHOR not in src or ANCHOR not in src:
        print("tool-feed-structured: anchors not found, skipped")
        return 0
    src = src.replace(IMPORT_ANCHOR, IMPORT_NEW, 1)
    src = src.replace(ANCHOR, HOOK, 1)
    TARGET.write_text(src)
    print("tool-feed-structured: structured tool calls now feed the capsule")
    return 0


if __name__ == "__main__":
    sys.exit(main())
