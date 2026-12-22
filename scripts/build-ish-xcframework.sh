#!/usr/bin/env bash
# =============================================================================
# stage2-ish · build OpenMinis/ish-arm64 (iSH fork, ARM64 guest) for iOS and
#              package it as a static xcframework for the Operit2 Runner.
#
#   scripts/build-ish-xcframework.sh [-o OUT_DIR] [--simulator] [--clean] [-h]
#
# Pipeline
#   1. clone OpenMinis/ish-arm64 at the pinned commit below (git fetch <sha>,
#      codeload tarball fallback; never tracks master)
#   2. meson setup <work>/build/ios <src> --cross-file <ios cross file>
#        -Dguest_arch=arm64 --buildtype=release -Dkernel=ish -Dengine=asbestos
#        -Dlog_handler=nslog -Djit=false
#   3. ninja libish.a libish_emu.a libfakefs.a
#   4. lipo -info sanity check, libtool -static merge -> libishcore.a
#   5. xcodebuild -create-xcframework -> $OUT/ISHCore.xcframework
#      (fallback: keep the raw .a files when xcodebuild is missing)
#
# Fixed output layout ($ISH_OUT_DIR, default: <build-kit>/build-ish)
#   ISHCore.xcframework/            ios-arm64 (+ ios-arm64-simulator) slices
#   lib/<slice>/libishcore.a        merged archive (ish + ish_emu + fakefs)
#   lib/<slice>/libish.a libish_emu.a libfakefs.a
#   include/                        ish headers in original layout
#                                   (kernel/…, fs/…, app/ISHShellExecutor.h)
#   ish-runtime.env                 KEY=VALUE consumed by later stages
#   manifest.json                   commit, slices, sha256, sizes
#
# Environment overrides
#   ISH_ARM64_REPO=https://github.com/OpenMinis/ish-arm64.git
#   ISH_ARM64_COMMIT=8a61cd5d3a6e226d6a56cfd556123b8658225f69
#   ISH_WORK_DIR=~/.cache/operit2-ish-arm64   (clone + meson build dirs)
#   ISH_OUT_DIR=<build-kit>/build-ish         (fixed deliverable path)
#   ISH_DEPLOYMENT_TARGET=16.0
#   ISH_BUILD_SIMULATOR=0|1   (default 0: device slice only)
#   ISH_LOG_HANDLER=nslog|dprintf|stderr|os_log     (nslog = what the app uses)
#   ISH_JIT=0|1               (default 0: gadget interpreter, no exec memory)
#   ISH_JOBS=<n>
#   ISH_CC=clang              (candidate is searched in PATH: llvm@23 in CI)
#   ISH_CLEAN=1               (wipe clone and build dirs first)
#   ISH_SKIP_XCFRAMEWORK=1    (stop after staging lib/ + include/)
#   ISH_LIBTOOL=/usr/bin/libtool   (Apple libtool used to merge the archives)
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILDKIT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

ISH_ARM64_REPO="${ISH_ARM64_REPO:-https://github.com/OpenMinis/ish-arm64.git}"
# Pinned: master @ 2026-12-12 "Merge pull request #58 from OpenMinis/release/ios-1.16"
ISH_ARM64_COMMIT="${ISH_ARM64_COMMIT:-8a61cd5d3a6e226d6a56cfd556123b8658225f69}"
ISH_WORK_DIR="${ISH_WORK_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/operit2-ish-arm64}"
ISH_OUT_DIR="${ISH_OUT_DIR:-$BUILDKIT_ROOT/build-ish}"
ISH_DEPLOYMENT_TARGET="${ISH_DEPLOYMENT_TARGET:-16.0}"
ISH_BUILD_SIMULATOR="${ISH_BUILD_SIMULATOR:-0}"
ISH_LOG_HANDLER="${ISH_LOG_HANDLER:-nslog}"
ISH_JIT="${ISH_JIT:-0}"
ISH_CLEAN="${ISH_CLEAN:-0}"
ISH_SKIP_XCFRAMEWORK="${ISH_SKIP_XCFRAMEWORK:-0}"
ISH_CC="${ISH_CC:-clang}"
ISH_JOBS="${ISH_JOBS:-$(sysctl -n hw.ncpu 2>/dev/null || getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
ISH_TARGETS="libish.a libish_emu.a libfakefs.a"

