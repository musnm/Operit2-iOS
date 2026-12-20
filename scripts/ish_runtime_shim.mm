// ish_runtime_shim.mm — stage2-ish fallback implementation of the legacy
// operit ARM64 interpreter C API declared in <operit/arm64_runtime.h>.
//
// stage2 replaces the self-written ARM64 interpreter with OpenMinis/ish-arm64
// (libishcore.a + ISHShellExecutor). Rewiring Arm64TerminalBridge.mm onto
// ISHShellExecutor is a later step, so this translation unit provides the 14
// ort_arm64_* entry points the bridge references. Every entry point fails
// fast with a diagnostic instead of pretending to run guest code; once the
// bridge is ported, this shim can be removed from the Runner sources.
//
// It is compiled as Objective-C++ by Xcode (.mm) only because that is the
// target's existing C++ dialect; the code itself is plain C/C++.

#include <operit/arm64_runtime.h>

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

struct ort_arm64_vm {
    int placeholder;
};

namespace {

constexpr const char *kShimUnavailable =
    "ARM64 runtime shim: legacy ARM64 interpreter is not available in this "
    "stage2 build (iSH engine)";

thread_local char g_ort_arm64_last_error[512] = "ARM64 runtime shim: not initialized";

void ORTShimSetError(const char *format, ...) {
    va_list args;
    va_start(args, format);
    vsnprintf(g_ort_arm64_last_error, sizeof(g_ort_arm64_last_error), format, args);
    va_end(args);
}

}  // namespace

extern "C" ort_arm64_vm *ort_arm64_create(const ort_arm64_config *config) {
    if (config == nullptr || config->root_directory == nullptr ||
        config->root_directory[0] == '\0') {
        ORTShimSetError("ARM64 runtime shim: root_directory is required");
        return nullptr;
    }
    ort_arm64_vm *vm = static_cast<ort_arm64_vm *>(calloc(1, sizeof(ort_arm64_vm)));
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return nullptr;
    }
    ORTShimSetError("%s", kShimUnavailable);
    return vm;
}

extern "C" int ort_arm64_bind(ort_arm64_vm *vm, const char *host_directory,
                              const char *guest_path, uint32_t flags) {
    (void)host_directory;
    (void)guest_path;
    (void)flags;
    ORTShimSetError("%s (ort_arm64_bind)", vm ? kShimUnavailable
                                             : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" int ort_arm64_mount_peer(ort_arm64_vm *vm, const char *root,
                                    ort_peer_reader reader) {
    (void)root;
    (void)reader;
    ORTShimSetError("%s (ort_arm64_mount_peer)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" int ort_arm64_load(ort_arm64_vm *vm, const char *executable,
                              const char *const *argv, const char *const *envp) {
    (void)executable;
    (void)argv;
    (void)envp;
    ORTShimSetError("%s (ort_arm64_load)", vm ? kShimUnavailable
                                              : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" ort_arm64_result ort_arm64_run(ort_arm64_vm *vm, uint64_t instruction_budget) {
    (void)instruction_budget;
    // Value-initialize every field so the layout always tracks the header.
    ort_arm64_result result{};
    result.status = ORT_ARM64_FAULT;
    result.exit_code = vm ? 127 : 1;
    result.execution_threads = 1;
    ORTShimSetError("%s (ort_arm64_run)", vm ? kShimUnavailable
                                             : "ARM64 runtime shim: VM is null");
    return result;
}

extern "C" size_t ort_arm64_wait_sources(ort_arm64_vm *vm, ort_arm64_wait_source *sources,
                                         size_t capacity, int64_t *timeout_ns,
                                         int terminal_write) {
    (void)vm;
    (void)sources;
    (void)capacity;
    (void)terminal_write;
    if (timeout_ns != nullptr) *timeout_ns = -1;
    return 0;
}

extern "C" int ort_arm64_terminal_open(ort_arm64_vm *vm, uint32_t cols, uint32_t rows) {
    (void)cols;
    (void)rows;
    ORTShimSetError("%s (ort_arm64_terminal_open)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" int64_t ort_arm64_terminal_read(ort_arm64_vm *vm, void *bytes, size_t length) {
    (void)bytes;
    (void)length;
    ORTShimSetError("%s (ort_arm64_terminal_read)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    // Negative Linux errno (ENOSYS = 38).
    return -38;
}

extern "C" int64_t ort_arm64_terminal_write(ort_arm64_vm *vm, const void *bytes,
                                            size_t length) {
    (void)bytes;
    (void)length;
    ORTShimSetError("%s (ort_arm64_terminal_write)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    // Negative Linux errno (ENOSYS = 38).
    return -38;
}

extern "C" int ort_arm64_terminal_resize(ort_arm64_vm *vm, uint32_t cols, uint32_t rows) {
    (void)cols;
    (void)rows;
    ORTShimSetError("%s (ort_arm64_terminal_resize)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" int ort_arm64_terminal_signal(ort_arm64_vm *vm, int signo) {
    (void)signo;
    ORTShimSetError("%s (ort_arm64_terminal_signal)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    return -1;
}

extern "C" int ort_arm64_terminal_close(ort_arm64_vm *vm) {
    ORTShimSetError("%s (ort_arm64_terminal_close)",
                    vm ? kShimUnavailable : "ARM64 runtime shim: VM is null");
    // Closing an already unavailable console is idempotent.
    return 0;
}

extern "C" const char *ort_arm64_last_error(const ort_arm64_vm *vm) {
    (void)vm;
    if (g_ort_arm64_last_error[0] == '\0') ORTShimSetError("%s", kShimUnavailable);
    return g_ort_arm64_last_error;
}

extern "C" void ort_arm64_destroy(ort_arm64_vm *vm) {
    free(vm);
}

#if defined(__APPLE__)
// prepare-operit2-ios16.py defines std::__1::__libcpp_verbose_abort inside the
// legacy liboperit_arm64.a (c_api.cpp) because iOS 16.1.2's libc++ lacks it.
// Once this shim satisfies every ort_arm64_* reference, that archive member
// may no longer be pulled in, so keep a weak fallback definition here. A weak
// definition never conflicts with the strong one when c_api.o is linked.
#include <stdlib.h>
namespace std { inline namespace __1 {
__attribute__((visibility("default"), weak, noreturn))
void __libcpp_verbose_abort(const char *format, ...) {
    va_list args;
    va_start(args, format);
    vfprintf(stderr, format, args);
    va_end(args);
    abort();
}
} }  // namespace std::__1
#endif
