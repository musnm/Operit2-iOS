#!/usr/bin/env python3
"""Reject an Operit2 build whose Mach-O or plists still require a newer iOS.

Usage: validate-operit2-ios16.py <path/to/Runner.app>

Checks, against a target of iOS 16.1.2 (the device this repository targets):
  * every Mach-O LC_BUILD_VERSION / LC_VERSION_MIN_IPHONEOS
  * every Info.plist / AppFrameworkInfo.plist MinimumOSVersion
  * that Runner no longer imports std::__1::__libcpp_verbose_abort

Exits non-zero and prints each violation, so a broken build never ships.
"""
import json
import plistlib
import struct
import subprocess
import sys
from pathlib import Path

app = Path(sys.argv[1])
limit = (16, 1, 2)
report = []
errors = []


def version(n):
    return (n >> 16, (n >> 8) & 255, n & 255)


def scan_slice(data, base, path):
    magic = data[base:base + 4]
    if magic not in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe'):
        return
    header = 32 if magic[0] == 0xcf else 28
    ncmds = struct.unpack_from('<I', data, base + 16)[0]
    offset = base + header
    versions = []
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, offset)
        if size < 8 or offset + size > len(data):
            raise ValueError(f'Invalid load command: {path}')
        if cmd == 0x32:  # LC_BUILD_VERSION
            platform, minimum = struct.unpack_from('<II', data, offset + 8)
            if platform != 2:
                errors.append(f'{path}: unexpected Mach-O platform {platform}')
            versions.append(version(minimum))
        if cmd == 0x25:  # LC_VERSION_MIN_IPHONEOS
            versions.append(version(struct.unpack_from('<I', data, offset + 8)[0]))
        offset += size
    for v in versions:
        if v > limit:
            errors.append(f'{path}: binary minimum iOS {v} > device {limit}')
    report.append({'binary': str(path), 'minimum_versions': versions})


for path in sorted(app.rglob('*')):
    if not path.is_file():
        continue
    if path.name in ('Info.plist', 'AppFrameworkInfo.plist'):
        info = plistlib.loads(path.read_bytes())
        minimum = info.get('MinimumOSVersion')
        if minimum:
            v = tuple(map(int, minimum.split('.')))
            v = (v + (0, 0, 0))[:3]
            if v > limit:
                errors.append(f'{path}: plist minimum {minimum} > device {limit}')
    with path.open('rb') as f:
        magic = f.read(4)
        if magic not in (b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe',
                         b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
            continue
        f.seek(0)
        data = f.read()
    if magic in (b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
        count = struct.unpack_from('>I', data, 4)[0]
        wide = magic[-1] == 0xbf
        for i in range(count):
            at = 8 + i * (32 if wide else 20)
            base = struct.unpack_from('>Q' if wide else '>I', data, at + 8)[0]
            scan_slice(data, base, path.relative_to(app))
    else:
        scan_slice(data, 0, path.relative_to(app))

undefined = subprocess.check_output(['xcrun', 'nm', '-u', str(app / 'Runner')], text=True)
if '__ZNSt3__122__libcpp_verbose_abortEPKcz' in undefined:
    errors.append('Runner still imports libc++ verbose_abort missing on iOS 16.1.2')

Path('diagnostics').mkdir(exist_ok=True)
Path('diagnostics/ios16-compatibility.json').write_text(json.dumps({
    'device_version': limit,
    'binaries': report,
    'errors': errors,
}, indent=2) + '\n')

if errors:
    raise SystemExit('\n'.join(errors))
print(f'Compatibility gate passed for iOS {limit}: {len(report)} Mach-O slices checked')
