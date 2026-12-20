#!/usr/bin/env python3
"""operit_ios_tool_param_tolerant.

The model sometimes sends parameters the plugin tool schema does not declare
(e.g. `timeout` / `timeout_ms` for super_admin:terminal), and occasionally a
value that is not plain JSON. Both used to kill the whole tool call:

  1. JsExecutionRuntimeBridge.script.js threw
     "Tool request contains a non-JSON value" for an `undefined` object value.
     -> skip `undefined` keys on plain objects instead of throwing.
  2. JsToolManager.rs threw "Unknown tool parameter: ...".
     -> log and ignore the undeclared parameter, keep the call alive.
"""
from pathlib import Path

root = Path.cwd()
marker = "operit_ios_tool_param_tolerant"

js = root / "core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js"
rs = root / "core/crates/plugin/javascript-bridge/src/javascript/JsToolManager.rs"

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
