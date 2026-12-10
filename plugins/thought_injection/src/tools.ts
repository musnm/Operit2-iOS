/**
 * Tool implementations.
 *
 * The METADATA block the host parses is injected into the compiled module by
 * scripts/inject-metadata.js from src/tools.metadata.json, so this file stays
 * code only. Every tool declared there must be a key of the module.exports
 * object at the bottom; the build fails otherwise.
 *
 * Note on `export`: `settingsTool` carries the same `export async function`
 * shape as the rest on purpose. A bare `async function` compiles to no named
 * export, and the runtime resolves tools through those bindings as well as the
 * trailing module.exports object.
 */
import {
  BUILTIN_TEMPLATES,
  DEFAULT_PROMPT,
  Persona,
  PersonaError,
  PersonaMode,
  decodePersonaList,
  normalizePersona,
} from "./persona";
import {
  DEFAULT_TAIL,
  estimateTokens,
  getStore,
  preview,
  strip,
  utf8Length,
  wrap,
  BEGIN,
  END,
  localReceipt,
} from "./persona-engine";

type Args = Record<string, unknown>;

function str(args: Args, key: string): string | undefined {
  const value = args[key];
  if (typeof value === "string" && value.trim().length > 0) return value.trim();
  return undefined;
}

function need(args: Args, key: string): string {
  const value = str(args, key);
  if (!value) throw new PersonaError(`缺少必填参数：${key}`);
  return value;
}

function bool(args: Args, key: string): boolean | undefined {
  const value = args[key];
  if (typeof value === "boolean") return value;
  if (value === "true" || value === 1 || value === "1") return true;
  if (value === "false" || value === 0 || value === "0") return false;
  return undefined;
}

function lines(args: Args, key: string): string[] {
  const value = args[key];
  if (Array.isArray(value)) return value.filter((v): v is string => typeof v === "string");
  if (typeof value === "string" && value.trim()) {
    return value
      .split(",")
      .map((v) => v.trim())
      .filter((v) => v.length > 0);
  }
  return [];
}

function mode(args: Args, fallback: PersonaMode = "prepend"): PersonaMode {
  const value = str(args, "mode");
  return value === "append" || value === "replace" || value === "prepend" ? value : fallback;
}

/** Compact one-line summary so a list of 20 personas stays readable. */
function summarize(persona: Persona): Record<string, unknown> {
  return {
    id: persona.id,
    name: persona.name,
    mode: persona.mode,
    enabled: persona.enabled,
    builtin: persona.builtin,
    chars: persona.content.length,
    approxTokens: estimateTokens(persona.content),
    replyPrefix: persona.replyPrefix ?? null,
    selfcheckPass: persona.selfcheckPass ?? null,
    targets: persona.targets,
    models: persona.models,
    desc: persona.desc,
  };
}

/* ------------------------------------------------------------------ *
 * Tools
 * ------------------------------------------------------------------ */

export async function status(_args: Args): Promise<unknown> {
  const store = await getStore().load();
  const activeOne = store.personas.find((p) => p.enabled) ?? null;
  return {
    enabled: store.isEnabled,
    active: activeOne ? { id: activeOne.id, name: activeOne.name, mode: activeOne.mode } : null,
    total: store.personas.length,
    builtin: store.personas.filter((p) => p.builtin).length,
    custom: store.personas.filter((p) => !p.builtin).length,
    loadError: store.loadFailure,
    estimatedTokensWhenActive: activeOne ? estimateTokens(activeOne.content) : 0,
  };
}

export async function toggle(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const wanted = bool(args, "enabled");
  const enabled = await store.setEnabled(wanted === undefined ? !store.isEnabled : wanted);
  return { enabled };
}

export async function list(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const only = str(args, "filter");
  const items = store.personas
    .filter((p) => {
      if (only === "enabled") return p.enabled;
      if (only === "builtin") return p.builtin;
      if (only === "custom") return !p.builtin;
      return true;
    })
    .map(summarize);
  return { packageEnabled: store.isEnabled, count: items.length, personas: items };
}

