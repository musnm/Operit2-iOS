// ish_runtime_shim.mm — stage2-ish implementation of the legacy operit
// ARM64 interpreter C API (<operit/arm64_runtime.h>) on top of the
// OpenMinis/ish-arm64 kernel (libishcore.a).
//
// Each ort_arm64_vm owns a guest task created with become_new_init_child() +
// do_execve(). Guest stdio is attached to a host socketpair (the same idea as
// iSH's ISHShellExecutor, which uses pipes): fds 0/1/2 are adhoc realfs fds
// backed by dup()s of the guest end, while the host end is read/written by
// ort_arm64_terminal_read/write and exposed to the caller through
// ort_arm64_wait_sources.
//
// The guest task itself runs on its own pthread (task_start() spawns
// task_thread(), which calls task_run_current()); ort_arm64_run() observes its
// state under pids_lock and reports EXITED once the task becomes a zombie. A
// non-zero instruction budget bounds one host-side slice; the task keeps its
// state across calls, so the next run resumes observing the same task.
//
// This translation unit is Objective-C++ (.mm), so the iSH headers (which are
// written for C) need two small shims before they are included:
//   * extern "C" around the includes so kernel functions/variables keep C
//     linkage (the headers do not declare it themselves);
//   * `noreturn` and util/bits.h use C syntax that C++ diagnoses as errors
//     (void* -> char* implicit conversion and a function-like keyword).

#include <operit/arm64_runtime.h>

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <termios.h>
#include <unistd.h>

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif

#if !defined(noreturn)
#define noreturn __attribute__((noreturn))
#endif
// util/bits.h is C-only (implicit void* conversion). We only need the opaque
// bits_t type and BITS_SIZE macro in the declarations below.
#define BITS_H
typedef void bits_t;
#define BITS_SIZE(bits) ((((bits) - 1) / 8) + 1)

extern "C" {
#include "kernel/init.h"
#include "kernel/calls.h"
#include "kernel/task.h"
#include "fs/devices.h"
#include "fs/real.h"
}
#undef noreturn

#ifndef ARGV_MAX
#define ARGV_MAX (32 * 4096)
#endif

struct ORTBinding {
    char *host_directory;
    char *guest_path;
    uint32_t flags;
};

struct ort_arm64_vm {
    char root_directory[PATH_MAX];
    char executable[PATH_MAX];

    size_t argc;
    char *argv_blob;
    char *envp_blob;

    int host_fd;
    int guest_fd;
    uint32_t cols;
    uint32_t rows;

    bool loaded;
    bool started;
    bool terminal_open;

    int guest_pid;
    struct task *task;

    struct ORTBinding *bindings;
    size_t binding_count;
};

