# Operit2 iOS 兼容编译方案

为 **AAswordman/Operit2** 构建能在 **iOS 16.x**（低至 16.0）设备上运行的 IPA，并附带可选的增强插件。

上游默认按 `iOS 16.4` 编译，装上后在 16.1.x 设备上**启动即闪退**。本仓库记录完整兼容方案、踩坑过程，以及一键编译工作流。

---

## 目录

| 路径 | 内容 |
| --- | --- |
| `README.md` | 编译方案与问题分析（本文） |
| `docs/builds.md` | 产物清单、哈希、已知问题 |
| `scripts/` | iOS 16 兼容补丁、校验、签名脚本 |
| `.github/workflows/` | 一键编译工作流 |
| `plugins/github_connection/` | **GitHub 连接插件**（AI 可直接读写仓库） |

---

## 一、结果速览

| 项目 | 值 |
| --- | --- |
| 上游仓库 | `AAswordman/Operit2` |
| 已验证提交 | `f350c2314e04a58ee299bb00bb7af068260fe7fa` |
| 目标设备 | iPhone15,3 / iOS 16.1.2 |
| 产物最低系统 | **iOS 16.0** |
| 产物大小 | ≈ 484 MB（arm64，含 382 MB rootfs） |
| Bundle ID | `app.operit` |

---

## 二、为什么原版会闪退

实机崩溃日志（`Runner-2026-12-08-194328.ips`）：

```json
"termination": {
  "namespace": "DYLD",
  "indicator": "Symbol missing",
  "reasons": [
    "Symbol not found: __ZNSt3__122__libcpp_verbose_abortEPKcz",
    "Referenced from: Runner.app/Runner (built for iOS 16.4 which is newer than running OS)",
    "Expected in: /usr/lib/libc++.1.dylib"
  ]
}
```

两个独立问题叠加：

1. **最低系统版本过高**
   `Podfile`、`project.pbxproj`、`AppFrameworkInfo.plist`、`build_arm64_runtime.sh` 全部写死 `16.4`。

2. **libc++ 符号版本不匹配**
   二进制引用了 `std::__1::__libcpp_verbose_abort`，该符号由 **iOS 16.4 起**的 libc++ 提供。16.1.2 系统库里没有，dyld 直接终止进程。

---

## 三、兼容补丁（`scripts/prepare-operit2-ios16.py`）

构建前在源码树中就地修改，不改上游仓库：

| 文件 | 修改 |
| --- | --- |
| `apps/flutter/app/ios/Runner.xcodeproj/project.pbxproj` | `IPHONEOS_DEPLOYMENT_TARGET = 16.4` → `16.0` |
| `apps/flutter/app/ios/Podfile` | `platform :ios, '16.4'` → `'16.0'`，post_install 同步 |
| `apps/flutter/app/ios/Flutter/AppFrameworkInfo.plist` | `MinimumOSVersion` 16.4 → 16.0 |
| `apps/flutter/app/ios/build_arm64_runtime.sh` | 运行时回退默认值 16.4 → 16.0 |
| `hosts/ios/linux-runtime/src/api/c_api.cpp` | 追加 `std::__1::__libcpp_verbose_abort` 的本地实现 |

**关键的那段 C++**：

```cpp
#if defined(__APPLE__)
// operit_ios16_libcpp_compat: preserve fatal diagnostic + abort semantics.
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
namespace std { inline namespace __1 {
__attribute__((visibility("default"), noreturn))
void __libcpp_verbose_abort(const char* format, ...) {
    va_list args;
    va_start(args, format);
    vfprintf(stderr, format, args);
    va_end(args);
    abort();
}
} }
#endif
```

放在 `c_api.cpp` 而不是独立文件，是因为 **`c_api.cpp` 必然被链接进 Runner**，避免静态库成员被 dead-strip 掉。

---

## 四、打包前的硬性校验（`scripts/validate-operit2-ios16.py`）

打包前逐项扫描，任何一项不满足直接失败，杜绝"看起来能编但装上闪退"：

- 遍历 `Runner.app` 下**所有 Mach-O**，解析 `LC_BUILD_VERSION` / `LC_VERSION_MIN_IPHONEOS`，任何高于目标版本即失败
- 遍历**所有 `Info.plist` / `AppFrameworkInfo.plist`** 的 `MinimumOSVersion`
- 检查 `Runner` 的未定义符号中**不得再出现** `__ZNSt3__122__libcpp_verbose_abortEPKcz`

实测结果：36 个 plist、23 个 Mach-O 全部 ≤ 16.1.2，最高 16.0。

---

## 五、App Group 与巨魔签名

Operit2 的分享扩展依赖 App Group `group.app.operit.incoming`。**未签名包内该 entitlements 出现次数为 0**，系统不会建立共享容器，App 会报：

```
无法接收附件: PlatformException(INCOMING_FILE_FAILED,
The Operit2 incoming-file App Group is unavailable., null, null)
```

### 正确做法

只注入 **App Group 一项**（`scripts/sign-operit2-appgroup.py`）：

```xml
<key>application-identifier</key><string>8KLRN8Q2NA.app.operit</string>
<key>com.apple.developer.team-identifier</key><string>8KLRN8Q2NA</string>
<key>com.apple.security.application-groups</key>
<array><string>group.app.operit.incoming</string></array>
```

