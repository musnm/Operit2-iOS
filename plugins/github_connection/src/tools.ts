/**
 * Tool implementations for the GitHub Connection package.
 *
 * Every function takes the raw argument map the model produced and returns a
 * JSON-serialisable value. Errors are thrown as GitHubError so the runtime can
 * show a readable message instead of a stack trace.
 */
import {
  clampLimit,
  contentsPath,
  GitHubError,
  json,
  repoBase,
  request,
  verifyAndLoad,
} from "./github";

type Args = Record<string, unknown>;

function str(args: Args, key: string): string | undefined {
  const value = args[key];
  if (typeof value === "string" && value.trim().length > 0) return value.trim();
  return undefined;
}

function need(args: Args, key: string): string {
  const value = str(args, key);
  if (!value) throw new GitHubError(`缺少必填参数：${key}`);
  return value;
}

function num(args: Args, key: string): number | undefined {
  const value = args[key];
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return undefined;
}

function query(values: Record<string, string | number | undefined>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === "") continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.length ? `?${parts.join("&")}` : "";
}

/** whoami: verifies the token and reports account plus scopes. */
export async function whoami(): Promise<unknown> {
  const account = await verifyAndLoad(true);
  return {
    login: account.login,
    name: account.name ?? "",
    publicRepos: account.publicRepos,
    privateRepos: account.privateRepos ?? 0,
    scopes: account.scopes ?? "",
  };
}

/** list_repos: own repositories or another user's public ones. */
export async function listRepos(args: Args): Promise<unknown> {
  const owner = str(args, "owner");
  const limit = clampLimit(args.limit);
  const base = owner ? `/users/${encodeURIComponent(owner)}/repos` : "/user/repos";
  const repos = await json<Array<Record<string, unknown>>>(
    base + query({ per_page: limit, sort: owner ? undefined : "updated" }),
  );
  return (repos ?? []).map((r) => ({
    fullName: r.full_name,
    private: r.private,
    description: r.description,
    defaultBranch: r.default_branch,
    language: r.language,
    stars: r.stargazers_count,
    updatedAt: r.updated_at,
  }));
}

/** get_repo: metadata for one repository. */
export async function getRepo(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const info = await json<Record<string, unknown>>(repoBase(repo));
  return {
    fullName: info.full_name,
    description: info.description,
    defaultBranch: info.default_branch,
    private: info.private,
    language: info.language,
    stars: info.stargazers_count,
    forks: info.forks_count,
    openIssues: info.open_issues_count,
    htmlUrl: info.html_url,
  };
}

/** list_files: entries of one directory. */
export async function listFiles(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const path = contentsPath(repo, str(args, "path") ?? "");
  const entries = await json<unknown>(path + query({ ref: str(args, "ref") }));
  if (!Array.isArray(entries)) {
    // A file path returns an object; surface it instead of pretending it is a directory.
    const single = entries as Record<string, unknown>;
    return [{ name: single.name, path: single.path, type: single.type, size: single.size }];
  }
  return entries.map((e) => {
    const entry = e as Record<string, unknown>;
    return { name: entry.name, path: entry.path, type: entry.type, size: entry.size };
  });
}

/** read_file: raw text of one file. */
export async function readFile(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const path = need(args, "path");
  const response = await request(contentsPath(repo, path) + query({ ref: str(args, "ref") }), {
    accept: "application/vnd.github.raw",
    raw: true,
  });
  return { path, content: response.text };
}

/** write_file: create or update a file with one commit. */
export async function writeFile(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const path = need(args, "path");
  const content = typeof args.content === "string" ? args.content : need(args, "content");
  const branch = str(args, "branch");
  const endpoint = contentsPath(repo, path);

  const body: Record<string, unknown> = {
    message: str(args, "message") ?? `Update ${path}`,
    content: base64Utf8(content),
  };
  if (branch) body.branch = branch;

  // An existing file requires its blob SHA; a missing one means this is a new file.
  try {
    const existing = await json<Record<string, unknown>>(endpoint + query({ ref: branch }));
    if (existing && typeof existing.sha === "string") body.sha = existing.sha;
  } catch (error) {
    if (!(error instanceof GitHubError && error.status === 404)) throw error;
  }

  const result = await json<Record<string, unknown>>(endpoint, { method: "PUT", body });
  const commit = (result.commit ?? {}) as Record<string, unknown>;
  return { path, sha: result.content && (result.content as Record<string, unknown>).sha, commit: commit.sha };
}

/** delete_file: remove one file with a commit. */
export async function deleteFile(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const path = need(args, "path");
  const branch = str(args, "branch");
  const endpoint = contentsPath(repo, path);

  const existing = await json<Record<string, unknown>>(endpoint + query({ ref: branch }));
  const sha = existing && typeof existing.sha === "string" ? existing.sha : undefined;
  if (!sha) throw new GitHubError(`文件不存在或无法取得 SHA：${path}`);

  const body: Record<string, unknown> = {
    message: str(args, "message") ?? `Delete ${path}`,
    sha,
  };
  if (branch) body.branch = branch;

  const result = await json<Record<string, unknown>>(endpoint, { method: "DELETE", body });
  const commit = (result.commit ?? {}) as Record<string, unknown>;
  return { path, deleted: true, commit: commit.sha };
}