namespace {

thread_local char g_ort_arm64_last_error[512] = "ARM64 runtime shim: not initialized";

void ORTShimSetError(const char *format, ...) {
    va_list args;
    va_start(args, format);
    vsnprintf(g_ort_arm64_last_error, sizeof(g_ort_arm64_last_error), format, args);
    va_end(args);
}

void ORTShimClearError() {
    g_ort_arm64_last_error[0] = '\0';
}

char *ORTShimStrdup(const char *text) {
    if (text == nullptr) return nullptr;
    size_t length = strlen(text) + 1;
    char *copy = static_cast<char *>(malloc(length));
    if (copy != nullptr) memcpy(copy, text, length);
    return copy;
}

// Linux errno values differ from Darwin's; the API returns Linux errnos.
int ORTShimLinuxErrno(int error) {
    if (error == EAGAIN || error == EWOULDBLOCK) return 11;
    if (error == EINTR) return 4;
    if (error == EIO) return 5;
    if (error == EBADF) return 9;
    if (error == EACCES) return 13;
    if (error == EFAULT) return 14;
    if (error == EPIPE) return 32;
    if (error == EPROTONOSUPPORT) return 93;
    return 5;
}

int ORTDecodeExitStatus(int status) {
    if (status & 0xff) return 128 + (status & 0x7f);
    return (status >> 8) & 0xff;
}

// ---------------------------------------------------------------- kernel ---

pthread_mutex_t g_kernel_mutex = PTHREAD_MUTEX_INITIALIZER;
// 0 = not booted, 1 = booted, 2 = boot failed (g_kernel_error holds reason)
int g_kernel_state = 0;
char g_kernel_error[512] = "";

// Boot the single iSH kernel instance with the first VM's root directory.
// iSH's kernel state (mount table, pid 1) is process-wide; later VMs share it.
int ORTEnsureKernel(ort_arm64_vm *vm) {
    pthread_mutex_lock(&g_kernel_mutex);
    if (g_kernel_state == 1) {
        pthread_mutex_unlock(&g_kernel_mutex);
        return 0;
    }
    if (g_kernel_state == 2) {
        ORTShimSetError("%s", g_kernel_error[0] ? g_kernel_error
                                                : "iSH kernel failed to boot");
        pthread_mutex_unlock(&g_kernel_mutex);
        return -1;
    }

    int err = mount_root(&realfs, vm->root_directory);
    if (err < 0) {
        snprintf(g_kernel_error, sizeof(g_kernel_error),
                 "mount_root(%s) failed: %d", vm->root_directory, err);
        g_kernel_state = 2;
        ORTShimSetError("%s", g_kernel_error);
        pthread_mutex_unlock(&g_kernel_mutex);
        return -1;
    }

    err = become_first_process();
    if (err < 0) {
        snprintf(g_kernel_error, sizeof(g_kernel_error),
                 "become_first_process failed: %d", err);
        g_kernel_state = 2;
        ORTShimSetError("%s", g_kernel_error);
        pthread_mutex_unlock(&g_kernel_mutex);
        return -1;
    }
    current->thread = pthread_self();

    // Best-effort pseudo filesystems; the shell does not require them but
    // tools inside the guest expect /proc and /dev/pts to exist.
    do_mount(&procfs, "proc", "/proc", "", 0);
    do_mount(&devptsfs, "devpts", "/dev/pts", "", 0);

    // Apply this VM's recorded bindings as realfs mounts at their guest path.
    for (size_t i = 0; i < vm->binding_count; ++i) {
        struct ORTBinding *binding = &vm->bindings[i];
        int flags = (binding->flags & ORT_ARM64_BIND_READ_ONLY) ? (int) MS_READONLY_ : 0;
        if (binding->host_directory && binding->guest_path)
            do_mount(&realfs, binding->host_directory, binding->guest_path, "", flags);
    }

    g_kernel_state = 1;
    pthread_mutex_unlock(&g_kernel_mutex);
    return 0;
}

// Attach a socketpair guest end to fds 0/1/2 of the current task.
int ORTAttachStdio(ort_arm64_vm *vm) {
    if (vm->guest_fd < 0) {
        ORTShimSetError("ARM64 runtime shim: terminal socket is closed");
        return -1;
    }
    for (int index = 0; index < 3; ++index) {
        int host_dup = dup(vm->guest_fd);
        if (host_dup < 0) {
            ORTShimSetError("ARM64 runtime shim: dup(guest stdio) failed: %s",
                            strerror(errno));
            return -1;
        }
        struct fd *fd = adhoc_fd_create(&realfs_fdops);
        if (fd == nullptr) {
            close(host_dup);
            ORTShimSetError("ARM64 runtime shim: adhoc_fd_create failed");
            return -1;
        }
        fd->real_fd = host_dup;
        fd->dir = NULL;
        // Present stdio as a TTY-ish character device so guest libc doesn't
        // reject fstat on its handles (same reasoning as kernel/init.c).
        fd->stat.mode = S_IFCHR | 0620;
        fd->stat.rdev = dev_make(TTY_PSEUDO_SLAVE_MAJOR, 0);
        fd_t installed = f_install(fd, 0);
        if (installed < 0) {
            ORTShimSetError("ARM64 runtime shim: f_install failed: %d", (int) installed);
            return (int) installed;
        }
    }
    // The guest task's duplicated ends now own the connection; drop the
    // host's copy so a guest exit produces EOF on the host end.
    close(vm->guest_fd);
    vm->guest_fd = -1;
    return 0;
}

int ORTStartTask(ort_arm64_vm *vm) {
    if (!vm->loaded) {
        ORTShimSetError("ARM64 runtime shim: ort_arm64_load must be called first");
        return -1;
    }
    if (ORTEnsureKernel(vm) != 0) return -1;

    struct task *saved_current = current;
    int err = become_new_init_child();
    if (err < 0) {
        ORTShimSetError("ARM64 runtime shim: become_new_init_child failed: %d", err);
        return -1;
    }
    struct task *task = current;

    if (ORTAttachStdio(vm) != 0) {
        current = saved_current;
        return -1;
    }

    err = do_execve(vm->executable, vm->argc, vm->argv_blob, vm->envp_blob);
    if (err < 0) {
        current = saved_current;
        ORTShimSetError("ARM64 runtime shim: do_execve(%s) failed: %d",
                        vm->executable, err);
        return -1;
    }

    vm->guest_pid = task->pid;
    vm->task = task;
    // task_start() creates the guest pthread, whose task_thread() runs
    // task_run_current() until the guest exits.
    int start_err = task_start(task);
    current = saved_current;
    if (start_err != 0) {
        vm->task = nullptr;
        vm->guest_pid = 0;
        ORTShimSetError("ARM64 runtime shim: task_start failed: %d", start_err);
        return -1;
    }
    vm->started = true;
    ORTShimClearError();
    return 0;
}

bool ORTPollTaskExit(ort_arm64_vm *vm, int *status_out) {
    bool exited = false;
    int status = 0;
    lock(&pids_lock);
    struct task *task = vm->task;
    if (task != nullptr && task->zombie) {
        exited = true;
        status = (int) task->exit_code;
        if (task->group != nullptr && task->group->doing_group_exit)
            status = (int) task->group->group_exit_code;
    }
    unlock(&pids_lock);
    if (exited && status_out != nullptr) *status_out = status;
    return exited;
}

void ORTFreeBindings(ort_arm64_vm *vm) {
    for (size_t i = 0; i < vm->binding_count; ++i) {
        free(vm->bindings[i].host_directory);
        free(vm->bindings[i].guest_path);
    }
    free(vm->bindings);
    vm->bindings = nullptr;
    vm->binding_count = 0;
}

}  // namespace

