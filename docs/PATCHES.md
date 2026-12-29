# 当前补丁清单

主入口：`scripts/run-defect-fixes.sh`。每个脚本都必须由管线或 workflow 引用，否则被 `audit-pipeline.py` 报出。

## 构建与兼容

- `prepare-operit2-ios16.py`：把 deployment target / libc++ 符号兼容降到 iOS 16。
- `validate-operit2-ios16.py`：打包前扫描 Mach-O / plist 最低系统版本。
- `sign-operit2-appgroup.py`：只注入 App Group 等安全 entitlement 并签名。
- `test-selective-minis.py`：Selective Minis 补丁回归测试。
- `audit-pipeline.py`：检查补丁脚本是否接入管线。

## 终端与 Shell

- `fix-operit2-terminal-env.py`：roothide / rootless 环境探测、终端 profile 过滤。
- `operit2-ios-roothide-jbroot-env.py`：启动时导出 `OPERIT_JBROOT`。
- `operit2-ios-native-shell-probe.py`：保留探测成功的 PTY 配置并优先发现越狱根 shell。
- `operit2-ios-terminal-close-idempotent.py`：关闭终端幂等。
- `operit2-ios-terminal-env-ui.py`：设置页显示实际终端环境探测信息。
- `operit2-ios-terminal-system-profile.py`：启用 iOS system shell profile。
- `operit2-ios-sandbox-stage1.py` / `-fix.py`：单线程执行、safepoint 4096、run budget 250k、entitlements、`CFFIXED_USER_HOME`。
- `operit2-ios-legacy-memory-budget.py`：旧解释器按 `os_proc_available_memory()` 计算 resident budget。

## 聊天 / UI / 工具

- `fix-operit2-ui-defects.py`：处理中状态复位、终端默认配置切换等。
- `fix-operit2-hook-timeout.py`：插件 pre-hook 超时不再中断整轮。
- `fix-operit2-paste-ios.py`、`fix-operit2-pasted-text-send.py`、`fix-operit2-clipboard-button.py`、`operit2-ios-paste-any.py`、`operit2-ios-paste-native.py`：图片 / 长文本粘贴。
- `fix-operit2-stale-chat.py`：删除会话后插件页不再空白。
- `fix-operit2-device-surface.py`、`operit2-ios-device-surface-hint-fix.py`：设备界面错误提示。
- `operit2-ios-presentation.py`：Presentation V1 注入，避免红屏。
- `operit2-ios-execution-overlay.py`：移除工作区全屏执行浮层，保留 marker。
- `operit2-ios-browser-safe-js.py`：WKWebView JS 异常与延迟调用保护。
- `operit2-ios-globguard.py`：防止旧补丁递归扫描脚本链。
- `operit2-ios-selective-minis.py`：Claude 缓存预算、IncomingFileStore 的 App Group 回退。
- `operit2-ios-tool-param-tolerant.py`：工具参数容错、默认终端 cwd。

### Tool feed / 浮层

- `operit2-ios-tool-feed.py`：安装 `ToolCallFeed` / `ToolLiveBar`。
- `operit2-ios-tool-sheet.py`：安装 `ToolLiveSheet`。
- `operit2-ios-tool-feed-bridge.py`：工具调用 -> feed 桥。
- `operit2-ios-tool-feed-structured.py`：从结构化消息渲染器喂状态。
- `operit2-ios-tool-feed-persist.py`：会话内保留记录。
- `operit2-ios-tool-feed-history.py`：从历史恢复。
- `operit2-ios-tool-feed-disk.py`：落盘缓存、删除会话时清理。
- `operit2-ios-tool-live-wire.py`：把 live bar 插到输入框上方。
- `operit2-ios-tool-feed-stale-running.py`：回复结束后清理 stale running，修正浮层“执行中”。

Dart 源文件：`ToolCallFeed.dart`、`ToolCallFeedBridge.dart`、`ToolFeedPersistence.dart`、`ToolLiveBar.dart`、`ToolLiveSheet.dart`、`ExecutionStatusOverlay.dart`。

## 已移除

- stage2 iSH 引擎替换：`build-ish-xcframework.sh`、`patch-ios-ish-link.py`、`ish_runtime_shim.mm`、memory governor、JIT 开关和测试脚本。
- 旧解释器时代补丁和已被替代的粘贴脚本。
