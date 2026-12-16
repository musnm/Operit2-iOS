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

IMPORT_FEED_OLD = "import 'package:flutter/foundation.dart';"
IMPORT_FEED_NEW = ("import 'package:flutter/foundation.dart';\n\n"
                   "import 'ToolFeedPersistence.dart';  // operit_ios_tool_feed_disk")

UPSERT_OLD = """    notifyListeners();
  }

  void setRunDetail(ToolRunDetail detail) {"""
UPSERT_NEW = """    notifyListeners();
    ToolFeedPersistence.schedule(chatId, _items);  // operit_ios_tool_feed_disk
  }

  void setRunDetail(ToolRunDetail detail) {"""

ENDRUN_OLD = """    notifyListeners();
  }

  void upsert(ToolCallItem item) {"""
ENDRUN_NEW = """    notifyListeners();
    ToolFeedPersistence.schedule(chatId, _items);  // operit_ios_tool_feed_disk
  }

  void upsert(ToolCallItem item) {"""

BRIDGE_IMPORT_OLD = "import 'ToolCallFeed.dart';"
BRIDGE_IMPORT_NEW = ("import 'ToolCallFeed.dart';\n"
                     "import 'ToolFeedPersistence.dart';  // operit_ios_tool_feed_disk")

BRIDGE_FOR_OLD = """  static ToolCallFeed feedFor(String chatId) {
    return _feeds.putIfAbsent(chatId, () => ToolCallFeed(chatId));
  }"""
BRIDGE_FOR_NEW = """  static ToolCallFeed feedFor(String chatId) {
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
  }"""

DRAWER_IMPORT_OLD = "import '../../../core/bridge/OperitRuntimeBridge.dart';"
DRAWER_IMPORT_NEW = ("import '../../../core/bridge/OperitRuntimeBridge.dart';\n"
                     "import '../../features/chat/components/workspace/execution/ToolFeedPersistence.dart';"
                     "  // operit_ios_tool_feed_disk")

DRAWER_DELETE_OLD = """      final deleted = await _chatCoreProxy.deleteChatHistory(
        chatId: history.id,
      );"""
DRAWER_DELETE_NEW = """      final deleted = await _chatCoreProxy.deleteChatHistory(
        chatId: history.id,
      );
      // operit_ios_tool_feed_disk: deleting a chat also drops its cached feed.
      if (deleted) {
        await ToolFeedPersistence.remove(history.id);
      }"""


def patch(path: Path, old: str, new: str, label: str) -> bool:
    if not path.is_file():
        print(f"tool-feed-disk: {label} target missing, skipped")
        return False
    src = path.read_text()
    if MARK in src:
        print(f"tool-feed-disk: {label} already patched")
        return False
    if old not in src:
        print(f"tool-feed-disk: {label} anchor not found, skipped")
        return False
    path.write_text(src.replace(old, new, 1))
    print(f"tool-feed-disk: {label} patched")
    return True


def main() -> int:
    src = SRC_DIR / "ToolFeedPersistence.dart"
    if not src.is_file():
        print("tool-feed-disk: source missing, skipped")
        return 0
    if not EXEC_DIR.is_dir():
        print("tool-feed-disk: execution dir missing; run tool-feed install first")
        return 0
    shutil.copyfile(src, EXEC_DIR / "ToolFeedPersistence.dart")
    patch(FEED, IMPORT_FEED_OLD, IMPORT_FEED_NEW, "feed import")
    patch(FEED, UPSERT_OLD, UPSERT_NEW, "feed upsert")
    patch(FEED, ENDRUN_OLD, ENDRUN_NEW, "feed endRun")
    patch(BRIDGE, BRIDGE_IMPORT_OLD, BRIDGE_IMPORT_NEW, "bridge import")
    patch(BRIDGE, BRIDGE_FOR_OLD, BRIDGE_FOR_NEW, "bridge feedFor")
    patch(DRAWER, DRAWER_IMPORT_OLD, DRAWER_IMPORT_NEW, "drawer import")
    patch(DRAWER, DRAWER_DELETE_OLD, DRAWER_DELETE_NEW, "drawer delete")
    print("tool-feed-disk: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