extern "C" ort_arm64_vm *ort_arm64_create(const ort_arm64_config *config) {
    if (config == nullptr || config->root_directory == nullptr ||
        config->root_directory[0] == '\0') {
        ORTShimSetError("ARM64 runtime shim: root_directory is required");
        return nullptr;
    }
    if (strlen(config->root_directory) >= PATH_MAX) {
        ORTShimSetError("ARM64 runtime shim: root_directory is too long");
        return nullptr;
    }

    ort_arm64_vm *vm = static_cast<ort_arm64_vm *>(calloc(1, sizeof(ort_arm64_vm)));
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return nullptr;
    }
    strcpy(vm->root_directory, config->root_directory);
    vm->host_fd = -1;
    vm->guest_fd = -1;
    vm->cols = 80;
    vm->rows = 24;

    int fds[2] = {-1, -1};
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, fds) != 0) {
        ORTShimSetError("ARM64 runtime shim: socketpair failed: %s", strerror(errno));
        free(vm);
        return nullptr;
    }
    vm->host_fd = fds[0];
    vm->guest_fd = fds[1];

    int flags = fcntl(vm->host_fd, F_GETFL, 0);
    if (flags >= 0) fcntl(vm->host_fd, F_SETFL, flags | O_NONBLOCK);
#ifdef SO_NOSIGPIPE
    int one = 1;
    setsockopt(vm->host_fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
#endif

    ORTShimClearError();
    return vm;
}

