#!/usr/bin/env python3
"""Visible iSH JIT preference, default OFF; plus opt-in memory governor gate."""
from pathlib import Path

root = Path.cwd()
here = Path(__file__).resolve().parent

# Make the runtime memory governor explicitly opt-in in the link patcher.
# The boot-time page limit remains; the live sampler/brake only runs when
# OPERIT_ISH_MEMORY_GOVERNOR=1, avoiding startup crashes in normal launches.
link = here / "patch-ios-ish-link.py"
if link.is_file():
    t = link.read_text()
    old = 'call = "    ORTInstallMemoryGovernor(); // operit_ios_ish_memory_governor_boot_v1\\n"'
    new = 'call = \'    if (getenv("OPERIT_ISH_MEMORY_GOVERNOR") != NULL && strcmp(getenv("OPERIT_ISH_MEMORY_GOVERNOR"), "1") == 0) ORTInstallMemoryGovernor(); // operit_ios_ish_memory_governor_boot_v1\\n\''
    if old in t:
        link.write_text(t.replace(old, new, 1))
        print("memory governor gated behind OPERIT_ISH_MEMORY_GOVERNOR=1")

shims = [p for p in (here / "ish_runtime_shim.mm", root / "apps/flutter/app/ios/Runner/ish_runtime_shim.mm") if p.is_file()]
if not shims:
    raise SystemExit("ish_runtime_shim.mm not found")

for path in shims:
    s = path.read_text()
    if "operit_ios_ish_jit_toggle_v1" in s:
        continue
    inc = "#include <unistd.h>\n"
    if s.count(inc) != 1:
        raise SystemExit(f"shim include anchor count={s.count(inc)}")
    if "#import <Foundation/Foundation.h>" not in s:
        s = s.replace(inc, inc + "#import <Foundation/Foundation.h>\n", 1)
    helper = """// operit_ios_ish_jit_toggle_v1: default OFF; preference is only a request.
void ORTApplyJitPreference() {
    NSUserDefaults *defaults = [NSUserDefaults standardUserDefaults];
    BOOL enabled = NO;
    if ([defaults objectForKey:@"operit.ish.jit.enabled"] != nil)
        enabled = [defaults boolForKey:@"operit.ish.jit.enabled"];
    setenv("ISH_JIT", enabled ? "1" : "0", 1);
}

"""
    anchor = "int ORTEnsureKernel(ort_arm64_vm *vm) {\n"
    boot = "    int err = mount_root(&realfs, vm->root_directory);\n"
    if s.count(anchor) != 1 or s.count(boot) != 1:
        raise SystemExit(f"shim anchors kernel={s.count(anchor)} boot={s.count(boot)}")
    s = s.replace(anchor, helper + anchor, 1)
    s = s.replace(boot, "    ORTApplyJitPreference(); // operit_ios_ish_jit_toggle_call_v1\n" + boot, 1)
    path.write_text(s)

swift = root / "apps/flutter/app/ios/Runner/AppleRuntimeChannel.swift"
if swift.is_file():
    s = swift.read_text()
    if "operit_ios_ish_jit_toggle" not in s:
        anchor = "  private func handle(call: FlutterMethodCall, result: @escaping FlutterResult) {\n"
        case = '    case "dataRescue":\n'
        if s.count(anchor) != 1 or s.count(case) != 1:
            raise SystemExit("Swift anchor mismatch")
        helpers = """  // operit_ios_ish_jit_toggle: persisted preference, default false.
  private static let ishJitKey = "operit.ish.jit.enabled"
  private static func ishJitJson(_ e: Bool) -> String {
    return e ? "{\\"ok\\":true,\\"value\\":true}" : "{\\"ok\\":true,\\"value\\":false}"
  }
  private static func ishJitArgument(_ a: Any?) -> Bool? {
    if let v = a as? Bool { return v }
    return (a as? [String: Any])?["value"] as? Bool
  }

"""
        cases = """    case "getIshJitEnabled":
      result(Self.ishJitJson(UserDefaults.standard.bool(forKey: Self.ishJitKey)))
    case "setIshJitEnabled":
      guard let enabled = Self.ishJitArgument(call.arguments) else {
        result(FlutterError(code: "INVALID_ARGS", message: "setIshJitEnabled expects a boolean", details: nil))
        return
      }
      UserDefaults.standard.set(enabled, forKey: Self.ishJitKey)
      result(Self.ishJitJson(enabled))
"""
        s = s.replace(anchor, helpers + anchor, 1).replace(case, cases + case, 1)
        swift.write_text(s)

