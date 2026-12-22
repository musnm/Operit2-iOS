#!/usr/bin/env python3
"""Restore process-wide iSH live-memory feed and measured legacy fallback budget."""
from pathlib import Path
HERE = Path(__file__).resolve().parent
shim = HERE / 'ish_runtime_shim.mm'
raw = (HERE / 'ish_memory_governor.inc').read_text()
headers = ''.join(line + '\n' for line in raw.splitlines() if line.startswith('#include '))
body = '\n'.join(line for line in raw.splitlines() if not line.startswith('#include ')) + '\n'
marker = 'operit_ios_ish_dynamic_memory_v1'
call = '    ORTInstallMemoryGovernor();\n\n'
source = shim.read_text()
if marker in source:
    if body not in source or source.count(call) != 1:
        raise SystemExit('partial or unknown iSH dynamic-memory patch')
    print('iSH dynamic memory governor already applied')
else:
    insertion = '// ---------------------------------------------------------------- kernel ---\n'
    boot = '    int err = mount_root(&realfs, vm->root_directory);\n'
    if source.count(insertion) != 1 or source.count(boot) != 1:
        raise SystemExit('iSH dynamic memory: pinned shim anchor mismatch')
    source = headers + '\n' + source
    source = source.replace(insertion, body + '\n' + insertion, 1)
    source = source.replace(boot, call + boot, 1)
    shim.write_text(source)
    print('iSH dynamic memory: host budget + 250ms footprint/pressure feed installed')
assert 'extern "C" void ish_set_memory_status' in source
assert 'extern "C" void ish_set_anon_page_limit' in source
assert source.index(call) < source.index('    int err = mount_root(')

# This field is still consumed when the legacy engine is selected. It is not
# the stage2 iSH admission controller and must not be mistaken for MemTotal.
bridge = Path.cwd() / 'apps/flutter/app/ios/Runner/Arm64TerminalBridge.mm'
text = bridge.read_text()
bridge_marker = 'operit_ios_dynamic_memory_config_v2'
old = '  config.resident_memory_limit = 512ULL * 1024 * 1024;'
new = '''  // operit_ios_dynamic_memory_config_v2: measured budget, not fabricated MemTotal.
  const uint64_t available = static_cast<uint64_t>(os_proc_available_memory());
  config.resident_memory_limit = available > 0
      ? available - available / 5
      : (512ULL << 20);'''
if bridge_marker not in text:
    if text.count(old) != 1:
        raise SystemExit('legacy memory configuration anchor mismatch')
    if '#include <os/proc.h>' not in text and '#import <os/proc.h>' not in text:
        text = '#include <os/proc.h>\n' + text
    bridge.write_text(text.replace(old, new, 1))
elif new not in text:
    raise SystemExit('partial legacy memory configuration patch')
print('legacy measured budget verified; stage2 uses live iSH governor')
