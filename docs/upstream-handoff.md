# 上游合入说明（iOS 兼容与缺陷修复）

基线：`AAswordman/Operit2 @ f350c2314e04a58ee299bb00bb7af068260fe7fa`
所有补丁均为 **幂等脚本**（已打过会跳过；上游代码形状变化会显式报错，不会静默产出坏包）。
只影响 iOS 分支；Android（proot）路径未改动。

应用顺序（在仓库根目录执行）：

```bash
python3 scripts/prepare-operit2-ios16.py
python3 scripts/fix-operit2-ui-defects.py
python3 scripts/fix-operit2-hook-timeout.py
python3 scripts/fix-operit2-paste-ios.py
python3 scripts/fix-operit2-stale-chat.py
python3 scripts/fix-operit2-pasted-text-send.py
python3 scripts/fix-operit2-device-surface.py     # 会链式调用 terminal-env → clipboard-button → guest-memory → browser-safe-js
```

---

## 1. iOS 16 兼容（不改就闪退）

| 项 | 内容 |
|---|---|
| 现象 | 16.4 编译的包在 iOS 16.1.x 启动即崩（DYLD 缺 `__libcpp_verbose_abort`） |
| 根因 | deployment target 写死 16.4；libc++ 该符号 16.4 才有 |
| 改动 | `Podfile` / `project.pbxproj` / `AppFrameworkInfo.plist` / `build_arm64_runtime.sh` 16.4→16.0；`hosts/ios/linux-runtime/src/api/c_api.cpp` 增加 `std::__1::__libcpp_verbose_abort` 本地实现 |
| 校验 | `validate-operit2-ios16.py` 扫描所有 Mach-O/plist 版本与未定义符号，超出即失败 |

## 2. `sign-operit2-appgroup.py`：App Group

只注入 `group.app.operit.incoming` 三项 entitlements；**不要**加 `platform-application` / `get-task-allow` / `run-unsigned-code` 等平台权限（会导致 launchd 拒绝启动、且无崩溃日志）。

## 3. 终端不可用 / 切换无效（含 roothide）

| 项 | 内容 |
|---|---|
| 现象 | `COMMAND_ERROR: Selected default terminal is unavailable`；切换默认档不生效 |
| 根因 1 | `hosts/ios/src/terminal.rs` 只探测 `/bin/sh`；rootless / roothide 的 shell 在随机 `.jbroot-*` 或 `/var/jb` 下，判成不可用 |
| 根因 2 | 不可用档仍留在列表里，选中后被拒或回退，表现为“切换不了” |
| 改动 | 1）`IosTerminalHost` 增加环境探测：`OPERIT_JBROOT/MINIS_JBROOT/JBROOT` → `DYLD_INSERT_LIBRARIES` 里的 `.jbroot*` → 扫描容器目录 `.jbroot*` → `/var/jb`、`/private/preboot/jb`、`/`；在 `usr/bin/sh`、`bin/sh`、bash、zsh 中实际 probe（含/不含 controlling-TTY），并注入 `<root>/usr/lib` 到 `DYLD_LIBRARY_PATH`。2）`ProfileTerminalHost::settings()` 只保留本机可启动的内置档并修正默认档。 |
| 脚本 | `fix-operit2-terminal-env.py` |

## 4. 长文本粘贴发送丢正文

| 项 | 内容 |
|---|---|
| 现象 | `pasted_text.txt` 芯片可见，发送后模型只收到短文本 |
| 根因 | 直发路径未带上界面显示的附件，Core 重新读取时列表已为空 |
| 改动 | `AIChatScreen._sendMessageAfterNextFrame` 把 `_attachments` 作为 `attachmentsOverride` 显式传给 `sendUserMessage`，发送成功后清空 composer |
| 脚本 | `fix-operit2-pasted-text-send.py` |

## 5. 图片粘贴（iOS 系统菜单不提供）

| 项 | 内容 |
|---|---|
| 现象 | 长按输入框无法粘贴图片 |
| 根因 | iOS 对 Flutter 文本框的系统编辑菜单不含“粘贴图片”，任何依赖菜单回调的方案都不触发 |
| 改动 | 附件“+”菜单新增「粘贴图片」，直接读 `UIPasteboard` 并走既有 `onPasteImages`；原生侧补 `watchClipboardImages` 通道（`UIPasteboard.changedNotification`）作为补充触发 |
| 脚本 | `fix-operit2-clipboard-button.py`、`fix-operit2-paste-ios.py` |

## 6. 设备界面报错泄露内部路径

