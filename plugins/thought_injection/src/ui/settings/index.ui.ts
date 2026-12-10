/**
 * 思维注入 · 设置页（Compose DSL）
 *
 * 按宿主实际 DSL 编写，要点：
 *   1. 导出 default 与 Screen 两处，宿主两种都认。
 *   2. useState 返回 [值, setter]，setter 只接收值，不接收 updater 函数。
 *   3. 首帧不 await 读盘；异步加载挂在 LazyColumn 的 onLoad 上，用 useRef 防止重复。
 *   4. 调工具走 ctx.callTool("包名:工具名", 参数)，返回 { success, data, message }。
 *   5. 整页包一层 try/catch，构建失败时渲染错误原因而不是白屏。
 */
import type { ComposeDslContext, ComposeNode, ToolResult } from "../../compose-dsl";

type SettingsAction = "status" | "toggle" | "activate" | "deactivate" | "reset" | "install-default";

interface PersonaRow {
    id: string;
    name: string;
    desc: string;
    mode: string;
    enabled: boolean;
    builtin: boolean;
    replyPrefix: string | null;
    chars: number;
    approxTokens: number;
}

interface SettingsSnapshot {
    enabled: boolean;
    loadError: string | null;
    active: { id: string; name: string } | null;
    personas: PersonaRow[];
}

function Screen(ctx: ComposeDslContext): ComposeNode | null {
    try {
        return build(ctx);
    } catch (cause) {
        const UIx = ctx && ctx.UI;
        if (!UIx) return null;
        const msg = cause instanceof Error ? (cause.stack || cause.message) : String(cause);
        return UIx.Column({ fillMaxSize: true, padding: 20, spacing: 10 }, [
            UIx.Text({ text: "页面加载失败", style: "titleLarge" }),
            UIx.Text({ text: msg, style: "bodySmall", color: "#FF3B30" }),
        ]);
    }
}