log()  { printf '[ish-xcframework] %s\n' "$*"; }
warn() { printf '[ish-xcframework] WARNING: %s\n' "$*" >&2; }
die()  { printf '[ish-xcframework] ERROR: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        -o|--out)    [ $# -ge 2 ] || die "-o needs a directory"; ISH_OUT_DIR="$2"; shift 2 ;;
        --simulator) ISH_BUILD_SIMULATOR=1; shift ;;
        --clean)     ISH_CLEAN=1; shift ;;
        -h|--help)   sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
        *)           die "unknown argument: $1 (try --help)" ;;
    esac
done

# ---------------------------------------------------------------- preflight --
[ "$(uname -s)" = "Darwin" ] || die "macOS only: needs xcrun + the iOS SDKs"
for tool in xcrun meson ninja git lipo curl; do
    command -v "$tool" >/dev/null 2>&1 || die "missing '$tool' (brew install meson ninja; xcode-select --install)"
done
command -v "$ISH_CC" >/dev/null 2>&1 || die "C compiler '$ISH_CC' not found (brew install llvm@23, or set ISH_CC)"
case "$ISH_JIT" in 1|true|yes) JIT_OPT=true ;; *) JIT_OPT=false ;; esac

log "work dir  : $ISH_WORK_DIR"
log "out dir   : $ISH_OUT_DIR"
log "ish pin   : $ISH_ARM64_COMMIT"
log "cc / jobs : $ISH_CC / $ISH_JOBS"
log "jit / emit : $JIT_OPT / $JIT_OPT"

# ------------------------------------------------------------------- source --
ISH_SRC_DIR="$ISH_WORK_DIR/src"
ISH_PIN_FILE="$ISH_SRC_DIR/.ish-commit"

if [ "$ISH_CLEAN" = "1" ]; then
    log "--clean: removing $ISH_SRC_DIR and $ISH_WORK_DIR/build"
    rm -rf "$ISH_SRC_DIR" "$ISH_WORK_DIR/build"
fi
mkdir -p "$ISH_WORK_DIR"

