#!/usr/bin/env python3
"""Keep the UI responsive while the guest is busy.

The arm64 terminal pump runs on a serial session queue. Each pump calls
ort_arm64_run with a 256M-instruction budget, and readOutput drains up to 64 KB in
one uninterruptible loop. While that runs, dispatch_sync control commands
(terminalWrite/Screen/Execute) from Rust block, so the whole app appears frozen.

Lower the per-pump guest budget and the per-read chunk so a pump returns to the
queue quickly. Both are plain constants; the pump already handles
ORT_ARM64_BUDGET by re-scheduling, so behaviour is unchanged apart from latency.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
BRIDGE = ROOT / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"
MARK = "operit_ios_guest_pump_fix"

OLD_RUN = "static const uint64_t ORTRunBudget = 268435456;"
NEW_RUN = "static const uint64_t ORTRunBudget = 8388608;  // operit_ios_guest_pump_fix: 8M"

OLD_BUDGET = """  uint8_t bytes[8192];
  NSUInteger budget = 64 * 1024;"""
NEW_BUDGET = """  uint8_t bytes[8192];
  // operit_ios_guest_pump_fix: drain in smaller slices so the queue is never held long.
  NSUInteger budget = 16 * 1024;"""


def main() -> int:
    if not BRIDGE.is_file():
        raise SystemExit(f"missing {BRIDGE}")
    src = BRIDGE.read_text()
    if MARK in src:
        print("guest pump: already patched")
        return 0
    if OLD_RUN not in src:
        raise SystemExit("Arm64TerminalBridge: ORTRunBudget not found")
    if OLD_BUDGET not in src:
        raise SystemExit("Arm64TerminalBridge: read budget block not found")
    src = src.replace(OLD_RUN, NEW_RUN, 1).replace(OLD_BUDGET, NEW_BUDGET, 1)
    BRIDGE.write_text(src)
    print("guest pump: run budget 8M, read slice 16KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
