#!/usr/bin/env bash
# Ordered defect-fix pipeline for the iOS 16 build.
set -euo pipefail
trap 'rc=$?; echo "::error::defect-fixes failed (rc=$rc) at line $LINENO: $BASH_COMMAND"' ERR

cd "$(git rev-parse --show-toplevel)"

python3 .buildkit/scripts/fix-operit2-ui-defects.py
python3 .buildkit/scripts/fix-operit2-hook-timeout.py
python3 .buildkit/scripts/fix-operit2-paste-ios.py
python3 .buildkit/scripts/fix-operit2-stale-chat.py
python3 .buildkit/scripts/fix-operit2-pasted-text-send.py
python3 .buildkit/scripts/fix-operit2-device-surface.py
python3 .buildkit/scripts/operit2-ios-paste-any.py
python3 .buildkit/scripts/operit2-ios-presentation.py
python3 .buildkit/scripts/operit2-ios-execution-overlay.py
python3 .buildkit/scripts/operit2-ios-guest-rlimit.py
python3 .buildkit/scripts/operit2-ios-guest-fork.py
python3 .buildkit/scripts/operit2-ios-guest-pump.py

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
if grep -q 'pasteFromClipboard' \
    apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart; then
  echo "::error::legacy menu-time paste overlay still present"; exit 1
fi
grep -q 'operit_ios_stale_chat_fix' \
  plugins/packages/buildin/character_cards/src/ui-sidebar-native.ts
if grep -q 'if (chat === undefined) throw new Error' \
    plugins/packages/buildin/character_cards/src/ui-sidebar-native.ts; then
  echo "::error::stale chat still throws"; exit 1
fi
grep -q 'operit_ios_pasted_text_send_fix' \
  core/crates/runtime/application/src/services/ChatServiceCore.rs
grep -q 'operit_ios_device_surface_fix' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspaceArtifactPicker.dart
grep -q 'watchClipboardImages' apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift
grep -q 'clipboardImagesChanged' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart

# Execution overlay + system terminal profile.
grep -q 'operit_ios_execution_overlay' \
  apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart
test -f apps/flutter/app/lib/ui/features/chat/components/workspace/execution/ExecutionStatusOverlay.dart
grep -q 'operit_ios_system_terminal_fix' \
  hosts/common/operit-host-native-terminal/src/lib.rs
grep -q 'operit_ios_terminal_env_fix' hosts/ios/src/terminal.rs
# Guest file-descriptor limit.
grep -q 'operit_ios_guest_nofile_fix' \
  hosts/ios/linux-runtime/src/linux/process/resource_limits.cpp
grep -q 'operit_ios_guest_nofile_fix' \
  hosts/ios/linux-runtime/src/linux/process/resource_limits.h
# Guest fork/exec (vfork + CLONE_PIDFD).
grep -q 'operit_ios_guest_fork_fix' \
  hosts/ios/linux-runtime/src/linux/syscall_process.cpp
grep -q 'operit_ios_guest_fork_fix' \
  hosts/ios/linux-runtime/src/runtime/process/lifecycle.cpp
grep -q 'case 58:' hosts/ios/linux-runtime/src/linux/syscalls.cpp
# Guest pump budget (UI responsiveness).
grep -q 'operit_ios_guest_pump_fix' apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm
# Paste-any + presentation envelope.
grep -q 'operit_ios_paste_any_fix' \
  apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart
grep -q 'operit_ios_presentation_fix' \
  apps/flutter/app/lib/ui/features/packages/screens/ToolPkgUiLauncherScreen.dart

echo "All defect fixes applied and verified"
