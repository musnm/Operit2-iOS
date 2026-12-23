#!/usr/bin/env python3
"""Wire a real, visible iSH native JIT switch through UserDefaults.

The iOS host reads `operit.ish.jit.enabled` before the iSH kernel boots and sets
ISH_JIT to "1" or "0" (missing key defaults to YES). Flutter's settings page can
read and persist the same value through the existing operit/runtime channel.

The patch is idempotent and works both in the normal pipeline (before
patch-ios-ish-link.py installs the shim) and on an already-installed shim.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path.cwd()
BUILDKIT_SCRIPTS = Path(__file__).resolve().parent

SHIM_SOURCE = BUILDKIT_SCRIPTS / "ish_runtime_shim.mm"
SHIM_INSTALLED = REPO / "apps/flutter/app/ios/Runner/ish_runtime_shim.mm"
SWIFT = REPO / "apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift"
DART = (
    REPO
    / "apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart"
)

SHIM_HELPER_MARK = "operit_ios_ish_jit_toggle_v1"
SHIM_CALL_MARK = "operit_ios_ish_jit_toggle_call_v1"
SWIFT_MARK = "operit_ios_ish_jit_toggle"
DART_MARK = "operit_ios_ish_jit_toggle"


def fail(message: str) -> "None":
    print(f"operit2-ios-jit-toggle: ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def patch_shim(path: Path) -> bool:
    source = path.read_text()
    if SHIM_HELPER_MARK in source:
        if (
            source.count(SHIM_HELPER_MARK) != 1
            or source.count(SHIM_CALL_MARK) != 1
            or "operit.ish.jit.enabled" not in source
            or 'setenv("ISH_JIT"' not in source
        ):
            fail(f"{path}: partial iSH JIT preference patch")
        return False

    include_anchor = "#include <unistd.h>\n"
    helper_anchor = "int ORTEnsureKernel(ort_arm64_vm *vm) {\n"
    boot_anchor = "    int err = mount_root(&realfs, vm->root_directory);\n"
    for label, anchor in (
        ("shim include anchor", include_anchor),
        ("ORTEnsureKernel anchor", helper_anchor),
        ("kernel boot anchor", boot_anchor),
    ):
        if source.count(anchor) != 1:
            fail(f"{path}: {label} matched {source.count(anchor)} times")

    if "#import <Foundation/Foundation.h>" not in source:
        source = source.replace(
            include_anchor,
            include_anchor + "#import <Foundation/Foundation.h>\n",
            1,
        )

    helper = f"""// {SHIM_HELPER_MARK}: read the user's JIT switch before booting the kernel.
void ORTApplyJitPreference() {{
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    BOOL enabled = YES;
    if ([defaults objectForKey:@"operit.ish.jit.enabled"] != nil) {{
        enabled = [defaults boolForKey:@"operit.ish.jit.enabled"];
    }}
    setenv("ISH_JIT", enabled ? "1" : "0", 1);
}}

"""
    source = source.replace(helper_anchor, helper + helper_anchor, 1)

    call = f"    ORTApplyJitPreference(); // {SHIM_CALL_MARK}\n"
    source = source.replace(boot_anchor, call + boot_anchor, 1)

    path.write_text(source)
    return True


def patch_swift(path: Path) -> bool:
    if not path.is_file():
        fail(f"missing {path}")
    source = path.read_text()
    if SWIFT_MARK in source:
        for token in (
            "getIshJitEnabled",
            "setIshJitEnabled",
            "operit.ish.jit.enabled",
            "UserDefaults.standard",
        ):
            if token not in source:
                fail(f"{path}: partial iSH JIT channel patch (missing {token})")
        return False

    handle_anchor = (
        "  private func handle(call: FlutterMethodCall, "
        "result: @escaping FlutterResult) {\n"
    )
    case_anchor = '    case "dataRescue":\n'
    for label, anchor in (
        ("handle anchor", handle_anchor),
        ("case anchor", case_anchor),
    ):
        if source.count(anchor) != 1:
            fail(f"{path}: {label} matched {source.count(anchor)} times")

    helpers = f"""  // {SWIFT_MARK}: persisted switch for the native iSH ARM64 JIT.
  private static let ishJitDefaultsKey = "operit.ish.jit.enabled"

  private static func ishJitEnabled() -> Bool {{
    let defaults = UserDefaults.standard
    if defaults.object(forKey: ishJitDefaultsKey) == nil {{
      return true
    }}
    return defaults.bool(forKey: ishJitDefaultsKey)
  }}

  private static func ishJitStateJSON(_ enabled: Bool) -> String {{
    return "{{\\"ok\\":true,\\"value\\":\\(enabled ? "true" : "false")}}"
  }}

  private static func ishJitArgument(_ arguments: Any?) -> Bool? {{
    if let value = arguments as? Bool {{
      return value
    }}
    if let map = arguments as? [String: Any] {{
      if let value = map["value"] as? Bool {{
        return value
      }}
      if let value = map["enabled"] as? Bool {{
        return value
      }}
    }}
    return nil
  }}

