#!/usr/bin/env python3
"""Make the iOS ARM64 guest memory cap follow the device at runtime.

The bridge hard-coded `config.resident_memory_limit = 512 MiB`, so every device
reported MemTotal 524288 kB and large builds died with
`guest resident memory limit exceeded`.

Changes:
1. `Memory::limit_` becomes atomic and settable at runtime; the refill path reads
   the live value, so /proc/meminfo and the OOM gate follow it.
2. `Machine` exposes setter/getters; the C API gains
   `ort_arm64_set_memory_limit` / `ort_arm64_resident_memory`.
3. The ObjC bridge computes the cap from `os_proc_available_memory()` at VM
   creation (before the first guest load) and runs a 250 ms governor plus a
   memory-pressure source: 80% of available normally, 50% under 15% headroom,
   0 under 10% or after 2 s without a feed (fail-closed).
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
RUNTIME = REPO / "hosts/ios/linux-runtime"
ADDRESS = RUNTIME / "src/memory/address_space.h"
MACHINE_H = RUNTIME / "src/runtime/machine.h"
MACHINE_CPP = RUNTIME / "src/runtime/machine.cpp"
HEADER = RUNTIME / "include/operit/arm64_runtime.h"
CAPI = RUNTIME / "src/api/c_api.cpp"
BRIDGE = REPO / "apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm"

MARK = "operit_ios_guest_memory_adaptive"

OLD_LIMIT_FIELD = "    uint64_t limit_;"
NEW_LIMIT_FIELD = "    std::atomic<uint64_t> limit_;"

OLD_CTOR = "    explicit Memory(uint64_t limit) : limit_(limit) { memory_detail::MemoryDiagnostics::arm(); }"
NEW_CTOR = """    explicit Memory(uint64_t limit) : limit_(limit) { memory_detail::MemoryDiagnostics::arm(); }
    // operit_ios_guest_memory_adaptive: the host may lower or raise the cap while
    // guests run, so the OOM gate and /proc/meminfo must read a live value.
    void set_limit(uint64_t bytes) noexcept {
        limit_.store(bytes, std::memory_order_relaxed);
    }"""

OLD_GATE = "            if (resident() + page_size > limit_)"
NEW_GATE = "            if (resident() + page_size > limit())"

OLD_LIMIT_GETTER = """    uint64_t limit() const {
        return limit_;
    }"""
NEW_LIMIT_GETTER = """    uint64_t limit() const {
        return limit_.load(std::memory_order_relaxed);
    }"""

OLD_PUBLIC = """  public:
    std::string error;"""
NEW_PUBLIC = """  public:
    // operit_ios_guest_memory_adaptive: runtime control of the guest resident cap.
    void set_resident_memory_limit(uint64_t bytes);
    uint64_t resident_memory_limit() const;
    uint64_t resident_memory() const;
    std::string error;"""

OLD_MACHINE_CTOR_END = """    initialize_ptrace();
    bind_runtime_signal_queues();
}
"""
NEW_MACHINE_CTOR_END = """    initialize_ptrace();
    bind_runtime_signal_queues();
}

void Machine::set_resident_memory_limit(uint64_t bytes) {
    auto entry = processes_.find(1);
    if (entry != processes_.end() && entry->second->image.memory)
        entry->second->image.memory->set_limit(bytes);
}

uint64_t Machine::resident_memory_limit() const {
    auto entry = processes_.find(1);
    return entry != processes_.end() && entry->second->image.memory
        ? entry->second->image.memory->limit() : 0;
}

uint64_t Machine::resident_memory() const {
    auto entry = processes_.find(1);
    return entry != processes_.end() && entry->second->image.memory
        ? entry->second->image.memory->resident() : 0;
}
"""

OLD_HEADER_DECL = """ort_arm64_vm *ort_arm64_create(const ort_arm64_config *config);"""
NEW_HEADER_DECL = """ort_arm64_vm *ort_arm64_create(const ort_arm64_config *config);

/* operit_ios_guest_memory_adaptive: change the guest resident cap while it runs.
 * The bridge drives this from host memory pressure; 0 stops new anonymous page
 * allocation (fail-closed). */
