#!/usr/bin/env bash
# Ordered defect-fix pipeline; per-script failure annotated. OPTIONAL scripts warn+continue.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
mkdir -p diagnostics
python3 .buildkit/scripts/audit-pipeline.py

OPTIONAL="operit2-ios-roothide-jbroot-env.py operit2-ios-terminal-close-idempotent.py operit2-ios-terminal-env-ui.py operit2-ios-browser-safe-js.py fix-operit2-clipboard-button.py"

# Order matters: installers first, then patches that edit the installed files.
SCRIPTS="
fix-operit2-ui-defects.py
fix-operit2-hook-timeout.py
fix-operit2-paste-ios.py
fix-operit2-stale-chat.py
fix-operit2-pasted-text-send.py
operit2-ios-globguard.py
operit2-ios-roothide-jbroot-env.py
fix-operit2-clipboard-button.py
fix-operit2-terminal-env.py
operit2-ios-native-shell-probe.py
fix-operit2-device-surface.py
operit2-ios-device-surface-hint-fix.py
operit2-ios-terminal-close-idempotent.py
operit2-ios-terminal-env-ui.py
operit2-ios-browser-safe-js.py
operit2-ios-paste-any.py
operit2-ios-presentation.py
operit2-ios-execution-overlay.py
operit2-ios-sandbox-stage1.py
operit2-ios-sandbox-stage1-fix.py
operit2-ios-legacy-memory-budget.py
operit2-ios-paste-native.py
operit2-ios-tool-feed.py
operit2-ios-tool-sheet.py
operit2-ios-tool-feed-bridge.py
operit2-ios-tool-feed-structured.py
operit2-ios-tool-feed-persist.py
operit2-ios-tool-feed-history.py
operit2-ios-tool-feed-disk.py
operit2-ios-tool-live-wire.py
operit2-ios-tool-feed-stale-running.py
operit2-ios-tool-param-tolerant.py
operit2-ios-selective-minis.py
"

for s in $SCRIPTS; do
  log="diagnostics/patch-$s.log"
  echo "::group::patch $s"
  if python3 ".buildkit/scripts/$s" >"$log" 2>&1; then
    cat "$log"
    echo "::endgroup::"
    continue
  fi
  tail -40 "$log" || true
  if echo " $OPTIONAL " | grep -q " $s "; then
    echo "::warning::optional patch skipped: $s"
    echo "::endgroup::"
    continue
  fi
  last=$(grep -E 'SystemExit|Error|error|not found|recognised|Traceback|missing' "$log" | tail -3 | tr '\n' ' ' || true)
  echo "::error::patch script failed: $s :: ${last}"
  echo "::endgroup::"
  exit 1
done

git diff --stat | tee diagnostics/fix-stat.txt
git diff -- core apps/flutter/app/lib apps/flutter/app/ios plugins/packages/buildin hosts > diagnostics/fixes.patch
test -s diagnostics/fixes.patch

fail() { echo "::error::$1"; exit 1; }

check_marker() {
  local marker="$1" file="$2"
  grep -qF -- "$marker" "$file" || fail "assertion failed: '$marker' not found in $file"
}

for f in \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveBar.dart \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolFeedPersistence.dart ; do
  test -f "$f" || fail "assertion failed: missing file $f"
done

check_marker 'operit_ios_hook_timeout_fix' core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs
check_marker 'operit_ios_terminal_state_fix' core/crates/runtime/application/src/services/core/MessageProcessingDelegate.rs
check_marker 'operit_ios_default_terminal_fix' apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart
check_marker 'operit_ios_clipboard_image_fix' apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart
check_marker 'operit_ios_stale_chat_fix' plugins/packages/buildin/character_cards/src/ui-sidebar-native.ts
check_marker 'operit_ios_pasted_text_send_fix' core/crates/runtime/application/src/services/ChatServiceCore.rs
check_marker 'operit_ios_device_surface_fix' apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspaceArtifactPicker.dart
check_marker 'operit_ios_device_surface_hint_fix' apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfacePicker.dart
check_marker 'operit_ios_execution_overlay' apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart
check_marker 'operit_ios_tool_feed_structured' apps/flutter/app/lib/ui/features/chat/components/part/StructuredMessagePartRenderer.dart
check_marker 'operit_ios_tool_feed_persist' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
check_marker 'operit_ios_tool_feed_history' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
check_marker 'operit_ios_tool_feed_disk' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
check_marker 'operit_ios_tool_feed_disk' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
check_marker 'operit_ios_tool_feed_disk' apps/flutter/app/lib/ui/main/components/DrawerContent.dart
check_marker 'operit_ios_tool_feed_stale_running' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
check_marker 'operit_ios_tool_feed_stale_running' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolFeedPersistence.dart
check_marker 'operit_ios_tool_feed_stale_running' apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart
check_marker 'operit_ios_system_terminal_fix' hosts/common/operit-host-native-terminal/src/lib.rs
check_marker 'operit_ios_sandbox_stage1' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
check_marker 'execution_threads = 1' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
check_marker 'ORTRunBudget = 250000' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
check_marker 'std::min<uint64_t>(4096' hosts/common/operit-linux-runtime/backends/arm64/src/runtime/parallel.cpp
check_marker 'platform-application' apps/flutter/app/ios/Runner/Runner.entitlements
check_marker 'CFFIXED_USER_HOME' hosts/ios/src/terminal.rs
check_marker 'operit_ios_native_shell_probe_v2' hosts/ios/src/terminal.rs
check_marker 'operit_ios_sandbox_stage1_profiles' core/crates/foundation/host-api/src/ProfileTerminalHost.rs
check_marker 'operit_ios_legacy_memory_budget_v1' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
check_marker 'operit_ios_tool_param_tolerant' core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js
check_marker 'operit_ios_tool_param_tolerant' core/crates/plugin/javascript-bridge/src/javascript/JsToolManager.rs

check_marker 'operit_ios_selective_cache_budget' core/crates/provider/services/src/chat/llmprovider/ClaudeProvider.rs
check_marker 'operit_ios_selective_inbox_fallback' apps/flutter/app/ios/Shared/IncomingFileStore.swift

echo "All defect fixes applied and verified"
