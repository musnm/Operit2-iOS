#!/usr/bin/env python3
"""Fix guest-memory patch anchor drift (c_api.cpp).

Upstream no longer has `return nullptr;\\n}` immediately followed by
`extern "C" int ort_arm64_bind(`. Re-anchor on the bind symbol alone so the
memory-limit functions are inserted right before it.
"""
from __future__ import annotations

import sys
from pathlib import Path

TARGET = Path.cwd() / ".buildkit/scripts/operit2-ios-guest-memory.py"
OLD = '''OLD_CAPI_CREATE_END = """    return nullptr;
}
extern "C" int ort_arm64_bind("""'''
NEW = "OLD_CAPI_CREATE_END = 'extern \"C\" int ort_arm64_bind('  # operit_ios_gm_anchor"

OLD2 = '''NEW_CAPI_CREATE_END = """    return nullptr;
}
extern "C" int ort_arm64_set_memory_limit'''
NEW2 = '''NEW_CAPI_CREATE_END = """extern "C" int ort_arm64_set_memory_limit'''


def main() -> int:
    if not TARGET.is_file():
        print("guest-memory anchor: script missing, skip")
        return 0
    src = TARGET.read_text()
    if "operit_ios_gm_anchor" in src:
        print("guest-memory anchor: already applied")
        return 0
    if OLD not in src or OLD2 not in src:
        print("guest-memory anchor: pattern not matched, skip")
        return 0
    src = src.replace(OLD, NEW, 1).replace(OLD2, NEW2, 1)
    TARGET.write_text(src)
    print("guest-memory anchor: re-anchored on ort_arm64_bind")
    return 0


if __name__ == "__main__":
    sys.exit(main())
