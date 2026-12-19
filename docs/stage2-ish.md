# stage2-ish · 换引擎到 OpenMinis/ish-arm64（第一步：构建接入）

分支：`stage2-ish`（自 `main` @ `d8ef309158c5cb07a2ef87f9db3455f4ba241c36` 切出，main 未动）

本分支只做**第一步**：把 ish-arm64 以 xcframework 的形式编出来并上传为 CI 产物。
**不链接**进 Runner，也不动 `Arm64TerminalBridge.mm` —— 那是下一步（2.2/2.3）。

---

## 1. 调研摘要：OpenMinis/ish-arm64

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/OpenMinis/ish-arm64`（`ish-app/ish` 的 fork，默认分支 `master`） |
| 固定 commit | `8a61cd5d3a6e226d6a56cfd556123b8658225f69`（2026-12-12，*Merge pull request #58 from OpenMinis/release/ios-1.16*） |
| 语言 / 构建 | C（gnu11）+ meson + ninja；`project('ish','c', default_library=static)` |
| 授权 | LICENSE.md / LICENSE.IOS（fork 自 ish-app/ish） |

### 1.1 meson 目标（`meson.build`）

| 行 | 语句 | 产物 |
| --- | --- | --- |
| 138 | `libish_emu = library('ish_emu', emu_src, …)` | `libish_emu.a`（ARM64 gadget 解释器：`asbestos/guest-arm64/*`、`asbestos/*.c`、`emu/tlb.c`、`emu/arch/arm64/fpu.c`、`kernel/native_offload*.c`、`gadgets-aarch64/*.S`、生成的 `cpu-offsets.h`） |
| 1688 | `libfakefs = library('fakefs', ['fs/fake-db.c','fs/fake-migrate.c','fs/fake-rebuild.c'], dependencies: sqlite3)` | `libfakefs.a` |
| 1792 | `libish = library('ish', src, …)` | `libish.a`（kernel/* 72 个 .c + fs/* + util/* + `platform/darwin.c` + `vdso/arm64` 目标） |
| 1794 | `ish = declare_dependency(link_with: [libish, libish_emu, libfakefs], dependencies: [librt, libm, libdl, threads, sqlite3])` | 链接顺序 |
| 1813/1838 | `executable('ish', ['main.c'], …)` | **仅 `not meson.is_cross_build()`** 时生成；iOS 交叉构建不会编它 |

- 交叉构建只需 `libish.a libish_emu.a libfakefs.a` 三个 ninja 目标。
- `meson_options.txt`：`engine`(asbestos|unicorn, 默认 asbestos)、`kernel`(ish|linux, 默认 ish)、`guest_arch`(x86|arm64, 默认 x86)、`jit`(默认 false)、`jit_emit`、`log_handler`(默认 dprintf；app 用 `nslog`)、`offload_test_symbol/prebuilt`(默认 false)。
- **submodule 不需要**：`.gitmodules` 里的 `deps/libapps`、`deps/libarchive`、`deps/linux` 均不参与 `kernel=ish` 的 arm64 构建。
  - `deps/libarchive` 只被 `tools/meson.build` 里可选的 `fakefsify` CLI 使用（找不到 libarchive 就整段跳过）；
  - `deps/linux` 只在 `-Dkernel=linux` 时用。
  - 所以可以走 codeload tarball（无 submodule）构建。
- `vdso/arm64/meson.build` 用 `clang -target aarch64-linux-gnu -fuse-ld=lld` 生成 `libvdso.so.elf`；找不到编译器时退化为 stub target。CI 的 `llvm@23 + lld@23` 已满足（`clang` 在 PATH 里）。

### 1.2 头文件 / 入口 API

- 头文件就是**仓库源码树的原始布局**（`kernel/*.h`、`fs/*.h`、`util/*.h`、`emu/*.h`、`asbestos/*.h`、`platform/*.h`、`xX_main_Xx.h`…），`include_directories('.')`，没有单独的 include 目录。构建脚本把 `*.h` 按原布局拷进 `build-ish/include/`（不含 deps/tests/benchmark，共 **130** 个）。
- **`app/ISHShellExecutor.h` 存在**（3679 B），公开 API：
  - `+executeCommand:lineCallback:completion:` → `/bin/sh -c <cmd>`，返回 guest pid
  - `+executeExecutable:arguments:environment:lineCallback:completion:`
  - `+executeCommandSync:timeout:lineCallback:`（同步带超时）
  - `+killProcess:withSignal:`
  - 回调 `ISHShellLineCallback(line, isStdErr)` / `ISHShellCompletionCallback(result)`，结果对象含 `exitCode/pid/error/output/errorOutput/duration`。
- `app/ISHShellExecutor.m` 依赖：`kernel/init.h`（`become_new_init_child`）、`kernel/calls.h`（`do_execve`）、`kernel/task.h`（`current/task_start/pid_get_task/send_signal/pids_lock`）、`fs/devices.h`（`adhoc_fd_create`）、`fs/real.h`（`realfs_fdops`）、`AppDelegate.h`（`ProcessExitedNotification`，定义在 `app/AppDelegate.m`）、`LinuxInterop.h`。
- 启动序列（`main.c` / `app/AppDelegate.m`）：
  `ish_set_anon_page_limit()` → `mount_root(&fakefs, <root>/data)` → `become_first_process(); current->thread = pthread_self()` → `FsInitialize()` + mknod `/dev/*`、`do_mount(procfs,devpts)` → `do_execve(...)` → `task_start(current)` → `task_run_current()`；进程退出通知由 `exit_hook`/`die_handler`（AppDelegate）投递 `ProcessExitedNotification`。
- 日志：`-Dlog_handler=nslog` → `kernel/log.c` 的 `LOG_HANDLER_NSLOG` 分支用 `NSLog(CFSTR("%s"), …)`（需要 Foundation/CoreFoundation）。
- 链接面：`sqlite3`（`cc.find_library('sqlite3')`，iOS SDK 的 `libsqlite3.tbd`）、`threads`（darwin 免参）、CoreFoundation/Foundation（nslog）。

---

## 2. 本分支改动

### 2.1 新增 `scripts/build-ish-xcframework.sh`

- 固定 pin：`ISH_ARM64_COMMIT=8a61cd5d3a6e226d6a56cfd556123b8658225f69`；`git init + fetch --depth 1 <sha>`，失败自动退 codeload tarball（实测本沙盒里 `git clone` 被 SSL 掐断，但 `git fetch <sha>` 与 codeload 都通）。
- 交叉文件（每 slice 生成一份）：`host_machine system=darwin / cpu_family=aarch64`，`c_args = ['-arch','arm64','-target','arm64-apple-ios16.0','-isysroot',<iphoneos sdk>]`，`needs_exe_wrapper=true`。
- `meson setup <work>/build/ios <src> --cross-file … -Dguest_arch=arm64 --buildtype=release -Dkernel=ish -Dengine=asbestos -Dlog_handler=nslog -Djit=false`，已配置则 `--reconfigure`（配合 CI 缓存做增量）。
- `ninja libish.a libish_emu.a libfakefs.a`，`lipo -archs` 校验是 arm64 Mach-O。
- 打包：`/usr/bin/libtool -static` 合并三个 .a → `libishcore.a`；`xcodebuild -create-xcframework`（`xcodebuild` 不在时自动跳过，保留 raw .a）；`--simulator` / `ISH_BUILD_SIMULATOR=1` 时可加 `ios-arm64-simulator` slice（默认只 device）。
- 固定产物路径 `$ISH_OUT_DIR`（默认 `<build-kit>/build-ish`，CI 设为 `$GITHUB_WORKSPACE/build-ish`）：

```
build-ish/
  ISHCore.xcframework/            ios-arm64（+ ios-arm64-simulator）slice，Headers = include/
  lib/ios-arm64/libishcore.a      libish.a libish_emu.a libfakefs.a
  include/                        kernel/ fs/ app/ISHShellExecutor.h …（原布局，130 个头文件）
  ish-runtime.env                 KEY=VALUE（commit / slices / ISH_XCFRAMEWORK / ISH_INCLUDE_DIR / ISH_LIB_DIR）
  manifest.json                   commit、slices、各 .a 的 bytes + sha256
```

- 环境变量：`ISH_ARM64_REPO/COMMIT`、`ISH_WORK_DIR`（默认 `~/.cache/operit2-ish-arm64`，含 `src/` 与 `build/{ios,ios-simulator}`）、`ISH_OUT_DIR`、`ISH_DEPLOYMENT_TARGET=16.0`、`ISH_BUILD_SIMULATOR`、`ISH_LOG_HANDLER=nslog`、`ISH_JIT=0`、`ISH_JOBS`、`ISH_CC=clang`、`ISH_LIBTOOL=/usr/bin/libtool`、`ISH_CLEAN=1`、`ISH_SKIP_XCFRAMEWORK=1`。
- 只在 macOS 运行（需要 `xcrun` + iOS SDK）；非 Darwin 直接报错退出。
- 本机用“桩工具链”做过一次全流程 dry-run（uname/xcrun/meson/ninja/lipo/libtool/xcodebuild 打桩）：取源→两 slice→staging→env/manifest 全部跑通，`include/app/ISHShellExecutor.h` 在产物里。

### 2.2 `.github/workflows/build-operit2-complete.yml`

- 新输入：
  - `buildkit_ref`（可选，默认空 → 用 `github.ref_name`，即“在哪个 ref 上 dispatch 就用哪个 build kit”）
  - `ish_engine`（choice：`off`(默认) | `build`）——`build` 才跑 ish 步骤
- `Checkout build kit` 的 `ref:` 改为 `${{ github.event.inputs.buildkit_ref || github.ref_name }}`（main 上 dispatch 仍是 main）。
- `ipa` job 在 “Install toolchain and ldid” 之后新增 4 步（均 `if: github.event.inputs.ish_engine == 'build'`）：
  1. `Cache iSH ARM64 meson build`（actions/cache：`~/.cache/operit2-ish-arm64/{src,build}`，key 含 pin）
  2. `Install meson for iSH ARM64 (stage2)`（`brew install meson`）
  3. `Build iSH ARM64 xcframework (stage2)`（`ISH_OUT_DIR=$GITHUB_WORKSPACE/build-ish`，日志 `diagnostics/ish-build.log`，断言 `libishcore.a/libish*.a` 与 `ISHShellExecutor.h` 存在）
  4. `Upload iSH ARM64 xcframework (stage2)`（artifact `ish-arm64-xcframework-<run_id>`：xcframework + lib + include + env + manifest）
- `Publish release`：`--target` 改为 `$BUILDKIT_REF`，非 main 的构建自动 `--prerelease`，notes 里带上 `buildkit <ref>` 与引擎说明。
- **未改**：链接（Runner target / pbxproj）保持原样；`--notes` 里原先的 “guest NOFILE 8192; vfork+CLONE_PIDFD; arm64 pump budget” 已删（见 2.3）。

### 2.3 `scripts/run-defect-fixes.sh`（规格 2.4）

- `SCRIPTS` 中去掉并注释掉 4 个补丁（文件保留、可 revert 恢复）：
  `operit2-ios-guest-memory-lite.py`、`operit2-ios-guest-rlimit.py`、`operit2-ios-guest-fork.py`、`operit2-ios-guest-pump.py`
- 同步删掉 4 条只对旧解释器成立的断言：
  `grep operit_ios_guest_memory_lite`（Arm64TerminalBridge.mm）、`grep operit_ios_guest_nofile_fix`（resource_limits.cpp）、`grep operit_ios_guest_fork_fix`（syscall_process.cpp）、`grep -q 'case 58:'`（syscalls.cpp）。
- 保留：`operit_ios_sandbox_stage1` 相关断言（stage1 仍会跑，`ORTRunBudget = 250000` 的 regex 不依赖 pump 的 `\d+` 初值）。
- `scripts/audit-pipeline.py` 的 `SKIP` 里给这 4 个脚本加了理由（`spec 2.4 retired: old ARM64 interpreter replaced by OpenMinis/ish-arm64`），audit 仍全绿（40 个脚本全部有归属）。

---

## 3. 触发方式（不自动跑）

Actions → *Build Operit2 iOS16 with fixes and App Group* → Run workflow →
**Use workflow from: `stage2-ish`**，参数：`ish_engine = build`（其余默认）。

等价 CLI：

```bash
gh workflow run build-operit2-complete.yml --repo musnm/Operit2-iOS --ref stage2-ish \
  -f ish_engine=build
```

产物：`ish-arm64-xcframework-<run_id>`（`ISHCore.xcframework` + `lib/` + `include/` + `ish-runtime.env` + `manifest.json`）与原有 IPA。

本地（macOS，需 `xcode-select --install`、`brew install meson ninja llvm@23 lld@23`）：

```bash
bash scripts/build-ish-xcframework.sh                 # 只 device slice
bash scripts/build-ish-xcframework.sh --simulator     # 加 ios-arm64-simulator
ISH_OUT_DIR=/tmp/ish-out bash scripts/build-ish-xcframework.sh --clean
```

---

## 4. 下一步还差什么

1. **链接（2.2/2.3）**：给 Runner target 加 `ISHCore.xcframework`（或 `-lishcore` + `LIBRARY_SEARCH_PATHS=$(OUT)/lib/ios-arm64`），`HEADER_SEARCH_PATHS += $(OUT)/include $(OUT)/include/app`，`OTHER_LDFLAGS += -lsqlite3 -framework CoreFoundation`（`-lc++ -lz -lresolv` 已在）。建议做成幂等 python 补丁脚本（沿用 `prepare-operit2-ios16.py` 风格）在 `Apply defect fixes` 之后执行；编译定义加 `GUEST_ARM64=1`。
2. **运行时接入（方案 A / B）**：
   - A：`ISHShellExecutor.{h,m}` 搬进 Runner，但 `.m` 依赖 `AppDelegate.h`（`ProcessExitedNotification`）与启动序列（`mount_root(&fakefs, root/data)` → `become_first_process` → mknod `/dev` → `do_mount(procfs,devpts)` → `do_execve` → `task_start`），要写一层 ~100 行的 boot glue 并替换 `exit_hook`；
   - B：写 `ish_runtime_shim.mm` 实现 `Arm64TerminalBridge.mm` 用到的 14 个 `ort_arm64_*` 函数（`create/bind/mount_peer/load/run/wait_sources/terminal_open/read/write/resize/signal/close/last_error/destroy`，另有 4 个类型 `ort_arm64_vm/config/result/wait_source`），把 `ort_arm64_run(budget)` 映射到 `task_run_current()` + 唤醒机制。
3. **rootfs**：ish 需要自己的 fakefs 根（`data/` 下有 fakefs sqlite 索引）——把现有 `arm64-rootfs.tar.gz`（Alpine 3.21 aarch64）或 ish 的 rootfs 导入 fakefs（ish-arm64 的 `fs/fake-rebuild.c`/`fakefsify` 或 AppDelegate 的 Roots 流程），并在首次启动时跑。
4. **校验门**：`validate-operit2-ios16.py` 现在会扫所有 Mach-O —— 新链接进来的 `libishcore.a` 成员若带 LC_BUILD_VERSION > 16.0 会直接失败：构建脚本已用 `-target …-ios16.0` 保证；但 `Runner` 的未定义符号检查（`__libcpp_verbose_abort`）仍需关注。
5. **清理**：接入完成后可删 `hosts/common/operit-linux-runtime/backends/arm64` 的构建步骤（`build_arm64_runtime.sh` 的 `liboperit_arm64.a`）与 pbxproj 的 “Build ARM64 Runtime” phase。
