#!/usr/bin/env bash
# Ordered defect-fix pipeline; each script's failure is annotated. clipboard-button is optional.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
mkdir -p diagnostics

SCRIPTS="
fix-operit2-ui-defects.py
fix-operit2-hook-timeout.py
fix-operit2-paste-ios.py
fix-operit2-stale-chat.py
fix-operit2-pasted-text-send.py
operit2-ios-globguard.py
fix-operit2-clipboard-button.py
fix-operit2-terminal-env.py
fix-operit2-device-surface.py
operit2-ios-paste-any.py
operit2-ios-presentation.py
operit2-ios-execution-overlay.py
operit2-ios-tool-feed.py
operit2-ios-tool-sheet.py
operit2-ios-guest-rlimit.py
operit2-ios-guest-fork.py
operit2-ios-guest-pump.py
operit2-ios-tool-feed-bridge.py
operit2-ios-tool-live-wire.py
operit2-ios-paste-native.py
"

for s in $SCRIPTS; do
  log="diagnostics/patch-$s.log"
  echo "::group::patch $s"
  if [ "$s" = "fix-operit2-clipboard-button.py" ]; then
    if ! python3 ".buildkit/scripts/$s" >"$log" 2>&1; then
      echo "::warning::clipboard-button patch skipped (non-fatal)"
      tail -20 "$log" || true
      echo "::endgroup::"
      continue
    fi
  elif ! python3 ".buildkit/scripts/$s" >"$log" 2>&1; then
    tail -80 "$log" || true
    last=$(grep -E 'SystemExit|Error|error|not found|recognised|Traceback|missing' "$log" | tail -3 | tr '\n' ' ' || true)
    echo "::error::patch script failed: $s :: ${last}"
    echo "::endgroup::"
    exit 1
  fi
  cat "$log"
  echo "::endgroup::"
done

git diff --stat | tee diagnostics/fix-stat.txt
git diff -- core apps/flutter/app/lib apps/flutter/app/ios plugins/packages/buildin hosts > diagnostics/fixes.patch
test -s diagnostics/fixes.patch

grep -q 'operit_ios_hook_timeout_fix' \
  core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs
if grep -q 'return Err(manager.reportToolPkgHookTimeout' \
    core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs; then
  echo "::error::pre-hook timeout still aborts the turn"; exit 1
fi
grep -q 'operit_ios_terminal_state_fix' \
  core/crates/runtime/application/src/services/core/MessageProcessingDelegate.rs
grep -q 'operit_ios_default_terminal_fix' \
  apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart
grep -q 'operit_ios_clipboard_image_fix' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart
grep -q 'operit_ios_stale_chat_fix' \
  plugins/packages/buildin/character_cards/src/ui-sidebar-native.ts
grep -q 'operit_ios_pasted_text_send_fix' \
  core/crates/runtime/application/src/services/ChatServiceCore.rs
grep -q 'operit_ios_device_surface_fix' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspaceArtifactPicker.dart
grep -q 'watchClipboardImages' apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift
grep -q 'operit_ios_execution_overlay' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ExecutionStatusOverlay.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveBar.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart
# ToolLiveSheet: single-call detail (+ pager), Agent task-detail header, per-kind
# output blocks, and the stop / sub-agent controls.
grep -q 'buildOutputBlocks' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart
grep -q 'Agent 任务详情' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart
grep -q 'ToolKindCatalog' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
grep -q 'operit_ios_tool_feed_bridge' \
  apps/flutter/app/lib/ui/features/chat/components/part/ToolCallResultMergeRender.dart
grep -q 'operit_ios_tool_feed_bridge' \
  apps/flutter/app/lib/ui/features/chat/components/ChatArea.dart
grep -q 'operit_ios_tool_live_wire' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/classic/ClassicChatInputSection.dart
grep -q 'operit_ios_tool_live_wire' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/agent/AgentChatInputSection.dart
# Bar visible for the whole run (driven by `processing`) + stop wired to cancel.
grep -q 'active: processing' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/classic/ClassicChatInputSection.dart
grep -q 'onStop: widget.onCancelMessage' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/classic/ClassicChatInputSection.dart
grep -q 'onStop: widget.onCancelMessage' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/agent/AgentChatInputSection.dart
grep -q 'pasteboardImagesPasted' apps/flutter/app/ios/Runner/AppDelegate.swift
# [req-I] image-only clipboard offers a tappable Paste via canPerformAction swizzle.
grep -q 'canPerformAction:withSender:' apps/flutter/app/ios/Runner/AppDelegate.swift
grep -q '_operit_canPerformAction' apps/flutter/app/ios/Runner/AppDelegate.swift
grep -q 'operit_ios_paste_native' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart
grep -q 'operit_ios_paste_native' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatAttachmentMenuPopup.dart
grep -q 'operit_ios_system_terminal_fix' \
  hosts/common/operit-host-native-terminal/src/lib.rs
grep -q 'operit_ios_terminal_env_fix' hosts/ios/src/terminal.rs
grep -q 'operit_ios_guest_nofile_fix' \
  hosts/ios/linux-runtime/src/linux/process/resource_limits.cpp
grep -q 'operit_ios_guest_nofile_fix' \
  hosts/ios/linux-runtime/src/linux/process/resource_limits.h
grep -q 'operit_ios_guest_fork_fix' \
  hosts/ios/linux-runtime/src/linux/syscall_process.cpp
grep -q 'operit_ios_guest_fork_fix' \
  hosts/ios/linux-runtime/src/runtime/process/lifecycle.cpp
grep -q 'case 58:' hosts/ios/linux-runtime/src/linux/syscalls.cpp
grep -q 'operit_ios_guest_pump_fix' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
grep -q 'operit_ios_paste_any_fix' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart
grep -q 'operit_ios_presentation_fix' \
  apps/flutter/app/lib/ui/features/packages/screens/ToolPkgUiLauncherScreen.dart

echo "All defect fixes applied and verified"