fetch_tarball() {
    # codeload tarball: used when git cannot fetch the pinned SHA directly
    local slug url tgz
    slug="${ISH_ARM64_REPO#https://github.com/}"
    slug="${slug#git@github.com:}"
    slug="${slug%.git}"
    case "$slug" in
        */*) : ;;
        *) die "cannot derive a GitHub slug from ISH_ARM64_REPO=$ISH_ARM64_REPO" ;;
    esac
    url="https://codeload.github.com/$slug/tar.gz/$ISH_ARM64_COMMIT"
    tgz="$ISH_WORK_DIR/ish-arm64-$ISH_ARM64_COMMIT.tar.gz"
    log "fallback: curl $url"
    curl -fsSL --retry 3 --retry-delay 2 -o "$tgz" "$url" || die "tarball download failed: $url"
    rm -rf "$ISH_SRC_DIR"
    mkdir -p "$ISH_SRC_DIR"
    tar xzf "$tgz" -C "$ISH_SRC_DIR" --strip-components=1 || die "tar extract failed"
    rm -f "$tgz"
}

if [ -f "$ISH_PIN_FILE" ] && [ "$(cat "$ISH_PIN_FILE")" = "$ISH_ARM64_COMMIT" ] \
        && [ -f "$ISH_SRC_DIR/meson.build" ]; then
    log "source already pinned at $ISH_ARM64_COMMIT: $ISH_SRC_DIR"
else
    rm -rf "$ISH_SRC_DIR"
    mkdir -p "$ISH_SRC_DIR"
    log "fetching $ISH_ARM64_REPO @ $ISH_ARM64_COMMIT"
    if git init -q "$ISH_SRC_DIR" 2>/dev/null \
        && git -C "$ISH_SRC_DIR" remote add origin "$ISH_ARM64_REPO" 2>/dev/null \
        && git -C "$ISH_SRC_DIR" fetch -q --depth 1 origin "$ISH_ARM64_COMMIT" 2>/dev/null; then
        git -C "$ISH_SRC_DIR" checkout -q --detach FETCH_HEAD
        got="$(git -C "$ISH_SRC_DIR" rev-parse HEAD)"
        [ "$got" = "$ISH_ARM64_COMMIT" ] || die "fetched $got, expected $ISH_ARM64_COMMIT"
    else
        warn "git fetch of the pinned SHA failed; falling back to the codeload tarball"
        fetch_tarball
    fi
    [ -f "$ISH_SRC_DIR/meson.build" ] || die "ish-arm64 source incomplete: $ISH_SRC_DIR/meson.build missing"
    printf '%s\n' "$ISH_ARM64_COMMIT" > "$ISH_PIN_FILE"
    log "source ready: $ISH_SRC_DIR"
fi

# ---------------------------------------------------------- pinned JIT safety --
# map_dual() owns partial-map cleanup; keep runtime failure on the gadget path.
JIT_SOURCE="$ISH_SRC_DIR/asbestos/guest-arm64/jit.c"
if [ -f "$JIT_SOURCE" ]; then
    python3 - "$JIT_SOURCE" <<'PYJIT'
from pathlib import Path
import sys
p = Path(sys.argv[1]); text = p.read_text()
marker = "/* operit_ios_jit_dualmap_gadget_fallback_v1 */"
anchor = "    if (!have_region && !have_images) {"
if marker not in text:
    if text.count(anchor) != 1:
        raise SystemExit("jit.c fallback anchor must match exactly once")
    fallback = "    if (!have_region) {\n        /* map_dual/map_jit failed: clear partial state and keep gadget execution. */\n        region = NULL;\n        rw_delta = 0;\n        dual_map = false;\n    }\n"
    map_anchor = "    bool have_images = aot_nregistered > 0;"
    if text.count(map_anchor) != 1:
        raise SystemExit("jit.c post-map anchor must match exactly once")
    text = text.replace(map_anchor, marker + "\n" + fallback + map_anchor, 1)
    p.write_text(text)
PYJIT
else
    die "pinned iSH jit.c not found: $JIT_SOURCE"
fi

# ------------------------------------------------------------- cross / build --
write_cross_file() {   # $1=sdk  $2=target triple  $3=output file
    local sdk="$1" triple="$2" out="$3" sdk_path
    sdk_path="$(xcrun --sdk "$sdk" --show-sdk-path)" || die "xcrun cannot find the $sdk SDK"
    cat > "$out" <<EOF
# generated by build-ish-xcframework.sh — iOS cross build for ish-arm64
[binaries]
c = '$ISH_CC'
ar = 'ar'
ranlib = 'ranlib'

[host_machine]
system = 'darwin'
cpu_family = 'aarch64'
cpu = 'aarch64'
endian = 'little'

[built-in options]
c_args = ['-arch', 'arm64', '-target', '$triple', '-isysroot', '$sdk_path']
c_link_args = ['-arch', 'arm64', '-target', '$triple', '-isysroot', '$sdk_path']

[properties]
needs_exe_wrapper = true
EOF
    log "cross file: $out ($triple, sdk=$sdk_path)"
}

build_slice() {   # $1=slice name  $2=sdk  $3=target triple
    local slice="$1" sdk="$2" triple="$3"
    local build_dir="$ISH_WORK_DIR/build/$slice"
    local cross_file="$ISH_WORK_DIR/cross-$slice.txt"
    local setup_log="$ISH_WORK_DIR/meson-setup-$slice.log"
    local ninja_log="$ISH_WORK_DIR/ninja-$slice.log"

    write_cross_file "$sdk" "$triple" "$cross_file"
    log "── slice $slice ($triple) ──────────────────────────────────────────"

    if [ -f "$build_dir/build.ninja" ] && [ "$ISH_CLEAN" != "1" ]; then
        log "meson setup --reconfigure $build_dir"
        if ! meson setup --reconfigure "$build_dir" "$ISH_SRC_DIR" --cross-file "$cross_file" \
                -Dguest_arch=arm64 --buildtype=release \
                -Dkernel=ish -Dengine=asbestos -Dlog_handler="$ISH_LOG_HANDLER" \
                -Djit="$JIT_OPT" -Djit_emit="$JIT_OPT" \
                -Doffload_test_symbol=false -Doffload_test_prebuilt=false \
                > "$setup_log" 2>&1; then
            tail -40 "$setup_log" >&2
            die "meson setup --reconfigure failed ($slice) — see $setup_log"
        fi
    else
        rm -rf "$build_dir"
        log "meson setup $build_dir"
        if ! meson setup "$build_dir" "$ISH_SRC_DIR" --cross-file "$cross_file" \
                -Dguest_arch=arm64 --buildtype=release \
                -Dkernel=ish -Dengine=asbestos -Dlog_handler="$ISH_LOG_HANDLER" \
                -Djit="$JIT_OPT" -Djit_emit="$JIT_OPT" \
                -Doffload_test_symbol=false -Doffload_test_prebuilt=false \
                > "$setup_log" 2>&1; then
            tail -40 "$setup_log" >&2
            die "meson setup failed ($slice) — see $setup_log"
        fi
    fi

    log "ninja -C $build_dir $ISH_TARGETS"
    if ! ninja -C "$build_dir" -j "$ISH_JOBS" $ISH_TARGETS > "$ninja_log" 2>&1; then
        tail -60 "$ninja_log" >&2
        die "ninja failed ($slice) — see $ninja_log"
    fi
    local t
    for t in $ISH_TARGETS; do
        [ -f "$build_dir/$t" ] || die "$slice: $build_dir/$t was not produced"
    done
    if lipo -archs "$build_dir/libish.a" 2>/dev/null | grep -q 'arm64'; then
        log "lipo: $(lipo -info "$build_dir/libish.a" 2>&1)"
    else
        die "$slice: libish.a is not an arm64 Mach-O archive"
    fi
}

build_slice ios iphoneos "arm64-apple-ios${ISH_DEPLOYMENT_TARGET}"
BUILD_SLICES="ios"
SLICES="ios-arm64"

if [ "$ISH_BUILD_SIMULATOR" = "1" ]; then
    build_slice ios-simulator iphonesimulator "arm64-apple-ios${ISH_DEPLOYMENT_TARGET}-simulator"
    BUILD_SLICES="$BUILD_SLICES ios-simulator"
    SLICES="$SLICES ios-arm64-simulator"
fi

# ------------------------------------------------------------------ staging --
STAGE_DIR="$ISH_WORK_DIR/stage"
rm -rf "$STAGE_DIR"
mkdir -p "$STAGE_DIR/lib" "$STAGE_DIR/include"
log "staging in $STAGE_DIR (slices: $SLICES)"

# Apple libtool (not GNU): /usr/bin/libtool; xcrun --find libtool is not reliable
LIBTOOL="${ISH_LIBTOOL:-/usr/bin/libtool}"
if [ ! -x "$LIBTOOL" ]; then
    LIBTOOL="$(xcrun --find libtool 2>/dev/null || command -v libtool || true)"
fi
[ -n "$LIBTOOL" ] && [ -x "$LIBTOOL" ] || die "Apple libtool not found (ships with the Xcode command line tools)"

for bslice in $BUILD_SLICES; do
    case "$bslice" in
        ios)           slice="ios-arm64" ;;
        ios-simulator) slice="ios-arm64-simulator" ;;
        *)             die "unknown build slice: $bslice" ;;
    esac
    mkdir -p "$STAGE_DIR/lib/$slice"
    for t in $ISH_TARGETS; do
        cp "$ISH_WORK_DIR/build/$bslice/$t" "$STAGE_DIR/lib/$slice/$t"
    done
    # one merged archive so the Runner target links a single file
    "$LIBTOOL" -static -o "$STAGE_DIR/lib/$slice/libishcore.a" \
        "$STAGE_DIR/lib/$slice/libish.a" \
        "$STAGE_DIR/lib/$slice/libish_emu.a" \
        "$STAGE_DIR/lib/$slice/libfakefs.a" \
        || die "libtool -static merge failed ($slice)"
    log "merged libishcore.a ($slice): $(du -h "$STAGE_DIR/lib/$slice/libishcore.a" | cut -f1)"