export async function get(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const id = need(args, "id");
  const hit = store.personas.find((p) => p.id === id || p.name === id);
  if (!hit) throw new PersonaError(`没有 ID 或名称为 ${id} 的思维`);
  return { ...summarize(hit), content: hit.content };
}

export async function create(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const name = need(args, "name");
  const content = need(args, "content");
  const persona: Persona = normalizePersona({
    id: str(args, "id"),
    name,
    desc: str(args, "desc") ?? "",
    content,
    mode: mode(args),
    enabled: bool(args, "enabled") ?? false,
    replyPrefix: str(args, "replyPrefix"),
    selfcheckPass: str(args, "selfcheckPass"),
    selfcheckReply: str(args, "selfcheckReply"),
    targets: lines(args, "targets"),
    models: lines(args, "models"),
    builtin: false,
  });
  if (store.personas.some((p) => p.id === persona.id)) {
    throw new PersonaError(`ID 已存在：${persona.id}；要改请用 thought_update`);
  }
  const saved = await store.upsert(persona);
  return summarize(saved);
}

export async function update(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const id = need(args, "id");
  const current = store.personas.find((p) => p.id === id || p.name === id);
  if (!current) throw new PersonaError(`没有 ID 或名称为 ${id} 的思维`);

  const merged: Persona = {
    ...current,
    name: str(args, "name") ?? current.name,
    desc: str(args, "desc") ?? current.desc,
    content: typeof args.content === "string" ? (args.content as string) : current.content,
    mode: str(args, "mode") ? mode(args, current.mode) : current.mode,
    enabled: bool(args, "enabled") ?? current.enabled,
    replyPrefix: "replyPrefix" in args ? str(args, "replyPrefix") : current.replyPrefix,
    selfcheckPass: "selfcheckPass" in args ? str(args, "selfcheckPass") : current.selfcheckPass,
    selfcheckReply: "selfcheckReply" in args ? str(args, "selfcheckReply") : current.selfcheckReply,
    targets: "targets" in args ? lines(args, "targets") : current.targets,
    models: "models" in args ? lines(args, "models") : current.models,
  };
  const saved = await store.upsert(merged);
  return summarize(saved);
}

export async function remove(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const id = need(args, "id");
  const target = store.personas.find((p) => p.id === id || p.name === id);
  if (!target) throw new PersonaError(`没有 ID 或名称为 ${id} 的思维`);
  await store.remove(target.id);
  return { removed: target.id, name: target.name };
}

export async function activate(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const id = str(args, "id");
  if (!id || id === "none") {
    const next = await store.deactivateAll();
    return { enabled: next.filter((p) => p.enabled).length, activated: null };
  }
  const target = store.personas.find((p) => p.id === id || p.name === id);
  if (!target) throw new PersonaError(`没有 ID 或名称为 ${id} 的思维`);
  const next = await store.activateOnly(target.id);
  return { enabled: next.filter((p) => p.enabled).length, activated: target.id };
}

/** Runs the injection over a system prompt and returns the exact result. */
export async function injectPrompt(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const system = typeof args.system === "string" ? (args.system as string) : "";
  const options = {
    target: str(args, "target"),
    model: str(args, "model"),
    tail: typeof args.tail === "string" ? (args.tail as string) : DEFAULT_TAIL,
  };
  const result = preview(system, store.personas, options);
  return {
    packageEnabled: store.isEnabled,
    activeCount: result.activeCount,
    bytes: result.bytes,
    approxTokens: estimateTokens(result.text),
    text: store.isEnabled ? result.text : (args.system ?? ""),
  };
}

/** Dry-run view over the full template set without touching stored state. */
export async function previewInjection(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const system = typeof args.system === "string" ? (args.system as string) : "";
  const id = str(args, "id");
  const candidates = id
    ? store.personas.filter((p) => (p.id === id || p.name === id) && p.content.length > 0).map((p) => ({ ...p, enabled: true }))
    : store.personas;
  const result = preview(system, candidates, {
    target: str(args, "target"),
    model: str(args, "model"),
    tail: typeof args.tail === "string" ? (args.tail as string) : DEFAULT_TAIL,
  });
  return { activeCount: result.activeCount, bytes: result.bytes, text: result.text };
}

