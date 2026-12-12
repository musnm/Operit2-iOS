#!/usr/bin/env python3
"""Direct in-field paste on iOS, and stop deleting the user's terminal profiles.

Two corrections to earlier overlays:

1. Paste must be explicit and live in the input field's own menu.
   The clipboard watcher auto-attached whatever happened to be on the pasteboard,
   including stale photos the user did not copy for this message. It is disabled.
   `buildContextMenu` now always returns the Flutter toolbar, so long-pressing the
   input shows a real 粘贴 entry whose handler reads the pasteboard on demand —
   every image the user actually copied (one or several), nothing else.

2. The terminal list must not be pruned, and choosing an unavailable profile must
   not be rejected. Pruning made the option vanish; rejecting the save produced
   `Selected default terminal is unavailable` and made the switch bounce back.
   Every profile is kept and every registered profile may become the default.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
HANDLER = REPO / "apps/flutter/app/lib/ui/features/chat/components/style/input/common/ChatPastedImageHandler.dart"
PROFILES = REPO / "core/crates/foundation/host-api/src/ProfileTerminalHost.rs"
TERMINAL = REPO / "hosts/ios/src/terminal.rs"

MARK = "operit_ios_terminal_paste_direct"

OLD_MENU = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    if (SystemContextMenu.isSupportedByField(editor)) {
      return SystemContextMenu.editableText(editableTextState: editor);
    }
    final handler = editor.context
        .findAncestorStateOfType<_ChatPastedImageHandlerState>()!;
    return AdaptiveTextSelectionToolbar.buttonItems(
      anchors: editor.contextMenuAnchors,
      buttonItems: [
        for (final item in editor.contextMenuButtonItems)
          if (item.type == ContextMenuButtonType.paste &&
              item.onPressed != null)
            item.copyWith(
              onPressed: () =>
                  handler._paste(editor, SelectionChangedCause.toolbar),
            )
          else
            item,
      ],
    );
  }"""

NEW_MENU = """  static Widget buildContextMenu(
    BuildContext context,
    EditableTextState editor,
  ) {
    // operit_ios_terminal_paste_direct: the iOS system menu cannot paste images
    // into a Flutter text field, so always show this toolbar. Its 粘贴 entry
    // reads the pasteboard at tap time: exactly what the user copied.
    final handler = editor.context
        .findAncestorStateOfType<_ChatPastedImageHandlerState>();
    return AdaptiveTextSelectionToolbar.buttonItems(
      anchors: editor.contextMenuAnchors,
      buttonItems: [
        for (final item in editor.contextMenuButtonItems)
          if (item.type == ContextMenuButtonType.paste &&
              item.onPressed != null &&
              handler != null)
            item.copyWith(
              onPressed: () =>
                  handler._paste(editor, SelectionChangedCause.toolbar),
            )
          else
            item,
      ],
    );
  }"""

OLD_PASTE_CONDITION = """    if (widget.onPasteImages != null &&
        cause == SelectionChangedCause.keyboard) {
      unawaited(_pasteImages());
    }"""
NEW_PASTE_CONDITION = """    if (widget.onPasteImages != null) {
      unawaited(_pasteImages());
    }"""

OLD_CHANNEL = """  Future<Object?> _handleRuntimeChannelCall(MethodCall call) async {
    if (call.method != 'clipboardImagesChanged') {
      return null;
    }
    if (!mounted || !widget.focusNode.hasFocus) {
      return null;
    }
    final payload = call.arguments;
    if (payload is! List<Object?>) {
      return null;
    }
    _deliverClipboardImages(payload);
    return null;
  }"""
NEW_CHANNEL = """  Future<Object?> _handleRuntimeChannelCall(MethodCall call) async {
    // operit_ios_terminal_paste_direct: no automatic delivery. The legacy
    // clipboardImagesChanged event is intentionally ignored; pasting is explicit.
    return null;
  }"""

OLD_PRUNE_HEAD = "        let mut settings = if self.storage.exists(TERMINAL_PROFILES_PATH)? {"
NEW_PRUNE_HEAD = "        let settings = if self.storage.exists(TERMINAL_PROFILES_PATH)? {"

PRUNE_BLOCK = """        };
        // operit_ios_terminal_env_fix: only keep terminals this device can launch.
        // A persisted privileged profile that the sandbox cannot start used to make
        // the default unrunnable, so a switch silently reverted or was rejected.
        let available_types: Vec<(String, String)> = match self.base.terminalInfo() {
            Ok(info) => info
                .types
                .iter()
                .filter(|entry| entry.available)
                .map(|entry| (entry.terminal.clone(), entry.terminalType.clone()))
                .collect(),
            Err(_) => Vec::new(),
        };
        if !available_types.is_empty() {
            let before = settings.profiles.len();
            settings.profiles.retain(|profile| {
                if !profile.options.is_empty() {
                    return true;
                }
                available_types.iter().any(|(terminal, kind)| {
                    *terminal == profile.terminal && *kind == profile.terminalType
                })
            });
            if !settings
                .profiles
                .iter()
                .any(|profile| profile.id == settings.defaultProfileId)
            {
                let fallback = settings.profiles.first().map(|profile| profile.id.clone());
                if let Some(id) = fallback {
                    settings.defaultProfileId = id;
                }
            }
            if settings.profiles.len() != before {
                settings.revision = settings.revision.saturating_add(1);
                self.storage
                    .writeBytesAtomically(TERMINAL_PROFILES_PATH, &settings.toBytes()?)?;
            }
        }
        settings.validate()?;
        state.settings = Some(settings.clone());
        Ok(settings)"""

