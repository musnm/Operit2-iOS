/**
 * Thought Injection engine: strip, build, preview, store.
 *
 * Split out from persona.ts so each file stays reviewable; the model,
 * builtin templates and normalisation live there.
 */
import {
  BEGIN,
  BUILTIN_TEMPLATES,
  DEFAULT_TAIL,
  END,
  LEGACY_TAIL_HEADING,
  PREFIX_HEADING,
  PREFIX_RAW,
  Persona,
  PersonaError,
  PersonaFile,
  decodePersonaList,
  asBool,
  singleSelection,
  repairSeeds,
} from "./persona.js";

// Re-exported so callers can take the whole public surface from one module.
export { BEGIN, END, DEFAULT_TAIL, PREFIX_HEADING, PREFIX_RAW, LEGACY_TAIL_HEADING } from "./persona.js";

/* ------------------------------------------------------------------ *
 * Engine
 * ------------------------------------------------------------------ */

export function wrap(text: string): string {
  return `${BEGIN}\n${text}\n${END}`;
}

/**
 * Removes paired ops-notes blocks, previously appended reply-prefix sections,
 * then the fixed legacy tail.
 *
 * Unpaired markers are left alone on purpose: deleting from a stray opener to
 * end-of-string would eat real prompt text. The reply-prefix section is cut
 * whole, because its body is free text with no closing marker — leaving it in
 * place is what makes a second injection stack a duplicate prefix block.
 */
export function strip(system: string): string {
  let value = system;
  for (;;) {
    const first = value.indexOf(BEGIN);
    if (first < 0) break;
    const last = value.indexOf(END, first + BEGIN.length);
    if (last < 0) break;
    value = value.slice(0, first) + value.slice(last + END.length);
  }
  value = stripPrefixSection(value);
  const tail = value.indexOf(LEGACY_TAIL_HEADING);
  if (tail >= 0) value = value.slice(0, tail);
  return value.trim();
}

/**
 * Cuts every reply-prefix section: from its heading up to the next blank-line
 * separated section boundary (or end of string).
 */