| 项 | 内容 |
|---|---|
| 现象 | 选择设备界面 / 全屏“主屏幕·接管”显示 `INTERNAL_ERROR: This device has no system UI provider` + `/operit/...` 路径 |
| 根因 | iOS 无 `UiAutomationHost`（平台限制），UI 直接渲染原始错误 |
| 改动 | `DeviceSurfaceController` 统一 `describeDeviceSurfaceError`：能力缺失转中文说明，其它错误剔除 `Rust error location` 与 `/operit/` 行；`WorkspaceArtifactPickerStatus` 增加 `unsupportedHint` |
| 脚本 | `fix-operit2-device-surface.py` |

## 7. 前置插件超时中断流 / 卡“处理中”

| 项 | 内容 |
|---|---|
| 现象 | 所有页面转圈；日志 `ToolPkgHookTimeout ... receive.stream.failed` |
| 改动 | `ToolPkgPreHookTimeout` 超时改为跳过继续；`MessageProcessingDelegate` 错误态无条件发布 |
| 脚本 | `fix-operit2-hook-timeout.py`、`fix-operit2-ui-defects.py` |

## 8. 已删会话导致插件页空白

| 项 | 内容 |
|---|---|
| 现象 | 删会话后角色卡/工作流/扩展页空白转圈；`chatFor` 抛 “The conversation no longer exists” |
| 改动 | `character_cards/src/ui-sidebar-native.ts`：`chatFor` 返回非空回退 + `hasChat()` 守卫（保持 strict 模式可编译） |
| 脚本 | `fix-operit2-stale-chat.py` |

## 9. 终端默认配置锁死

| 项 | 内容 |
|---|---|
| 现象 | 切换默认终端无效（`_busy` 未复位） |
| 改动 | `TerminalProfilesSettings` 先清锁 + `try/finally` 复位 |
| 脚本 | `fix-operit2-ui-defects.py` |

## 10. **iOS 内置 Linux 终端内存上限写死 512MB**

| 项 | 内容 |
|---|---|
| 现象 | 任何设备 `/proc/meminfo` 恒为 `524288 kB`；大任务报 `guest resident memory limit exceeded` |
| 根因 | `apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm` 写死 `config.resident_memory_limit = 512ULL*1024*1024`；`/proc/meminfo` 输出 `Memory::limit()` |
| 改动 | C++：`Memory::limit_` 改原子并可运行时设置；`Machine` 暴露 setter；C API 增加 `ort_arm64_set_memory_limit` / `ort_arm64_resident_memory`。ObjC：VM 创建时按 `os_proc_available_memory()*0.8` 计算上限（页对齐）；创建后、首次 `ort_arm64_load` 前启动 250ms `dispatch_source` 调度器 + `DISPATCH_SOURCE_TYPE_MEMORYPRESSURE`；`<15%` 降到 50%，`<10%` 或 2s 无 feed 置 0（fail-closed），压力解除自动放开。 |
| 涉及文件 | `hosts/ios/linux-runtime/src/memory/address_space.h`、`src/runtime/machine.{h,cpp}`、`include/operit/arm64_runtime.h`、`src/api/c_api.cpp`、`apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm` |
| 脚本 | `operit2-ios-guest-memory.py` |

## 11. **iOS 浏览器 FWFEvaluateJavaScriptError / Zone 未捕获**

| 项 | 内容 |
|---|---|
| 现象 | `PlatformException(FWFEvaluateJavaScriptError ...)`；`RuntimeBrowserOwner._configureTab` 的 `onPageStarted` 注入抛出且无人接 |
| 根因 | 裸 `runJavaScript` + fire-and-forget + iOS 主 frame 未就绪即注入 |
| 改动 | `RuntimeBrowserOwner.dart`：新增 `_safeRunJavaScript`（仅吞 `FWFEvaluateJavaScriptError`，其余记 `ClientLogger.w`；可要求 frame 就绪）；`stopCurrentLoad`、blob 下载、chrome hooks、desktop viewport、downloads 回调全部改走它；`onPageStarted` 的注入与 chrome hooks 改 `unawaited(...catchError)`；documentStart 注入在 frame 未就绪时记录并在 `onPageFinished` 重试（`_deferredDocumentStart`）；`addDocumentStartJavaScript` 与频道注册级联加 try/catch。 |
| 建议 | 维持 `webview_all`，无需更换 `flutter_inappwebview`（问题在调用层，不在引擎） |
| 脚本 | `operit2-ios-browser-safe-js.py` |

---

## 推荐给上游的合入方式

1. 先合 1、2（否则 iOS 16 设备装不上）。
2. 再合 3、5、10、11（终端与浏览器是用户可见缺陷）。
3. 其余（4、6、7、8、9）按缺陷单逐条合。

每个脚本开头都有注释写明现象、根因、改动点与上游文件，可直接作为 patch 说明使用。