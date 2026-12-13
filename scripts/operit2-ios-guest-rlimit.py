#!/usr/bin/env python3
"""Raise the guest file-descriptor limit (RLIMIT_NOFILE) to 8192.

Operit's built-in Linux runtime keeps the guest NOFILE cap inside
src/linux/process/resource_limits.{h,cpp}; DescriptorTable enforces the soft value
and returns EMFILE past it, which breaks ld64.lld / multi-file compiles
("No file descriptors available"). Raise soft+hard to 8192. Host-side rlimit is
intentionally decoupled (see tests/descriptor_budget.cpp) and is not touched.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
CPP = ROOT / "hosts/ios/linux-runtime/src/linux/process/resource_limits.cpp"
HDR = ROOT / "hosts/ios/linux-runtime/src/linux/process/resource_limits.h"
MARK = "operit_ios_guest_nofile_fix"

OLD_CPP = "    limits_[static_cast<uint32_t>(Resource::OpenFiles)] = {1024, maximum_open_files};"
NEW_CPP = ("    // operit_ios_guest_nofile_fix: 8192 fds for ld64.lld / multi-file compiles.\n"
           "    limits_[static_cast<uint32_t>(Resource::OpenFiles)] = {8192, 8192};")

OLD_HDR = "constexpr uint64_t maximum_open_files = 1024 * 1024;"
NEW_HDR = "constexpr uint64_t maximum_open_files = 8192;  // operit_ios_guest_nofile_fix"


def main() -> int:
    for path in (CPP, HDR):
        if not path.is_file():
            raise SystemExit(f"missing {path}")
    cpp = CPP.read_text()
    hdr = HDR.read_text()
    if MARK in cpp and MARK in hdr:
        print("guest nofile: already patched")
        return 0
    if OLD_CPP not in cpp:
        raise SystemExit("resource_limits.cpp: OpenFiles default not found")
    if OLD_HDR not in hdr:
        raise SystemExit("resource_limits.h: maximum_open_files not found")
    CPP.write_text(cpp.replace(OLD_CPP, NEW_CPP, 1))
    HDR.write_text(hdr.replace(OLD_HDR, NEW_HDR, 1))
    print("guest nofile: soft+hard raised to 8192")
    return 0


if __name__ == "__main__":
    sys.exit(main())
