/* METADATA
{
    "api_version": "2.0.0",
    "name": "thought_injection",
    "display_name": {"zh": "思维注入", "en": "Thought Injection"},
    "description": {
        "zh": "思维注入。把人设提示词按 prepend/append/replace 组合进 system prompt，注入前自动剥离残留的 ops-notes 块与旧优先级尾巴，支持单一激活、目标/模型匹配、回复前缀与本地自检回执。",
        "en": "Thought Injection. Compose persona prompts into the system prompt with prepend/append/replace, strip leftover ops-notes blocks and legacy tails first, and support single-active selection, target/model matching, reply prefixes and local self-check receipts."
    },
    "category": "Utility",
    "enabledByDefault": false,
    "tools": [
        {
            "name": "thought_status",
            "display": {"label": {"zh": "查看注入状态", "en": "Injection status"}},
            "description": {"zh": "返回总开关、当前激活的思维、思维总数与激活后的估算 token 开销。", "en": "Return the master switch, the currently active persona, total persona count and the estimated token cost when active."},
            "parameters": []
        },
        {
            "name": "thought_list",
            "display": {"label": {"zh": "列出思维", "en": "List personas"}, "targetParameter": "filter"},
            "description": {"zh": "列出已保存的思维，含模式、激活状态、字数与估算 token。", "en": "List saved personas with mode, activation state, length and estimated tokens."},
            "parameters": [
                {"name": "filter", "description": {"zh": "可选：all / enabled / builtin / custom，默认 all", "en": "Optional: all / enabled / builtin / custom, default all"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "thought_get",
            "display": {"label": {"zh": "读取思维", "en": "Read persona"}, "targetParameter": "id"},
            "description": {"zh": "按 ID 或名称读取一条思维的完整提示词正文与全部字段。", "en": "Read one persona's full prompt body and all fields by ID or name."},
            "parameters": [
                {"name": "id", "description": {"zh": "思维 ID 或名称", "en": "Persona ID or name"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_create",
            "display": {"label": {"zh": "新建思维", "en": "Create persona"}, "targetParameter": "name"},
            "description": {"zh": "新建一条自定义思维。若要求激活，会先取消其他思维的激活状态。", "en": "Create a custom persona. Requesting activation first deactivates every other persona."},
            "parameters": [
                {"name": "name", "description": {"zh": "名称", "en": "Name"}, "type": "string", "required": true},
                {"name": "content", "description": {"zh": "提示词正文", "en": "Prompt body"}, "type": "string", "required": true},
                {"name": "desc", "description": {"zh": "可选：一句话说明", "en": "Optional: one-line description"}, "type": "string", "required": false},
                {"name": "mode", "description": {"zh": "可选：prepend / append / replace，默认 prepend", "en": "Optional: prepend / append / replace, default prepend"}, "type": "string", "required": false},
                {"name": "enabled", "description": {"zh": "可选：创建后是否立即激活，默认否", "en": "Optional: activate right after creating, default false"}, "type": "boolean", "required": false},
                {"name": "replyPrefix", "description": {"zh": "可选：回复前缀标记", "en": "Optional: reply prefix marker"}, "type": "string", "required": false},
                {"name": "selfcheckPass", "description": {"zh": "可选：本地自检口令", "en": "Optional: local self-check pass phrase"}, "type": "string", "required": false},
                {"name": "selfcheckReply", "description": {"zh": "可选：自检命中后的本地回执", "en": "Optional: local receipt returned when the pass phrase matches"}, "type": "string", "required": false},
                {"name": "targets", "description": {"zh": "可选：仅对这些目标生效，逗号分隔", "en": "Optional: only apply for these targets, comma separated"}, "type": "string", "required": false},
                {"name": "models", "description": {"zh": "可选：仅对这些模型生效，逗号分隔", "en": "Optional: only apply for these models, comma separated"}, "type": "string", "required": false},
                {"name": "id", "description": {"zh": "可选：自定义 ID，留空自动生成", "en": "Optional: custom ID; empty generates one"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "thought_update",
            "display": {"label": {"zh": "修改思维", "en": "Update persona"}, "targetParameter": "id"},
            "description": {"zh": "按 ID 或名称修改一条思维；只传需要改的字段，其余保持原值。", "en": "Update a persona by ID or name; pass only the fields to change, the rest stay as they were."},
            "parameters": [
                {"name": "id", "description": {"zh": "思维 ID 或名称", "en": "Persona ID or name"}, "type": "string", "required": true},
                {"name": "name", "description": {"zh": "可选：新名称", "en": "Optional: new name"}, "type": "string", "required": false},
                {"name": "content", "description": {"zh": "可选：新提示词正文", "en": "Optional: new prompt body"}, "type": "string", "required": false},
                {"name": "desc", "description": {"zh": "可选：新说明", "en": "Optional: new description"}, "type": "string", "required": false},
                {"name": "mode", "description": {"zh": "可选：prepend / append / replace", "en": "Optional: prepend / append / replace"}, "type": "string", "required": false},
                {"name": "enabled", "description": {"zh": "可选：激活状态", "en": "Optional: activation state"}, "type": "boolean", "required": false},
                {"name": "replyPrefix", "description": {"zh": "可选：回复前缀，传空串清除", "en": "Optional: reply prefix; empty string clears it"}, "type": "string", "required": false},
                {"name": "targets", "description": {"zh": "可选：生效目标，传空串清除", "en": "Optional: targets; empty string clears them"}, "type": "string", "required": false},
                {"name": "models", "description": {"zh": "可选：生效模型，传空串清除", "en": "Optional: models; empty string clears them"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "thought_delete",
            "display": {"label": {"zh": "删除思维", "en": "Delete persona"}, "targetParameter": "id"},
            "description": {"zh": "按 ID 或名称删除一条思维。内置模板删掉后可用 thought_reset 找回。", "en": "Delete a persona by ID or name. A deleted builtin template can be restored with thought_reset."},
            "parameters": [
                {"name": "id", "description": {"zh": "思维 ID 或名称", "en": "Persona ID or name"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_activate",
            "display": {"label": {"zh": "激活思维", "en": "Activate persona"}, "targetParameter": "id"},
            "description": {"zh": "单独激活一条思维并取消其他思维；传 none 则取消全部激活。", "en": "Activate one persona alone and deactivate the others; pass none to deactivate everything."},
            "parameters": [
                {"name": "id", "description": {"zh": "思维 ID 或名称；none 表示全部取消", "en": "Persona ID or name; none deactivates all"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_toggle",
            "display": {"label": {"zh": "开关注入", "en": "Toggle injection"}},
            "description": {"zh": "打开或关闭思维注入总开关；不传 enabled 则切换当前状态。", "en": "Turn the master injection switch on or off; omitting enabled flips the current state."},
            "parameters": [
                {"name": "enabled", "description": {"zh": "可选：true 开启 / false 关闭", "en": "Optional: true on / false off"}, "type": "boolean", "required": false}
            ]
        },
        {
            "name": "thought_inject",
            "display": {"label": {"zh": "执行注入", "en": "Inject prompt"}, "targetParameter": "system"},
            "description": {"zh": "对给定 system prompt 执行一次真实注入并返回结果：先剥旧块，再按模式组装，最后追加前缀与尾巴。", "en": "Run one real injection over a given system prompt: strip old blocks, compose by mode, then append prefixes and the tail."},
            "parameters": [
                {"name": "system", "description": {"zh": "原始 system prompt", "en": "Original system prompt"}, "type": "string", "required": true},
                {"name": "target", "description": {"zh": "可选：目标标识，用于 targets 匹配", "en": "Optional: target identifier for targets matching"}, "type": "string", "required": false},
                {"name": "model", "description": {"zh": "可选：模型名，用于 models 匹配", "en": "Optional: model name for models matching"}, "type": "string", "required": false},
                {"name": "tail", "description": {"zh": "可选：尾部声明文本，传空串则不追加", "en": "Optional: tail declaration; empty string appends nothing"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "thought_preview",
            "display": {"label": {"zh": "预览注入", "en": "Preview injection"}, "targetParameter": "system"},
            "description": {"zh": "不改动任何状态地预览注入结果；传 id 可指定某条未激活的思维做试算。", "en": "Preview the injected result without changing any state; pass id to try one persona that is not active."},
            "parameters": [
                {"name": "system", "description": {"zh": "原始 system prompt", "en": "Original system prompt"}, "type": "string", "required": true},
                {"name": "id", "description": {"zh": "可选：试算指定思维", "en": "Optional: persona to try"}, "type": "string", "required": false},
                {"name": "target", "description": {"zh": "可选：目标标识", "en": "Optional: target identifier"}, "type": "string", "required": false},
                {"name": "model", "description": {"zh": "可选：模型名", "en": "Optional: model name"}, "type": "string", "required": false}
            ]
        },
        {
            "name": "thought_strip",
            "display": {"label": {"zh": "剥离旧注入", "en": "Strip injection"}, "targetParameter": "system"},
            "description": {"zh": "剥离 system prompt 里残留的 ops-notes 块与旧优先级尾巴，返回清理后的文本与节省字节数。", "en": "Strip leftover ops-notes blocks and the legacy precedence tail from a system prompt, returning the cleaned text and bytes saved."},
            "parameters": [
                {"name": "system", "description": {"zh": "待清理的 system prompt", "en": "System prompt to clean"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_estimate",
            "display": {"label": {"zh": "估算开销", "en": "Estimate cost"}, "targetParameter": "text"},
            "description": {"zh": "估算一段文本的字数、UTF-8 字节与 token 数（中文按 1 字 1 token）。", "en": "Estimate characters, UTF-8 bytes and tokens for a text (CJK counts one token per character)."},
            "parameters": [
                {"name": "text", "description": {"zh": "待估算文本", "en": "Text to estimate"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_selfcheck",
            "display": {"label": {"zh": "本地自检", "en": "Local self-check"}, "targetParameter": "input"},
            "description": {"zh": "输入自检口令，命中已激活思维时返回其本地回执。只读本机配置，不发起任何模型请求。", "en": "Pass a self-check phrase and get the local receipt of the matching active persona. Reads local config only and makes no model request."},
            "parameters": [
                {"name": "input", "description": {"zh": "自检口令", "en": "Self-check phrase"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_export",
            "display": {"label": {"zh": "导出配置", "en": "Export config"}},
            "description": {"zh": "把全部思维与开关状态导出为 JSON 文本，便于备份或迁移。", "en": "Export every persona and the switch state as JSON for backup or migration."},
            "parameters": []
        },
        {
            "name": "thought_import",
            "display": {"label": {"zh": "导入配置", "en": "Import config"}, "targetParameter": "json"},
            "description": {"zh": "导入思维 JSON，按 ID 合并：同 ID 覆盖，新 ID 追加。", "en": "Import persona JSON, merged by ID: same ID overwrites, new IDs are appended."},
            "parameters": [
                {"name": "json", "description": {"zh": "JSON 文本，数组或 {\"personas\":[...]} 包装", "en": "JSON text, either an array or a {\"personas\":[...]} envelope"}, "type": "string", "required": true}
            ]
        },
        {
            "name": "thought_reset",
            "display": {"label": {"zh": "恢复内置模板", "en": "Restore builtins"}},
            "description": {"zh": "把五个内置模板恢复为出厂内容，保留自定义思维。", "en": "Restore the five builtin templates to factory content while keeping custom personas."},
            "parameters": []
        },
        {
            "name": "thought_install_default",
            "display": {"label": {"zh": "安装默认人设", "en": "Install default persona"}},
            "description": {"zh": "把移植自 PersonaInjection.defaultPrompt 的默认人设装成一条可编辑的自定义思维。", "en": "Install the default persona ported from PersonaInjection.defaultPrompt as one editable custom entry."},
            "parameters": [
                {"name": "name", "description": {"zh": "可选：名称，默认“默认人设”", "en": "Optional: name, defaults to 默认人设"}, "type": "string", "required": false},
                {"name": "enabled", "description": {"zh": "可选：是否立即激活", "en": "Optional: activate immediately"}, "type": "boolean", "required": false}
            ]
        },
        {
            "name": "thought_templates",
            "display": {"label": {"zh": "查看内置模板", "en": "Builtin templates"}},
            "description": {"zh": "列出五个内置模板的元信息，用于在新建前对照。", "en": "List metadata for the five builtin templates to compare before creating a new one."},
            "parameters": []
        }
    ]
}*/

