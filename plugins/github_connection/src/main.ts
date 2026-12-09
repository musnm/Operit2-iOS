/* METADATA
{
    "api_version": "2.0.0",
    "name": "github_connection",
    "display_name": {"zh": "GitHub 连接", "en": "GitHub Connection"},
    "description": {
        "zh": "连接 GitHub 账号。先设置 Personal Access Token，之后 AI 可以直接读取仓库、提交文件、创建分支、管理 Issue 和 PR。",
        "en": "Connect a GitHub account. Set a personal access token, then the AI can read repositories, commit files, create branches and manage issues and pull requests."
    },
    "category": "Utility",
    "enabledByDefault": false,
    "tools": [
        {
            "name": "github_whoami",
            "display": {"label": {"zh": "查看 GitHub 账号", "en": "GitHub account"}},
            "description": {"zh": "验证令牌并返回当前登录的 GitHub 账号信息与令牌权限范围。", "en": "Verify the token and return the signed-in GitHub account and token scopes."},
            "parameters": []
        },
        {
            "name": "github_list_repos",
            "display": {"label": {"zh": "列出仓库", "en": "List repositories"}, "targetParameter": "owner"},
            "description": {"zh": "列出账号自己的仓库，或指定用户的公开仓库。", "en": "List your own repositories, or another user's public repositories."},
            "parameters": [
                {"name": "owner", "description": {"zh": "可选：用户名，留空则列出自己的", "en": "Optional: user name; empty means your own"}, "type": "string", "required": false},
                {"name": "limit", "description": {"zh": "返回条数，默认 30，最大 100", "en": "Result count, default 30, max 100"}, "type": "number", "required": false}
            ]
        },
        {
            "name": "github_get_repo",
            "display": {"label": {"zh": "仓库信息", "en": "Repository info"}, "targetParameter": "repo"},
            "description": {"zh": "读取单个仓库的元数据：默认分支、描述、星标、语言等。", "en": "Read one repository's metadata: default branch, description, stars, language."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名，格式 owner/name", "en": "Repository full name, owner/name"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "github_list_files",
            "display": {"label": {"zh": "列出目录", "en": "List files"}, "targetParameter": "path"},
            "description": {"zh": "列出仓库中某个目录的文件与子目录。", "en": "List files and subdirectories of a directory in the repository."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "path", "description": {"zh": "目录路径，留空为仓库根目录", "en": "Directory path; empty means repository root"}, "type": "string", "required": false},
                {"name": "ref", "description": {"zh": "可选：分支或 commit", "en": "Optional: branch or commit"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_read_file",
            "display": {"label": {"zh": "读取文件", "en": "Read file"}, "targetParameter": "path"},
            "description": {"zh": "读取仓库中一个文件的原始文本内容。", "en": "Read the raw text content of one file in the repository."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "path", "description": {"zh": "文件路径", "en": "File path"}, "type": "string", "required": true},
                {"name": "ref", "description": {"zh": "可选：分支或 commit", "en": "Optional: branch or commit"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_write_file",
            "display": {"label": {"zh": "写入文件", "en": "Write file"}, "targetParameter": "path"},
            "description": {"zh": "创建或更新仓库中的文件并提交。已存在的文件会自动带上其 SHA。", "en": "Create or update a file and commit it. Existing files automatically include their SHA."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "path", "description": {"zh": "文件路径", "en": "File path"}, "type": "string", "required": true},
                {"name": "content", "description": {"zh": "完整文件内容", "en": "Full file content"}, "type": "string", "required": true},
                {"name": "message", "description": {"zh": "提交信息", "en": "Commit message"}, "type": "string", "required": false},
                {"name": "branch", "description": {"zh": "可选：目标分支", "en": "Optional: target branch"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_delete_file",
            "display": {"label": {"zh": "删除文件", "en": "Delete file"}, "targetParameter": "path"},
            "description": {"zh": "删除仓库中的一个文件并提交。", "en": "Delete one file in the repository and commit it."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "path", "description": {"zh": "文件路径", "en": "File path"}, "type": "string", "required": true},
                {"name": "message", "description": {"zh": "提交信息", "en": "Commit message"}, "type": "string", "required": false},
                {"name": "branch", "description": {"zh": "可选：目标分支", "en": "Optional: target branch"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_list_commits",
            "display": {"label": {"zh": "提交历史", "en": "Commits"}, "targetParameter": "repo"},
            "description": {"zh": "列出仓库的提交历史。", "en": "List the commit history of a repository."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "branch", "description": {"zh": "可选：分支或 commit", "en": "Optional: branch or commit"}, "type": "string", "required": false},
                {"name": "limit", "description": {"zh": "返回条数，默认 30", "en": "Result count, default 30"}, "type": "number", "required": false}
            ]
        },
        {
            "name": "github_create_branch",
            "display": {"label": {"zh": "创建分支", "en": "Create branch"}, "targetParameter": "branch"},
            "description": {"zh": "从某个已有分支或默认分支创建新分支。", "en": "Create a new branch from an existing branch or the default branch."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "branch", "description": {"zh": "新分支名", "en": "New branch name"}, "type": "string", "required": true},
                {"name": "from", "description": {"zh": "可选：源分支，留空用默认分支", "en": "Optional: source branch; empty uses default"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_list_issues",
            "display": {"label": {"zh": "列出 Issue", "en": "List issues"}, "targetParameter": "repo"},
            "description": {"zh": "列出仓库的 Issue。", "en": "List issues of a repository."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "state", "description": {"zh": "状态：open / closed / all，默认 open", "en": "State: open / closed / all, default open"}, "type": "string", "required": false},
                {"name": "limit", "description": {"zh": "返回条数，默认 30", "en": "Result count, default 30"}, "type": "number", "required": false}
            ]
        },
        {
            "name": "github_create_issue",
            "display": {"label": {"zh": "新建 Issue", "en": "Create issue"}, "targetParameter": "title"},
            "description": {"zh": "在仓库中新建一个 Issue。", "en": "Create a new issue in a repository."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "title", "description": {"zh": "标题", "en": "Title"}, "type": "string", "required": true},
                {"name": "body", "description": {"zh": "正文", "en": "Body"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "github_comment_issue",
            "display": {"label": {"zh": "评论 Issue", "en": "Comment issue"}, "targetParameter": "repo"},
            "description": {"zh": "给指定 Issue 或 PR 添加评论。", "en": "Add a comment to an issue or pull request."},
            "parameters": [
                {"name": "repo", "description": {"zh": "仓库全名 owner/name", "en": "Repository full name owner/name"}, "type": "string", "required": true},
                {"name": "number", "description": {"zh": "Issue 或 PR 编号", "en": "Issue or PR number"}, "type": "number", "required": true},
                {"name": "body", "description": {"zh": "评论内容", "en": "Comment body"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "github_search",
            "display": {"label": {"zh": "搜索", "en": "Search"}, "targetParameter": "query"},
            "description": {"zh": "在 GitHub 上搜索仓库、代码、Issue、提交或用户。", "en": "Search GitHub for repositories, code, issues, commits or users."},
            "parameters": [
                {"name": "query", "description": {"zh": "搜索关键词，支持 GitHub 限定语法", "en": "Search query, supports GitHub qualifiers"}, "type": "string", "required": true},
                {"name": "kind", "description": {"zh": "类型：repositories / code / issues / commits / users", "en": "Kind: repositories / code / issues / commits / users"}, "type": "string", "required": false},
                {"name": "limit", "description": {"zh": "返回条数，默认 30", "en": "Result count, default 30"}, "type": "number", "required": false}
            ]
        },
        {
            "name": "github_api",
            "display": {"label": {"zh": "通用 API", "en": "Raw API"}, "targetParameter": "path"},
            "description": {"zh": "直接调用任意 GitHub REST API 路径，用于 PR 创建合并、Issue 关闭等未单独封装的操作。", "en": "Call any GitHub REST API path directly, for operations not wrapped individually such as creating or merging pull requests and closing issues."},
            "parameters": [
                {"name": "path", "description": {"zh": "API 路径，如 /repos/o/r/pulls", "en": "API path, for example /repos/o/r/pulls"}, "type": "string", "required": true},
                {"name": "method", "description": {"zh": "方法：GET/POST/PATCH/PUT/DELETE，默认 GET", "en": "Method: GET/POST/PATCH/PUT/DELETE, default GET"}, "type": "string", "required": false},
                {"name": "body", "description": {"zh": "可选：JSON 字符串请求体", "en": "Optional: JSON string request body"}, "type": "string", "required": false}
            ]
        }
    ]
}*/
