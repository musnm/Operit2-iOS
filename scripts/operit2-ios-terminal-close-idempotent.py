#!/usr/bin/env python3
"""Make closing a terminal session idempotent so stale tabs cannot raise errors.

Symptom: closing a Workspace terminal tab raises
`INTERNAL_ERROR: iOS terminal session backend is not registered: ios-arm64-...`
from `RuntimeTerminalService.rs:709`.

Cause: the Rust host owns a live PTY table, the Dart UI owns its own tab list, and
nothing reconciles them. After the ARM64 VM is recycled or the app restarts the
host table is empty while the UI still shows the tab, so closing asks the host to
close a session it no longer knows.

Layer 1 (here): `closeTerminalPty` treats "not registered" as already-closed.
Layer 2 (here): the Dart close path swallows the failure so its tab removal always
runs and no orphan tab accumulates.
Layer 3 (event subscription + reconcile) is a separate follow-up.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
SERVICE = REPO / "core/crates/runtime/application/src/services/RuntimeTerminalService.rs"
PANEL = REPO / "apps/flutter/app/lib/ui/features/chat/components/workspace/WorkspacePanel.dart"

MARK = "operit_ios_terminal_close_fix"

OLD_RUST = """        let _ = targetNodeId;
        self.terminalHost
            .closePtySession(&sessionId)
            .map_err(|error| error.message)?;
        close_terminal_pty_output_stream(&sessionId);"""

NEW_RUST = """        let _ = targetNodeId;
        // operit_ios_terminal_close_fix: closing a session that the host already
        // dropped (VM recycled, app restarted, PTY reaped) means it is closed, so
        // it must not surface as an internal error.
        if let Err(error) = self.terminalHost.closePtySession(&sessionId) {
            if !error.message.contains("not registered") {
                return Err(error.message);
            }
        }
        close_terminal_pty_output_stream(&sessionId);"""

OLD_DART = """    await WidgetsBinding.instance.endOfFrame;
    await WorkspaceTerminalSessions(
      targetNodeId: owner?.nodeId,
    ).closePtySession(sessionId);"""

NEW_DART = """    await WidgetsBinding.instance.endOfFrame;
    try {
      await WorkspaceTerminalSessions(
        targetNodeId: owner?.nodeId,
      ).closePtySession(sessionId);
    } catch (error, stackTrace) {
      // operit_ios_terminal_close_fix: the host may already have dropped this
      // session; the caller still removes the tab, so never abort the close.
      debugPrint('closePtySession failed (ignored): $error\\n$stackTrace');
    }"""


def main() -> int:
    for path in (SERVICE, PANEL):
        if not path.is_file():
            raise SystemExit(f"missing {path}")

    rust = SERVICE.read_text()
    if MARK not in rust:
        if OLD_RUST not in rust:
            raise SystemExit("RuntimeTerminalService: closeTerminalPty shape not recognised")
        rust = rust.replace(OLD_RUST, NEW_RUST, 1)
        SERVICE.write_text(rust)

    dart = PANEL.read_text()
    if MARK not in dart:
        if OLD_DART not in dart:
            raise SystemExit("WorkspacePanel: _closeManualTerminalSession shape not recognised")
        dart = dart.replace(OLD_DART, NEW_DART, 1)
        PANEL.write_text(dart)

    print("terminal close: idempotent on the host, tab removal always runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())