extern "C" int ort_arm64_bind(ort_arm64_vm *vm, const char *host_directory,
                              const char *guest_path, uint32_t flags) {
    if (vm == nullptr || host_directory == nullptr || host_directory[0] == '\0' ||
        guest_path == nullptr || guest_path[0] != '/') {
        ORTShimSetError("ARM64 runtime shim: invalid bind arguments");
        return -1;
    }
    struct ORTBinding *grown = static_cast<ORTBinding *>(
        realloc(vm->bindings, sizeof(ORTBinding) * (vm->binding_count + 1)));
    if (grown == nullptr) {
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return -1;
    }
    vm->bindings = grown;
    struct ORTBinding *binding = &vm->bindings[vm->binding_count];
    binding->host_directory = ORTShimStrdup(host_directory);
    binding->guest_path = ORTShimStrdup(guest_path);
    binding->flags = flags;
    if (binding->host_directory == nullptr || binding->guest_path == nullptr) {
        free(binding->host_directory);
        free(binding->guest_path);
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return -1;
    }
    vm->binding_count++;
    ORTShimClearError();
    return 0;
}

extern "C" int ort_arm64_mount_peer(ort_arm64_vm *vm, const char *root,
                                    ort_peer_reader reader) {
    (void)root;
    (void)reader;
    ORTShimSetError("ARM64 runtime shim: peer mounts are not implemented yet");
    (void)vm;
    return -1;
}

extern "C" int ort_arm64_load(ort_arm64_vm *vm, const char *executable,
                              const char *const *argv, const char *const *envp) {
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: VM is null");
        return -1;
    }
    if (executable == nullptr || executable[0] != '/' ||
        strlen(executable) >= sizeof(vm->executable)) {
        ORTShimSetError("ARM64 runtime shim: executable must be an absolute guest path");
        return -1;
    }

    // Build argv blob: NUL-separated strings followed by a final NUL.
    const char *const fallback_argv[2] = {executable, nullptr};
    if (argv == nullptr || argv[0] == nullptr) argv = fallback_argv;

    size_t argc = 0;
    size_t argv_bytes = 1;  // final NUL
    for (; argv[argc] != nullptr; ++argc) {
        size_t length = strlen(argv[argc]) + 1;
        if (argv_bytes + length > ARGV_MAX) {
            ORTShimSetError("ARM64 runtime shim: argv is too long");
            return -1;
        }
        argv_bytes += length;
    }
    char *argv_blob = static_cast<char *>(malloc(argv_bytes));
    if (argv_blob == nullptr) {
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return -1;
    }
    size_t position = 0;
    for (size_t i = 0; i < argc; ++i) {
        size_t length = strlen(argv[i]) + 1;
        memcpy(argv_blob + position, argv[i], length);
        position += length;
    }
    argv_blob[position] = '\0';

    // Build envp blob: same NUL-separated layout; an empty environment is a
    // single NUL byte.
    size_t envc = 0;
    size_t envp_bytes = 1;
    if (envp != nullptr) {
        for (; envp[envc] != nullptr; ++envc) {
            size_t length = strlen(envp[envc]) + 1;
            if (envp_bytes + length > ARGV_MAX) {
                free(argv_blob);
                ORTShimSetError("ARM64 runtime shim: environment is too long");
                return -1;
            }
            envp_bytes += length;
        }
    }
    char *envp_blob = static_cast<char *>(malloc(envp_bytes));
    if (envp_blob == nullptr) {
        free(argv_blob);
        ORTShimSetError("ARM64 runtime shim: out of memory");
        return -1;
    }
    position = 0;
    for (size_t i = 0; i < envc; ++i) {
        size_t length = strlen(envp[i]) + 1;
        memcpy(envp_blob + position, envp[i], length);
        position += length;
    }
    envp_blob[position] = '\0';

    // Validate that the executable exists in the host rootfs directory.
    char host_path[PATH_MAX * 2];
    int written = snprintf(host_path, sizeof(host_path), "%s%s",
                           vm->root_directory, executable);
    struct stat info;
    if (written < 0 || (size_t) written >= sizeof(host_path) ||
        stat(host_path, &info) != 0) {
        free(argv_blob);
        free(envp_blob);
        ORTShimSetError("ARM64 runtime shim: executable not found in rootfs: %s",
                        executable);
        return -1;
    }

    free(vm->argv_blob);
    free(vm->envp_blob);
    vm->argv_blob = argv_blob;
    vm->envp_blob = envp_blob;
    vm->argc = argc;
    strcpy(vm->executable, executable);
    vm->loaded = true;
    ORTShimClearError();
    return 0;
}