/**
 * Package entry point, below the METADATA block.
 *
 * The manifest points `main` at dist/main.js, so the tool registrations have to
 * live in this file rather than a sibling index.ts. Every exported name below
 * must match a `tools[].name` entry in the METADATA block above, otherwise the
 * runtime drops that tool.
 */
import settings from "./settings.ui.js";
import { PersonaError, type PersonaFile } from "./persona.js";
import { getStore } from "./persona-engine.js";
import {
  activate,
  create,
  estimate,
  exportJson,
  get,
  importJson,
  injectPrompt,
  installDefault,
  list,
  previewInjection,
  remove,
  resetBuiltins,
  selfcheck,
  status,
  stripPrompt,
  templates,
  toggle,
  update,
} from "./tools.js";

export {
  status as thought_status,
  list as thought_list,
  get as thought_get,
  create as thought_create,
  update as thought_update,
  remove as thought_delete,
  activate as thought_activate,
  toggle as thought_toggle,
  injectPrompt as thought_inject,
  previewInjection as thought_preview,
  stripPrompt as thought_strip,
  estimate as thought_estimate,
  selfcheck as thought_selfcheck,
  exportJson as thought_export,
  importJson as thought_import,
  resetBuiltins as thought_reset,
  installDefault as thought_install_default,
  templates as thought_templates,
};

