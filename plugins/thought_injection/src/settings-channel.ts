/**
 * Settings IPC channel shared by the main runtime and the screen.
 *
 * The handler map lives per execution context, so the main entry registers it.
 * The screen reaches the same actions through the thought_settings tool, which
 * forwards here — a screen cannot touch the config store directly.
 */
import { PersonaError } from "./persona";
import { getStore } from "./persona-engine";
import { installDefault } from "./tools";

export const SETTINGS_CHANNEL = "thought.settings";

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

/** Handles every settings action. Never returns persona prompt bodies. */
export async function settingsRequest(request: SettingsRequest): Promise<unknown> {
  const store = await getStore().load();
  switch (request?.action) {
    case "status":
      return snapshotOf();
    case "toggle":
      await store.setEnabled(!store.isEnabled);
      return snapshotOf();
    case "activate":
      if (!request.id) throw new PersonaError("缺少思维 ID");
      await store.activateOnly(request.id);
      return snapshotOf();
    case "deactivate":
      await store.deactivateAll();
      return snapshotOf();
    case "reset":
      await store.resetBuiltins();
      return snapshotOf();
    case "install-default":
      await installDefault({});
      return snapshotOf();
    case "export":
      return {
        snapshot: await snapshotOf(),
        json: JSON.stringify(store.exportPersonas(), null, 2),
      };
    default:
      throw new PersonaError("未知的设置操作");
  }
}

/** Registers the IPC handler in whichever runtime calls it. */
export function registerSettingsChannel(): void {
  (ToolPkg as unknown as {
    ipc: { on(channel: string, handler: (payload: unknown) => Promise<unknown>): void };
  }).ipc.on(SETTINGS_CHANNEL, (payload) => settingsRequest(payload as SettingsRequest));
}
