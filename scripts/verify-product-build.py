#!/usr/bin/env python3
"""No feature claim without compiled source markers and a recorded build identity."""
import argparse
import json
import plistlib
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument('--app')
p.add_argument('--build-number',default='117')
a=p.parse_args()
root=Path.cwd()
checks={
 'native_shell': ('hosts/ios/src/terminal.rs','operit_ios_native_shell_v2'),
 'native_probe': ('hosts/ios/src/terminal.rs','operit_ios_native_shell_probe_v2'),
 'hybrid': ('hosts/ios/src/terminal.rs','HYBRID_TERMINAL'),
 'dynamic_memory': ('apps/flutter/app/ios/Runner/ish_runtime_shim.mm','operit_ios_ish_dynamic_memory_v1'),
 'memory_feed': ('apps/flutter/app/ios/Runner/ish_runtime_shim.mm','ish_set_memory_status(footprint + available'),
 'legacy_memory': ('apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm','operit_ios_dynamic_memory_config_v2'),
 'cache_budget': ('core/crates/provider/services/src/chat/llmprovider/ClaudeProvider.rs','operit_ios_selective_cache_budget'),
 'inbox_fallback': ('apps/flutter/app/ios/Shared/IncomingFileStore.swift','operit_ios_selective_inbox_fallback'),
 'tool_params': ('core/crates/plugin/sdk/src/JsExecutionRuntimeBridge.script.js','operit_ios_tool_param_tolerant'),
}
for feature,(file,marker) in checks.items():
 path=root/file
 if not path.is_file() or marker not in path.read_text():
  raise SystemExit(f'missing requested feature: {feature} ({file})')
 print(f'PASS {feature}')
manifest=root/'build-ish/manifest.json'
if not manifest.is_file(): raise SystemExit('missing built iSH manifest')
data=json.loads(manifest.read_text())
if data.get('engine')!='OpenMinis/ish-arm64' or data.get('jit') is not True:
 raise SystemExit('wrong engine or JIT was not compiled')
record={'requested_build':a.build_number,'features':list(checks),'ish':data}
if a.app:
 app=Path(a.app)
 with (app/'Info.plist').open('rb') as f: info=plistlib.load(f)
 if str(info.get('CFBundleVersion'))!=a.build_number:
  raise SystemExit(f'wrong IPA version: {info.get("CFBundleVersion")} != {a.build_number}')
 record['app']={k:info.get(k) for k in ['CFBundleVersion','CFBundleIdentifier','CFBundleShortVersionString']}
 print(f'PASS CFBundleVersion={a.build_number}')
Path('diagnostics').mkdir(exist_ok=True)
Path('diagnostics/product-verification.json').write_text(json.dumps(record,indent=2)+'\n')
print('Product source/engine/version gate passed; device runtime testing is separate.')
