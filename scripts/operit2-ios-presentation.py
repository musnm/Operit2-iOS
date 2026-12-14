#!/usr/bin/env python3
"""Inject a Presentation V1 envelope for every compose_dsl route.

Improved fallback: callers such as the chat attachment panel may spread their
params directly into initialState (mode/ownerKey/folderPath) without an `input`
key. Collect those params into `input` so presentation is never null.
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
    Object? rawInput = state['input'];
    if (rawInput is! Map) {
      rawInput = <String, Object?>{
        for (final e in state.entries)
          if (e.key != 'presentation' && e.key != 'input') e.key: e.value,
      };
    }
    final input = rawInput as Map;
    final owned = _ownedPresentation ??=
        ContributionPresentationContext.create(input: input);
    debugPrint('operit_ios_presentation_fix seed: input=$input requestId=${owned.requestId}');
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


def apply(old: str, new: str, label: str) -> None:
    src = LAUNCHER.read_text()
    if old not in src:
        raise SystemExit(f"{label}: pattern not found")
    LAUNCHER.write_text(src.replace(old, new, 1))
    print(f"{label}: patched")


def main() -> int:
    if not LAUNCHER.is_file():
        raise SystemExit(f"missing {LAUNCHER}")
    src = LAUNCHER.read_text()
    if MARK in src and "rawInput is! Map" in src:
        print("presentation: already patched (improved)")
        return 0
    if MARK in src:
        # Replace old helper body with the improved one.
        start = src.find("  // operit_ios_presentation_fix")
        end = src.find("\n  }", start)
        if start != -1 and end != -1:
            LAUNCHER.write_text(src[:start] + NEW_FIELD.split("\n", 2)[2] + src[end:])
            print("presentation: helper upgraded to improved fallback")
            return 0
    apply(OLD_IMPORT, NEW_IMPORT, "import")
    apply(OLD_FIELD, NEW_FIELD, "helper")
    apply(OLD_UPD, NEW_UPD, "__operit_input_state")
    apply(OLD_INIT, NEW_INIT, "state")
    print("presentation: envelope injected (improved fallback)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
