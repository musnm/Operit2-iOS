#!/usr/bin/env python3
"""Make guest fork/exec work for make and clang (posix_spawn).

Root causes (verified on f350c231):
- vfork(58) has no dispatch route -> ENOSYS, so GNU make's per-recipe vfork fails.
- clone/clone3 reject CLONE_PIDFD (0x1000) via the allowed mask -> EINVAL, which
  is what glibc >= 2.34 posix_spawn passes (clang driver).

Fixes:
1. Route syscall 58 to dispatch_process and implement it as CLONE_VM|CLONE_VFORK|SIGCHLD.
2. Strip CLONE_PIDFD before cloning and write -1 to parent_tid so glibc treats
   the pidfd as absent instead of getting EINVAL / a garbage descriptor.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
SYSCALLS = ROOT / "hosts/ios/linux-runtime/src/linux/syscalls.cpp"
PROC = ROOT / "hosts/ios/linux-runtime/src/linux/syscall_process.cpp"
LIFE = ROOT / "hosts/ios/linux-runtime/src/runtime/process/lifecycle.cpp"
MARK = "operit_ios_guest_fork_fix"

OLD_ROUTE = """    case 220:
    case 221:"""
NEW_ROUTE = """    case 58: // vfork (make recipes -> CLONE_VM|CLONE_VFORK)
    case 220:
    case 221:"""

OLD_CLONE = """    case 220: { // AArch64 clone(flags, child_stack, parent_tid, tls, child_tid)
        ProcessClone request;
        request.flags = a[0] & ~uint64_t{255};
        request.exit_signal = a[0] & 255;
        request.stack = a[1];
        request.parent_tid = a[2];
        request.tls = a[3];
        request.child_tid = a[4];
        return processes->clone(cpu, request);
    }"""

NEW_CLONE = """    case 58: { // operit_ios_guest_fork_fix: vfork as CLONE_VM|CLONE_VFORK|SIGCHLD.
        ProcessClone request;
        request.flags = 0x100 | 0x4000; // CLONE_VM | CLONE_VFORK
        request.exit_signal = 17;       // SIGCHLD
        return processes->clone(cpu, request);
    }
    case 220: { // AArch64 clone(flags, child_stack, parent_tid, tls, child_tid)
        ProcessClone request;
        request.flags = a[0] & ~uint64_t{255};
        request.exit_signal = a[0] & 255;
        request.stack = a[1];
        request.parent_tid = a[2];
        request.tls = a[3];
        request.child_tid = a[4];
        // operit_ios_guest_fork_fix: posix_spawn passes CLONE_PIDFD. Strip it and
        // report -1 so glibc skips the pidfd instead of hitting EINVAL.
        const bool wants_pidfd = (request.flags & 0x1000) != 0;
        request.flags &= ~uint64_t{0x1000};
        const uint32_t pid = processes->clone(cpu, request);
        if (wants_pidfd && request.parent_tid) {
            const int32_t none = -1;
            memory_.copy_in(request.parent_tid, &none, sizeof(none));
        }
        return pid;
    }"""

OLD_CLONE3 = """        ProcessClone request;
        request.flags = fields[0];
        request.parent_tid = fields[3];
        request.child_tid = fields[2];
        request.exit_signal = uint32_t(fields[4]);
        request.stack = fields[5] + fields[6];
        request.tls = fields[7];
        return processes->clone(cpu, request);"""

NEW_CLONE3 = """        ProcessClone request;
        request.flags = fields[0];
        request.parent_tid = fields[3];
        request.child_tid = fields[2];
        request.exit_signal = uint32_t(fields[4]);
        request.stack = fields[5] + fields[6];
        request.tls = fields[7];
        // operit_ios_guest_fork_fix: same CLONE_PIDFD handling as clone().
        const bool wants_pidfd = (request.flags & 0x1000) != 0;
        request.flags &= ~uint64_t{0x1000};
        const uint32_t pid = processes->clone(cpu, request);
        if (wants_pidfd && request.parent_tid) {
            const int32_t none = -1;
            memory_.copy_in(request.parent_tid, &none, sizeof(none));
        }
        return pid;"""

OLD_ALLOWED = "                                 0x400000 | 0x800000;"
NEW_ALLOWED = ("                                 0x400000 | 0x800000 | 0x1000; "
               "// operit_ios_guest_fork_fix: CLONE_PIDFD")


def apply(path: Path, old: str, new: str, label: str) -> None:
    if not path.is_file():
        raise SystemExit(f"missing {path}")
    src = path.read_text()
    if old not in src:
        raise SystemExit(f"{label}: expected pattern not found")
    path.write_text(src.replace(old, new, 1))
    print(f"{label}: patched")


def main() -> int:
    if MARK in LIFE.read_text():
        print("guest fork: already patched")
        return 0
    apply(SYSCALLS, OLD_ROUTE, NEW_ROUTE, "syscalls.cpp route vfork")
    apply(PROC, OLD_CLONE, NEW_CLONE, "syscall_process.cpp clone/vfork")
    apply(PROC, OLD_CLONE3, NEW_CLONE3, "syscall_process.cpp clone3 pidfd")
    apply(LIFE, OLD_ALLOWED, NEW_ALLOWED, "lifecycle.cpp allowed mask")
    print("guest fork/exec: vfork routed, CLONE_PIDFD accepted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