function build(ctx: ComposeDslContext): ComposeNode | null {
    const UI = ctx.UI;
    if (!UI) return null;
    const colors = (ctx.MaterialTheme && ctx.MaterialTheme.colorScheme) || {};

    const snapState = ctx.useState<SettingsSnapshot | null>("ti_snapshot", null);
    const busyState = ctx.useState<boolean>("ti_busy", false);
    const noticeState = ctx.useState<string>("ti_notice", "");
    const loadedOnce = ctx.useRef("ti_loaded_once", false);

    const snapshot = snapState[0] as SettingsSnapshot | null;
    const busy = busyState[0] === true;
    const notice = (noticeState[0] as string) || "";

    /**
     * The tool returns loose JSON, so narrow it here instead of trusting the
     * shape: a malformed snapshot would otherwise render blank fields.
     */
    function asSnapshot(value: unknown): SettingsSnapshot | null {
        if (!value || typeof value !== "object") return null;
        const rec = value as Record<string, unknown>;
        if (typeof rec.enabled !== "boolean" || !Array.isArray(rec.personas)) return null;
        return {
            enabled: rec.enabled,
            loadError: typeof rec.loadError === "string" ? rec.loadError : null,
            active: rec.active && typeof rec.active === "object" ? (rec.active as SettingsSnapshot["active"]) : null,
            personas: rec.personas as PersonaRow[],
        };
    }

    /** Runs one settings action through the package's own tool surface. */
    function call(action: SettingsAction, id?: string): Promise<void> {
        busyState[1](true);
        const params: Record<string, unknown> = { action };
        if (id !== undefined) params.id = id;
        return ctx
            .callTool("thought_injection:thought_settings", params)
            .then(function (result: ToolResult) {
                if (result && result.success) {
                    const next = asSnapshot(result.data);
                    snapState[1](next);
                    const message = result.message || (result.data && (result.data as Record<string, unknown>).message);
                    noticeState[1](typeof message === "string" ? message : "");
                } else {
                    noticeState[1]((result && result.message) || "操作失败");
                }
            })
            .catch(function (cause: unknown) {
                noticeState[1]("操作失败：" + String(cause));
            })
            .then(function () {
                busyState[1](false);
            });
    }

    function onLoad(): void {
        if (loadedOnce.current === true) return;
        loadedOnce.current = true;
        call("status");
    }

    function badge(text: string, active: boolean): ComposeNode {
        return UI.Surface(
            {
                containerColor: active ? (colors.primaryContainer || "#D6E2FF") : (colors.surfaceVariant || "#EEF1F8"),
                shape: { type: "rounded", cornerRadius: 8 },
                paddingHorizontal: 8,
                paddingVertical: 2,
            },
            [
                UI.Text({
                    text,
                    style: "labelMedium",
                    color: active ? (colors.onPrimaryContainer || "#001849") : (colors.onSurfaceVariant || "#8E8E93"),
                }),
            ],
        );
    }

    function infoRow(title: string, value: string): ComposeNode {
        return UI.Row({ fillMaxWidth: true, paddingVertical: 4, verticalAlignment: "center" }, [
            UI.Text({ text: title, style: "bodySmall", color: colors.onSurfaceVariant || "#8E8E93", width: 88 }),
            UI.Text({ text: value || "-", style: "bodyMedium", weight: 1, weightFill: false, maxLines: 3, overflow: "ellipsis" }),
        ]);
    }

    const enabled = !!(snapshot && snapshot.enabled);
    const activeName = snapshot && snapshot.active ? snapshot.active.name : null;

    const header = UI.Column({ fillMaxWidth: true, spacing: 4 }, [
        UI.Row({ fillMaxWidth: true, verticalAlignment: "center" }, [
            UI.Text({ text: "思维注入", style: "headlineSmall", fontWeight: "bold", weight: 1, weightFill: false }),
            badge(enabled ? "已开启" : "已关闭", enabled),
        ]),
        UI.Text({
            text: "把人设提示词组合进 system prompt。注入前会先剥掉残留的 ops-notes 块和旧的优先级尾巴，避免重复堆积。",
            style: "bodySmall",
            color: colors.onSurfaceVariant || "#8E8E93",
        }),
    ]);

    const statusCard = UI.Card({ fillMaxWidth: true, padding: 12 }, [
        infoRow("注入", enabled ? "已开启" : "已关闭"),
        infoRow("当前思维", activeName || "未激活"),
        infoRow("思维数", snapshot ? String(snapshot.personas.length) : "-"),
        snapshot && snapshot.loadError
            ? UI.Text({ text: "配置读取失败：" + snapshot.loadError, style: "bodySmall", color: colors.error || "#EF4444", paddingTop: 4 })
            : null,
        notice ? UI.Text({ text: notice, style: "bodySmall", color: colors.primary || "#3F6FD8", paddingTop: 4 }) : null,
    ].filter(Boolean));

    const buttons = UI.Row({ fillMaxWidth: true, spacing: 8, paddingTop: 8 }, [
        UI.Button({ text: enabled ? "关闭注入" : "开启注入", enabled: !busy, onClick: () => call("toggle") }),
        UI.Button({ text: "取消全部激活", enabled: !busy, onClick: () => call("deactivate") }),
        UI.Button({ text: "安装默认人设", enabled: !busy, onClick: () => call("install-default") }),
        UI.Button({ text: "恢复内置模板", enabled: !busy, onClick: () => call("reset") }),
    ]);

    const rows: ComposeNode[] = [];
    const list = (snapshot && snapshot.personas) || [];
    for (let i = 0; i < list.length; i += 1) {
        const row = list[i];
        const tag = row.enabled ? "已激活" : row.builtin ? "内置" : "自定义";
        rows.push(
            UI.Card({ fillMaxWidth: true, padding: 12 }, [
                UI.Row({ fillMaxWidth: true, verticalAlignment: "center" }, [
                    UI.Text({ text: row.name, style: "titleSmall", fontWeight: "bold", weight: 1, weightFill: false, maxLines: 1, overflow: "ellipsis" }),
                    badge(tag, row.enabled),
                ]),
                UI.Text({
                    text: row.mode + " · " + row.chars + " 字 · ≈" + row.approxTokens + " tokens"
                        + (row.replyPrefix ? " · 前缀 " + row.replyPrefix : ""),
                    style: "bodySmall",
                    color: colors.onSurfaceVariant || "#8E8E93",
                    paddingTop: 2,
                }),
                row.desc
                    ? UI.Text({ text: row.desc, style: "bodySmall", color: colors.onSurfaceVariant || "#8E8E93", paddingTop: 2 })
                    : null,
                row.enabled
                    ? null
                    : UI.Button({
                        text: "单独激活",
                        enabled: !busy,
                        onClick: () => call("activate", row.id),
                    }),
            ].filter(Boolean)),
        );
    }

    const emptyHint = rows.length === 0
        ? UI.Text({ text: "正在读取思维列表…", style: "bodyMedium", color: colors.onSurfaceVariant || "#8E8E93" })
        : null;

    return UI.LazyColumn(
        {
            key: "thought_injection_settings",
            fillMaxSize: true,
            spacing: 10,
            padding: { horizontal: 16, vertical: 12 },
            onLoad,
        },
        [header, statusCard, buttons, emptyHint].filter(Boolean).concat(rows),
    );
}

exports.default = Screen;
exports.Screen = Screen;