function stripPrefixSection(value: string): string {
  let out = value;
  for (;;) {
    const start = out.indexOf(PREFIX_HEADING);
    if (start < 0) return out;
    // The section runs until a blank line followed by a new "## " heading,
    // which is where the next injected block or the original prompt resumes.
    const rest = out.slice(start);
    const boundary = rest.search(/\n\s*\n(?=##\s)/);
    const end = boundary < 0 ? out.length : start + boundary;
    out = out.slice(0, start) + out.slice(end);
  }
}

/** Filters personas by enabled state, content and target/model constraints. */
export function active(list: Persona[], target?: string, model?: string): Persona[] {
  return list.filter((persona) => {
    if (!persona.enabled || persona.content.length === 0) return false;
    if (persona.targets.length > 0) {
      if (target === undefined || !persona.targets.includes(target)) return false;
    }
    if (persona.models.length > 0) {
      if (model === undefined) return false;
      const lowered = model.toLowerCase();
      if (!persona.models.some((want) => lowered.includes(want.toLowerCase()))) return false;
    }
    return true;
  });
}

export interface BuildOptions {
  target?: string;
  model?: string;
  tail?: string;
}

/** Assembles the final system prompt. */
export function build(system: string, personas: Persona[], options: BuildOptions = {}): string {
  const clean = strip(system);
  const items = active(personas, options.target, options.model);
  const tail = options.tail ?? DEFAULT_TAIL;
  if (items.length === 0) return clean;

  const body: string[] = [];
  const replacement = items.find((item) => item.mode === "replace");
  if (replacement) {
    body.push(wrap(replacement.content));
  } else {
    for (const item of items) if (item.mode === "prepend") body.push(wrap(item.content));
    if (clean.length > 0) body.push(clean);
    for (const item of items) if (item.mode === "append") body.push(wrap(item.content));
  }

  const prefixes = items
    .map((item) => item.replyPrefix ?? "")
    .filter((prefix) => prefix.length > 0);
  if (prefixes.length > 0) body.push(PREFIX_RAW + prefixes.join(" "));
  if (tail.length > 0) body.push(tail);
  return body.join("\n\n");
}

export interface PreviewResult {
  text: string;
  activeCount: number;
  bytes: number;
}

export function preview(system: string, personas: Persona[], options: BuildOptions = {}): PreviewResult {
  const text = build(system, personas, options);
  return {
    text,
    activeCount: active(personas, options.target, options.model).length,
    bytes: utf8Length(text),
  };
}

export function utf8Length(text: string): number {
  let bytes = 0;
  for (const char of text) {
    const code = char.codePointAt(0) ?? 0;
    if (code < 0x80) bytes += 1;
    else if (code < 0x800) bytes += 2;
    else if (code < 0x10000) bytes += 3;
    else bytes += 4;
  }
  return bytes;
}

/**
 * Rough token estimate: CJK counts as one token per character, everything else
 * as four characters per token.
 */
export function estimateTokens(text: string): number {
  let cjk = 0;
  let other = 0;
  for (const char of text) {
    const code = char.codePointAt(0) ?? 0;
    if (code >= 0x4e00 && code <= 0x9fff) cjk += 1;
    else other += 1;
  }
  return cjk + Math.floor(other / 4);
}

/**
 * Local self-check: returns the stored reply for a matching pass phrase.
 * It answers from local state only and never verifies a provider request.
 */
export function localReceipt(input: string, personas: Persona[]): string | null {
  const key = input.trim();
  if (key.length === 0) return null;
  const hit = personas.find((persona) => persona.enabled && persona.selfcheckPass === key);
  return hit ? hit.selfcheckReply ?? null : null;
}

/* ------------------------------------------------------------------ *
 * Store
 * ------------------------------------------------------------------ */

const CONFIG_NAME = "persona";

interface StoredShape extends Record<string, unknown> {
  enabled: boolean;
  personas: Persona[];
}

export class PersonaStore {
  private data: StoredShape = { enabled: false, personas: BUILTIN_TEMPLATES.map((p) => ({ ...p })) };
  private loaded = false;
  private loadError: string | null = null;
  private readonly handle: Promise<StoredShape>;

  constructor() {
    this.handle = PluginConfig.use<StoredShape>(CONFIG_NAME, {
      enabled: false,
      personas: BUILTIN_TEMPLATES.map((p) => ({ ...p })),
    }) as Promise<StoredShape>;
  }

  /** Loads once, repairs seeds, and tops up any missing builtin template. */
  async load(): Promise<PersonaStore> {
    if (this.loaded) return this;
    const raw = await this.handle;
    const enabled = asBool(raw.enabled, false);
    let list: Persona[] = BUILTIN_TEMPLATES.map((p) => ({ ...p }));

    if (Array.isArray(raw.personas)) {
      try {
        list = repairSeeds(decodePersonaList(raw.personas));
      } catch (error) {
        this.loadError = error instanceof Error ? error.message : String(error);
        list = BUILTIN_TEMPLATES.map((p) => ({ ...p }));
      }
    }

    for (const template of BUILTIN_TEMPLATES) {
      if (!list.some((item) => item.id === template.id)) list.push({ ...template });
    }

    this.data = { enabled, personas: singleSelection(list) };
    this.loaded = true;
    return this;
  }

  get loadFailure(): string | null {
    return this.loadError;
  }

  get isEnabled(): boolean {
    return this.data.enabled;
  }

  get personas(): Persona[] {
    return this.data.personas;
  }

  private async persist(next: Persona[], recover = false): Promise<void> {
    if (this.loadError !== null && !recover) {
      throw new PersonaError("原配置读取失败；请先导入正确 JSON，或明确恢复模板后再写入。");
    }
    this.data.personas = singleSelection(next);
    this.loadError = null;
    const storage = await this.handle;
    storage.enabled = this.data.enabled;
    storage.personas = this.data.personas;
    await PluginConfig.flush(storage);
  }

  async setEnabled(value: boolean): Promise<boolean> {
    await this.load();
    this.data.enabled = value;
    await this.persist(this.data.personas, true);
    return this.data.enabled;
  }

  async upsert(item: Persona): Promise<Persona> {
    await this.load();
    const next = this.data.personas.slice();
    if (item.enabled) for (let i = 0; i < next.length; i += 1) next[i] = { ...next[i], enabled: false };
    const index = next.findIndex((p) => p.id === item.id);
    if (index >= 0) next[index] = item;
    else next.push(item);
    await this.persist(next);
    return item;
  }

  async remove(id: string): Promise<boolean> {
    await this.load();
    const next = this.data.personas.filter((p) => p.id !== id);
    if (next.length === this.data.personas.length) throw new PersonaError(`没有 ID 为 ${id} 的思维`);
    await this.persist(next);
    return true;
  }

  async activateOnly(id: string): Promise<Persona[]> {
    await this.load();
    if (!this.data.personas.some((p) => p.id === id)) throw new PersonaError(`没有 ID 为 ${id} 的思维`);
    const next = this.data.personas.map((p) => ({ ...p, enabled: p.id === id }));
    await this.persist(next);
    return this.data.personas;
  }

  async deactivateAll(): Promise<Persona[]> {
    await this.load();
    await this.persist(this.data.personas.map((p) => ({ ...p, enabled: false })));
    return this.data.personas;
  }

  async resetBuiltins(): Promise<Persona[]> {
    await this.load();
    const custom = this.data.personas.filter((p) => !p.builtin);
    await this.persist([...custom, ...BUILTIN_TEMPLATES.map((p) => ({ ...p }))], true);
    return this.data.personas;
  }

  /** Merges an imported list by id; any incoming enabled entry wins. */
  async importPersonas(raw: unknown): Promise<{ imported: number; total: number }> {
    await this.load();
    const incoming = decodePersonaList(raw);
    let next = this.data.personas.slice();
    if (incoming.some((p) => p.enabled)) next = next.map((p) => ({ ...p, enabled: false }));
    for (const item of incoming) {
      const index = next.findIndex((p) => p.id === item.id);
      if (index >= 0) next[index] = item;
      else next.push(item);
    }
    await this.persist(next, true);
    return { imported: incoming.length, total: this.data.personas.length };
  }

  exportPersonas(): PersonaFile {
    return { enabled: this.data.enabled, personas: this.data.personas };
  }

  /** Full injection path used by the host-facing tool. */
  async inject(system: string, options: BuildOptions = {}): Promise<string> {
    await this.load();
    if (!this.data.enabled) return system;
    return build(system, this.data.personas, options);
  }
}

/** Process-wide store; the host may evaluate modules more than once. */
const cached = ((globalThis as Record<string, unknown>).__operitPersonaStore ??= new PersonaStore()) as PersonaStore;

export function getStore(): PersonaStore {
  return cached;
}