"""
    source = source.replace(handle_anchor, helpers + handle_anchor, 1)

    cases = """    case "getIshJitEnabled":
      result(Self.ishJitStateJSON(Self.ishJitEnabled()))
    case "setIshJitEnabled":
      guard let enabled = Self.ishJitArgument(call.arguments) else {
        result(FlutterError(code: "INVALID_ARGS", message: "setIshJitEnabled expects a boolean", details: nil))
        return
      }
      UserDefaults.standard.set(enabled, forKey: Self.ishJitDefaultsKey)
      result(Self.ishJitStateJSON(enabled))
"""
    source = source.replace(case_anchor, cases + case_anchor, 1)
    path.write_text(source)
    return True


def patch_dart(path: Path) -> bool:
    if not path.is_file():
        fail(f"missing {path}")
    source = path.read_text()
    if DART_MARK in source:
        for token in (
            "getIshJitEnabled",
            "setIshJitEnabled",
            "MethodChannel('operit/runtime')",
            "defaultTargetPlatform == TargetPlatform.iOS",
            "iSH 原生 JIT（重启生效）",
        ):
            if token not in source:
                fail(f"{path}: partial iSH JIT UI patch (missing {token})")
        return False

    material_import = "import 'package:flutter/material.dart';\n"
    services_import = "import 'package:flutter/services.dart';\n"
    field_anchor = "  bool _storageBusy = false;\n"
    init_anchor = "    unawaited(_load());\n    unawaited(_loadStorage());\n"
    method_anchor = (
        "  /// Saves a different default without modifying any launch profiles.\n"
    )
    build_anchor = (
        "        if (_storage != null || _storageError != null) "
        "_storageSection(l10n),\n"
    )
    if source.count(material_import) != 1 or source.count(services_import) != 1:
        fail(f"{path}: material/services import anchor mismatch")

    if "package:flutter/foundation.dart" not in source:
        source = source.replace(
            material_import,
            material_import
            + "import 'package:flutter/foundation.dart'\n"
            + "    show TargetPlatform, defaultTargetPlatform;\n",
            1,
        )

    for label, anchor in (
        ("state field anchor", field_anchor),
        ("initState anchor", init_anchor),
        ("selectDefault anchor", method_anchor),
        ("build insertion anchor", build_anchor),
    ):
        if source.count(anchor) != 1:
            fail(f"{path}: {label} matched {source.count(anchor)} times")

    source = source.replace(
        field_anchor,
        field_anchor
        + "  bool _ishJitEnabled = true;\n"
        + "  bool _ishJitLoading = true;\n"
        + "  bool _ishJitSaving = false;\n"
        + "  Object? _ishJitError;\n",
        1,
    )

    source = source.replace(
        init_anchor,
        init_anchor + "    unawaited(_loadIshJitEnabled());\n",
        1,
    )

    methods = f"""  /// Loads the persisted native JIT preference from the iOS host.
  ///
  /// {DART_MARK}: the value lives in NSUserDefaults so the iSH shim can read
  /// it before the kernel boots on the next launch.
  Future<void> _loadIshJitEnabled() async {{
    if (mounted) setState(() => _ishJitLoading = true);
    try {{
      const channel = MethodChannel('operit/runtime');
      final response = await channel.invokeMethod<Object?>('getIshJitEnabled');
      final decoded = response is String ? jsonDecode(response) : response;
      if (decoded is! Map ||
          decoded['ok'] != true ||
          decoded['value'] is! bool) {{
        throw StateError('getIshJitEnabled returned $response');
      }}
      final enabled = decoded['value'] as bool;
      if (!mounted) return;
      setState(() {{
        _ishJitEnabled = enabled;
        _ishJitError = null;
      }});
    }} catch (error) {{
      if (mounted) setState(() => _ishJitError = error);
    }} finally {{
      if (mounted) setState(() => _ishJitLoading = false);
    }}
  }}

  /// Persists the switch through the host and asks for a restart.
  Future<void> _setIshJitEnabled(bool value) async {{
    if (_ishJitSaving) return;
    setState(() {{
      _ishJitSaving = true;
      _ishJitError = null;
    }});
    try {{
      const channel = MethodChannel('operit/runtime');
      final response = await channel.invokeMethod<Object?>(
        'setIshJitEnabled',
        <String, Object?>{{'value': value}},
      );
      final decoded = response is String ? jsonDecode(response) : response;
      if (decoded is! Map ||
          decoded['ok'] != true ||
          decoded['value'] is! bool) {{
        throw StateError('setIshJitEnabled returned $response');
      }}
      final enabled = decoded['value'] as bool;
      if (!mounted) return;
      setState(() => _ishJitEnabled = enabled);
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(content: Text('iSH 原生 JIT 设置已保存，请重启 App 生效')),
      );
    }} catch (error) {{
      if (!mounted) return;
      setState(() => _ishJitError = error);
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        SnackBar(content: Text('iSH 原生 JIT 保存失败：$error')),
      );
    }} finally {{
      if (mounted) setState(() => _ishJitSaving = false);
    }}
  }}

  /// {DART_MARK}: visible iOS-only switch backed by NSUserDefaults.
  Widget _ishJitSection(BuildContext context) {{
    final colors = Theme.of(context).colorScheme;
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: SwitchListTile(
        key: const ValueKey('operit-ish-jit-toggle'),
        secondary: const Icon(Icons.memory_rounded),
        title: const Text('iSH 原生 JIT（重启生效）'),
        subtitle: Text(
          _ishJitError != null
              ? '读取或保存失败：$_ishJitError'
              : _ishJitLoading
              ? '正在读取当前设置…'
              : _ishJitSaving
              ? '正在保存…'
              : '开启后使用原生 ARM64 JIT；修改后需重启 App 生效。',
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
            color: _ishJitError != null ? colors.error : null,
          ),
        ),
        value: _ishJitEnabled,
        onChanged: _ishJitLoading || _ishJitSaving
            ? null
            : (value) => unawaited(_setIshJitEnabled(value)),
      ),
    );
  }}

"""
    source = source.replace(method_anchor, methods + method_anchor, 1)
    source = source.replace(
        build_anchor,
        "        if (defaultTargetPlatform == TargetPlatform.iOS)\n"
        "          _ishJitSection(context),\n"
        + build_anchor,
        1,
    )
    path.write_text(source)
    return True


def main() -> int:
    shim_paths = [path for path in (SHIM_SOURCE, SHIM_INSTALLED) if path.is_file()]
    if not shim_paths:
        fail("ish_runtime_shim.mm not found in buildkit scripts or Runner")
    for path in shim_paths:
        changed = patch_shim(path)
        print(f"iSH JIT shim: {'patched' if changed else 'already present'} ({path})")
    if SHIM_INSTALLED not in shim_paths:
        print("iSH JIT shim: link step will install the patched buildkit source")

    changed = patch_swift(SWIFT)
    print(f"AppleRuntimeChannel: {'patched' if changed else 'already present'}")
    changed = patch_dart(DART)
    print(f"TerminalProfilesSettings: {'patched' if changed else 'already present'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
