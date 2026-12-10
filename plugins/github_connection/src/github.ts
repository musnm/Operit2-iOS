/**
 * GitHub REST client for the Operit tool package runtime.
 *
 * The token lives in PluginConfig (plugin-private storage) rather than the
 * conversation, so tools read it from there and it never reaches model context.
 */

const API_ROOT = "https://api.github.com";
const USER_AGENT = "Operit-GitHubConnection";
// Only api.github.com is allowed so a stored token can never be sent elsewhere.
const ALLOWED_HOST = "api.github.com";

export interface GitHubAccount {
  login: string;
  name: string | null;
  publicRepos: number;
  privateRepos: number | null;
  scopes: string | null;
}

/** Raised for every failure the tools surface to the model. */
export class GitHubError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "GitHubError";
  }
}

interface Settings extends Record<string, unknown> {
  token: string;
}

let settingsPromise: Promise<Settings> | null = null;

/** Loads the persisted token lazily so plugin activation stays cheap. */
async function settings(): Promise<Settings> {
  if (!settingsPromise) {
    settingsPromise = PluginConfig.use("settings", { token: "" }) as Promise<Settings>;
  }
  return settingsPromise;
}

export async function getToken(): Promise<string> {
  const value = (await settings()).token;
  return typeof value === "string" ? value.trim() : "";
}

/** Stores or clears the personal access token. */
export async function setToken(raw: string): Promise<void> {
  const s = await settings();
  s.token = raw.trim();
  await PluginConfig.flush(s);
  cachedAccount = null;
}

export async function hasToken(): Promise<boolean> {
  return (await getToken()).length > 0;
}

let cachedAccount: GitHubAccount | null = null;

function methodAllowed(method: string): boolean {
  return ["GET", "POST", "PUT", "PATCH", "DELETE"].includes(method);
}

/** Percent-encodes one path segment without collapsing separators. */
function segment(value: string): string {
  return encodeURIComponent(value);
}

function encodePath(path: string): string {
  return path.split("/").map((part) => segment(part)).join("/");
}

function buildQuery(values: Record<string, string | number | undefined>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === null || value === "") continue;
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return parts.length ? `?${parts.join("&")}` : "";
}

export interface RawResponse {
  status: number;
  headers: Record<string, string>;
  text: string;
}

/** Issues one authenticated GitHub REST call and enforces the host allowlist. */
export async function request(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    accept?: string;
    /** Returns the body as text even when GitHub would serialise JSON. */
    raw?: boolean;
  } = {},
): Promise<RawResponse> {
  const token = await getToken();
  if (!token) {
    throw new GitHubError("未设置 GitHub 令牌。请打开 GitHub 连接设置页保存 Personal Access Token。");
  }
  const method = (options.method ?? "GET").toUpperCase();
  if (!methodAllowed(method)) {
    throw new GitHubError(`不支持的 HTTP 方法：${method}`);
  }

  const url = path.startsWith("http") ? path : API_ROOT + (path.startsWith("/") ? path : `/${path}`);
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new GitHubError(`无效的 API 路径：${path}`);
  }
  if (parsed.protocol !== "https:" || parsed.hostname !== ALLOWED_HOST) {
    throw new GitHubError("令牌只允许发送到 https://api.github.com");
  }

  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
    Accept: options.accept ?? "application/vnd.github+json",
    "User-Agent": USER_AGENT,
    "X-GitHub-Api-Version": "2022-11-28",
  };

  const init: Record<string, unknown> = {
    url: parsed.toString(),
    method,
    headers,
    connect_timeout: 15000,
    read_timeout: 60000,
    follow_redirects: true,
    responseType: options.raw ? "text" : "json",
    validateStatus: false,
  };
  if (options.body !== undefined) {
    init.body = JSON.stringify(options.body);
    headers["Content-Type"] = "application/json";
  }

  const response = (await Tools.Net.http(init)) as Record<string, unknown>;
  const status = Number(response.status ?? response.status_code ?? 0);
  const text = extractText(response);
  const responseHeaders = (response.headers ?? {}) as Record<string, string>;

  if (status === 401) {
    throw new GitHubError("GitHub 令牌无效或已过期（401）。请重新保存令牌。", 401);
  }
  if (status < 200 || status >= 300) {
    throw new GitHubError(`GitHub 返回 ${status}：${text.slice(0, 1200)}`, status);
  }
  return { status, headers: responseHeaders, text };
}

/** Normalises the several shapes the host may return for a response body. */
function extractText(response: Record<string, unknown>): string {
  const data = response.data ?? response.body ?? response.text;
  if (typeof data === "string") return data;
  if (data && typeof data === "object") {
    try {
      return JSON.stringify(data);
    } catch {
      return String(data);
    }
  }
  return "";
}

/** Parses a response body, tolerating empty 204 replies. */
export async function json<T = unknown>(
  path: string,
  options: Parameters<typeof request>[1] = {},
): Promise<T> {
  const response = await request(path, options);
  if (!response.text.trim()) return null as T;
  try {
    return JSON.parse(response.text) as T;
  } catch {
    throw new GitHubError(`GitHub 返回了非 JSON 内容：${response.text.slice(0, 200)}`);
  }
}

const SCOPES_HEADER = "x-oauth-scopes";

/** Verifies the stored token against /user and returns the account. */
export async function verifyAndLoad(force = false): Promise<GitHubAccount> {
  if (cachedAccount && !force) return cachedAccount;
  const response = await request("/user");
  const me = JSON.parse(response.text) as {
    login: string;
    name?: string | null;
    public_repos?: number;
    total_private_repos?: number;
  };
  cachedAccount = {
    login: me.login,
    name: me.name ?? null,
    publicRepos: me.public_repos ?? 0,
    privateRepos: me.total_private_repos ?? null,
    scopes: findHeader(response.headers, SCOPES_HEADER) || null,
  };
  return cachedAccount;
}

function findHeader(headers: Record<string, string>, name: string): string {
  const key = Object.keys(headers).find((k) => k.toLowerCase() === name);
  return key ? headers[key] : "";
}

/** Splits and validates an "owner/name" repository argument. */
export function repoBase(repo: string): string {
  const parts = repo.split("/");
  if (parts.length !== 2 || !parts[0] || !parts[1]) {
    throw new GitHubError("仓库参数格式必须是 owner/name");
  }
  return `/repos/${segment(parts[0])}/${segment(parts[1])}`;
}

export function contentsPath(repo: string, path: string): string {
  const clean = path.replace(/^\/+|\/+$/g, "");
  return `${repoBase(repo)}/contents${clean ? `/${encodePath(clean)}` : ""}`;
}

export function clampLimit(value: unknown, fallback = 30): number {
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(100, Math.max(1, Math.trunc(n)));
}
