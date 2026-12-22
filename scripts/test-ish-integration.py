#!/usr/bin/env python3
"""Dry-run the actual iSH link patch in the CI checkout layout."""
from pathlib import Path
import subprocess, tempfile

ROOT = Path(__file__).resolve().parent
KIT_ROOT = ROOT.parent
APP_ROOT = KIT_ROOT.parent
build = (ROOT / 'build-ish-xcframework.sh').read_text()
workflow_path = KIT_ROOT / '.github/workflows/build-operit2-complete.yml'
if not workflow_path.is_file():
    workflow_path = APP_ROOT / '.github/workflows/build-operit2-complete.yml'
workflow = workflow_path.read_text()
assert build.count('-Djit_emit="$JIT_OPT"') == 2
assert "'jit_emit': jit == 'true'" in build and "ISH_JIT='$JIT_OPT'" in build
assert 'region = NULL;' in build and 'dual_map = false;' in build and 'gadget execution' in build
assert "ISH_JIT: '1'" in workflow
assert "${{ github.event.inputs.build_number || '117' }}" in workflow
assert 'python3 .buildkit/scripts/test-ish-memory.py' in workflow
assert 'python3 .buildkit/scripts/test-ish-integration.py' in workflow
assert 'operit_ios_ish_memory_governor_boot_v1' in workflow

pbx = '''/* Begin PBXBuildFile section */
/* End PBXBuildFile section */
/* Begin PBXFileReference section */
/* End PBXFileReference section */
3D2A10282D000001003D2A10 /* Arm64RootFilesystem.h */,
3D2A10312D000001003D2A10 /* liboperit_arm64.a */,
3D2A10262D000001003D2A10 /* Arm64RootFilesystem.mm in Sources */,
3D2A10302D000001003D2A10 /* liboperit_arm64.a in Frameworks */,
'''
for ident in ['97C147061CF9000F007C117D','97C147071CF9000F007C117D','249021D4217E4FDB00AE95B9']:
    pbx += f'''\t\t{ident} /* Fixture */ = {{
\t\t\tbuildSettings = {{
\t\t\t\tHEADER_SEARCH_PATHS = (
\t\t\t\t\t"$(inherited)",
\t\t\t\t);
\t\t\t\tOTHER_LDFLAGS = (
\t\t\t\t\t"$(inherited)",
\t\t\t\t);
\t\t\t\tCODE_SIGN_ENTITLEMENTS = Runner/Runner.entitlements;
\t\t\t}};
\t\t}};
'''
with tempfile.TemporaryDirectory(prefix='ish-link-fixture-') as td:
    root = Path(td)
    runner = root / 'apps/flutter/app/ios/Runner'
    runner.mkdir(parents=True)
    (root / 'apps/flutter/app/ios/Runner.xcodeproj').mkdir(parents=True)
    (root / 'apps/flutter/app/ios/Runner.xcodeproj/project.pbxproj').write_text(pbx)
    (root / 'diagnostics').mkdir()
    (runner / 'Arm64TerminalBridge.mm').write_text('#include <unistd.h>\nvoid fixture(){\n  config.resident_memory_limit = 512ULL * 1024 * 1024;\n}\n')
    fixture_kit = root / '.buildkit/scripts'
    fixture_kit.mkdir(parents=True)
    for name in ['patch-ios-ish-link.py','ish_runtime_shim.mm','ish_memory_governor.inc']:
        (fixture_kit / name).write_bytes((ROOT / name).read_bytes())
    cmd = ['python3', str(fixture_kit / 'patch-ios-ish-link.py')]
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    shim = (runner / 'ish_runtime_shim.mm').read_text()
    assert shim.count('operit_ios_ish_memory_governor_header_v1') == 1
    assert shim.count('operit_ios_ish_memory_governor_body_v1') == 1
    assert shim.count('operit_ios_ish_memory_governor_boot_v1') == 1
    assert shim.count('setenv("ISH_JIT", "1", 1)') == 1
    bridge = (runner / 'Arm64TerminalBridge.mm').read_text()
    assert 'os_proc_available_memory()' in bridge and 'available / 5' in bridge
    before = (root / 'apps/flutter/app/ios/Runner.xcodeproj/project.pbxproj').read_text()
    result = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    after = (root / 'apps/flutter/app/ios/Runner.xcodeproj/project.pbxproj').read_text()
    assert before == after and shim.count('ORTInstallMemoryGovernor();') == 1
print('PASS actual patch source fixture dry-run: links, governor, JIT, budget, idempotence')