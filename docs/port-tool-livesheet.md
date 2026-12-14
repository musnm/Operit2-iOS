# 移植清单：OpenMinis ToolLiveSheet / ToolCapsule → Operit2 Flutter

来源：OpenMinis/OpenMinis（Swift/SwiftUI）。目标：Operit2（Flutter/Dart + Rust core）。

## 1. 数据层（前提）
Minis 的实时胶囊依赖 block 级工具事件：`AssistantBlock.kind = shellTool/fileRead/fileWrite/fileEdit/browser/readImage/memory/delegate`，
字段：`id, kind, content(args), status(running|success|failed|cancelled), startedAt, duration, output`。

Operit2 落点：
- 消息模型：Dart 侧 chat message/part 渲染（`apps/flutter/app/lib/ui/features/chat/components/part/*`）。
- 需要新增聚合器 `ToolCallFeed`：从当前会话消息流解析每次工具调用 → `ToolCallItem{id,name,argsSummary,status,startedAt,duration,outputTail}`，按会话 id 归属，仅当前会话可见。
- 若消息里没有 status/耗时，需在 core 侧工具执行处埋点（`core/crates/runtime/application/src/...` 工具执行包装）发事件到 Dart（EventChannel 或现有 stream）。

## 2. 浮动条 + 历史 Sheet
Minis：`src/ios/Views/Chat/ToolLiveSheet.swift`
- 输入框上方常驻一条：`正在执行 (Xs) · N 次调用`，点击展开全屏 sheet。
- Sheet：按时间列出本会话所有工具调用，含参数、流式 shell 输出、文件 diff、浏览器快照；支持滚动/缩放。

Operit2 落点：
- 组件 `ToolLiveBar` 放在 chat 输入区上方（`ClassicChatInputSection.dart` / `AgentChatInputSection.dart` 的 Column 内，输入框之上），不进 WorkspacePanel。
- 点击 `showModalBottomSheet(isScrollControlled:true)` → `ToolLiveSheetView`，数据来源 `ToolCallFeed`。
- 只对当前 chatId 的 feed 订阅；其它会话/主页不渲染。

## 3. 消息流工具胶囊
Minis：`src/ios/Views/Chat/AssistantBlockView.swift` 的 `ToolCapsuleView`（icon+accent+commandStartTime+onStop+detailBlock），
折叠：`Cells/BridgedToolGroupV3.swift` `ToolGroupRowView(toolCount, failedCount, cancelledCount, duration, isExpanded)`，
折叠策略：`Agent/MessageList/ToolFoldPlanner.swift`。

Operit2 落点：
- 已有工具消息渲染处加胶囊样式（图标/名称/摘要/状态/耗时/›）。
- 连续工具调用折叠成组头 `已运行 N 个工具 · Xs`。

## 4. 原生粘贴
Minis 原生 `UITextView` 覆写 `paste(_:)`。Flutter 需在 Runner 对文本输入视图 swizzle `paste:`：
- 读 `UIPasteboard.general.itemProviders`（当前项全部图片），走 method channel `pasteboardImagesPasted` 推给 Dart；
- Dart `ChatPastedImageHandler` 监听并 `onPasteImages(...)`；无图则回退文本粘贴；空剪贴板不显示粘贴。
- 移除所有自造“粘贴图片”按钮/菜单项。

## 验收
1. 输入框点系统/输入法“粘贴”：剪贴板是图→贴图；是字→贴字；空→无粘贴项。
2. 对话输入框上方出现 `正在执行 (Xs) · N 次调用`，点开看本会话全部工具调用与输出。
3. 消息流每个工具调用有胶囊、连续折叠成组。
4. 主页/其它对话无上述浮层。
