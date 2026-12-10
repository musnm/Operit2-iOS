/**
 * Settings bridge for the UI screen.
 *
 * The screen cannot touch the config store directly, so it calls this tool
 * through ctx.callTool and gets the same snapshot the main entry would produce.
 *
 * Exported with the same `export async function` shape as every other tool: the
 * compiled module must carry an `exports.settingsTool` binding too, because the
 * runtime resolves some tools through the named exports rather than only the
 * trailing module.exports object.
 */
async function settingsTool(args: Args): Promise<unknown> {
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
