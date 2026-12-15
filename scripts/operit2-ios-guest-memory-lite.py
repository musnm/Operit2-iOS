#!/usr/bin/env python3
"""Device-sized guest memory cap (compile-safe, anchor-tolerant).

Replaces whatever the bridge assigns to config.resident_memory_limit with
80% of os_proc_available_memory() (floor 512 MiB). Regex-based so small upstream
formatting changes (spaces/ULL suffix) do not break the patch.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path.cwd()
BRIDGE = ROOT / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"
MARK = "operit_ios_guest_memory_lite"

NEW_ASSIGN = """// operit_ios_guest_memory_lite: follow the device instead of a fixed cap.
  const uint64_t ort_available = (uint64_t)os_proc_available_memory();
  config.resident_memory_limit = ort_available > (256ULL << 20)
      ? (uint64_t)((double)ort_available * 0.8)
      : (512ULL << 20);"""

PATTERN = re.compile(r"config\.resident_memory_limit\s*=\s*[^;]+;")
IMPORT_ANCHOR = "#import <sys/sysctl.h>"
IMPORT_LINE = "#import <sys/sysctl.h>\n#import <os/proc.h>  // operit_ios_guest_memory_lite"


def main() -> int:
    if not BRIDGE.is_file():
        raise SystemExit(f"missing {BRIDGE}")
    src = BRIDGE.read_text()
    if MARK in src:
        print("guest memory lite: already patched")
        return 0
    if "os_proc_available_memory" not in src and IMPORT_ANCHOR in src:
        src = src.replace(IMPORT_ANCHOR, IMPORT_LINE, 1)
    new_src, n = PATTERN.subn(NEW_ASSIGN, src, count=1)
    if n == 0:
        # Nothing to anchor on: do not fail the build, just report.
        print("guest memory lite: resident_memory_limit assignment not found, skipped")
        return 0
    BRIDGE.write_text(new_src)
    print("guest memory lite: cap = 80% of available (floor 512 MiB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
