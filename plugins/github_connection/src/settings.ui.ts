import type { ComposeDslContext, ComposeNode } from "../../../../types/v200/compose-dsl";

type SettingsAction = "status" | "save" | "verify" | "clear";

interface SettingsSnapshot {
    configured: boolean;
    account: string | null;
    message: string;
}

/**
 * Token entry page for the GitHub connection package.
 *
 * The page only ever sends the token to the main runtime; it is never echoed
 * back, so a saved secret cannot be read out of the UI state.
 */
export default function Settings(ctx: ComposeDslContext): ComposeNode {
    const { UI, Modifier: M } = ctx;
    const colors = ctx.MaterialTheme.colorScheme;
    const [token, setToken] = ctx.useState("token", "");
    const [snapshot, setSnapshot] = ctx.useState<SettingsSnapshot | null>("snapshot", null);
    const [activeAction, setActiveAction] = ctx.useState<SettingsAction | null>("active-action", null);
    const [notice, setNotice] = ctx.useState("notice", "");
    const [requestError, setRequestError] = ctx.useState("request-error", "");
    const busy = activeAction !== null;

    /** Dispatches one settings action to the package main runtime. */
    async function request(action: SettingsAction): Promise<void> {
        if (busy) return;
        setActiveAction(action);
        setNotice("");
        setRequestError("");
        try {
            const result = await ToolPkg.ipc.call<
                { action: SettingsAction; token: string },
                SettingsSnapshot
            >("github.settings", { action, token }, { targetRuntime: "main" });
            setSnapshot(result);
            if (result.message) setNotice(result.message);
            if (action === "save" || action === "clear") setToken("");
        } catch (error) {
            setRequestError(error instanceof Error ? error.message : String(error));
        } finally {
            setActiveAction(null);
        }
    }

    /** Loads the current connection state when the page opens. */
    function load(): () => void {
        void request("status");
        return () => {};
    }

    ctx.useEffect("load", load, []);

    /** Wraps related controls in a themed card. */
    function section(children: ComposeNode[]): ComposeNode {
        return UI.Card({
            fillMaxWidth: true,
            containerColor: colors.surfaceContainerLow,
            shape: { cornerRadius: 14 },
            border: { color: colors.outlineVariant, width: 1 },
            elevation: 0,
        }, UI.Column({ fillMaxWidth: true, modifier: M.padding(16), spacing: 10 }, children));
    }

    const status = snapshot?.configured
        ? (snapshot.account ? `已连接：${snapshot.account}` : "已保存令牌，但尚未验证成功")
        : "尚未设置令牌";

    const content: ComposeNode[] = [
        UI.Text({
            text: "填入 GitHub Personal Access Token 后，AI 就能直接读写你的仓库。令牌只保存在本机插件配置里，不会进入对话内容。",
            style: "bodyMedium",
            color: colors.onSurfaceVariant,
        }),
        section([
            UI.Text({ text: "连接状态", style: "titleMedium", color: colors.onSurface }),
            UI.Text({ text: status, style: "bodyMedium", color: colors.onSurfaceVariant }),
        ]),
        section([
            UI.Text({ text: "访问令牌", style: "titleMedium", color: colors.onSurface }),
            UI.Text({
                text: "以 ghp_ 或 github_pat_ 开头。经典令牌勾选 repo；细粒度令牌至少需要 Contents 读写。",
                style: "bodySmall",
                color: colors.onSurfaceVariant,
            }),
            UI.TextField({
                key: "github-token-field",
                fillMaxWidth: true,
                value: token,
                onValueChange: setToken,
                minLines: 1,
                maxLines: 3,
                style: { color: colors.onSurface },
                decoration: {
                    filled: true,
                    fillColor: colors.surfaceContainerLowest,
                    cornerRadius: 10,
                    borderColor: colors.outlineVariant,
                    focusedBorderColor: colors.primary,
                    contentPadding: { horizontal: 14, vertical: 12 },
                    placeholder: "ghp_xxxxxxxxxxxxxxxxxxxx",
                },
            }),
            UI.FlowRow({ fillMaxWidth: true, spacing: 12, runSpacing: 6, itemVerticalAlignment: "center" }, [
                UI.Button({
                    enabled: !busy && token.trim().length > 0,
                    onClick: () => request("save"),
                }, UI.Text({ text: activeAction === "save" ? "正在验证…" : "保存并验证", inheritStyle: true })),
                UI.OutlinedButton({
                    enabled: !busy,
                    onClick: () => request("verify"),
                }, UI.Text({ text: activeAction === "verify" ? "验证中…" : "重新验证", inheritStyle: true })),
                UI.OutlinedButton({
                    enabled: !busy && (snapshot?.configured ?? false),
                    onClick: () => request("clear"),
                }, UI.Text({ text: "断开连接", inheritStyle: true })),
            ]),
        ]),
    ];

    if (notice !== "") {
        content.push(UI.Text({ text: notice, style: "bodySmall", color: colors.onSurfaceVariant }));
    }
    if (requestError !== "") {
        content.push(UI.Text({ text: requestError, style: "bodyMedium", color: colors.error }));
    }
    if (snapshot === null && requestError === "") {
        content.push(UI.Text({ text: "正在加载…", style: "bodyMedium", color: colors.onSurfaceVariant }));
    } else if (snapshot !== null) {
        content.push(section([
            UI.Text({ text: "可用工具", style: "titleMedium", color: colors.onSurface }),
            UI.Text({
                text: "github_whoami、github_list_repos、github_get_repo、github_list_files、github_read_file、github_write_file、github_delete_file、github_list_commits、github_create_branch、github_list_issues、github_create_issue、github_comment_issue、github_search、github_api",
                style: "bodySmall",
                color: colors.onSurfaceVariant,
            }),
        ]));
    }

    return UI.ScrollArea({ key: "github-settings-page", modifier: M.fillMaxSize(), thumbVisibility: true },
        UI.Box({ contentAlignment: "topCenter", modifier: M.fillMaxWidth().padding(16, 16, 16, 24) },
            UI.Column({ modifier: M.widthIn(0, 720).fillMaxWidth(), spacing: 16 }, content)));
}
