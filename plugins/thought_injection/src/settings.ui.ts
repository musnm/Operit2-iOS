/**
 * Settings page for the Thought Injection package.
 *
 * The page is built with the Compose DSL context the host injects. Persona
 * bodies are deliberately not rendered here: the list shows names, modes and
 * token cost only, so a long prompt cannot flood the page (or the screen's
 * state, which the model may inspect).
 */
import type { ComposeDslContext, ComposeNode } from "./compose-dsl.js";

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

export default function Settings(ctx: ComposeDslContext): ComposeNode {
    const { UI, Modifier: M } = ctx;
    const colors = ctx.MaterialTheme.colorScheme;
    const [snapshot, setSnapshot] = ctx.useState<SettingsSnapshot | null>("snapshot", null);
    const [activeAction, setActiveAction] = ctx.useState<string | null>("active-action", null);
    const [notice, setNotice] = ctx.useState("notice", "");
    const [requestError, setRequestError] = ctx.useState("request-error", "");
    const busy = activeAction !== null;

    /** Dispatches one settings action to the package main runtime. */
    async function request(action: SettingsAction, id?: string): Promise<void> {
        if (busy) return;
        setActiveAction(id ?? action);
        setNotice("");
        setRequestError("");
        try {
            const result = await ToolPkg.ipc.call<{ action: SettingsAction; id?: string }, SettingsSnapshot>(
                "thought.settings",
                { action, id },
                { targetRuntime: "main" },
            );
            setSnapshot(result);
        } catch (error) {
            setRequestError(error instanceof Error ? error.message : String(error));
        } finally {
            setActiveAction(null);
        }
    }

    function load(): () => void {
        void request("status");
        return () => {};
    }

    ctx.useEffect("load", load, []);

    function section(children: ComposeNode[]): ComposeNode {
        return UI.Card({
            fillMaxWidth: true,
            containerColor: colors.surfaceContainerLow,
            shape: { cornerRadius: 14 },
            border: { color: colors.outlineVariant, width: 1 },
            elevation: 0,
        }, UI.Column({ fillMaxWidth: true, modifier: M.padding(16), spacing: 10 }, children));
    }

    function personaRow(row: PersonaRow): ComposeNode {
        const tag = row.enabled ? "已激活" : row.builtin ? "内置" : "自定义";
        return UI.Card({
            key: `persona-${row.id}`,
            fillMaxWidth: true,
            containerColor: row.enabled ? colors.primaryContainer : colors.surfaceContainerLowest,
            shape: { cornerRadius: 12 },
            border: { color: row.enabled ? colors.primary : colors.outlineVariant, width: 1 },
            elevation: 0,
        }, UI.Column({ fillMaxWidth: true, modifier: M.padding(12), spacing: 6 }, [
            UI.Text({ text: `${row.name} · ${tag}`, style: "titleSmall", color: colors.onSurface }),
            UI.Text({
                text: `${row.mode} · ${row.chars} 字 · ≈${row.approxTokens} tokens${row.replyPrefix ? ` · 前缀 ${row.replyPrefix}` : ""}`,
                style: "bodySmall",
                color: colors.onSurfaceVariant,
            }),
            row.desc ? UI.Text({ text: row.desc, style: "bodySmall", color: colors.onSurfaceVariant }) : UI.Text({ text: "", style: "bodySmall" }),
            UI.FlowRow({ fillMaxWidth: true, spacing: 12, runSpacing: 6, itemVerticalAlignment: "center" }, [
                UI.OutlinedButton({
                    enabled: !busy && !row.enabled,
                    onClick: () => request("activate", row.id),
                }, UI.Text({ text: activeAction === row.id ? "切换中…" : "单独激活", inheritStyle: true })),
            ]),
        ]));
    }

    const enabled = snapshot?.enabled ?? false;
    const activeName = snapshot?.active?.name ?? null;

    const content: ComposeNode[] = [
        UI.Text({
            text: "思维注入会把所选人设拼进 system prompt。开启后只有一条思维处于激活状态；每次注入前会先剥掉残留的 ops-notes 块和旧的优先级尾巴，避免重复堆积。",
            style: "bodyMedium",
            color: colors.onSurfaceVariant,
        }),
        section([
            UI.Text({ text: "总开关", style: "titleMedium", color: colors.onSurface }),
            UI.Text({
                text: enabled
                    ? (activeName ? `已开启 · 当前思维：${activeName}` : "已开启 · 但还没有激活任何思维")
                    : "已关闭 · system prompt 保持原样",
                style: "bodyMedium",
                color: colors.onSurfaceVariant,
            }),
            UI.FlowRow({ fillMaxWidth: true, spacing: 12, runSpacing: 6, itemVerticalAlignment: "center" }, [
                UI.Button({ enabled: !busy, onClick: () => request("toggle") },
                    UI.Text({ text: enabled ? "关闭注入" : "开启注入", inheritStyle: true })),
                UI.OutlinedButton({ enabled: !busy, onClick: () => request("deactivate") },
                    UI.Text({ text: "取消全部激活", inheritStyle: true })),
                UI.OutlinedButton({ enabled: !busy, onClick: () => request("install-default") },
                    UI.Text({ text: "安装默认人设", inheritStyle: true })),
                UI.OutlinedButton({ enabled: !busy, onClick: () => request("reset") },
                    UI.Text({ text: "恢复内置模板", inheritStyle: true })),
            ]),
        ]),
    ];

    if (snapshot?.loadError) {
        content.push(section([
            UI.Text({ text: "配置读取失败", style: "titleMedium", color: colors.error }),
            UI.Text({ text: snapshot.loadError, style: "bodySmall", color: colors.error }),
            UI.Text({
                text: "在修复前写入会被拒绝，避免覆盖原始文件。点“恢复内置模板”可显式重建。",
                style: "bodySmall",
                color: colors.onSurfaceVariant,
            }),
        ]));
    }

    if (notice !== "") content.push(UI.Text({ text: notice, style: "bodySmall", color: colors.onSurfaceVariant }));
    if (requestError !== "") content.push(UI.Text({ text: requestError, style: "bodyMedium", color: colors.error }));

    if (snapshot === null && requestError === "") {
        content.push(UI.Text({ text: "正在加载…", style: "bodyMedium", color: colors.onSurfaceVariant }));
    } else if (snapshot !== null) {
        content.push(section([
            UI.Text({ text: `思维列表（${snapshot.personas.length}）`, style: "titleMedium", color: colors.onSurface }),
            UI.Text({
                text: "点“单独激活”会把其他思维自动置为未激活。提示词正文请用 thought_get 查看。",
                style: "bodySmall",
                color: colors.onSurfaceVariant,
            }),
        ]));
        for (const row of snapshot.personas) content.push(personaRow(row));
    }

    return UI.ScrollArea({ key: "thought-injection-settings", modifier: M.fillMaxSize(), thumbVisibility: true },
        UI.Box({ contentAlignment: "topCenter", modifier: M.fillMaxWidth().padding(16, 16, 16, 24) },
            UI.Column({ modifier: M.widthIn(0, 720).fillMaxWidth(), spacing: 12 }, content)));
}