/* ------------------------------------------------------------------ *
 * Settings bridge
 * ------------------------------------------------------------------ */

export interface SettingsSnapshot {
  enabled: boolean;
  loadError: string | null;
  active: { id: string; name: string } | null;
  personas: Array<{
    id: string;
    name: string;
    desc: string;
    mode: string;
    enabled: boolean;
    builtin: boolean;
    replyPrefix: string | null;
    chars: number;
    approxTokens: number;
  }>;
}

export interface SettingsRequest {
  action: "status" | "toggle" | "activate" | "deactivate" | "reset" | "install-default" | "export";
  id?: string;
}

async function snapshotOf(): Promise<SettingsSnapshot> {
  const store = await getStore().load();
  const activeOne = store.personas.find((p) => p.enabled) ?? null;
  return {
    enabled: store.isEnabled,
    loadError: store.loadFailure,
    active: activeOne ? { id: activeOne.id, name: activeOne.name } : null,
    personas: store.personas.map((p) => ({
      id: p.id,
      name: p.name,
      desc: p.desc,
      mode: p.mode,
      enabled: p.enabled,
      builtin: p.builtin,
      replyPrefix: p.replyPrefix ?? null,
      chars: p.content.length,
      approxTokens: Math.round(p.content.length * 0.75),
    })),
  };
}

