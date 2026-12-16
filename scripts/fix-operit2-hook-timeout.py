#!/usr/bin/env python3
"""Stop a slow/timed-out pre-hook from killing the whole chat turn.

Works on both upstream shapes:
  * old: ToolPkgPreHookTimeout::runHook with budget.hasExpired()/remainingForHook()
  * new (v2.0.0-preview.53+): remainingTimeoutMillis().ok_or_else(...) and an
    `if budget.remainingTimeoutMillis().is_none() { return Err(...) }` second gate.

A pre-hook is optional enrichment: when the shared before-hook deadline is gone,
skip the hook (log it) and let the turn continue instead of returning
TOOLPKG_BEFORE_HOOK_TIMEOUT and leaving the composer stuck.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TARGET = REPO / "core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs"
MARK = "operit_ios_hook_timeout_fix"

# ---- old upstream shape -----------------------------------------------------
EXPIRED_OLD = """                if budget.hasExpired() {
                    return Err(manager.reportToolPkgHookTimeout(packageName, hookId, stage));
                }
                Ok(result)"""

EXPIRED_NEW = """                if budget.hasExpired() {
                    // operit_ios_hook_timeout_fix: a pre-hook is optional enrichment.
                    // Reporting the timeout as a turn error aborts the whole response
                    // stream and leaves the conversation stuck in a non-terminal state,
                    // which then blocks every later action. Log it and continue.
                    let reason = manager.reportToolPkgHookTimeout(packageName, hookId, stage);
                    eprintln!("operit_ios_hook_timeout_fix: skipping hook after deadline: {reason}");
                    return Ok(None);
                }
                Ok(result)"""

REMAINING_OLD = """        self.remainingTimeoutMillis()
            .ok_or_else(|| manager.reportToolPkgHookTimeout(packageName, hookId, event))
    }"""

REMAINING_NEW = """        // operit_ios_hook_timeout_fix: an exhausted budget no longer aborts the turn.
        match self.remainingTimeoutMillis() {
            Some(millis) => Ok(millis),
            None => {
                let reason = manager.reportToolPkgHookTimeout(packageName, hookId, event);
                eprintln!("operit_ios_hook_timeout_fix: hook budget exhausted: {reason}");
                Ok(1)
            }
        }
    }"""

# ---- new upstream shape (v2.0.0-preview.53+) --------------------------------
NEW_FIRST_GATE_OLD = """                let timeout = budget
                    .remainingTimeoutMillis()
                    .ok_or_else(|| manager.reportToolPkgHookTimeout(packageName, hookId, stage))?;"""

NEW_FIRST_GATE_NEW = """                // operit_ios_hook_timeout_fix: exhausted budget skips the hook, not the turn.
                let timeout = match budget.remainingTimeoutMillis() {
                    Some(millis) => millis,
                    None => {
                        let reason = manager.reportToolPkgHookTimeout(packageName, hookId, stage);
                        eprintln!("operit_ios_hook_timeout_fix: hook budget exhausted: {reason}");
                        return Ok(None);
                    }
                };"""

NEW_SECOND_GATE_OLD = """                if budget.remainingTimeoutMillis().is_none() {
                    return Err(manager.reportToolPkgHookTimeout(packageName, hookId, stage));
                }"""

NEW_SECOND_GATE_NEW = """                if budget.remainingTimeoutMillis().is_none() {
                    // operit_ios_hook_timeout_fix: skip the hook, do not abort the response stream.
                    let reason = manager.reportToolPkgHookTimeout(packageName, hookId, stage);
                    eprintln!("operit_ios_hook_timeout_fix: hook timed out after run: {reason}");
                    return Ok(None);
                }"""


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()

    if MARK in source:
        print("hook timeout overlay already applied")
        return 0

    applied = 0

    # new upstream shape
    if NEW_FIRST_GATE_OLD in source:
        source = source.replace(NEW_FIRST_GATE_OLD, NEW_FIRST_GATE_NEW, 1)
        applied += 1
    if NEW_SECOND_GATE_OLD in source:
        source = source.replace(NEW_SECOND_GATE_OLD, NEW_SECOND_GATE_NEW, 1)
        applied += 1

    # old upstream shape
    if EXPIRED_OLD in source:
        source = source.replace(EXPIRED_OLD, EXPIRED_NEW, 1)
        applied += 1
    if REMAINING_OLD in source:
        source = source.replace(REMAINING_OLD, REMAINING_NEW, 1)
        applied += 1

    if applied == 0:
        # Upstream may have refactored the file again; do not break the build for
        # an optional timeout-degradation patch.
        print("ToolPkgPreHookTimeout: anchors not found on this upstream; skipped")
        return 0

    TARGET.write_text(source)
    print(f"ToolPkgPreHookTimeout: degraded {applied} timeout path(s) to skip-and-continue")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
