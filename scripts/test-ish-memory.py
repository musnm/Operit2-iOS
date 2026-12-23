#!/usr/bin/env python3
"""Compile the real governor with mocks on macOS; execute assertions on POSIX/Linux."""
from pathlib import Path
import platform
import subprocess
import tempfile
import shutil

root = Path(__file__).resolve().parent
raw = (root / 'ish_memory_governor.inc').read_text()
body = '\n'.join(line for line in raw.splitlines() if not line.startswith('#include '))
prefix = r'''
#include <cassert>
#include <cstdint>
#include <climits>
#include <cstdio>
#include <unistd.h>
#include <cstdlib>
#include <cstring>
#if defined(__APPLE__)
#define mach_task_self mock_mach_task_self
#define task_info mock_task_info
#define os_proc_available_memory mock_os_proc_available_memory
#define ish_set_anon_page_limit mock_ish_set_anon_page_limit
#define ish_set_memory_status mock_ish_set_memory_status
#else
void *_NSConcreteGlobalBlock[32];
#endif
using kern_return_t=int;
using mach_msg_type_number_t=unsigned;
using task_info_t=int*;
struct task_vm_info_data_t { uint64_t phys_footprint; };
#define KERN_SUCCESS 0
#define TASK_VM_INFO 22
#define TASK_VM_INFO_COUNT 12
#define TASK_VM_INFO_REV1_COUNT 10
static task_vm_info_data_t fake_info{1000};
static unsigned fake_count=TASK_VM_INFO_COUNT;
static int fake_result=0;
static uint64_t fake_available=9000,installed_limit,installed_avail;
static bool installed_critical;
static long installed_pages;
#if defined(__APPLE__)
extern "C" int mock_mach_task_self(){return 1;}
extern "C" int mock_task_info(int,int,task_info_t out,unsigned* n){*n=fake_count;if(fake_result==0)*reinterpret_cast<task_vm_info_data_t*>(out)=fake_info;return fake_result;}
extern "C" uint64_t mock_os_proc_available_memory(){return fake_available;}
extern "C" void mock_ish_set_anon_page_limit(long n){installed_pages=n;}
extern "C" void mock_ish_set_memory_status(uint64_t l,uint64_t a,bool c){installed_limit=l;installed_avail=a;installed_critical=c;}
#else
extern "C" int mach_task_self(){return 1;}
extern "C" int task_info(int,int,task_info_t out,unsigned* n){*n=fake_count;if(fake_result==0)*reinterpret_cast<task_vm_info_data_t*>(out)=fake_info;return fake_result;}
extern "C" uint64_t os_proc_available_memory(){return fake_available;}
extern "C" void ish_set_anon_page_limit(long n){installed_pages=n;}
extern "C" void ish_set_memory_status(uint64_t l,uint64_t a,bool c){installed_limit=l;installed_avail=a;installed_critical=c;}
#endif
using dispatch_source_t=struct FakeSource*;
using dispatch_queue_t=int*;
using dispatch_block_t=void (^)(void);
struct FakeSource{dispatch_block_t handler;unsigned long data;bool resumed=false,cancelled=false;};
#define DISPATCH_QUEUE_SERIAL 0
#define DISPATCH_SOURCE_TYPE_TIMER ((void*)1)
#define DISPATCH_SOURCE_TYPE_MEMORYPRESSURE ((void*)2)
#define DISPATCH_MEMORYPRESSURE_NORMAL 1ul
#define DISPATCH_MEMORYPRESSURE_WARN 2ul
#define DISPATCH_MEMORYPRESSURE_CRITICAL 4ul
#define DISPATCH_TIME_NOW 0
#define NSEC_PER_MSEC 1000000ull
static dispatch_source_t created_timer,created_pressure;
static bool fail_timer=false,fail_pressure=false;
static unsigned long long timer_interval;
static dispatch_queue_t dispatch_queue_create(const char*,int){static int q;return &q;}
static dispatch_source_t dispatch_source_create(void* type,unsigned long,unsigned long,dispatch_queue_t){if(type==DISPATCH_SOURCE_TYPE_TIMER&&fail_timer)return nullptr;if(type==DISPATCH_SOURCE_TYPE_MEMORYPRESSURE&&fail_pressure)return nullptr;auto*s=new FakeSource{};if(type==DISPATCH_SOURCE_TYPE_TIMER)created_timer=s;else created_pressure=s;return s;}
static void dispatch_source_set_timer(dispatch_source_t,unsigned long long,unsigned long long interval,unsigned long long){timer_interval=interval;}
static void dispatch_source_set_event_handler(dispatch_source_t s,dispatch_block_t b){s->handler=b;}
static void dispatch_resume(dispatch_source_t s){s->resumed=true;}
static void dispatch_source_cancel(dispatch_source_t s){s->cancelled=true;}
static unsigned long dispatch_source_get_data(dispatch_source_t s){return s->data;}
'''
suffix = r'''
int main(int argc,char**argv){
 if(argc>1&&strcmp(argv[1],"no-timer")==0){fail_timer=true;ORTInstallMemoryGovernor();assert(installed_limit==0);assert(created_pressure->cancelled&&created_pressure->resumed);puts("PASS no timer keeps legacy admission");return 0;}
 assert(ORTSampleMemory());assert(installed_limit==10000&&installed_avail==9000&&!installed_critical);
 fake_count=TASK_VM_INFO_REV1_COUNT-1;assert(!ORTSampleMemory());fake_count=TASK_VM_INFO_COUNT;
 fake_result=1;assert(!ORTSampleMemory());fake_result=0;
 fake_available=UINT64_MAX;assert(!ORTSampleMemory());fake_available=9000;
 ORTInstallMemoryGovernor();assert(installed_pages==(long)((9000-1800)/sysconf(_SC_PAGESIZE)));
 assert(created_timer&&created_timer->resumed&&created_pressure&&created_pressure->resumed);
 assert(timer_interval==250*NSEC_PER_MSEC);
 created_pressure->data=DISPATCH_MEMORYPRESSURE_CRITICAL;created_pressure->handler();assert(installed_critical);
 created_pressure->data=DISPATCH_MEMORYPRESSURE_WARN;created_pressure->handler();assert(installed_critical);
 created_pressure->data=DISPATCH_MEMORYPRESSURE_NORMAL;created_pressure->handler();assert(!installed_critical);
 puts("PASS valid sample, failures, overflow, host pages, timer, pressure hysteresis");
}
'''

def must(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        diagnostic = (result.stdout + result.stderr).strip()
        encoded = diagnostic.replace('%', '%25').replace('\r', '').replace('\n', '%0A')
        print('::error::ish-memory fixture failed: ' + encoded[-1800:])
        raise SystemExit(result.returncode)
    return result

with tempfile.TemporaryDirectory(prefix='ish-memory-tests-') as temp:
    d=Path(temp)
    (d/'test.cpp').write_text(prefix+'\n'+body+'\n'+suffix)
    compiler=shutil.which('clang++')
    if not compiler: raise SystemExit('clang++ is required')
    compile_cmd=[compiler,'-std=c++17','-fblocks']
    if platform.system() == 'Darwin':
        sdk = must(['xcrun','--sdk','macosx','--show-sdk-path']).stdout.strip()
        compile_cmd += ['-isysroot', sdk]
    must(compile_cmd+[str(d/'test.cpp'),'-o',str(d/'test')])
    if platform.system() != 'Darwin':
        must([str(d/'test')])
        must([str(d/'test'),'no-timer'])
    else:
        print('macOS compile/link passed; runtime mock assertions are covered on Linux.')
print('Memory mocks passed.')
