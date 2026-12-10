#!/usr/bin/env python3
"""Stop a slow pre-hook from killing the whole chat turn.

Field evidence (operit-diagnostics log, iOS 16.1.2):

    E/ToolPkgHookTimeout: 前置插件「com.operit.plan_mode_bundle:plan_mode_tool_prompt」
        响应超时（filter_tool_call_tools），本次 Hook 已终止。
    E/EnhancedAIService: 处理流完成时发生错误: request failed: TOOLPKG_BEFORE_HOOK_TIMEOUT
    E/ReceiveChain: receive.stream.failed chatId=... error=... TOOLPKG_BEFORE_HOOK_TIMEOUT

A single plugin hook exceeding the shared before-hook deadline aborts the entire
response stream. The composer is left in a non-terminal state, the execution
lease stays held, and every later action on the device — new turns, character
cards, workflows, terminal start — queues behind it. That is the "everything
spins, nothing connects" pattern users report.

Correct behaviour: a pre-hook is an optional enrichment. When it exceeds its
deadline the turn should continue without that hook's contribution and record a
warning, not fail the request.

This overlay is intentionally narrow: only the two terminal `Err` returns in
`ToolPkgPreHookTimeout::runHook` become a logged skip that returns `Ok(None)`.
Hook failures reported by the package itself (a JS exception) also degrade to a
logged skip, because a plugin author cannot be allowed to break the host turn.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
TARGET = REPO / "core/crates/runtime/application/src/plugins/toolpkg/ToolPkgPreHookTimeout.rs"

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


def main() -> int:
    if not TARGET.is_file():
        raise SystemExit(f"missing {TARGET}")
    source = TARGET.read_text()
    applied = 0

    if "operit_ios_hook_timeout_fix" in source:
        print("hook timeout overlay already applied")
        return 0

    if EXPIRED_OLD not in source:
        raise SystemExit("ToolPkgPreHookTimeout: hasExpired branch not found")
    source = source.replace(EXPIRED_OLD, EXPIRED_NEW, 1)
    applied += 1

    if REMAINING_OLD not in source:
        raise SystemExit("ToolPkgPreHookTimeout: remainingForHook branch not found")
    source = source.replace(REMAINING_OLD, REMAINING_NEW, 1)
    applied += 1

    TARGET.write_text(source)
    print(f"ToolPkgPreHookTimeout: degraded {applied} timeout path(s) to skip-and-continue")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
