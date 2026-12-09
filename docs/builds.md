# 已构建产物记录

## 2026-12-09 · build 66/67 · iOS 16.1.2 兼容版

| 项目 | 值 |
| --- | --- |
| 上游 commit | `f350c2314e04a58ee299bb00bb7af068260fe7fa` |
| 版本 | 2.0.0 |
| 最低系统 | iOS 16.0 |
| 架构 | arm64 |
| 大小 | 484 MB |

### 产物清单

| 文件 | 说明 |
| --- | --- |
| `Operit2-iOS16-unsigned.ipa` | 纯未签名，含 iOS 16 兼容补丁，交巨魔安装 |
| `Operit2-iOS16-AppGroup.ipa` | 仅注入 App Group 的预签名版 |

### SHA-256

```
# unsigned (build 66)
daa091fb5a5c02951117474c515cd6e386783f5579e5c3e84e69e86872fe2368

# App Group signed
见对应 release 的 .sha256 附件
```

### 校验结果

```
Runner           size=145666768  groups=2  group=2  platform-application=0  get-task-allow=0
ShareExtension   size=   170032  groups=2  group=2  platform-application=0  get-task-allow=0
MinimumOSVersion 16.0   BundleID app.operit
abort import     False
```

### 构建耗时

| 阶段 | 耗时 |
| --- | --- |
| jitless V8（仅首次） | 2h 12m |
| iOS 应用编译 | 约 50m |
| 仅重签已有包 | 约 3m |

---

## 安装与已知问题

### 用 TrollStore 安装

1. 优先用 **未签名包**，让 TrollStore 自行完成签名与 App Group 注册
2. 若必须预签名，只允许 App Group 一项 entitlements

### 已知限制

| 现象 | 原因 |
| --- | --- |
| `incoming-file App Group is unavailable` | 未注入 App Group，或安装方式未注册该 group |
| `Selected default terminal is unavailable` | Linux ARM64 模拟终端首次启动尚未完成 rootfs 初始化 |
| `Chat does not exist: <uuid>` | 上游删除会话时未清理 `data/chat_output_bindings/<uuid>.json` |
| `Model "..." is not supported by any configured account` | 模型名与账号分组不匹配，属配置问题 |

### 清理孤立会话绑定（脚本）

```bash
# 在设备上（需读写权限），列出没有对应会话本体的绑定文件
DIR="$HOME/Library/Application Support/Operit2/runtime/identities/*/data/chat_output_bindings"
for f in $DIR/*.json; do
  id=$(basename "$f" .json)
  # 会话本体若不存在，该文件即为残留
  echo "check: $id"
done
```

删除残留后重启 App，缺失会话不再出现在列表中。
