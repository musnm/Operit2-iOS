/**
 * Package entry point.
 *
 * Each exported async function named after a declared tool is invoked by the
 * runtime with the model's argument object. Keeping them thin keeps the tool
 * surface obvious and lets tools.ts own the GitHub semantics.
 */
import { GitHubError, getToken, hasToken, setToken, verifyAndLoad } from "./github";
import {
  callApi,
  commentIssue,
  createBranch,
  createIssue,
  deleteFile,
  getRepo,
  listCommits,
  listFiles,
  listIssues,
  listRepos,
  readFile,
  search,
  whoami,
  writeFile,
} from "./tools";

export {
  whoami as github_whoami,
  listRepos as github_list_repos,
  getRepo as github_get_repo,
  listFiles as github_list_files,
  readFile as github_read_file,
  writeFile as github_write_file,
  deleteFile as github_delete_file,
  listCommits as github_list_commits,
  createBranch as github_create_branch,
  listIssues as github_list_issues,
  createIssue as github_create_issue,
  commentIssue as github_comment_issue,
  search as github_search,
  callApi as github_api,
};

/** Reports whether a token is stored, without revealing it. */
export async function settingsStatus(): Promise<{ configured: boolean; account: string | null }> {
  const configured = await hasToken();
  if (!configured) return { configured: false, account: null };
  try {
    const account = await verifyAndLoad();
    return { configured: true, account: account.login };
  } catch (error) {
    return { configured: true, account: null };
  }
}

export interface SaveRequest {
  action: "save" | "clear" | "verify";
  token?: string;
}

/** Handles settings actions from the plugin UI. */
export async function settingsRequest(request: SaveRequest): Promise<{
  configured: boolean;
  account: string | null;
  message: string;
}> {
  switch (request.action) {
    case "save": {
      const token = (request.token ?? "").trim();
      if (!token) throw new GitHubError("令牌不能为空");
      if (!/^(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})$/.test(token)) {
        throw new GitHubError("令牌格式看起来不正确，应以 ghp_ / gho_ / ghu_ / ghs_ / github_pat_ 开头");
      }
      await setToken(token);
      const account = await verifyAndLoad(true);
      return {
        configured: true,
        account: account.login,
        message: `已连接 ${account.login}`,
      };
    }
    case "clear": {
      await setToken("");
      return { configured: false, account: null, message: "已断开连接" };
    }
    case "verify": {
      if (!(await getToken())) return { configured: false, account: null, message: "尚未设置令牌" };
      const account = await verifyAndLoad(true);
      return { configured: true, account: account.login, message: `令牌有效：${account.login}` };
    }
    default:
      throw new GitHubError("未知的设置操作");
  }
}

/** Registers navigation entry points for the package. */
export function registerToolPkg(): boolean {
  const route = "toolpkg:com.operit.github_connection:ui:settings";
  const title = { zh: "GitHub 连接", en: "GitHub Connection" };
  ToolPkg.registerNavigationEntry({
    id: "github-connection",
    route,
    title,
    surface: "toolbox",
    icon: "Code",
    order: 170,
  });
  return true;
}
