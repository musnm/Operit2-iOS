#!/usr/bin/env python3
"""Restore the process-wide iSH live-memory feed before kernel startup.
Run after existing app patches, before patch-ios-ish-link copies the shim.
Headers remain outside the C++ namespace. Requires real pinned-kernel symbols.
"""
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