dart = root / "apps/flutter/app/lib/ui/features/settings/workspace/TerminalProfilesSettings.dart"
if dart.is_file():
    s = dart.read_text()
    if "operit_ios_ish_jit_toggle" not in s:
        mat = "import 'package:flutter/material.dart';\n"
        field = "  bool _storageBusy = false;\n"
        init = "    unawaited(_load());\n    unawaited(_loadStorage());\n"
        build = "        if (_storage != null || _storageError != null) _storageSection(l10n),\n"
        for name, anchor in (("material", mat), ("field", field), ("init", init), ("build", build)):
            if s.count(anchor) != 1:
                raise SystemExit(f"Dart {name} anchor count={s.count(anchor)}")
        if "package:flutter/foundation.dart" not in s:
            s = s.replace(mat, mat + "import 'package:flutter/foundation.dart' show TargetPlatform, defaultTargetPlatform;\n", 1)
        s = s.replace(field, field + "  bool _ishJitEnabled = false;\n  bool _ishJitLoading = true; // operit_ios_ish_jit_toggle\n", 1)
        s = s.replace(init, init + "    unawaited(_loadIshJit());\n", 1)
        methods = """  Future<void> _loadIshJit() async {
    try {
      const channel = MethodChannel('operit/runtime');
      final response = await channel.invokeMethod<Object?>('getIshJitEnabled');
      final decoded = response is String ? jsonDecode(response) : response;
      if (mounted && decoded is Map && decoded['ok'] == true && decoded['value'] is bool) {
        setState(() {
          _ishJitEnabled = decoded['value'] as bool;
          _ishJitLoading = false;
        });
        return;
      }
    } catch (_) {}
    if (mounted) setState(() => _ishJitLoading = false);
  }

  Future<void> _setIshJit(bool value) async {
    try {
      const channel = MethodChannel('operit/runtime');
      final response = await channel.invokeMethod<Object?>('setIshJitEnabled', <String, Object?>{'value': value});
      final decoded = response is String ? jsonDecode(response) : response;
      if (decoded is Map && decoded['ok'] == true && decoded['value'] is bool) {
        if (mounted) setState(() => _ishJitEnabled = decoded['value'] as bool);
        ScaffoldMessenger.maybeOf(context)?.showSnackBar(
          const SnackBar(content: Text('iSH JIT 偏好已保存，重启 App 生效；普通启动仍回退解释执行')),
        );
      }
    } catch (_) {}
  }

  Widget _ishJitSection(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(top: 12),
      child: SwitchListTile(
        key: const ValueKey('operit-ish-jit-toggle'),
        title: const Text('允许 iSH 原生 JIT（重启生效）'),
        subtitle: const Text('仅在通过支持 JIT 的方式打开（如 RepoStore「通过 JIT 打开」）时才有作用；普通打开会回退解释执行。'),
        value: _ishJitEnabled,
        onChanged: _ishJitLoading ? null : (v) => unawaited(_setIshJit(v)),
      ),
    );
  }

"""
        marker = "  /// Loads the saved profiles and host-registered editing capabilities together.\n"
        if s.count(marker) != 1:
            raise SystemExit("Dart method anchor mismatch")
        s = s.replace(marker, methods + marker, 1)
        s = s.replace(build, "        if (defaultTargetPlatform == TargetPlatform.iOS) _ishJitSection(context),\n" + build, 1)
        dart.write_text(s)

print("iSH JIT toggle patch applied (default OFF; memory governor opt-in)")
