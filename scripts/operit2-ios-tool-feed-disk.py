#!/usr/bin/env python3
"""Persist the per-conversation tool feed on disk.

Lets the composer capsule + history sheet survive killing the app: each chat's
tool calls are cached in <appSupport>/tool_feed/<chatId>.json, loaded when the
chat's feed is first requested, and removed when the conversation is deleted.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
SRC_DIR = Path(__file__).resolve().parent
EXEC_DIR = ROOT / "apps/flutter/app/lib/ui/features/chat/components/workspace/execution"
FEED = EXEC_DIR / "ToolCallFeed.dart"
BRIDGE = EXEC_DIR / "ToolCallFeedBridge.dart"
DRAWER = ROOT / "apps/flutter/app/lib/ui/main/components/DrawerContent.dart"
MARK = "operit_ios_tool_feed_disk"

PATCHES = [
    ("feed import", FEED,
     "import 'package:flutter/foundation.dart';",
     "import 'package:flutter/foundation.dart';\n\nimport 'ToolFeedPersistence.dart';  // operit_ios_tool_feed_disk"),
    ("feed upsert", FEED,
     """    notifyListeners();
  }

  void setRunDetail(ToolRunDetail detail) {""",
     """    notifyListeners();
    ToolFeedPersistence.schedule(chatId, _items);  // operit_ios_tool_feed_disk
  }

  void setRunDetail(ToolRunDetail detail) {"""),
    ("feed endRun", FEED,
     """    notifyListeners();
  }

  void upsert(ToolCallItem item) {""",
     """    notifyListeners();
    ToolFeedPersistence.schedule(chatId, _items);  // operit_ios_tool_feed_disk
  }

  void upsert(ToolCallItem item) {"""),
    ("bridge import", BRIDGE,
     "import 'ToolCallFeed.dart';",
     "import 'ToolCallFeed.dart';\nimport 'ToolFeedPersistence.dart';  // operit_ios_tool_feed_disk"),
    ("bridge feedFor", BRIDGE,
     """  static ToolCallFeed feedFor(String chatId) {
    return _feeds.putIfAbsent(chatId, () => ToolCallFeed(chatId));
  }""",
     """  static ToolCallFeed feedFor(String chatId) {
    return _feeds.putIfAbsent(chatId, () {
      final feed = ToolCallFeed(chatId);
      // operit_ios_tool_feed_disk: rehydrate from disk after an app restart.
      ToolFeedPersistence.load(chatId).then((items) {
        if (items.isEmpty || feed.items.isNotEmpty) return;
        for (final item in items) {
          feed.upsert(item);
        }
      });
      ToolFeedPersistence.prune();
      return feed;
    });
  }"""),
    ("drawer import", DRAWER,
     "import '../../../core/bridge/OperitRuntimeBridge.dart';",
     "import '../../../core/bridge/OperitRuntimeBridge.dart';\nimport '../../features/chat/components/workspace/execution/ToolFeedPersistence.dart';  // operit_ios_tool_feed_disk"),
    ("drawer delete", DRAWER,
     """      final deleted = await _chatCoreProxy.deleteChatHistory(
        chatId: history.id,
      );""",
     """      final deleted = await _chatCoreProxy.deleteChatHistory(
        chatId: history.id,
      );
      // operit_ios_tool_feed_disk: deleting a chat also drops its cached feed.
      if (deleted) {
        await ToolFeedPersistence.remove(history.id);
      }"""),
]


def apply(label: str, path: Path, old: str, new: str) -> None:
    if not path.is_file():
        print(f"tool-feed-disk: {label} target missing, skipped")
        return
    src = path.read_text()
    if old not in src:
        # anchor gone or already replaced (compare by the marker line in new)
        if "operit_ios_tool_feed_disk" in new and new in src:
            print(f"tool-feed-disk: {label} already patched")
        else:
            print(f"tool-feed-disk: {label} anchor not found, skipped")
        return
    path.write_text(src.replace(old, new, 1))
    print(f"tool-feed-disk: {label} patched")


def main() -> int:
    src = SRC_DIR / "ToolFeedPersistence.dart"
    if not src.is_file():
        print("tool-feed-disk: source missing, skipped")
        return 0
    if not EXEC_DIR.is_dir():
        print("tool-feed-disk: execution dir missing; run tool-feed install first")
        return 0
    shutil.copyfile(src, EXEC_DIR / "ToolFeedPersistence.dart")
    for label, path, old, new in PATCHES:
        apply(label, path, old, new)
    print("tool-feed-disk: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
