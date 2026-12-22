#!/usr/bin/env python3
"""Run against the patched checkout; tests exact patched method, not a reimplementation."""
from pathlib import Path
import hashlib
import subprocess
import tempfile

root = Path.cwd()
patch = Path(__file__).resolve().with_name('operit2-ios-selective-minis.py')
rs = root / 'core/crates/provider/services/src/chat/llmprovider/ClaudeProvider.rs'
sw = root / 'apps/flutter/app/ios/Shared/IncomingFileStore.swift'
source = rs.read_text()
start = source.index('    /// Preserve caller cache policies;')
end = source.index('    /// Uses identical serialized content', start)
body = source[start:end]
assert 'operit_ios_selective_cache_budget' in body
before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (rs, sw)]
subprocess.run(['python3', str(patch)], check=True)
assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in (rs, sw)]
s = sw.read_text()
assert 'guard Bundle.main.bundleURL.pathExtension != "appex"' in s
assert 'directory = "IncomingAttachments"' in s
assert 'directory = "Operit2/LocalIncomingAttachments"' in s
assert 'throw InboxError.unavailable' in s

harness = '''use serde_json::{Map,Value,json};
struct Provider;
impl Provider {
fn cache_control_object(&self)->Value {json!({"type":"ephemeral"})}
''' + body + '''}
#[cfg(test)] mod tests {
use super::*;
fn run(mut v:Value)->Value {Provider.apply_stable_cache_breakpoints(v.as_object_mut().unwrap());v}
fn count(v:&Value)->usize {match v {Value::Object(m)=>usize::from(m.contains_key("cache_control"))+m.values().map(count).sum::<usize>(),Value::Array(a)=>a.iter().map(count).sum(),_=>0}}
#[test] fn normal_three_and_idempotent(){let v=run(json!({"tools":[{}],"system":[{}],"messages":[{"content":[{}]}]}));assert_eq!(count(&v),3);assert_eq!(run(v.clone()),v);}
#[test] fn full_caller_budget_unchanged(){let v=json!({"tools":[{},{}],"system":[{}],"messages":[{"content":[{"cache_control":null},{"cache_control":{}},{"cache_control":{}},{"cache_control":{}},{}]}]});assert_eq!(run(v.clone()),v);}
#[test] fn only_remaining_slot_added(){let v=run(json!({"tools":[{"cache_control":{}},{"cache_control":{}},{"cache_control":{}},{}],"system":[{}],"messages":[{"content":[{}]}]}));assert_eq!(count(&v),4);assert!(v["tools"][3].get("cache_control").is_some());assert!(v["system"][0].get("cache_control").is_none());}
#[test] fn ttl_and_null_preserved(){let v=json!({"tools":[{"cache_control":{"type":"ephemeral","ttl":"1h"}}],"system":[{"cache_control":null}],"messages":[{"content":[{"cache_control":{"type":"ephemeral","ttl":"5m"}}]}]});assert_eq!(run(v.clone()),v);}
#[test] fn schema_keys_are_not_breakpoints(){let v=run(json!({"tools":[{"input_schema":{"properties":{"cache_control":{"type":"string"}}}}],"system":[{}],"messages":[{"content":[{}]}]}));assert!(v["tools"][0].get("cache_control").is_some());assert!(v["messages"][0]["content"][0].get("cache_control").is_some());}
#[test] fn excessive_caller_budget_not_silently_rewritten(){let v=json!({"system":[{"cache_control":{}},{"cache_control":{}},{"cache_control":{}},{"cache_control":{}},{"cache_control":{}}],"tools":[{}]});assert_eq!(run(v.clone()),v);}
#[test] fn empty_request_unchanged(){assert_eq!(run(json!({})),json!({}));}
#[test] fn skip_empty_or_nonobject_content(){let v=run(json!({"messages":[{"content":[{},null,3]},{"content":[]},{"content":"text"}]}));assert_eq!(count(&v),1);assert!(v["messages"][0]["content"][0].get("cache_control").is_some());}
}
'''
with tempfile.TemporaryDirectory(prefix='operit-selective-test-') as temp:
    crate = Path(temp)
    (crate / 'src').mkdir()
    (crate / 'Cargo.toml').write_text('[package]\nname="selective-cache-test"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nserde_json="=1.0.133"\n')
    (crate / 'src/lib.rs').write_text(harness)
    subprocess.run(['cargo', 'test', '--manifest-path', str(crate / 'Cargo.toml')], check=True)
print('PASS: eight Rust tests, patch idempotence, Runner/extension guard structure.')
