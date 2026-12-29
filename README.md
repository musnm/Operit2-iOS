# Operit2 iOS 16 构建套件

为 [AAswordman/Operit2](https://github.com/AAswordman/Operit2) `v2.0.0-preview.53` 构建可在 iOS 16.x（实测目标 iPhone15,3 / iOS 16.1.2）安装的未签名 / TrollStore IPA。

当前主线：**stage2-ish**。当前构建：**build 126**（`CFBundleVersion=126`）。

- Release: https://github.com/musnm/Operit2-iOS/releases/tag/operit2-complete-52572106936
- IPA: https://github.com/musnm/Operit2-iOS/releases/download/operit2-complete-52572106936/Operit2-iOS16-complete.ipa
- 构建页: https://github.com/musnm/Operit2-iOS/actions/runs/52572106936
- SHA256: `9774d6b40448c316eb852e4f0e0e7043c4deaec36933894dbef25d2307fec35c`

## 当前状态

- **引擎**：旧的 `liboperit_arm64.a` ARM64 解释器。
- **已移除**：stage2 iSH 引擎替换、JIT、动态内存 governor 及对应构建/链接脚本。它们曾和 ARM64 启动 139 高度相关。
- **动态内存**：旧解释器仍保留设备实测预算：`os_proc_available_memory() - 20%`，低于 256 MB 时回退 512 MB。
- **浮层状态**：回复结束或重新加载后，不再残留“执行中”；持久化的 running 记录会修正为 cancelled。
- **浏览器**：保留 WKWebView JS 异常保护、延迟回调和 fire-and-forget 兜底。

## 目录

```text
.github/workflows/build-operit2-complete.yml   主线 CI
scripts/run-defect-fixes.sh                    补丁总管线（顺序执行 + marker 断言）
scripts/operit2-ios-*.py / fix-operit2-*.py    各类补丁脚本
scripts/*.dart                                 Flutter 侧 UI 源文件（由管线复制进 App）
docs/PATCHES.md                                当前补丁清单
plugins/github_connection/                     可选的 GitHub 连接插件源码
```

## 构建

Workflow：`.github/workflows/build-operit2-complete.yml`

输入参数：

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `source_ref` | 上游 tag / commit，或 `latest` | `v2.0.0-preview.53` |
| `build_number` | 产物 `CFBundleVersion` | `117` |
| `buildkit_ref` | 构建套件 ref | 当前运行 ref |

流程：rootfs（Ubuntu）→ 应用 iOS 16 兼容补丁 → 应用 defect fixes → 构建 iOS ARM64 runtime / Flutter App → 校验实际 `CFBundleVersion` → App Group 签名 → 打包 IPA → 发布 Release。

## 注意

- 不要重新加回 stage2 iSH / JIT / live memory governor，除非先完成真机验证和独立开关。
- 补丁脚本必须通过 `scripts/audit-pipeline.py`，并保证 `run-defect-fixes.sh` 中的 marker 断言存在。
- `platform-application` 等 entitlement 由 `operit2-ios-sandbox-stage1.py` 注入，签名由 `sign-operit2-appgroup.py` 处理。
