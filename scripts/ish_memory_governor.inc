// operit_ios_ish_dynamic_memory_v1
// Feed the pinned iSH footprint admission controller; do not allocate the budget.
#include <climits>
#include <cstdint>
#include <cstdio>
#include <unistd.h>
#include <dispatch/dispatch.h>
#include <mach/mach.h>
#include <mach/task_info.h>
#include <os/proc.h>

extern "C" void ish_set_anon_page_limit(long pages);
extern "C" void ish_set_memory_status(uint64_t limit, uint64_t available, bool critical);

static dispatch_source_t g_ort_memory_timer;
static dispatch_source_t g_ort_memory_pressure;
static bool g_ort_memory_critical = false; // serialized sampler queue only

static bool ORTSampleMemory(void) {
    task_vm_info_data_t info = {};
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    kern_return_t result = task_info(mach_task_self(), TASK_VM_INFO,
                                    reinterpret_cast<task_info_t>(&info), &count);
    if (result != KERN_SUCCESS || count < TASK_VM_INFO_REV1_COUNT) return false;
    const uint64_t available = static_cast<uint64_t>(os_proc_available_memory());
    const uint64_t footprint = static_cast<uint64_t>(info.phys_footprint);
    if (available > UINT64_MAX - footprint || available + footprint == 0) return false;
    ish_set_memory_status(footprint + available, available, g_ort_memory_critical);
    return true;
}

// Once, under the kernel initialization lock, before guest startup.
static void ORTInstallMemoryGovernor(void) {
    const uint64_t available = static_cast<uint64_t>(os_proc_available_memory());
    const long pageSize = sysconf(_SC_PAGESIZE);
    if (available > 0 && pageSize > 0) {
        // Worst-case commitment costs one HOST page per guest page, not 4KiB.
        const uint64_t budget = available - available / 5;
        const uint64_t pages = budget / static_cast<uint64_t>(pageSize);
        if (pages > 0 && pages <= static_cast<uint64_t>(LONG_MAX))
            ish_set_anon_page_limit(static_cast<long>(pages));
    }
    dispatch_queue_t queue = dispatch_queue_create("app.operit.ish.memory", DISPATCH_QUEUE_SERIAL);
    g_ort_memory_timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, queue);
    g_ort_memory_pressure = dispatch_source_create(DISPATCH_SOURCE_TYPE_MEMORYPRESSURE, 0,
        DISPATCH_MEMORYPRESSURE_NORMAL | DISPATCH_MEMORYPRESSURE_WARN |
        DISPATCH_MEMORYPRESSURE_CRITICAL, queue);
    // Once live mode is entered the kernel brakes after 2s without a fresh feed.
    if (!g_ort_memory_timer) {
        if (g_ort_memory_pressure) {
            dispatch_source_cancel(g_ort_memory_pressure);
            dispatch_resume(g_ort_memory_pressure);
        }
        fprintf(stderr, "[ish-memory] sampler unavailable; boot ledger budget retained\n");
        return;
    }
    const bool live = ORTSampleMemory();
    dispatch_source_set_timer(g_ort_memory_timer, DISPATCH_TIME_NOW,
                              250 * NSEC_PER_MSEC, 25 * NSEC_PER_MSEC);
    dispatch_source_set_event_handler(g_ort_memory_timer, ^{ ORTSampleMemory(); });
    dispatch_resume(g_ort_memory_timer);
    if (g_ort_memory_pressure) {
        dispatch_source_set_event_handler(g_ort_memory_pressure, ^{
            unsigned long event = dispatch_source_get_data(g_ort_memory_pressure);
            if (event & DISPATCH_MEMORYPRESSURE_CRITICAL) g_ort_memory_critical = true;
            else if (event & DISPATCH_MEMORYPRESSURE_NORMAL) g_ort_memory_critical = false;
            ORTSampleMemory();
        });
        dispatch_resume(g_ort_memory_pressure);
    }
    fprintf(stderr, "[ish-memory] dynamic governor installed: available=%llu hostPage=%ld live=%d interval=250ms\n",
            static_cast<unsigned long long>(available), pageSize, live ? 1 : 0);
}