### ⚠️ 致命错误（已踩过）

曾尝试额外注入以下字段，导致**点开即闪退、且不产生崩溃日志**：

| 字段 | 后果 |
| --- | --- |
| `platform-application` | 平台级权限，普通 App 声明后 launchd 直接拒绝启动 |
| `get-task-allow` | 需要证书匹配，裸签名带上导致校验失败 |
| `run-unsigned-code` | 高危平台权限，被拒 |
| `dynamic-codesigning` | JIT 类平台权限，需受信任签名 |
| `com.apple.private.cs.debugger` | 私有调试权限，被拒 |

**结论：只写 App Group，其余一律不加。**

### 签名方式选择

- **交给巨魔安装（推荐）**：直接用未签名包，TrollStore 安装时自行完成签名与注册
- **需要预签名**：用 `ldid -S<entitlements>`，且必须通过 `ldid -e` 回读确认

---

## 六、构建流程要点

### 环境

| 组件 | 版本 |
| --- | --- |
| macOS runner | `macos-15`（arm64，有 `llvm@23`） |
| Flutter | FVM 4.3.0 + 上游 pin 的 `flutter-ohos 3.41.10-ohos-0.0.2-beta.operit.16` |
| Rust | 1.95.0 + `aarch64-apple-ios` |
| LLVM / LLD | `llvm@23` / `lld@23`（brew） |
| V8 | 上游脚本源码构建 jitless 版 |

### 步骤

1. 检出上游固定 commit
2. 拉取 `scripts/` 下的补丁脚本
3. 应用 iOS 16 兼容补丁
4. 复用已构建的 rootfs 产物（`operit2-rootfs-*.tar.gz`，382 MB）
5. 安装 FVM / Flutter / Rust / llvm@23 / lld@23
6. 准备 jitless V8（**首次约 2 小时，之后走缓存**）
7. 构建 iOS ARM64 运行库
8. 构建 Flutter 应用（`--no-codesign`）
9. **兼容性校验**
10. 打包 `Payload/Runner.app` → IPA
11. （可选）注入 App Group 并 ldid 签名

---

## 七、踩过的坑

| 问题 | 现象 | 解决 |
| --- | --- | --- |
| `macos-15` 排队 | `job was not acquired by Runner` | 换 `macos-15-intel`；但 Intel 池**没有 `llvm@23`**，只能编译用 arm64、签名用 intel |
| 短 SHA 当 ref | `actions/checkout` 失败 | 用完整 40 位 SHA，或 curl 直接取脚本 |
| V8 缓存键失效 | `Cache not found` | 不要用 `fail-on-cache-miss`，改 `restore-keys` 前缀匹配 |
| 重签 Flutter 框架 | ldid 报错退出 | **只签 Runner 和 ShareExtension**，不碰已带 Apple 签名的 framework |
| 注入平台权限 | 点开即闪退、无崩溃日志 | 只写 App Group |
| 运行中读日志 | `BlobNotFound` | 等步骤结束再读，或读 check-run annotations |

### 耗时参考

- V8 源码构建：**约 2 小时 12 分**（仅首次）
- iOS 应用编译：**约 50 分钟**
- 仅重签已有 IPA：**约 3 分钟**

---

## 八、给上游发新版本时怎么用

1. 取上游新的 commit SHA
2. 打开 [Actions](https://github.com/musnm/Operit2-iOS/actions/workflows/build-operit2-ios16.yml) → Run workflow
3. 填 `source_ref`（新 commit）、`build_number`
4. 等产物，校验通过后用巨魔安装

如果上游把 `16.4` 改成别的值、或 `c_api.cpp` 路径变动，补丁脚本会**显式报错**（不是静默失败），按提示调整即可。

---

## 九、增强插件

### GitHub 连接（`plugins/github_connection/`）

让 AI 直接操作 GitHub：读仓库、提文件、建分支、管 Issue。

移植自 `minis-mod-kit` 的 `15-github-connection`，按 Operit2 v2 插件规范重写为 TypeScript。

**14 个工具**：`whoami`、`list_repos`、`get_repo`、`list_files`、`read_file`、`write_file`、`delete_file`、`list_commits`、`create_branch`、`list_issues`、`create_issue`、`comment_issue`、`search`、`api`

**安全**：令牌存在插件私有配置，不进对话上下文；请求强制发往 `api.github.com`，有 host 白名单。

详见 [`plugins/github_connection/README.md`](plugins/github_connection/README.md)。

---

## 十、已知限制

- **分享扩展跨进程传文件**：必须有真实 App Group 容器。签名注入只是必要条件，能否建立容器还取决于安装方式（巨魔安装时注册）
- **Linux ARM64 模拟终端**：首次启动需解压 rootfs 初始化，界面显示的配置项在初始化完成前不可用
- **删除会话残留**：上游删会话时未清理 `data/chat_output_bindings/<chat-id>.json`，遗留文件会导致列表显示已删除会话并报 `Chat does not exist`

---

## 许可

上游 Operit2 遵循其自身许可（GPL-3.0）。本仓库的补丁脚本与插件为独立实现。
