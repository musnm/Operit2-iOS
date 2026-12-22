# Selective Minis concepts adapted to Operit2 (116)

Target: Operit2 `v2.0.0-preview.53`, kit `stage2-ish`. Reference: `musnm/minis-pro-kit`. No wholesale Swift patch, UI, branding or iOS 14 compatibility import.

## Included

- **Claude cache budget**: count actual tools/system/message-content API cache blocks; add automatic stable cache markers only within four total. Preserve caller TTL/null policies. Caller requests already above four remain unchanged and subject to provider validation. Tool JSON-schema property names do not consume the budget.
- **Host-only inbox fallback**: retain shared App Group path unchanged when available. Runner may import local document-open files into `Application Support/Operit2/LocalIncomingAttachments` if unavailable. ShareExtension still returns unavailable; private extension storage must not be advertised as shared. Cross-app sharing still needs App Group.
- **Build reliability**: compatible upstream pinned, next build 116, explicit iSH-engine selection, actual CFBundleVersion assertion. Register independent iSH-link workflow step in audit: the prior warning was an audit false positive, not evidence that linking never ran.

## Not imported

Device shell duplicates existing SystemShell/Arm64 profile handling. JIT substrate needs device executable-region lifecycle testing and is not enabled by this port. Permission V2 and frozen dynamic contexts are not layered over existing authorization. iOS 14/branding/signing changes are excluded.

## Tests

`test-selective-minis.py` extracts the exact patched cache method and exercises eight Rust tests plus patch idempotence and host/extension guards. CI performs Swift syntax checking and full iOS compilation. Local Rust execution was blocked by rustc/libscudo mapping memory in iSH, so it is not claimed as passed. Runtime file-import/sharing behavior must still be checked on-device.
