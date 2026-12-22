#!/usr/bin/env python3
"""Selectively adapt Minis cache-budget and local-container fallback concepts.
No wholesale runtime, UI, permission or signing changes.
"""
from pathlib import Path
ROOT = Path.cwd()

def prepare(relative, old, new, marker):
    path = ROOT / relative
    text = path.read_text()
    if marker in text:
        if new not in text:
            raise SystemExit(f'partial/unknown patch shape: {relative}')
        return path, text
    if text.count(old) != 1:
        raise SystemExit(f'anchor mismatch: {relative}')
    return path, text.replace(old, new)

old_cache = '''    /// Adds the same three stable breakpoints as Kotlin, without replacing caller policies.
    pub fn apply_stable_cache_breakpoints(&self, request_object: &mut Map<String, Value>) {
        for field in ["tools", "system"] {
            if let Some(block) = request_object
                .get_mut(field)
                .and_then(Value::as_array_mut)
                .and_then(|blocks| blocks.last_mut())
                .and_then(Value::as_object_mut)
            {
                block
                    .entry("cache_control")
                    .or_insert_with(|| self.cache_control_object());
            }
        }
        if let Some(messages) = request_object
            .get_mut("messages")
            .and_then(Value::as_array_mut)
        {
            for message in messages.iter_mut().rev() {
                let Some(content) = message.get_mut("content").and_then(Value::as_array_mut) else {
                    continue;
                };
                if let Some(block) = content.iter_mut().rev().find_map(Value::as_object_mut) {
                    block
                        .entry("cache_control")
                        .or_insert_with(|| self.cache_control_object());
                    break;
                }
            }
        }
    }

'''
new_cache = '''    /// Preserve caller cache policies; add stable markers only within the four-marker budget.
    pub fn apply_stable_cache_breakpoints(&self, request_object: &mut Map<String, Value>) {
        // operit_ios_selective_cache_budget: count only API cache-bearing blocks,
        // not arbitrary keys in tool input schemas or nested tool-result payloads.
        fn count_blocks(value: Option<&Value>) -> usize {
            value.and_then(Value::as_array).map_or(0, |blocks| {
                blocks.iter().filter(|block| {
                    block.as_object().is_some_and(|map| map.contains_key("cache_control"))
                }).count()
            })
        }
        let existing = count_blocks(request_object.get("tools"))
            + count_blocks(request_object.get("system"))
            + request_object.get("messages").and_then(Value::as_array).map_or(0, |messages| {
                messages.iter().map(|message| count_blocks(message.get("content"))).sum::<usize>()
            });
        // Caller-specified policies, even invalid excess markers, are never silently removed.
        let mut remaining = 4usize.saturating_sub(existing);
        for field in ["tools", "system"] {
            if remaining == 0 { break; }
            if let Some(block) = request_object
                .get_mut(field)
                .and_then(Value::as_array_mut)
                .and_then(|blocks| blocks.last_mut())
                .and_then(Value::as_object_mut)
            {
                if !block.contains_key("cache_control") {
                    block.insert("cache_control".to_string(), self.cache_control_object());
                    remaining -= 1;
                }
            }
        }
        if remaining == 0 { return; }
        if let Some(messages) = request_object.get_mut("messages").and_then(Value::as_array_mut) {
            for message in messages.iter_mut().rev() {
                let Some(content) = message.get_mut("content").and_then(Value::as_array_mut) else {
                    continue;
                };
                if let Some(block) = content.iter_mut().rev().find_map(Value::as_object_mut) {
                    block.entry("cache_control").or_insert_with(|| self.cache_control_object());
                    break;
                }
            }
        }
    }

'''
old_inbox = '''  /// Locates the explicitly configured container shared by the app and extension.
  static func root() throws -> URL {
    guard let group = Bundle.main.object(forInfoDictionaryKey: "OperitIncomingAppGroup") as? String,
          let container = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group) else {
      throw InboxError.unavailable
    }
    let root = container.appendingPathComponent("IncomingAttachments", isDirectory: true)
    try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    return root
  }

'''
new_inbox = '''  /// Keeps the shared inbox when provisioned; local imports can work without it.
  static func root() throws -> URL {
    // operit_ios_selective_inbox_fallback: extensions must never pretend their
    // private container is shared with Runner. Only the host app may fall back.
    let group = Bundle.main.object(forInfoDictionaryKey: "OperitIncomingAppGroup") as? String
    let container: URL
    let directory: String
    if let group,
       let shared = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: group) {
      container = shared
      directory = "IncomingAttachments"
    } else {
      guard Bundle.main.bundleURL.pathExtension != "appex",
            let local = FileManager.default.urls(for: .applicationSupportDirectory,
                                                in: .userDomainMask).first else {
        throw InboxError.unavailable
      }
      container = local
      directory = "Operit2/LocalIncomingAttachments"
    }
    let root = container.appendingPathComponent(directory, isDirectory: true)
    try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    return root
  }

'''
# Validate all anchors before writing either source file.
changes = [
    prepare('core/crates/provider/services/src/chat/llmprovider/ClaudeProvider.rs', old_cache, new_cache, 'operit_ios_selective_cache_budget'),
    prepare('apps/flutter/app/ios/Shared/IncomingFileStore.swift', old_inbox, new_inbox, 'operit_ios_selective_inbox_fallback'),
]
for path, text in changes:
    if path.read_text() != text:
        path.write_text(text)
    print(f'verified: {path}')
