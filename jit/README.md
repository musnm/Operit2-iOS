# iSH JIT stage2

Run `patch_jit_runtime.py TREE` on a private checkout. JIT is explicitly opt-in: ORT_ISH_JIT=1 is frozen into ISH_JIT before kernel startup; default is gadgets. Existing map_dual/MAP_JIT is used. The native getter reports jit_on and executable-region availability without triggering initialization. If region allocation fails, execution remains gadgets and the UI reports the state. No entitlements or external StikDebug provider are required; external provisioning remains deferred.

Build flags emitted by the patcher are `ISH_JIT=1` and `jit_emit=true`.