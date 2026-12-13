#!/usr/bin/env python3
"""Publish a roothide/TrollStore bootstrap root to the Rust terminal host.

Researched cause: roothide keeps its bootstrap under a randomised `.jbroot-*`
directory, and its binaries resolve `/var/jb`-style paths through `libroot`.
Operit's Rust host only sees the environment, so on roothide it finds nothing and
reports the system shell unavailable (open-source solutions either inject libroot
or bundle their own shell; we surface the real bootstrap path instead).

Fix: at launch, scan the app bundle and its container for `.jbroot*` entries (plus
the classic `/var/jb` and `/private/preboot/jb`) and export the first hit as
`OPERIT_JBROOT`. `IosTerminalHost::candidateRoots` already reads that variable.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
APP_DELEGATE = REPO / "apps/flutter/app/ios/Runner/AppDelegate.swift"

MARK = "operit_ios_roothide_jbroot"

OLD_LAUNCH = """    UNUserNotificationCenter.current().delegate = self
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)"""

NEW_LAUNCH = """    UNUserNotificationCenter.current().delegate = self
    // operit_ios_roothide_jbroot: publish the real bootstrap root before the Rust
    // terminal host starts, so roothide's randomised .jbroot can be probed.
    installJailbreakRootEnvironment()
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)"""

METHOD = """
  /// Exports the first roothide/bootstrap root found around the app bundle.
  ///
  /// operit_ios_roothide_jbroot: roothide hides the bootstrap under a randomised
  /// `.jbroot-<hash>` directory; the Rust host reads `OPERIT_JBROOT` and probes
  /// `usr/bin/sh`, `bin/sh`, bash and zsh beneath it.
  private func installJailbreakRootEnvironment() {
    let environment = ProcessInfo.processInfo.environment
    if environment["OPERIT_JBROOT"] != nil {
      return
    }
    var candidates: [String] = []
    var bundleRoot = Bundle.main.bundleURL
    for _ in 0..<5 {
      if let entries = try? FileManager.default.contentsOfDirectory(
        at: bundleRoot, includingPropertiesForKeys: nil
      ) {
        for entry in entries where entry.lastPathComponent.contains(".jbroot") {
          candidates.append(entry.path)
        }
      }
      bundleRoot.deleteLastPathComponent()
    }
    var containerRoot = URL(fileURLWithPath: NSHomeDirectory())
    for _ in 0..<5 {
      if let entries = try? FileManager.default.contentsOfDirectory(
        at: containerRoot, includingPropertiesForKeys: nil
      ) {
        for entry in entries where entry.lastPathComponent.contains(".jbroot") {
          candidates.append(entry.path)
        }
      }
      containerRoot.deleteLastPathComponent()
    }
    for fixed in ["/var/jb", "/private/preboot/jb"]
    where FileManager.default.fileExists(atPath: fixed) {
      candidates.append(fixed)
    }
    if let root = candidates.first {
      setenv("OPERIT_JBROOT", root, 1)
    }
  }
"""


def main() -> int:
    if not APP_DELEGATE.is_file():
        raise SystemExit(f"missing {APP_DELEGATE}")
    source = APP_DELEGATE.read_text()
    if MARK in source:
        print("roothide bootstrap export already installed")
        return 0
    if OLD_LAUNCH not in source:
        raise SystemExit("AppDelegate: didFinishLaunching shape not recognised")
    source = source.replace(OLD_LAUNCH, NEW_LAUNCH, 1)
    anchor = "\n  func didInitializeImplicitFlutterEngine("
    if anchor not in source:
        raise SystemExit("AppDelegate: implicit engine anchor not found")
    source = source.replace(anchor, METHOD + anchor, 1)
    APP_DELEGATE.write_text(source)
    print("AppDelegate: roothide bootstrap root exported as OPERIT_JBROOT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())