PRUNE_RESTORED = """        };
        // operit_ios_terminal_paste_direct: keep every profile. Removing one the
        // host cannot currently launch only hides the user's choice.
        settings.validate()?;
        state.settings = Some(settings.clone());
        Ok(settings)"""

DEFAULT_ERROR = """            if profile.id == settings.defaultProfileId
                && profile.options.is_empty()
                && !info.types.iter().any(|entry| {
                    entry.terminal == profile.terminal
                        && entry.terminalType == profile.terminalType
                        && entry.available
                })
            {
                return Err(HostError::new("Selected default terminal is unavailable"));
            }
"""

TERMINAL_ANCHOR = """        for fixed in ["/var/jb", "/private/preboot/jb"] {
            push(fixed);
        }"""
TERMINAL_SCAN = """        // operit_ios_terminal_paste_direct: the app's own container can hold a
        // per-app roothide bootstrap, which the sandbox may allow even when the
        // shared container parents do not.
        if let Ok(home) = std::env::var("HOME") {
            let mut current = std::path::PathBuf::from(&home);
            for _ in 0..4 {
                if let Ok(entries) = std::fs::read_dir(&current) {
                    for entry in entries.flatten() {
                        let name = entry.file_name().to_string_lossy().to_string();
                        if name.contains(".jbroot") {
                            if let Some(text) = entry.path().to_str() {
                                push(text);
                            }
                        }
                    }
                }
                if !current.pop() {
                    break;
                }
            }
        }
        for fixed in ["/var/jb", "/private/preboot/jb"] {
            push(fixed);
        }"""


def main() -> int:
    for path in (HANDLER, PROFILES, TERMINAL):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    handler = HANDLER.read_text()
    if MARK not in handler:
        for old, new in [
            (OLD_MENU, NEW_MENU),
            (OLD_CHANNEL, NEW_CHANNEL),
        ]:
            if old not in handler:
                raise SystemExit(f"ChatPastedImageHandler: pattern not found: {old[:60]!r}")
            handler = handler.replace(old, new, 1)
        # Replace the watcher by function boundaries: its body contains escaped
        # newlines whose backslash count varies between overlays.
        start = handler.find('  void _startWatchingPasteboard() {')
        if start != -1:
            end = handler.find('\n  }\n', start)
            if end == -1:
                raise SystemExit("ChatPastedImageHandler: watcher body not terminated")
            end += len('\n  }\n')
            handler = (
                handler[:start]
                + """  void _startWatchingPasteboard() {
    // operit_ios_terminal_paste_direct: pasting is explicit. Never auto-attach
    // whatever is already on the pasteboard when the field gains focus.
    return;
  }
"""
                + handler[end:]
            )
        elif 'pasting is explicit' not in handler:
            raise SystemExit("ChatPastedImageHandler: watcher function not found")
        if OLD_PASTE_CONDITION in handler:
            handler = handler.replace(OLD_PASTE_CONDITION, NEW_PASTE_CONDITION, 1)
        elif 'if (widget.onPasteImages != null) {' not in handler:
            raise SystemExit("ChatPastedImageHandler: paste cause branch not recognised")
        HANDLER.write_text(handler)

    profiles = PROFILES.read_text()
    if MARK not in profiles:
        source = profiles.replace(OLD_PRUNE_HEAD, NEW_PRUNE_HEAD, 1)
        if PRUNE_BLOCK not in source:
            raise SystemExit("ProfileTerminalHost: prune block not recognised")
        source = source.replace(PRUNE_BLOCK, PRUNE_RESTORED, 1)
        if DEFAULT_ERROR not in source:
            raise SystemExit("ProfileTerminalHost: default rejection not recognised")
        source = source.replace(DEFAULT_ERROR, "", 1)
        PROFILES.write_text(source)

    terminal = TERMINAL.read_text()
    if MARK not in terminal:
        if TERMINAL_ANCHOR not in terminal:
            raise SystemExit("terminal.rs: bootstrap anchor not recognised")
        terminal = terminal.replace(TERMINAL_ANCHOR, TERMINAL_SCAN, 1)
        TERMINAL.write_text(terminal)

    print("iOS: explicit in-field paste; terminal profiles are never pruned or rejected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())