done

# headers (source layout preserved: kernel/…, fs/…, app/ISHShellExecutor.h …)
HDR_LIST="$ISH_WORK_DIR/headers.txt"
( cd "$ISH_SRC_DIR" && find . -type f -name '*.h' \
    ! -path './deps/*' ! -path './tests/*' ! -path './benchmark/*' ! -path './.git/*' \
    | sed 's|^\./||' | sort ) > "$HDR_LIST"
( cd "$ISH_SRC_DIR" && tar -cf - -T "$HDR_LIST" ) | tar -xf - -C "$STAGE_DIR/include"
[ -f "$STAGE_DIR/include/app/ISHShellExecutor.h" ] || die "app/ISHShellExecutor.h missing from staged headers"
log "headers staged: $(wc -l < "$HDR_LIST" | tr -d ' ') files"
if [ -f "$ISH_WORK_DIR/build/ios/cpu-offsets.h" ]; then
    cp "$ISH_WORK_DIR/build/ios/cpu-offsets.h" "$STAGE_DIR/include/cpu-offsets.h"
fi

# ------------------------------------------------------------- xcframework --
if [ "$ISH_SKIP_XCFRAMEWORK" = "1" ]; then
    log "ISH_SKIP_XCFRAMEWORK=1: keeping raw static libraries only"
