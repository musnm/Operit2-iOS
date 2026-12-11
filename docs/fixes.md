# 修复清单与“新版本一键编译”指引

本文件记录 `musnm/Operit2-iOS` 里所有对上游 Operit2 的兼容/缺陷修复，以及上游发新版时的编译方法。
**所有补丁脚本都是幂等的**（已打过会跳过），工作流每次运行会自动全部套用，无需人工重复说明。

---

## 一、编译入口（唯一推荐）

工作流：`.github/workflows/build-operit2-complete.yml`

- 触发方式：Actions → **Build Operit2 iOS16 with fixes and App Group** → Run workflow
- 输入参数：
  | 参数 | 说明 | 默认 |
  | --- | --- | --- |
  | `source_ref` | 上游 `AAswordman/Operit2` 的 commit SHA 或 tag | `f350c2314e04a58ee299bb00bb7af068260fe7fa` |
  | `build_number` | 产物 `CFBundleVersion` | `76` |

**上游发新版时**：把 `source_ref` 填成新版本的 SHA/tag 即可，全部修复脚本自动套用，产物自动发布到 Release。

> 若上游改了被补丁命中的代码（例如 `16.4` 改成别的值、某文件路径变动），对应脚本会**显式报错退出**，不会静默产出坏包；按报错行调整该脚本的匹配串即可。

---

## 二、修复清单（按脚本）

| 脚本 | 修复的缺陷 | 关键点 |
| --- | --- | --- |
| `prepare-operit2-ios16.py` | 16.4 打包在 iOS 16.1.x 启动闪退 | deployment target 16.4→16.0；`c_api.cpp` 补 `__libcpp_verbose_abort` |
| `validate-operit2-ios16.py` | 防止“能编但装上闪退” | 打包前扫描全部 plist/Mach-O 版本与未定义符号 |
| `sign-operit2-appgroup.py` | 分享扩展 App Group 不可用 | 只注入 App Group，**不加** platform-application 等平台权限 |
| `fix-operit2-ui-defects.py` | 对话卡“处理中”、六边形空白 | `MessageProcessingDelegate` 错误态无条件发布 |
| `fix-operit2-hook-timeout.py` | 前置插件超时导致整页转圈/流中断 | `ToolPkgPreHookTimeout` 超时改为跳过继续 |
| `fix-operit2-paste-ios.py` | iOS 图片粘贴失效 | 粘贴菜单弹出时直接读剪贴板 |
| `fix-operit2-stale-chat.py` | 删除会话后角色卡/工作流/扩展空白 | `chatFor` 返回非空回退 + `hasChat` 守卫（保持 strict 模式可编译） |
| `fix-operit2-pasted-text-send.py` | **长文本转 `pasted_text.txt` 后发送丢失正文** | 直发路径把界面显示的 `_attachments` 作为 `attachmentsOverride` 原样发出 |

---

## 三、工作流的固定校验（漏打补丁即失败）

`Apply defect fixes` 步骤会对每个修复检查标记字符串是否存在，缺失即 `exit 1`，从源头杜绝“补丁没生效却照样出包”：

- `operit_ios_hook_timeout_fix`
- `operit_ios_terminal_state_fix`
- `operit_ios_default_terminal_fix`
- `operit_ios_paste_image_fix`
- `operit_ios_stale_chat_fix`
- `operit_ios_pasted_text_send_fix`

另有 `Type-check the patched plugin package` 步骤对 `character_cards` 做 `tsc --noEmit`，插件类型不过即失败。

---

## 四、产物

每次成功构建自动发布 Release：
- 产物：`Operit2-iOS16-complete.ipa`（约 484 MB，最低 iOS 16.0）
- 附 `.sha256`
- Tag：`operit2-complete-<run_id>`

安装：TrollStore 直接装未签名/已注入 App Group 的包即可。