extern "C" ort_arm64_result ort_arm64_run(ort_arm64_vm *vm, uint64_t instruction_budget) {
    // Value-initialize every field so the layout always tracks the header.
    ort_arm64_result result{};
    result.status = ORT_ARM64_FAULT;
    result.exit_code = vm ? 127 : 1;
    result.execution_threads = 1;

    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: VM is null");
        return result;
    }
    if (!vm->loaded) {
        ORTShimSetError("ARM64 runtime shim: ort_arm64_load must be called first");
        return result;
    }
    if (!vm->started) {
        if (ORTStartTask(vm) != 0) return result;
    }

    int status = 0;
    if (ORTPollTaskExit(vm, &status)) {
        result.status = ORT_ARM64_EXITED;
        result.exit_code = ORTDecodeExitStatus(status);
        result.execution_threads = 1;
        ORTShimClearError();
        return result;
    }

    // The guest task keeps running on its own pthread. A zero budget yields a
    // scheduling boundary (BUDGET); otherwise report WAITING so the caller can
    // block on the terminal fd or its deadline and call run again.
    result.status = (instruction_budget == 0) ? ORT_ARM64_BUDGET : ORT_ARM64_WAITING;
    result.exit_code = 0;
    result.execution_threads = 1;
    return result;
}

extern "C" size_t ort_arm64_wait_sources(ort_arm64_vm *vm, ort_arm64_wait_source *sources,
                                         size_t capacity, int64_t *timeout_ns,
                                         int terminal_write) {
    // Wake periodically even with no terminal activity so run() can poll the
    // guest task's exit state (task_thread() has no host callback here).
    if (timeout_ns != nullptr) *timeout_ns = 20LL * 1000 * 1000;  // 20 ms
    if (vm == nullptr || vm->host_fd < 0) return 0;
    if (sources != nullptr && capacity >= 1) {
        sources[0].fd = vm->host_fd;
        sources[0].events = ORT_ARM64_WAIT_READ;
        if (terminal_write) sources[0].events |= ORT_ARM64_WAIT_WRITE;
    }
    return 1;
}

extern "C" int ort_arm64_terminal_open(ort_arm64_vm *vm, uint32_t cols, uint32_t rows) {
    if (vm == nullptr || vm->host_fd < 0) {
        ORTShimSetError("ARM64 runtime shim: terminal is unavailable");
        return -1;
    }
    vm->cols = cols;
    vm->rows = rows;
    vm->terminal_open = true;
    ORTShimClearError();
    return 0;
}

extern "C" int64_t ort_arm64_terminal_read(ort_arm64_vm *vm, void *bytes, size_t length) {
    if (vm == nullptr || vm->host_fd < 0 || bytes == nullptr) {
        ORTShimSetError("ARM64 runtime shim: terminal is unavailable");
        return -9;  // EBADF
    }
    ssize_t count = read(vm->host_fd, bytes, length);
    if (count >= 0) return (int64_t) count;
    int saved = errno;
    if (saved != EAGAIN && saved != EWOULDBLOCK && saved != EINTR) {
        ORTShimSetError("ARM64 runtime shim: terminal read failed: %s", strerror(saved));
    }
    return -(int64_t) ORTShimLinuxErrno(saved);
}

