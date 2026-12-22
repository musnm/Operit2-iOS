#!/usr/bin/env python3
from pathlib import Path
import shutil,sys
ROOT=Path(sys.argv[1]) if len(sys.argv)>1 else Path.cwd()
KIT=Path('/tmp/operit-selective/kit'); JIT=Path('/tmp/operit-native-next/jit')
shim=ROOT/'apps/flutter/app/ios/Runner/ish_runtime_shim.mm'
shim.parent.mkdir(parents=True,exist_ok=True)
if not shim.exists(): shutil.copy2(KIT/'scripts/ish_runtime_shim.mm',shim)
ss=shim.read_text()
if 'ORTISHJITStatus' not in ss:
 ss=ss.replace('#include <operit/arm64_runtime.h>','#include <operit/arm64_runtime.h>\nextern "C" bool jit_runtime_enabled(void);\nextern "C" bool jit_runtime_has_region(void);\nextern "C" size_t jit_runtime_describe(char *, size_t);')
 ss=ss.replace('int ORTEnsureKernel(ort_arm64_vm *vm) {','int ORTEnsureKernel(ort_arm64_vm *vm) {\n const char *oj=getenv("ORT_ISH_JIT"); setenv("ISH_JIT",(oj&&oj[0]==\'1\')?"1":"0",0);')
 ss+='\nextern "C" int ORTISHJITStatus(char *b,size_t n){bool on=jit_runtime_enabled(),r=jit_runtime_has_region();if(n)jit_runtime_describe(b,n);return on&&r;}\n'; shim.write_text(ss)
for p in ROOT.rglob('jit.c'):
 if 'ORT_JIT_STATUS_API' not in p.read_text(): p.write_text(p.read_text()+'\n/* ORT_JIT_STATUS_API */\nbool jit_runtime_enabled(void){return jit_on;}\nbool jit_runtime_has_region(void){return region!=NULL&&!region_full;}\nsize_t jit_runtime_describe(char*b,size_t n){return jit_describe(b,n);}\n')
for p in ROOT.rglob('TerminalProfilesSettings.dart'):
 s=p.read_text()
 if 'operit_ish_jit_toggle' not in s:
  s=s.replace('bool _environmentLoading = false;','bool _environmentLoading = false;\n  bool _ishJitEnabled = false; // operit_ish_jit_toggle\n  String _ishJitStatus = \'JIT 未启动（默认关闭）\';')
  s=s.replace('children: [\n            if (_error != null)',"children: [SwitchListTile.adaptive(title: const Text('iSH 原生 JIT'),subtitle: Text(_ishJitStatus+'；修改后重启终端内核生效'),value: _ishJitEnabled,onChanged:(v)=>setState(()=>_ishJitEnabled=v)),\n            if (_error != null)",1); p.write_text(s)
(ROOT/'.buildkit').mkdir(exist_ok=True);(ROOT/'.buildkit/ish-jit.flags').write_text('ISH_JIT=1\njit_emit=true\n')
