#!/usr/bin/env python3
"""operit_ios_tool_param_tolerant.

1. JS snapshot ignores undefined values instead of failing a call.
2. Plugin bridge logs/ignores undeclared tool parameters.
3. Standard terminal cwd "/" (or empty) means omitted -> default terminal dir;
   other illegal paths are still rejected.
4. Add direct rootless/roothide shell candidates under /usr/bin.
"""
from pathlib import Path

root = Path.cwd()
marker = "operit_ios_tool_param_tolerant"

js = root / "core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js"
rs = root / "core/crates/plugin/javascript-bridge/src/javascript/JsToolManager.rs"
_terminal = root / "core/crates/tool/services/src/tools/defaultTool/standard/StandardTerminalTools.rs"

# --- 1) JS runtime snapshot: ignore undefined object values -----------------
s = js.read_text()
if marker not in s:
    anchor = "if (array && ((key >>> 0) >= length || '' + (key >>> 0) !== key)) throw new TypeError('Tool request contains a non-JSON array hole or property');\n"
    if s.count(anchor) != 1:
        raise SystemExit(f"JS anchor count={s.count(anchor)} in {js}")
    s = s.replace(
        anchor,
        anchor + f"                if (!array && descriptor.value === undefined) continue; // {marker}\n",
    )
    js.write_text(s)

# --- 2) Rust plugin tool bridge: ignore undeclared parameters ---------------
s = rs.read_text()
if marker not in s:
    start = "                None => {\n                    let allowed"
    end = "            };\n            let value = self.convertToolParameterValue"
    if s.count(start) != 1 or s.count(end) != 1:
        raise SystemExit(
            f"RS anchor count start={s.count(start)} end={s.count(end)} in {rs}"
        )
    i = s.index(start)
    j = s.index(end, i)
    new = f'''                None => {{
                    // {marker}: undeclared parameters are logged and ignored
                    // instead of failing the whole call.
                    eprintln!(
                        "[tool-param-tolerant] Ignoring unknown tool parameter: {{}}:{{}}",
                        request.tool_name,
                        parameterName
                    );
                    continue;
                }}
'''
    rs.write_text(s[:i] + new + s[j:])

js_n = js.read_text().count(marker)
rs_n = rs.read_text().count(marker)
print(f"::warning::param-tolerant markers js={js_n} rs={rs_n}")
print(f"tool parameter tolerance applied js={js_n} rs={rs_n}")
if js_n < 1 or rs_n < 1:
    raise SystemExit(f"markers missing after patch: js={js_n} rs={rs_n}")

# --- 3) Terminal tool: cwd "/" means default terminal directory -------------
cwd_marker = "operit_ios_terminal_cwd_root_default"
ts = _terminal.read_text()
if cwd_marker not in ts:
    old = '        let requested = cwd.or_else(|| base.as_ref().map(|_| "."));\n'
    new = ('        // ' + cwd_marker + ': "/" is the terminal root, not a workspace-relative path.\n'
           '        let cwd = cwd.filter(|path| { let trimmed = path.trim(); !trimmed.is_empty() && trimmed != "/" });\n'
           + old)
    if ts.count(old) != 1:
        raise SystemExit(f"terminal cwd anchor count={ts.count(old)} in {_terminal}")
    ts = ts.replace(old, new, 1)
    _terminal.write_text(ts)
print("terminal cwd root tolerance applied:", _terminal.read_text().count(cwd_marker))


# --- 4) Rootless/roothide direct shell candidates ---------------------------
_term = root / "hosts/ios/src/terminal.rs"
ts = _term.read_text()
marker = "operit_ios_shell_direct_candidates"
if marker not in ts:
    old = """    fn candidateSystemShells() -> Vec<String> {
        let mut shells = Vec::new();
"""
    new = """    fn candidateSystemShells() -> Vec<String> {
        // operit_ios_shell_direct_candidates: rootless/roothide devices expose
        // bootstrap binaries in /usr/bin directly while the /var/jb symlink
        // chain may be invisible inside the app sandbox.
        let mut shells = vec![
            "/usr/bin/dash".to_string(),
            "/usr/bin/bash".to_string(),
            "/usr/bin/zsh".to_string(),
        ];
"""
    if ts.count(old) != 1:
        raise SystemExit(f"terminal candidateSystemShells anchor count={ts.count(old)}")
    ts = ts.replace(old, new, 1)
    _term.write_text(ts)
print("direct shell candidates:", _term.read_text().count(marker))