export async function stripPrompt(args: Args): Promise<unknown> {
  const system = need(args, "system");
  const cleaned = strip(system);
  return {
    before: utf8Length(system),
    after: utf8Length(cleaned),
    removedBytes: utf8Length(system) - utf8Length(cleaned),
    text: cleaned,
    markers: {
      begin: BEGIN,
      end: END,
      wrapExample: wrap("…"),
    },
  };
}

export async function estimate(args: Args): Promise<unknown> {
  const text = need(args, "text");
  return { characters: text.length, bytes: utf8Length(text), approxTokens: estimateTokens(text) };
}

/** Local self-check: answers from stored state, not from a provider round trip. */
export async function selfcheck(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const key = need(args, "input");
  const reply = localReceipt(key, store.personas);
  return {
    matched: reply !== null,
    reply,
    note: "本地自检只读取本机已存配置，不会向模型发起请求，也不代表任何远端校验。",
  };
}

export async function exportJson(_args: Args): Promise<unknown> {
  const store = await getStore().load();
  return { json: JSON.stringify(store.exportPersonas(), null, 2) };
}

export async function importJson(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const raw = typeof args.json === "string" ? (args.json as string) : JSON.stringify(args.data ?? null);
  if (raw === "null") throw new PersonaError("缺少必填参数：json");
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    throw new PersonaError(`JSON 解析失败：${error instanceof Error ? error.message : String(error)}`);
  }
  decodePersonaList(parsed); // fail fast with a precise message
  const result = await store.importPersonas(parsed);
  return { imported: result.imported, total: result.total };
}

export async function resetBuiltins(_args: Args): Promise<unknown> {
  const store = await getStore().load();
  const next = await store.resetBuiltins();
  return { total: next.length, builtin: next.filter((p) => p.builtin).length };
}

/** Installs the donor's default person prompt as a normal editable entry. */
export async function installDefault(args: Args): Promise<unknown> {
  const store = await getStore().load();
  const persona: Persona = normalizePersona({
    id: "builtin.default-persona",
    name: str(args, "name") ?? "默认人设",
    desc: "移植自 PersonaInjection.defaultPrompt",
    content: DEFAULT_PROMPT,
    mode: "prepend",
    enabled: bool(args, "enabled") ?? false,
    builtin: false,
  });
  const saved = await store.upsert(persona);
  return summarize(saved);
}

export async function templates(_args: Args): Promise<unknown> {
  return {
    count: BUILTIN_TEMPLATES.length,
    personas: BUILTIN_TEMPLATES.map(summarize),
  };
}

/**
 * Settings bridge for the UI screen.
 *
 * The screen cannot touch the config store directly, so it calls this tool
 * through ctx.callTool and gets the same snapshot the main entry would produce.
 */
export async function settingsTool(args: Args): Promise<unknown> {
  const { settingsRequest } = require("./settings-channel") as typeof import("./settings-channel");
  const a = args || {};
  const action = str(a, "action");
  if (!action) throw new PersonaError("缺少必填参数：action");
  return settingsRequest({ action: action as never, id: str(a, "id") });
}

module.exports = {
  thought_status: status,
  thought_list: list,
  thought_get: get,
  thought_create: create,
  thought_update: update,
  thought_delete: remove,
  thought_activate: activate,
  thought_toggle: toggle,
  thought_inject: injectPrompt,
  thought_preview: previewInjection,
  thought_strip: stripPrompt,
  thought_estimate: estimate,
  thought_selfcheck: selfcheck,
  thought_export: exportJson,
  thought_import: importJson,
  thought_reset: resetBuiltins,
  thought_install_default: installDefault,
  thought_templates: templates,
  thought_settings: settingsTool,
};
