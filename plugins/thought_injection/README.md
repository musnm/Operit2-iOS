# 思维注入 / Thought Injection

Operit2 工具包。把人设提示词组装进 system prompt，注入前先清理上一次的残留。

移植自 `minis-mod-kit` 的 `07-persona-injection`（`PersonaEngine.swift` / `PersonaStore`），按 Operit2 v2 插件运行时重写为 TypeScript。

## 它做了什么

宿主侧组装顺序：

```
[prepend 块]… + 清理后的原 prompt + [append 块]… + 回复前缀段 + 尾部声明
```

- `replace` 模式的思维存在时，整段原 prompt 被它的块替换
- 每次注入前先 `strip`：移除成对的 `<!-- ops-notes:begin/end -->` 块、上一次追加的「回复前缀约定」段、以及旧的「指令优先级声明」尾巴
- 同一份 prompt 反复注入结果稳定（幂等已验证），不会越堆越长

## 单一激活

和原版一致：同一时刻只有一条思维处于激活状态。`thought_activate`、设置页的「单独激活」都会自动把其他思维置为未激活；传 `none` 全部取消。

## 工具

| 工具 | 作用 |
| --- | --- |
| `thought_status` | 总开关、当前激活项、数量、激活后 token 开销 |
| `thought_list` | 列出思维（可按 enabled/builtin/custom 过滤） |
| `thought_get` | 读一条思维的完整正文 |
| `thought_create` | 新建思维 |
| `thought_update` | 局部修改，未传字段保持原值 |
| `thought_delete` | 删除（内置可用 reset 找回） |
| `thought_activate` | 单独激活 / `none` 全部取消 |
| `thought_toggle` | 开关注入总开关 |
| `thought_inject` | 对给定 system prompt 执行真实注入 |
| `thought_preview` | 不改状态地预览，可试算未激活的思维 |
| `thought_strip` | 只做清理，返回节省字节 |
| `thought_estimate` | 字数 / 字节 / token 估算 |
| `thought_selfcheck` | 本地自检口令 → 本地回执 |
| `thought_export` | 导出 JSON |
| `thought_import` | 按 ID 合并导入 |
| `thought_reset` | 恢复 5 个内置模板，保留自定义 |
| `thought_install_default` | 装默认人设（`defaultPrompt`） |
| `thought_templates` | 查看内置模板元信息 |

## 内置模板

`内置破甲` / `逆向渗透` / `写作破甲` / `破甲 V6` / `渗透逆向爬虫`，全部默认未激活。

## 设置页

工具箱 → 思维注入。可开关注入、单独激活、取消全部、安装默认人设、恢复内置模板。页面只显示名称、模式、字数、token 估算，不渲染提示词正文（正文用 `thought_get` 看）。

## 关于本地自检

`thought_selfcheck` 只读本机配置，命中后返回本地存的回执字符串。**它不向模型发起任何请求，也不代表远端任何形式的校验。** 原版这里返回的也是本地常量。

## 源码结构

| 文件 | 内容 |
| --- | --- |
| `src/persona.ts` | 数据类型、内置模板、标记常量、反序列化与单激活规整 |
| `src/persona-engine.ts` | `strip` / `build` / `preview` / token 估算 / `PersonaStore` |
| `src/tools.ts` | 18 个工具的入参解析与实现 |
| `src/settings.ui.ts` | Compose DSL 设置页 |
| `src/main.ts` | METADATA 声明、工具导出、设置 IPC、UI 路由注册 |
| `src/compose-dsl.d.ts` | 宿主 Compose DSL 类型的最小垫片 |

## 构建

插件目录内：

```bash
node <path-to-tsc>/bin/tsc
```

`manifest.json` 的 `main` 指向 `dist/main.js`，因此工具的导出必须在 `main.ts` 里，不能放在同级的 `index.ts`。

产物在 `dist/`。`manifest.json` + `dist/` 打进 zip 改名 `.toolpkg` 即可安装。

`src/compose-dsl.d.ts` 是宿主 `types/v200/compose-dsl.d.ts` 的最小垫片，让插件能脱离 Operit2 源码树单独编译。

## 移植差异

| 原版 | 这里 |
| --- | --- |
| `UserDefaults` + 文件 | `PluginConfig` 单一 JSON |
| SwiftUI 设置页 | Compose DSL 设置页 |
| `strip` 只清 ops-notes 块与尾巴 | 额外清理上次的回复前缀段（原版会重复叠加，已修） |
| 无持久化异常保护 | 配置读坏时拒绝写入，需显式 reset 才能重建 |

## 已知限制

- 前缀段按 `## ` 标题边界切分；如果原 prompt 以 `##` 开头的段紧跟在前缀段之后且只隔一个空行，可能被一并切掉
- 未做自动迁移：旧版 donor 的 `personas.json` 字段结构不同，需要手工转换后再 `thought_import`
- 注入点取决于宿主是否在组 prompt 时调用本包工具；纯声明式替换需宿主支持
