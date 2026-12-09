# GitHub 连接

给 Operit2 接上 GitHub 账号，让 AI 能直接读写仓库。

移植自 `minis-mod-kit` 的 `15-github-connection`，按 Operit2 v2 插件运行时重写为 TypeScript 工具包。

## 能力

| 工具 | 作用 |
| --- | --- |
| `github_whoami` | 验证令牌，返回账号与权限范围 |
| `github_list_repos` | 列出自己的仓库或他人公开仓库 |
| `github_get_repo` | 仓库元数据 |
| `github_list_files` | 列出目录 |
| `github_read_file` | 读取文件原文 |
| `github_write_file` | 创建或更新文件并提交 |
| `github_delete_file` | 删除文件并提交 |
| `github_list_commits` | 提交历史 |
| `github_create_branch` | 建分支 |
| `github_list_issues` | 列出 Issue |
| `github_create_issue` | 新建 Issue |
| `github_comment_issue` | 评论 Issue / PR |
| `github_search` | 搜索仓库/代码/Issue/提交/用户 |
| `github_api` | 通用 REST 调用（PR 合并、关闭 Issue 等） |

## 设置

1. 打开「工具包 → GitHub 连接」
2. 填入 Personal Access Token
3. 点验证，显示账号名即成功

**Token 权限建议**（Fine-grained token）：

| 用途 | 需要的权限 |
| --- | --- |
| 只读 | `Contents: Read`、`Metadata: Read` |
| 读写文件 | `Contents: Read and write` |
| 管理 Issue | `Issues: Read and write` |

经典 token 勾选 `repo` 即可。

## 安全边界

- 令牌存在插件私有配置里，**不进入对话上下文**，模型看不到明文
- 所有请求强制发往 `https://api.github.com`，代码里有 host 白名单，令牌不会被打到别的域名
- 令牌格式在保存时校验前缀（`ghp_` / `github_pat_` 等），减少误贴

## 构建

```bash
cd plugins/github_connection
npm install typescript@5.9.3 --no-save
npx tsc
```

产物在 `dist/`，把整个目录拷进 Operit2 的插件目录即可。

## 已知限制

- 未实现自动分页，单次最多 100 条
- 未处理速率限制重试（超出时 GitHub 返回 403，会直接报错）
- 未做 ETag 条件请求，并发写同一文件可能触发冲突
