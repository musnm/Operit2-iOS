#!/usr/bin/env python3
"""Device-sized guest memory cap (compile-safe replacement for the C++ patch).

The old patch added atomics/governor inside the runtime and broke the build.
This one only changes the value passed into the VM at creation: 80% of
os_proc_available_memory(), with a 512 MiB floor for small/low-memory devices.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
BRIDGE = ROOT / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"
MARK = "operit_ios_guest_memory_lite"

OLD = "  config.resident_memory_limit = 512ULL * 1024 * 1024;"
NEW = """  // operit_ios_guest_memory_lite: follow the device instead of a fixed 512 MiB cap.
  const uint64_t ort_available = (uint64_t)os_proc_available_memory();
  config.resident_memory_limit = ort_available > (256ULL << 20)
      ? (uint64_t)((double)ort_available * 0.8)
      : (512ULL << 20);"""

IMPORT_ANCHOR = "#import <sys/sysctl.h>"
IMPORT_LINE = "#import <sys/sysctl.h>\n#import <os/proc.h>  // operit_ios_guest_memory_lite"


def main() -> int:
    if not BRIDGE.is_file():
        raise SystemExit(f"missing {BRIDGE}")
    src = BRIDGE.read_text()
    if MARK in src:
        print("guest memory lite: already patched")
        return 0
    if OLD not in src:
        raise SystemExit("Arm64TerminalBridge: resident_memory_limit line not found")
    if "os_proc_available_memory" not in src and IMPORT_ANCHOR in src:
        src = src.replace(IMPORT_ANCHOR, IMPORT_LINE, 1)
    src = src.replace(OLD, NEW, 1)
    BRIDGE.write_text(src)
    print("guest memory lite: cap = 80% of available (floor 512 MiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