int ort_arm64_set_memory_limit(ort_arm64_vm *vm, uint64_t bytes);
uint64_t ort_arm64_resident_memory(const ort_arm64_vm *vm);"""

OLD_CAPI_CREATE_END = """    return nullptr;
}
extern "C" int ort_arm64_bind("""
NEW_CAPI_CREATE_END = """    return nullptr;
}
extern "C" int ort_arm64_set_memory_limit(ort_arm64_vm *vm, uint64_t bytes) {
    if (!vm)
        return -1;
    try {
        vm->machine.set_resident_memory_limit(bytes);
        return 0;
    } catch (...) {
        return -1;
    }
}
extern "C" uint64_t ort_arm64_resident_memory(const ort_arm64_vm *vm) {
    return vm ? vm->machine.resident_memory() : 0;
}
extern "C" int ort_arm64_bind("""

OLD_INCLUDES = """#include <operit/arm64_runtime.h>"""
NEW_INCLUDES = """#include <operit/arm64_runtime.h>
#import <mach/mach.h>
#import <os/proc.h>"""

OLD_CONSTS = """static const int ORTLinuxInterrupt = 2;"""
NEW_CONSTS = """static const int ORTLinuxInterrupt = 2;

// operit_ios_guest_memory_adaptive: the guest cap follows the live host budget.
static const double ORTGuestMemoryShare = 0.8;
static uint64_t ORTNowMillis(void) {
  return (uint64_t)(dispatch_time(DISPATCH_TIME_NOW, 0) / 1000000ull);
}
static uint64_t ORTProcessAvailableBytes(void) {
#if TARGET_OS_IOS
  if (@available(iOS 13.0, *)) {
    uint64_t available = os_proc_available_memory();
    if (available > 0) return available;
  }
#endif
  // The API can report zero before launch; derive a share of installed RAM.
  return (uint64_t)(NSProcessInfo.processInfo.physicalMemory / 2ull);
}
static uint64_t ORTGuestMemoryLimitBytes(void) {
  const uint64_t page = (uint64_t)getpagesize();
  const uint64_t share = (uint64_t)((double)ORTProcessAvailableBytes() * ORTGuestMemoryShare);
  return share > 0 ? (share / page) * page : 0;
}"""

OLD_CONFIG_LIMIT = "  config.resident_memory_limit = 512ULL * 1024 * 1024;"
NEW_CONFIG_LIMIT = "  config.resident_memory_limit = ORTGuestMemoryLimitBytes();"

OLD_SESSION_VM_PROP = """@property(nonatomic, assign) ort_arm64_vm *vm;"""
NEW_SESSION_VM_PROP = """@property(nonatomic, assign) ort_arm64_vm *vm;
@property(nonatomic, strong) dispatch_source_t memoryTimer;
@property(nonatomic, strong) dispatch_source_t memoryPressure;
@property(nonatomic, assign) uint64_t memoryFeedMillis;"""

OLD_SESSION_METHODS = """- (void)releaseVM;
@end"""
NEW_SESSION_METHODS = """- (void)releaseVM;
- (void)startMemoryGovernor;
- (void)stopMemoryGovernor;
- (void)memoryGovernorTick;
@end"""

OLD_RELEASE_VM = """- (void)releaseVM {
  [self cancelWait];"""
NEW_RELEASE_VM = """- (void)releaseVM {
  [self stopMemoryGovernor];
  [self cancelWait];"""

MEMORY_METHODS = """- (void)memoryGovernorTick {
  ort_arm64_vm *vm = self.vm;
  if (!vm) return;
  const uint64_t now = ORTNowMillis();
  if (self.memoryFeedMillis != 0 && now - self.memoryFeedMillis > 2000) {
    // A stalled feed must not keep allocating: fail closed, then recover.
    self.memoryFeedMillis = now;
    ort_arm64_set_memory_limit(vm, 0);
    return;
  }
  task_vm_info_data_t info;
  mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
  if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&info, &count) != KERN_SUCCESS) {
    if (self.memoryFeedMillis == 0 || now - self.memoryFeedMillis > 2000)
      ort_arm64_set_memory_limit(vm, 0);
    return;
  }
  self.memoryFeedMillis = now;
  const uint64_t available = ORTProcessAvailableBytes();
  const double total = (double)(info.phys_footprint + available);
  const double ratio = total > 0.0 ? (double)available / total : 0.0;
  const uint64_t page = (uint64_t)getpagesize();
  uint64_t limit;
  if (ratio < 0.10) {
    limit = 0;
  } else if (ratio < 0.15) {
    limit = (uint64_t)((double)available * 0.5);
  } else {
    limit = (uint64_t)((double)available * ORTGuestMemoryShare);
  }
  if (limit > 0) limit = (limit / page) * page;
  ort_arm64_set_memory_limit(vm, limit);
}

- (void)startMemoryGovernor {
  if (self.memoryTimer) return;
  self.memoryFeedMillis = 0;
  [self memoryGovernorTick];
  __weak ORTArm64TerminalSession *weakSelf = self;
  dispatch_source_t timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, self.queue);
  dispatch_source_set_timer(timer, dispatch_time(DISPATCH_TIME_NOW, 250ull * NSEC_PER_MSEC),
                            250ull * NSEC_PER_MSEC, 50ull * NSEC_PER_MSEC);
  dispatch_source_set_event_handler(timer, ^{ [weakSelf memoryGovernorTick]; });
  dispatch_resume(timer);
  self.memoryTimer = timer;
  dispatch_source_t pressure = dispatch_source_create(
      DISPATCH_SOURCE_TYPE_MEMORYPRESSURE, 0,
      DISPATCH_MEMORYPRESSURE_WARN | DISPATCH_MEMORYPRESSURE_CRITICAL, self.queue);
  if (pressure) {
    dispatch_source_set_event_handler(pressure, ^{ [weakSelf memoryGovernorTick]; });
    dispatch_resume(pressure);
    self.memoryPressure = pressure;
  }
}

- (void)stopMemoryGovernor {
  if (self.memoryTimer) {
    dispatch_source_cancel(self.memoryTimer);
    self.memoryTimer = nil;
  }
  if (self.memoryPressure) {
    dispatch_source_cancel(self.memoryPressure);
    self.memoryPressure = nil;
  }
}

"""

OLD_VM_CREATED = """    session.vm = ORTCreateVM(session.configuration, &failure);
    if (!session.vm) { [session fail:failure]; return; }"""
NEW_VM_CREATED = """    session.vm = ORTCreateVM(session.configuration, &failure);
    if (!session.vm) { [session fail:failure]; return; }
    // Before the first guest load: the cap and its governor must be live.
    [session startMemoryGovernor];"""


def patch_file(path: Path, pairs: list[tuple[str, str]], label: str) -> None:
    source = path.read_text()
    if MARK in source:
        return
    for old, new in pairs:
        if old not in source:
            raise SystemExit(f"{label}: pattern not found: {old[:60]!r}")
        source = source.replace(old, new, 1)
    path.write_text(source)


def main() -> int:
    for path in (ADDRESS, MACHINE_H, MACHINE_CPP, HEADER, CAPI, BRIDGE):
        if not path.is_file():
            raise SystemExit(f"missing {path}")
    patch_file(ADDRESS, [
        (OLD_LIMIT_FIELD, NEW_LIMIT_FIELD),
        (OLD_CTOR, NEW_CTOR),
        (OLD_GATE, NEW_GATE),
        (OLD_LIMIT_GETTER, NEW_LIMIT_GETTER),
    ], "address_space.h")
    patch_file(MACHINE_H, [(OLD_PUBLIC, NEW_PUBLIC)], "machine.h")
    patch_file(MACHINE_CPP, [(OLD_MACHINE_CTOR_END, NEW_MACHINE_CTOR_END)], "machine.cpp")
    patch_file(HEADER, [(OLD_HEADER_DECL, NEW_HEADER_DECL)], "arm64_runtime.h")
    patch_file(CAPI, [(OLD_CAPI_CREATE_END, NEW_CAPI_CREATE_END)], "c_api.cpp")
    patch_file(BRIDGE, [
        (OLD_INCLUDES, NEW_INCLUDES),
        (OLD_CONSTS, NEW_CONSTS),
        (OLD_CONFIG_LIMIT, NEW_CONFIG_LIMIT),
        (OLD_SESSION_VM_PROP, NEW_SESSION_VM_PROP),
        (OLD_SESSION_METHODS, NEW_SESSION_METHODS),
        (OLD_RELEASE_VM, MEMORY_METHODS + NEW_RELEASE_VM),
        (OLD_VM_CREATED, NEW_VM_CREATED),
        ("  if (_waitSource) dispatch_source_cancel(_waitSource);",
         "  if (_waitSource) dispatch_source_cancel(_waitSource);\n"
         "  if (_memoryTimer) dispatch_source_cancel(_memoryTimer);\n"
         "  if (_memoryPressure) dispatch_source_cancel(_memoryPressure);"),
    ], "Arm64TerminalBridge.mm")
    print("iOS guest memory: runtime-adaptive cap + governor installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())