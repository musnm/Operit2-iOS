#!/usr/bin/env node
/**
 * Injects the tool METADATA block into the compiled tools module.
 *
 * The declaration is ~16 KB of JSON. Keeping it inline in tools.ts made every
 * edit to that file a 29 KB write, and one clobbered rewrite silently dropped
 * every tool declaration — the package then loads with no tools at all. It is
 * split across tools.metadata.1.json / .2.json (each small enough to edit in one
 * go) and merged here into a single METADATA block on dist/tools.js.
 *
 * tsc output alone is therefore not a valid package: always run this after tsc.
 * The npm scripts do.
 *
 * Also enforces the two invariants the runtime depends on:
 *   - every declared tool is a key of module.exports
 *   - every module.exports key is declared
 */
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const srcDir = path.join(root, "src");
const toolsPath = path.join(root, "dist", "tools.js");

const parts = ["tools.metadata.1.json", "tools.metadata.2.json"].map((name) =>
  JSON.parse(fs.readFileSync(path.join(srcDir, name), "utf8")),
);
const merged = {
  ...parts[0],
  tools: parts.flatMap((p) => p.tools),
};
const declared = merged.tools.map((t) => t.name);

if (!fs.existsSync(toolsPath)) {
  console.error("dist/tools.js not found — run tsc first");
  process.exit(1);
}

let src = fs.readFileSync(toolsPath, "utf8");
// Strip any block from a previous run so the step is idempotent.
src = src.replace(/^\/\* METADATA[\s\S]*?\*\/\n/, "");

const block = `/* METADATA\n${JSON.stringify(merged, null, 2)}\n*/\n`;
fs.writeFileSync(toolsPath, block + src);

// Load the module with the host globals stubbed to read its real exports.
globalThis.PluginConfig = { async use(_n, d) { return d; }, async flush() {} };
globalThis.ToolPkg = { ipc: { on() {} }, registerToolboxUiModule() {} };
delete require.cache[require.resolve(toolsPath)];
const exported = Object.keys(require(toolsPath)).filter((k) => k.startsWith("thought_"));

const missing = declared.filter((n) => !exported.includes(n));
const extra = exported.filter((n) => !declared.includes(n));
if (missing.length || extra.length) {
  console.error("METADATA and module.exports disagree");
  if (missing.length) console.error("  declared but not exported:", missing);
  if (extra.length) console.error("  exported but not declared:", extra);
  process.exit(1);
}

console.log(`injected METADATA: ${declared.length} tools declared and exported`);
