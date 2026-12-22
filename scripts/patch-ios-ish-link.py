#!/usr/bin/env python3
"""stage2-ish: link the OpenMinis/ish-arm64 runtime into the iOS Runner target.

Run from the root of a checked-out AAswordman/Operit2 tree (CI invokes it as
`python3 .buildkit/scripts/patch-ios-ish-link.py` right after the defect-fix
pipeline, only when ish_engine == 'build').

What it does (idempotent):
  1. copies .buildkit/scripts/ish_runtime_shim.mm into
     apps/flutter/app/ios/Runner/ish_runtime_shim.mm and adds it to the Runner
     target's Sources build phase;
  2. adds build-ish/lib/ios-arm64/libishcore.a as a PBXFileReference and a file
     in the Runner Frameworks build phase (the legacy liboperit_arm64.a stays
     linked untouched);
  3. for every Runner target build configuration (Debug/Profile/Release):
       HEADER_SEARCH_PATHS += $(SRCROOT)/../../../../build-ish/include
                             $(SRCROOT)/../../../../build-ish/include/app
       OTHER_LDFLAGS       += -lsqlite3 -framework CoreFoundation
       GCC_PREPROCESSOR_DEFINITIONS += GUEST_ARM64=1

Paths are relative to apps/flutter/app/ios (SRCROOT): four levels up is the
GITHUB_WORKSPACE root where build-ish/ is produced by build-ish-xcframework.sh.
build-ish may not exist yet when this runs (it is built later in the job), so
existence is only reported as a note, never asserted.
"""
from pathlib import Path
import json
import re
import shutil
import sys

root = Path.cwd()
ios = root / "apps/flutter/app/ios"
pbx_path = ios / "Runner.xcodeproj/project.pbxproj"
shim_src = Path(__file__).resolve().parent / "ish_runtime_shim.mm"
governor_src = Path(__file__).resolve().parent / "ish_memory_governor.inc"
bridge_dst = ios / "Runner/Arm64TerminalBridge.mm"
HEADER_MARK = "// operit_ios_ish_memory_governor_header_v1"
BODY_MARK = "// operit_ios_ish_memory_governor_body_v1"
BUDGET_MARK = "// operit_ios_stage2_memory_budget_v1"
shim_dst = ios / "Runner/ish_runtime_shim.mm"
diagnostics = root / "diagnostics"

SHIM_FILE_REF = "15A000000000000000000001"
SHIM_BUILD_FILE = "15A000000000000000000002"
ISH_LIB_FILE_REF = "15A000000000000000000003"
ISH_LIB_BUILD_FILE = "15A000000000000000000004"

RUNNER_CONFIG_IDS = [
    "97C147061CF9000F007C117D",  # Runner Debug
    "97C147071CF9000F007C117D",  # Runner Release
    "249021D4217E4FDB00AE95B9",  # Runner Profile
]

ISH_INCLUDE_PATHS = [
    '"$(SRCROOT)/../../../../build-ish/include",',
    '"$(SRCROOT)/../../../../build-ish/include/app",',
]
ISH_LDFLAGS = [
    '"-lsqlite3",',
    '"-framework",',
    "CoreFoundation,",
]


