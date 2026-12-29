#!/usr/bin/env python3
"""Restore the device-measured resident budget for the legacy ARM64 runtime.

The stage2 live governor lived in ish_runtime_shim.mm and is intentionally
removed together with the stage2 engine. The legacy liboperit_arm64 runtime
still consumes Arm64TerminalBridge's `resident_memory_limit`; keep that value
derived from os_proc_available_memory() instead of a hardcoded 512 MiB.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path.cwd()
BRIDGE = ROOT / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"
MARK = "operit_ios_legacy_memory_budget_v1"
OLD = "  config.resident_memory_limit = 512ULL * 1024 * 1024;"
NEW = """  // operit_ios_legacy_memory_budget_v1: measured device budget for the legacy
  // ARM64 runtime; falls back to 512 MiB when the host cannot report memory.
  uint64_t available = static_cast<uint64_t>(os_proc_available_memory());
  config.resident_memory_limit = available >= 256ULL * 1024 * 1024
      ? (available - available / 5)
      : 512ULL * 1024 * 1024;"""


def main() -> int:
    if not BRIDGE.is_file():
        raise SystemExit("legacy memory: Arm64TerminalBridge.mm missing")
    src = BRIDGE.read_text()
    if MARK in src:
        print("legacy memory: budget already patched")
        return 0
    if OLD not in src:
        raise SystemExit("legacy memory: resident_memory_limit anchor not found")
    if "#include <os/proc.h>" not in src:
        anchor = "#include <unistd.h>\n"
        if anchor not in src:
            raise SystemExit("legacy memory: include anchor not found")
        src = src.replace(anchor, anchor + "#include <os/proc.h>\n", 1)
    src = src.replace(OLD, NEW, 1)
    BRIDGE.write_text(src)
    print("legacy memory: device-measured resident budget restored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
