# 工作流说明

仓库里有多个工作流，是历次迭代留下的。**只维护一条主线**，其余仅作历史记录。

## 主线（唯一需要使用的）

### `build-operit2-complete.yml`

一次产出**完整可用**的 IPA，包含全部能力：

| 能力 | 说明 |
| --- | --- |
| iOS 16.0 兼容 | 降 deployment target + libc++ 兼容符号 |
| 处理中卡死修复 | 失败时无条件发布终态 |
| 终端配置切换修复 | 解除 busy 锁 |
| 图片粘贴修复 | 接受所有粘贴来源 |
| App Group | `group.app.operit.incoming`，ldid 签名 |

产物：`Operit2-iOS16-complete.ipa`

用法：Actions → Build Operit2 iOS16 with fixes and App Group → Run workflow。无参数。

## 历史工作流（不要用于新版本）

| 文件 | 产物能力 | 状态 |
| --- | --- | --- |
| `build-operit2-ios16.yml` | 仅 iOS16 兼容 | 已被主线取代 |
| `build-operit2-fixed.yml` | 兼容 + 三处修复，**无 App Group** | 已被主线取代 |
| `thought-injection.yml` | 无关 | 保留 |

## 为什么会出现多个版本

早期为了快速定位问题，每次改动都新建一个工作流，导致产物能力分散：
有的包有修复但没有 App Group，有的包有 App Group 但没修复。
`build-operit2-complete.yml` 是合并后的唯一版本，后续改动**只在这个文件上增量修改**，不再新建。

## 产物对照

| 文件 | 有修复 | 有 App Group | 建议 |
| --- | --- | --- | --- |
| `Operit2-iOS16-complete.ipa` | ✅ | ✅ | **用这个** |
| `Operit2-iOS16-fixed.ipa` | ✅ | ❌ | 会弹 App Group 错误 |
| `Operit2-iOS16-TrollStore.ipa` | ❌ | ✅ | 旧 bug 还在 |
| `Operit2-iOS16-unsigned.ipa` | ❌ | ❌ | 仅兼容验证用 |

## 下载提示

release 资产约 484 MB，浏览器下载失败时可：
- 断点续传：`curl -C - -L <url> -o file.ipk`
- 或直接在该 release 页右键另存

下载后务必核对同名 `.sha256` 文件。
