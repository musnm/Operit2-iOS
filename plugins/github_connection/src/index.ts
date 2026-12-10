import settings from "./settings.ui.js";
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

export interface SettingsSnapshot {
  configured: boolean;
  account: string | null;
  message: string;
}

export interface SettingsRequest {
  action: "status" | "save" | "verify" | "clear";
  token?: string;
}

/** Handles every settings-page action without ever echoing the stored token. */
export async function settingsRequest(request: SettingsRequest): Promise<SettingsSnapshot> {
  switch (request?.action) {
    case "status": {
      if (!(await hasToken())) return { configured: false, account: null, message: "" };
      try {
        const account = await verifyAndLoad();
        return { configured: true, account: account.login, message: "" };
      } catch {
        return { configured: true, account: null, message: "已保存令牌，但验证失败，请重新保存。" };
      }
    }
    case "save": {
      const token = (request.token ?? "").trim();
      if (!token) throw new GitHubError("令牌不能为空");
      if (!/^(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})$/.test(token)) {
        throw new GitHubError("令牌格式不正确，应以 ghp_ / gho_ / ghu_ / ghs_ / github_pat_ 开头");
      }
      await setToken(token);
      const account = await verifyAndLoad(true);
      return { configured: true, account: account.login, message: `已连接 ${account.login}` };
    }
    case "verify": {
      if (!(await getToken())) return { configured: false, account: null, message: "尚未设置令牌" };
      const account = await verifyAndLoad(true);
      return { configured: true, account: account.login, message: `令牌有效：${account.login}` };
    }
    case "clear": {
      await setToken("");
      return { configured: false, account: null, message: "已断开连接" };
    }
    default:
      throw new GitHubError("未知的设置操作");
  }
}

/**
 * Registers the settings IPC handler.
 *
 * Handlers live in a per-execution-context Map owned by the engine, so the
 * channel must be registered in the runtime that serves the request. This is
 * called at module scope (for preloaded packages) and again from
 * registerToolPkg (for packages loaded on demand), which is what an externally
 * installed .toolpkg needs.
 */
function registerSettingsChannel(): void {
  ToolPkg.ipc.on("github.settings", (payload) => settingsRequest(payload as SettingsRequest));
}

registerSettingsChannel();

/**
 * Registers the settings page together with its navigation entry.
 *
 * The route and the navigation entry must be registered as a pair: an entry
 * without a page makes the runtime reject the entire package with
 * "registerNavigationEntry[0].route not found".
 */
export function registerToolPkg(): boolean {
  registerSettingsChannel();
  const route = "toolpkg:com.operit.github_connection:ui:settings";
  const title = { zh: "GitHub 连接", en: "GitHub Connection" };
  ToolPkg.registerUiRoute({
    id: "settings",
    route,
    title,
    runtime: "compose_dsl",
    screen: settings,
  });
  ToolPkg.registerNavigationEntry({
    id: "github-settings",
    route,
    title,
    surface: "toolbox",
    icon: "Code",
    order: 170,
  });
  return true;
}
