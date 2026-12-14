#!/usr/bin/env python3
"""Inject a Presentation V1 envelope for every compose_dsl route.

Plugins read `ctx.useState("presentation", null)`; the host only forwarded `input`
in the DSL initial state, so pages like ui:memory-attachment / ui:group-execution
red-screened. Fix at the single convergence point that builds runtime options and
wrap the raw input into {requestId, input} when the caller did not already supply
one (the toolpkg.ui.present dialog path already does).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path.cwd()
LAUNCHER = ROOT / "apps/flutter/app/lib/ui/features/packages/screens/ToolPkgUiLauncherScreen.dart"
MARK = "operit_ios_presentation_fix"

OLD_IMPORT = "import '../../../common/contributions/PluginWorkspacePresentation.dart';"
NEW_IMPORT = ("import '../../../common/contributions/PluginWorkspacePresentation.dart';\n"
              "import '../../../common/contributions/ContributionPresentationResult.dart';")

OLD_FIELD = "  int _nextComposeRequestId = 0;"
NEW_FIELD = """  int _nextComposeRequestId = 0;

  // operit_ios_presentation_fix: owns the envelope when the caller did not supply one.
  ContributionPresentationContext? _ownedPresentation;

  Map<String, Object?> _presentationSeedState() {
    final state = widget.initialState;
    if (state.containsKey('presentation')) return state;
    final input = state['input'];
    if (input is! Map) return state;
    final owned = _ownedPresentation ??=
        ContributionPresentationContext.create(input: input);
    return <String, Object?>{
      ...state,
      'presentation': <String, Object?>{
        'requestId': owned.requestId,
        'input': input,
      },
    };
  }"""

OLD_UPD = "      if (updateInputs) '__operit_input_state': widget.initialState,"
NEW_UPD = "      if (updateInputs) '__operit_input_state': _presentationSeedState(),"

OLD_INIT = "      if (initializeState) 'state': widget.initialState,"
NEW_INIT = "      if (initializeState) 'state': _presentationSeedState(),"


def apply(path: Path, old: str, new: str, label: str) -> None:
    src = path.read_text()
    if old not in src:
        raise SystemExit(f"{label}: pattern not found")
    path.write_text(src.replace(old, new, 1))
    print(f"{label}: patched")


def main() -> int:
    if not LAUNCHER.is_file():
        raise SystemExit(f"missing {LAUNCHER}")
    if MARK in LAUNCHER.read_text():
        print("presentation: already patched")
        return 0
    apply(LAUNCHER, OLD_IMPORT, NEW_IMPORT, "import")
    apply(LAUNCHER, OLD_FIELD, NEW_FIELD, "helper")
    apply(LAUNCHER, OLD_UPD, NEW_UPD, "__operit_input_state")
    apply(LAUNCHER, OLD_INIT, NEW_INIT, "state")
    print("presentation: envelope injected for compose_dsl routes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