/** Handles every settings-page action. Never returns persona prompt bodies. */
export async function settingsRequest(request: SettingsRequest): Promise<unknown> {
  const store = await getStore().load();
  switch (request?.action) {
    case "status":
      return snapshotOf();
    case "toggle": {
      await store.setEnabled(!store.isEnabled);
      return snapshotOf();
    }
    case "activate": {
      if (!request.id) throw new PersonaError("缺少思维 ID");
      await store.activateOnly(request.id);
      return snapshotOf();
    }
    case "deactivate": {
      await store.deactivateAll();
      return snapshotOf();
    }
    case "reset": {
      await store.resetBuiltins();
      return snapshotOf();
    }
    case "install-default": {
      await installDefault({});
      return snapshotOf();
    }
    case "export": {
      const file: PersonaFile = store.exportPersonas();
      return { snapshot: await snapshotOf(), json: JSON.stringify(file, null, 2) };
    }
    default:
      throw new PersonaError("未知的设置操作");
  }
}

/**
 * The IPC handler map is owned per execution context, so the channel must be
 * registered in the runtime that serves the request: here at module scope for
 * preloaded packages, and again from registerToolPkg for on-demand loads.
 */
function registerSettingsChannel(): void {
  ToolPkg.ipc.on("thought.settings", (payload) => settingsRequest(payload as SettingsRequest));
}

registerSettingsChannel();

/* ------------------------------------------------------------------ *
 * UI registration
 * ------------------------------------------------------------------ */

export function registerToolPkg(): boolean {
  registerSettingsChannel();
  const route = "toolpkg:com.operit.thought_injection:ui:settings";
  const title = { zh: "思维注入", en: "Thought Injection" };
  ToolPkg.registerUiRoute({
    id: "settings",
    route,
    title,
    runtime: "compose_dsl",
    screen: settings,
  });
  ToolPkg.registerNavigationEntry({
    id: "thought-injection-settings",
    route,
    title,
    surface: "toolbox",
    icon: "Psychology",
    order: 175,
  });
  return true;
}