elif command -v xcodebuild >/dev/null 2>&1; then
    XCARGS=(-create-xcframework)
    for slice in $SLICES; do
        XCARGS+=(-library "$STAGE_DIR/lib/$slice/libishcore.a" -headers "$STAGE_DIR/include")
    done
    rm -rf "$STAGE_DIR/ISHCore.xcframework"
    log "xcodebuild -create-xcframework (${#XCARGS[@]} args)"
    if ! xcodebuild "${XCARGS[@]}" -output "$STAGE_DIR/ISHCore.xcframework" \
            > "$ISH_WORK_DIR/xcframework.log" 2>&1; then
        cat "$ISH_WORK_DIR/xcframework.log" >&2
        die "xcodebuild -create-xcframework failed — see $ISH_WORK_DIR/xcframework.log"
    fi
else
    warn "xcodebuild not available; skipping ISHCore.xcframework (raw libs are still in lib/)"
fi

# ------------------------------------------------------------------ publish --
mkdir -p "$ISH_OUT_DIR"
rm -rf "$ISH_OUT_DIR/lib" "$ISH_OUT_DIR/include" "$ISH_OUT_DIR/ISHCore.xcframework" \
       "$ISH_OUT_DIR/ish-runtime.env" "$ISH_OUT_DIR/manifest.json"
cp -R "$STAGE_DIR/lib" "$ISH_OUT_DIR/lib"
cp -R "$STAGE_DIR/include" "$ISH_OUT_DIR/include"
if [ -d "$STAGE_DIR/ISHCore.xcframework" ]; then
    cp -R "$STAGE_DIR/ISHCore.xcframework" "$ISH_OUT_DIR/ISHCore.xcframework"
fi

ISH_XCFRAMEWORK="$ISH_OUT_DIR/ISHCore.xcframework"
[ -d "$ISH_XCFRAMEWORK" ] || ISH_XCFRAMEWORK=""

DEVICE_LIB_DIR="$ISH_OUT_DIR/lib/ios-arm64"

cat > "$ISH_OUT_DIR/ish-runtime.env" <<EOF
ISH_ARM64_REPO='$ISH_ARM64_REPO'
ISH_ARM64_COMMIT='$ISH_ARM64_COMMIT'
ISH_DEPLOYMENT_TARGET='$ISH_DEPLOYMENT_TARGET'
ISH_SLICES='$SLICES'
ISH_XCFRAMEWORK='$ISH_XCFRAMEWORK'
ISH_INCLUDE_DIR='$ISH_OUT_DIR/include'
ISH_LIB_DIR='$DEVICE_LIB_DIR'
ISH_JIT='$JIT_OPT'
EOF

python3 - "$ISH_OUT_DIR" "$ISH_ARM64_COMMIT" "$ISH_DEPLOYMENT_TARGET" "$SLICES" "$ISH_LOG_HANDLER" "$JIT_OPT" <<'PY'
import hashlib, json, os, sys
out, commit, target, slices, log_handler, jit = sys.argv[1:7]
def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()
libs = {}
for slice_name in slices.split():
    d = os.path.join(out, 'lib', slice_name)
    libs[slice_name] = {n: {'bytes': os.path.getsize(os.path.join(d, n)),
                            'sha256': sha(os.path.join(d, n))}
                        for n in sorted(os.listdir(d))}
manifest = {
    'engine': 'OpenMinis/ish-arm64',
    'commit': commit,
    'guest_arch': 'arm64',
    'kernel': 'ish',
    'deployment_target': target,
    'log_handler': log_handler,
    'jit': jit == 'true',
    'jit_emit': jit == 'true',
    'slices': slices.split(),
    'xcframework': os.path.isdir(os.path.join(out, 'ISHCore.xcframework')),
    'libs': libs,
}
with open(os.path.join(out, 'manifest.json'), 'w') as f:
    json.dump(manifest, f, indent=2)
    f.write('\n')
PY

log "done:"
log "  xcframework : ${ISH_XCFRAMEWORK:-<skipped>}"
log "  static libs : $DEVICE_LIB_DIR"
log "  headers     : $ISH_OUT_DIR/include"
log "  env         : $ISH_OUT_DIR/ish-runtime.env"
log "  manifest    : $ISH_OUT_DIR/manifest.json"
log "next (stage 2 link step, not done here): add to the Runner target"
log "  HEADER_SEARCH_PATHS += $ISH_OUT_DIR/include $ISH_OUT_DIR/include/app"
log "  OTHER_LDFLAGS       += -lsqlite3 -framework CoreFoundation (+ ISHCore.xcframework / libishcore.a)"
