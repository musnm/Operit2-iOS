#!/usr/bin/env bash
# Ordered defect-fix pipeline; per-script failure annotated. OPTIONAL scripts warn+continue.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
mkdir -p diagnostics
python3 .buildkit/scripts/audit-pipeline.py

OPTIONAL="operit2-ios-roothide-jbroot-env.py operit2-ios-terminal-close-idempotent.py operit2-ios-terminal-env-ui.py operit2-ios-browser-safe-js.py fix-operit2-clipboard-button.py"

# spec 2.4 (stage2-ish): the four guest-* patches below patched the self-written
# ARM64 interpreter (hosts/common/operit-linux-runtime/backends/arm64), which the
# stage2 engine swap (OpenMinis/ish-arm64) replaces. They are RETIRED on this
# branch — the script files stay in the repo (listed in audit-pipeline.py SKIP)
# and can be restored by reverting this hunk:
#   operit2-ios-guest-memory-lite.py  guest 512MB cap    -> ish-arm64 anon page limit
#   operit2-ios-guest-rlimit.py       guest NOFILE 8192  -> ish-arm64 kernel rlimit
#   operit2-ios-guest-fork.py         vfork/CLONE_PIDFD  -> ish-arm64 kernel fork
#   operit2-ios-guest-pump.py         ORTRunBudget 8M    -> no ort_arm64_run pump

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
operit2-ios-paste-native.py
operit2-ios-tool-feed.py
operit2-ios-tool-sheet.py
operit2-ios-tool-feed-bridge.py
operit2-ios-tool-feed-structured.py
operit2-ios-tool-feed-persist.py
operit2-ios-tool-feed-history.py
operit2-ios-tool-feed-disk.py
operit2-ios-tool-live-wire.py
operit2-ios-tool-param-tolerant.py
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

grep -q 'operit_ios_hook_timeout_fix' \
  core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs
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
grep -q 'operit_ios_device_surface_hint_fix' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/device/WorkspaceDeviceSurfacePicker.dart
grep -q 'operit_ios_execution_overlay' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveBar.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolLiveSheet.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
grep -q 'operit_ios_tool_feed_structured' \
  apps/flutter/app/lib/ui/features/chat/components/part/StructuredMessagePartRenderer.dart
grep -q 'operit_ios_tool_feed_persist' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
grep -q 'operit_ios_tool_feed_history' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolFeedPersistence.dart
grep -q 'operit_ios_tool_feed_disk' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeed.dart
grep -q 'operit_ios_tool_feed_disk' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ToolCallFeedBridge.dart
grep -q 'operit_ios_tool_feed_disk' \
  apps/flutter/app/lib/ui/main/components/DrawerContent.dart
# spec 2.4 (stage2-ish): the guest-memory-lite / guest-rlimit / guest-fork
# assertions are retired together with their patches (old interpreter only).
grep -q 'operit_ios_system_terminal_fix' \
  hosts/common/operit-host-native-terminal/src/lib.rs
# Sandbox stage 1 assertions.
grep -q 'operit_ios_sandbox_stage1' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
grep -q 'execution_threads = 1' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
grep -q 'ORTRunBudget = 250000' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
grep -q 'std::min<uint64_t>(4096' hosts/common/operit-linux-runtime/backends/arm64/src/runtime/parallel.cpp
grep -q 'platform-application' apps/flutter/app/ios/Runner/Runner.entitlements
grep -q 'CFFIXED_USER_HOME' hosts/ios/src/terminal.rs
grep -q 'operit_ios_sandbox_stage1_profiles' \
  core/crates/foundation/host-api/src/ProfileTerminalHost.rs
# Tool parameter tolerance (unknown / undefined params no longer kill a call).
grep -q 'operit_ios_tool_param_tolerant' \
  core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js
grep -q 'operit_ios_tool_param_tolerant' \
  core/crates/plugin/javascript-bridge/src/javascript/JsToolManager.rs

echo "All defect fixes applied and verified"