extern "C" int64_t ort_arm64_terminal_write(ort_arm64_vm *vm, const void *bytes,
                                            size_t length) {
    if (vm == nullptr || vm->host_fd < 0 || bytes == nullptr) {
        ORTShimSetError("ARM64 runtime shim: terminal is unavailable");
        return -9;  // EBADF
    }
    ssize_t count = write(vm->host_fd, bytes, length);
    if (count >= 0) return (int64_t) count;
    int saved = errno;
    if (saved != EAGAIN && saved != EWOULDBLOCK && saved != EINTR) {
        ORTShimSetError("ARM64 runtime shim: terminal write failed: %s", strerror(saved));
    }
    return -(int64_t) ORTShimLinuxErrno(saved);
}

extern "C" int ort_arm64_terminal_resize(ort_arm64_vm *vm, uint32_t cols, uint32_t rows) {
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: VM is null");
        return -1;
    }
    if (vm->host_fd >= 0) {
        struct winsize size;
        memset(&size, 0, sizeof(size));
        size.ws_row = (unsigned short) rows;
        size.ws_col = (unsigned short) cols;
        ioctl(vm->host_fd, TIOCSWINSZ, &size);
    }
    vm->cols = cols;
    vm->rows = rows;
    ORTShimClearError();
    return 0;
}

extern "C" int ort_arm64_terminal_signal(ort_arm64_vm *vm, int signo) {
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: VM is null");
        return -1;
    }
    struct task *task = nullptr;
    lock(&pids_lock);
    if (vm->guest_pid > 0)
        task = pid_get_task((dword_t) vm->guest_pid);
    if (task != nullptr)
        send_signal(task, signo, SIGINFO_NIL);
    unlock(&pids_lock);
    if (task == nullptr) {
        ORTShimSetError("ARM64 runtime shim: guest task is not running");
        return -1;
    }
    ORTShimClearError();
    return 0;
}

extern "C" int ort_arm64_terminal_close(ort_arm64_vm *vm) {
    if (vm == nullptr) {
        ORTShimSetError("ARM64 runtime shim: VM is null");
        return 0;
    }
    if (vm->guest_pid > 0) {
        lock(&pids_lock);
        struct task *task = pid_get_task((dword_t) vm->guest_pid);
        if (task != nullptr && !task->zombie)
            send_signal(task, SIGKILL_, SIGINFO_NIL);
        unlock(&pids_lock);
    }
    if (vm->host_fd >= 0) {
        close(vm->host_fd);
        vm->host_fd = -1;
    }
    if (vm->guest_fd >= 0) {
        close(vm->guest_fd);
        vm->guest_fd = -1;
    }
    vm->terminal_open = false;
    return 0;
}

extern "C" const char *ort_arm64_last_error(const ort_arm64_vm *vm) {
    (void)vm;
    if (g_ort_arm64_last_error[0] == '\0')
        ORTShimSetError("ARM64 runtime shim: no error");
    return g_ort_arm64_last_error;
}

extern "C" void ort_arm64_destroy(ort_arm64_vm *vm) {
    if (vm == nullptr) return;
    if (vm->guest_pid > 0) {
        lock(&pids_lock);
        struct task *task = pid_get_task((dword_t) vm->guest_pid);
        if (task != nullptr && !task->zombie)
            send_signal(task, SIGKILL_, SIGINFO_NIL);
        unlock(&pids_lock);
    }
    if (vm->host_fd >= 0) close(vm->host_fd);
    if (vm->guest_fd >= 0) close(vm->guest_fd);
    free(vm->argv_blob);
    free(vm->envp_blob);
    ORTFreeBindings(vm);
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