def fail(message: str) -> "None":
    print(f"patch-ios-ish-link: ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def insert_once(text: str, anchor: str, addition: str, label: str) -> str:
    if addition in text:
        return text
    count = text.count(anchor)
    if count != 1:
        fail(f"anchor for {label} matched {count} times (expected 1)")
    return text.replace(anchor, anchor + addition, 1)


def patch_array_setting(block: str, key: str, new_items: list[str], where: str,
                        dedupe: bool = True) -> str:
    """Append entries to `KEY = ( ... );` inside a buildSettings block."""
    pattern = re.compile(
        r"(?ms)^(\t+" + re.escape(key) + r" = \(\n)(.*?)(^\t+\);\n)"
    )
    match = pattern.search(block)
    if match is None:
        fail(f"{where}: {key} array not found")
    existing = match.group(2)
    missing = [item for item in new_items if item not in existing] if dedupe else list(new_items)
    if not missing:
        return block
    indent = re.match(r"\t+", match.group(1)).group(0) + "\t"
    addition = "".join(f"{indent}{item}\n" for item in missing)
    new_block = block[: match.end(2)] + addition + block[match.end(2):]
    return new_block


# ---------------------------------------------------------------- shim source
if not pbx_path.is_file():
    fail(f"project.pbxproj not found: {pbx_path} (run from the Operit2 checkout root)")
if not shim_src.is_file():
    fail(f"shim source not found: {shim_src}")
if not shim_dst.parent.is_dir():
    fail(f"Runner directory not found: {shim_dst.parent}")

# Always derive the destination from the pristine source, then apply marked, idempotent edits.
shim_text = shim_src.read_text()
if not governor_src.is_file():
    fail(f"shared memory governor not found: {governor_src}")
inc = governor_src.read_text()
header = "\n".join(line for line in inc.splitlines() if line.startswith("#include "))
body = "\n".join(line for line in inc.splitlines() if not line.startswith("#include "))
if shim_text.count(HEADER_MARK) > 1: fail("governor header marker is not unique")
if shim_text.count(BODY_MARK) > 1: fail("governor body marker is not unique")
if shim_text.count("operit_ios_ish_memory_governor_boot_v1") > 1: fail("governor boot marker is not unique")
if shim_text.count("operit_ios_ish_jit_default_on_v1") > 1: fail("JIT default marker is not unique")
if HEADER_MARK not in shim_text:
    anchor = "#include <unistd.h>\n"
    if shim_text.count(anchor) != 1: fail("shim include anchor must match exactly once")
    shim_text = shim_text.replace(anchor, anchor + header + "\n" + HEADER_MARK + "\n", 1)
if BODY_MARK not in shim_text:
    anchor = "namespace {\n"
    if shim_text.count(anchor) != 1: fail("shim namespace anchor must match exactly once")
    # Function definitions must be outside namespace and extern-C. Insert before namespace.
    shim_text = shim_text.replace(anchor, body + "\n" + BODY_MARK + "\n\n" + anchor, 1)
# Exactly one call before first boot mount, under the existing kernel mutex.
call = "    ORTInstallMemoryGovernor(); // operit_ios_ish_memory_governor_boot_v1\n"
anchor = "    int err = mount_root(&realfs, vm->root_directory);\n"
if call not in shim_text:
    if shim_text.count(anchor) != 1: fail("kernel boot mount anchor must match exactly once")
    shim_text = shim_text.replace(anchor, call + anchor, 1)
# Default-on JIT before any guest kernel initialization; caller can still override earlier explicitly.
setenv = '    setenv("ISH_JIT", "1", 1); // operit_ios_ish_jit_default_on_v1\n'
anchor = "    pthread_mutex_lock(&g_kernel_mutex);\n"
if setenv not in shim_text:
    if shim_text.count(anchor) != 1: fail("kernel mutex anchor must match exactly once")
    shim_text = shim_text.replace(anchor, setenv + anchor, 1)
shim_dst.write_text(shim_text)
if shim_dst.read_text() != shim_text: fail("failed to write patched shim")

pbx = pbx_path.read_text()
changes = [str(shim_dst.relative_to(root))]
if not bridge_dst.is_file():
    fail(f"Arm64TerminalBridge.mm missing after defect fixes: {bridge_dst}")
if bridge_dst.is_file():
    bridge = bridge_dst.read_text()
    if BUDGET_MARK not in bridge:
        old = "  config.resident_memory_limit = 512ULL * 1024 * 1024;"
        if bridge.count(old) != 1: fail("Arm64TerminalBridge resident memory anchor must match exactly once")
        include_anchor = "#include <unistd.h>\n"
        if bridge.count(include_anchor) != 1: fail("Arm64TerminalBridge include anchor must match exactly once")
        bridge = bridge.replace(include_anchor, include_anchor + "#include <os/proc.h>\n", 1)
        bridge = bridge.replace(old, "  // This legacy API fallback is not the stage2 guest budget; iSH governor is the primary constraint.\n  uint64_t available = static_cast<uint64_t>(os_proc_available_memory());\n  config.resident_memory_limit = available >= 256ULL * 1024 * 1024\n      ? (available - available / 5) : 512ULL * 1024 * 1024; // " + BUDGET_MARK, 1)
        bridge_dst.write_text(bridge)
        changes.append(str(bridge_dst.relative_to(root)))
    elif bridge.count(BUDGET_MARK) != 1:
        fail("memory budget marker is not unique")
    elif "#include <os/proc.h>" not in bridge or "os_proc_available_memory()" not in bridge:
        fail("memory budget marker exists without os_proc budget implementation")

# ------------------------------------------------------------- pbxproj part 1
if SHIM_FILE_REF in pbx:
    required = [
        SHIM_FILE_REF, SHIM_BUILD_FILE, ISH_LIB_FILE_REF, ISH_LIB_BUILD_FILE,
        "build-ish/include", "libishcore.a", "-lsqlite3", "GUEST_ARM64=1",
        "ish_runtime_shim.mm",
    ]
    missing = [token for token in required if token not in pbx]
    if missing:
        fail("project.pbxproj is partially patched; missing: " + ", ".join(missing))
    print("patch-ios-ish-link: project.pbxproj already patched (idempotent skip)")
else:
    # 1. PBXBuildFile entries
    pbx = insert_once(
        pbx,
        "/* Begin PBXBuildFile section */\n",
        f"\t\t{SHIM_BUILD_FILE} /* ish_runtime_shim.mm in Sources */ = "
        f"{{isa = PBXBuildFile; fileRef = {SHIM_FILE_REF} /* ish_runtime_shim.mm */; }};\n"
        f"\t\t{ISH_LIB_BUILD_FILE} /* libishcore.a in Frameworks */ = "
        f"{{isa = PBXBuildFile; fileRef = {ISH_LIB_FILE_REF} /* libishcore.a */; }};\n",
        "PBXBuildFile section",
    )

    # 2. PBXFileReference entries
    pbx = insert_once(
        pbx,
        "/* Begin PBXFileReference section */\n",
        f"\t\t{SHIM_FILE_REF} /* ish_runtime_shim.mm */ = "
        f'{{isa = PBXFileReference; lastKnownFileType = sourcecode.cpp.objcpp; '
        f'path = ish_runtime_shim.mm; sourceTree = "<group>"; }};\n'
        f"\t\t{ISH_LIB_FILE_REF} /* libishcore.a */ = "
        f'{{isa = PBXFileReference; explicitFileType = archive.ar; name = libishcore.a; '
        f'path = "../../../../build-ish/lib/ios-arm64/libishcore.a"; sourceTree = SOURCE_ROOT; }};\n',
        "PBXFileReference section",
    )

    # 3. Runner group (source file) + Frameworks group (static library)
    pbx = insert_once(
        pbx,
        "3D2A10282D000001003D2A10 /* Arm64RootFilesystem.h */,\n",
        f"\t\t\t\t{SHIM_FILE_REF} /* ish_runtime_shim.mm */,\n",
        "Runner group children",
    )
    pbx = insert_once(
        pbx,
        "3D2A10312D000001003D2A10 /* liboperit_arm64.a */,\n",
        f"\t\t\t\t{ISH_LIB_FILE_REF} /* libishcore.a */,\n",
        "Frameworks group children",
    )

    # 4. Runner target build phases (Sources + Frameworks)
    pbx = insert_once(
        pbx,
        "3D2A10262D000001003D2A10 /* Arm64RootFilesystem.mm in Sources */,\n",
        f"\t\t\t\t{SHIM_BUILD_FILE} /* ish_runtime_shim.mm in Sources */,\n",
        "Runner Sources build phase",
    )
    pbx = insert_once(
        pbx,
        "3D2A10302D000001003D2A10 /* liboperit_arm64.a in Frameworks */,\n",
        f"\t\t\t\t{ISH_LIB_BUILD_FILE} /* libishcore.a in Frameworks */,\n",
        "Runner Frameworks build phase",
    )

    # 5. Runner target build settings, one XCBuildConfiguration block at a time
    for config_id in RUNNER_CONFIG_IDS:
        block_pattern = re.compile(
            r"(?ms)^\t\t" + re.escape(config_id) + r" /\* [^*\n]+ \*/ = \{\n.*?^\t\t\};"
        )
        matches = list(block_pattern.finditer(pbx))
        if len(matches) != 1:
            fail(f"Runner build configuration {config_id} not found uniquely")
        block = matches[0].group(0)
        where = f"configuration {config_id}"

        if "build-ish/include" not in block:
            block = patch_array_setting(block, "HEADER_SEARCH_PATHS", ISH_INCLUDE_PATHS, where)
        if "-lsqlite3" not in block:
            # Append the full "-lsqlite3 / -framework CoreFoundation" group:
            # the block already contains an unrelated "-framework WebKit" pair,
            # so deduplicating token by token would strand CoreFoundation.
            block = patch_array_setting(block, "OTHER_LDFLAGS", ISH_LDFLAGS, where,
                                        dedupe=False)

        if "GCC_PREPROCESSOR_DEFINITIONS" in block:
            if "GUEST_ARM64=1" not in block:
                block = patch_array_setting(
                    block, "GCC_PREPROCESSOR_DEFINITIONS", ['"GUEST_ARM64=1",'], where
                )
        else:
            anchor = "\t\t\t\tCODE_SIGN_ENTITLEMENTS = Runner/Runner.entitlements;\n"
            if block.count(anchor) != 1:
                fail(f"{where}: CODE_SIGN_ENTITLEMENTS anchor not found")
            addition = (
                "\t\t\t\tGCC_PREPROCESSOR_DEFINITIONS = (\n"
                '\t\t\t\t\t"$(inherited)",\n'
                '\t\t\t\t\t"GUEST_ARM64=1",\n'
                "\t\t\t\t);\n"
            )
            block = block.replace(anchor, anchor + addition, 1)

        pbx = pbx[: matches[0].start()] + block + pbx[matches[0].end():]

    # Verify the result before writing back.
    for token in (
        SHIM_FILE_REF, SHIM_BUILD_FILE, ISH_LIB_FILE_REF, ISH_LIB_BUILD_FILE,
        "$(SRCROOT)/../../../../build-ish/include",
        "$(SRCROOT)/../../../../build-ish/include/app",
        '"../../../../build-ish/lib/ios-arm64/libishcore.a"',
        '"-lsqlite3"', "CoreFoundation", "GUEST_ARM64=1",
    ):
        if token not in pbx:
            fail(f"post-check failed: {token!r} missing from patched pbxproj")

    pbx_path.write_text(pbx)
    changes.append(str(pbx_path.relative_to(root)))
    print("patch-ios-ish-link: patched project.pbxproj")

# ---------------------------------------------------------------- diagnostics
lib_path = root / "build-ish/lib/ios-arm64/libishcore.a"
if not lib_path.is_file():
    print(
        "patch-ios-ish-link: note: build-ish/lib/ios-arm64/libishcore.a is not "
        "present yet (expected: built later in this job)"
    )

diagnostics.mkdir(exist_ok=True)
report = {
    "stage2_ish_link": True,
    "modified": changes,
    "runner_config_ids": RUNNER_CONFIG_IDS,
    "header_search_paths_added": [
        "$(SRCROOT)/../../../../build-ish/include",
        "$(SRCROOT)/../../../../build-ish/include/app",
    ],
    "ldflags_added": ["-lsqlite3", "-framework CoreFoundation"],
    "preprocessor_definitions_added": ["GUEST_ARM64=1"],
    "linked_library": "build-ish/lib/ios-arm64/libishcore.a",
    "shim": "apps/flutter/app/ios/Runner/ish_runtime_shim.mm",
    "legacy_liboperit_arm64_kept": True,
    "memory_governor": True,
    "jit_default": "ISH_JIT=1",
    "memory_budget_fallback": "80% available; 512MiB floor below 256MiB; governor is primary",
    "ish_lib_present_at_patch_time": lib_path.is_file(),
}
(diagnostics / "ish-link-patch.json").write_text(json.dumps(report, indent=2) + "\n")
print("patch-ios-ish-link: done ->", ", ".join(changes))
