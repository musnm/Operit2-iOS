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

# --- 1) JS runtime snapshot: ignore undefined object values -----------------
js = root / "core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js"
s = js.read_text()
anchor = "if (array && ((key >>> 0) >= length || '' + (key >>> 0) !== key)) throw new TypeError('Tool request contains a non-JSON array hole or property');\n"
marker = "                if (!array && descriptor.value === undefined) continue; // operit_ios_tool_param_tolerant\n"
if "operit_ios_tool_param_tolerant" not in s:
    assert s.count(anchor) == 1, s.count(anchor)
    s = s.replace(anchor, anchor + marker)
    js.write_text(s)

# --- 2) Rust plugin tool bridge: ignore undeclared parameters ---------------
rs = root / "core/crates/plugin/javascript-bridge/src/javascript/JsToolManager.rs"
s = rs.read_text()
if "operit_ios_tool_param_tolerant" not in s:
    i = s.index("                None => {\n                    let allowed")
    j = s.index("            };\n            let value = self.convertToolParameterValue", i)
    new = '''                None => {
                    // operit_ios_tool_param_tolerant: undeclared parameters are
                    // logged and ignored instead of failing the whole call.
                    eprintln!(
                        "[tool-param-tolerant] Ignoring unknown tool parameter: {}:{}",
                        request.tool_name,
                        parameterName
                    );
                    continue;
                }
'''
    s = s[:i] + new + s[j:]
    rs.write_text(s)

assert "operit_ios_tool_param_tolerant" in js.read_text()
assert "operit_ios_tool_param_tolerant" in rs.read_text()
print("tool parameter tolerance applied")