/** list_commits: recent commits of a branch. */
export async function listCommits(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const limit = clampLimit(args.limit);
  const commits = await json<Array<Record<string, unknown>>>(
    `${repoBase(repo)}/commits` + query({ per_page: limit, sha: str(args, "branch") }),
  );
  return (commits ?? []).map((c) => {
    const commit = (c.commit ?? {}) as Record<string, unknown>;
    const author = (commit.author ?? {}) as Record<string, unknown>;
    return {
      sha: c.sha,
      message: typeof commit.message === "string" ? commit.message.split("\n")[0] : "",
      author: author.name,
      date: author.date,
    };
  });
}

/** create_branch: branch from an explicit or default ref. */
export async function createBranch(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const branch = need(args, "branch");
  let source = str(args, "from");
  if (!source) {
    const info = await json<Record<string, unknown>>(repoBase(repo));
    source = typeof info.default_branch === "string" ? info.default_branch : undefined;
  }
  if (!source) throw new GitHubError("无法确定源分支");

  const ref = await json<Record<string, unknown>>(
    `${repoBase(repo)}/git/ref/heads/${encodePathSegment(source)}`,
  );
  const object = (ref.object ?? {}) as Record<string, unknown>;
  const sha = typeof object.sha === "string" ? object.sha : undefined;
  if (!sha) throw new GitHubError("无法获取源分支的 SHA");

  await json(`${repoBase(repo)}/git/refs`, {
    method: "POST",
    body: { ref: `refs/heads/${branch}`, sha },
  });
  return { branch, from: source, sha };
}

/** list_issues: issues filtered by state. */
export async function listIssues(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const limit = clampLimit(args.limit);
  const state = str(args, "state") ?? "open";
  if (!["open", "closed", "all"].includes(state)) {
    throw new GitHubError("state 只能是 open / closed / all");
  }
  const issues = await json<Array<Record<string, unknown>>>(
    `${repoBase(repo)}/issues` + query({ state, per_page: limit }),
  );
  return (issues ?? [])
    .filter((i) => !i.pull_request)
    .map((i) => ({ number: i.number, title: i.title, state: i.state, user: (i.user as Record<string, unknown>)?.login }));
}

/** create_issue: open a new issue. */
export async function createIssue(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const title = need(args, "title");
  const issue = await json<Record<string, unknown>>(`${repoBase(repo)}/issues`, {
    method: "POST",
    body: { title, body: str(args, "body") ?? "" },
  });
  return { number: issue.number, title: issue.title, url: issue.html_url };
}

/** comment_issue: comment on an issue or pull request. */
export async function commentIssue(args: Args): Promise<unknown> {
  const repo = need(args, "repo");
  const number = num(args, "number");
  if (!number || number <= 0) throw new GitHubError("number 必须是正整数");
  const body = need(args, "body");
  const comment = await json<Record<string, unknown>>(
    `${repoBase(repo)}/issues/${number}/comments`,
    { method: "POST", body: { body } },
  );
  return { id: comment.id, url: comment.html_url };
}

/** search: repositories, code, issues, commits or users. */
export async function search(args: Args): Promise<unknown> {
  const q = need(args, "query");
  const kind = str(args, "kind") ?? "repositories";
  if (!["repositories", "code", "issues", "commits", "users"].includes(kind)) {
    throw new GitHubError("kind 只能是 repositories / code / issues / commits / users");
  }
  const limit = clampLimit(args.limit);
  const result = await json<Record<string, unknown>>(
    `/search/${kind}` + query({ q, per_page: limit }),
  );
  const items = (result.items ?? []) as Array<Record<string, unknown>>;
  return {
    totalCount: result.total_count,
    items: items.slice(0, limit).map((i) => ({
      name: i.full_name ?? i.name ?? i.title ?? i.login,
      url: i.html_url,
      description: i.description,
    })),
  };
}

/** api: escape hatch for endpoints without a dedicated tool. */
export async function callApi(args: Args): Promise<unknown> {
  const path = need(args, "path");
  const method = (str(args, "method") ?? "GET").toUpperCase();
  const raw = args.body;
  let body: unknown;
  if (typeof raw === "string" && raw.trim()) {
    try {
      body = JSON.parse(raw);
    } catch {
      throw new GitHubError("body 必须是合法 JSON 字符串");
    }
  } else if (raw && typeof raw === "object") {
    body = raw;
  }
  const result = await request(path, { method, body });
  if (!result.text.trim()) return { status: result.status };
  try {
    return JSON.parse(result.text);
  } catch {
    return { status: result.status, text: result.text };
  }
}

function encodePathSegment(value: string): string {
  return value.split("/").map(encodeURIComponent).join("/");
}

/** Encodes UTF-8 text as base64 without relying on Buffer or btoa availability. */
function base64Utf8(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  // The runtime provides btoa; fall back to a manual table when it does not.
  if (typeof btoa === "function") return btoa(binary);
  const table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  let out = "";
  for (let i = 0; i < binary.length; i += 3) {
    const a = binary.charCodeAt(i);
    const b = i + 1 < binary.length ? binary.charCodeAt(i + 1) : NaN;
    const c = i + 2 < binary.length ? binary.charCodeAt(i + 2) : NaN;
    out += table[a >> 2];
    out += table[((a & 3) << 4) | (Number.isNaN(b) ? 0 : b >> 4)];
    out += Number.isNaN(b) ? "=" : table[((b & 15) << 2) | (Number.isNaN(c) ? 0 : c >> 6)];
    out += Number.isNaN(c) ? "=" : table[c & 63];
  }
  return out;
}
