/**
 * Package main entry: registration only.
 *
 * The host requires `manifest.main` to be a CommonJS module whose
 * `registerToolPkg()` registers UI surfaces and returns true. Tool definitions
 * do not live here — they are declared in the METADATA block of dist/tools.js,
 * which manifest.subpackages[].entry points at.
 */
import { registerSettingsChannel } from "./settings-channel";

const TITLE = { zh: "思维注入", en: "Thought Injection" };

/** Registers the settings screen and its toolbox entry. */
export function registerToolPkg(): boolean {
  registerSettingsChannel();
  (ToolPkg as unknown as {
    registerToolboxUiModule(definition: Record<string, unknown>): void;
  }).registerToolboxUiModule({
    id: "settings",
    runtime: "compose_dsl",
    screen: "dist/ui/settings/index.ui.js",
    title: TITLE,
  });
  return true;
}

module.exports = { registerToolPkg };
