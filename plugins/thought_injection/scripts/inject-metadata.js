#!/usr/bin/env node
/**
 * Injects the tool METADATA block into the compiled tools module.
 *
 * The declaration is ~16 KB of JSON; keeping it inline in tools.ts made every
 * edit to that file a 29 KB write, and one clobbered rewrite silently dropped
 * every tool declaration. It lives in tools.metadata.json instead and is
 * prepended here, so tsc output alone is not a valid package — always run this
 * after tsc (the npm scripts do).
 *
 * Also enforces the two invariants the runtime depends on:
 *   - every declared tool is a key of module.exports
 *   - every module.exports key is declared
 */
const fs = require("fs");
const path = require("path");

const root = path.resolve(__dirname, "..");
const metadataPath = path.join(root, "src", "tools.metadata.json");
const toolsPath = path.join(root, "dist", "tools.js");

if (!fs.existsSync(toolsPath)) {
  console.error("dist/tools.js not found — run tsc first");
  process.exit(1);
}

const metadata = fs.readFileSync(metadataPath, "utf8").trim();
const declared = JSON.parse(metadata).tools.map((t) => t.name);

let src = fs.readFileSync(toolsPath, "utf8");
// Strip any block from a previous run so the step is idempotent.
src = src.replace(/^\/\* METADATA[\s\S]*?\*\/\n/, "");

const block = `/* METADATA\n${metadata}\n*/\n`;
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
