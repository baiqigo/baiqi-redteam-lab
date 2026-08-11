# 前端工作台改造计划

## 目标
将 `brain_frontend` 从当前的静态预览壳升级为可工作的多 Agent 工作台：中文切换真正覆盖所有界面；中心区域展示 PI 主脑、编排分支和知识关系；点选任意节点进入该 Agent 的 CLI/TUI 风格实时会话；终端、事件、图谱与 Case 后端状态保持一致。

## 当前发现

- `brain_frontend/src/App.tsx` 将大部分界面文本直接写死为英文，`i18n.ts` 的字典只覆盖另一套旧导航键，因此语言切换只对少数调用 `t(...)` 的文本生效。
- `runtime.ts` 中 Agent、消息、终端行和关系均为 fixture；Chat 只把消息追加到浏览器内存，Terminal 是只读占位，不能形成真实对话或 CLI 操作。
- `Neural` 使用 Cytoscape 渲染固定关系，`Orchestration` 使用 ReactFlow 渲染固定 Agent 节点；两套图没有使用后端 `/knowledge-graph` 与 `/operational-graph`。
- `useCaseEvents` 已有 SSE 和断线后 timeline 补拉，但事件仅被送入 Timeline，没有归并到 Agent 状态、图谱、消息或终端日志。
- 后端现有契约包括 Case、timeline、runs、knowledge-graph、operational-graph、commands 和 SSE；当前没有 Agent thread/session、PTY 输入、CLI 输出或独立 Agent stream 接口。
- PentAGI 本地参考仓库已拉取到 `E:\xiazai\UserData\Temp\opentgtylab-ui-references\pentagi`。重点参考：Flow 中心 Tab/布局、`@xterm/xterm` 终端封装、日志过滤与搜索、实时订阅、可测试的页面拆分，而不是复制其 GraphQL 业务层。

## 设计方向

### 1. 工作台骨架
保留现有 Allotment 的可调分栏思路，但重做信息架构：

- 左侧：工作区/Case、PI 主脑、Agent 分支列表、知识库与产物入口。
- 中央：可切换的「任务编排」「关系图谱」「Agent 会话」「事件时间线」中心面板。
- 底部：当前选中节点的 xterm CLI/TUI 面板，可展开、搜索、清空和跳转到最新输出。
- 右侧：节点 Inspector，展示状态、来源、当前任务、最近事件、能力和快捷操作。
- 当前选中 Agent 写入 URL/query state，支持刷新后恢复；点图节点、左侧列表、运行卡片都进入同一会话视图。

### 2. 国际化
先建立完整的 typed message key 表，所有用户可见文本都从字典读取，包括：

- 导航、面板标题、按钮、占位符、状态、来源、错误、空状态。
- Agent 名称/角色、事件类型、图谱节点类型、运行 adapter 文案。
- 任务模板和默认 prompt 中的界面文案；技术标识、命令、URL、文件名保留原值。

增加开发期检查：对 `App.tsx` 等 UI 文件扫描裸露英文 UI 文本；缺少翻译键时在开发环境明确显示缺键，而不是静默回退到英文。语言切换后无需刷新，日期/数字也按 locale 格式化。

### 3. 真实数据模型
将 `runtime.ts` 的 fixture 类型拆成：

- `AgentNode`：id、name、role、status、color、parent、currentTask、capabilities、provenance。
- `AgentSession`：agentId、sessionId、connection、messages、thinking/tool events、terminalLines、cursor。
- `GraphProjection`：后端 nodes/edges 加 UI layout、kind metadata 和 selection state。
- `WorkbenchState`：activeCase、activeAgent、activeView、locale、connection、lastRevision。

统一由 API/SSE 驱动；fixture 只作为无 Case 时的明确 empty/demo 模式，不再伪装成真实 Agent 回复。

### 4. 图谱体验
以 Obsidian 风格的流畅神经网络为交互目标，但不复制 Obsidian 私有实现：

- 知识图谱使用后端 `knowledge-graph` 数据，Cytoscape 保留为底层渲染器。
- 使用连续力导布局、节点按 kind/status 分层配色、边标签按需显示、平滑缩放/拖拽/框选。
- 选中节点时高亮一阶邻居，其他节点降噪；侧栏显示节点详情与证据来源。
- 支持搜索节点、聚焦当前 Agent/Case、重置布局、锁定手工布局；避免每次 SSE 更新都重排整个图。
- 运行拓扑与知识关系分成两个视图：前者表达 PI → 分支/worker，后者表达目标 → 资产/信号/假设/证据/发现。

### 5. PI 主脑与分支会话
将 PI 主脑作为根节点，分支 Agent 作为可点击节点：

- 点击 PI：打开主管会话，显示任务拆解、委派、汇总和全局事件。
- 点击分支：打开该 Agent 的独立 CLI/TUI 会话，显示该节点自己的消息、工具调用、终端输出和状态。
- 会话头部显示连接状态、运行/空闲/等待审批/失败、当前任务和 provenance。
- 消息与终端必须区分：消息是对话语义，终端是命令/日志流；事件时间线可跳转到对应消息或终端片段。
- 支持输入消息、发送、停止/中断、重连、清空本地视图；服务端不可用时显示真实断开状态，不生成伪回复。

### 6. CLI/TUI 终端
参考 PentAGI 的 xterm 封装，新增 `@xterm/xterm`、fit/search 等依赖和适配层：

- 终端输出按事件增量写入，避免数组变化导致重复渲染。
- 支持 ANSI 色彩、自动跟随尾部、搜索上下跳转、过滤 Agent/task、复制和清空。
- 终端输入发送到后端 PTY/session channel；没有通道时明确显示“只读/未连接”。
- 终端组件只处理渲染，连接生命周期、重连、事件去重由 hook/store 管理。

### 7. 后端实时契约（前端接入前置条件）
在保留现有 Case SSE 的基础上增加最小契约，避免前端猜测：

- `GET /cases/{case_id}/agents`：返回 PI 与当前分支 Agent 快照。
- `GET /cases/{case_id}/agents/{agent_id}/events`：历史会话/工具/终端事件。
- `GET /cases/{case_id}/agents/{agent_id}/stream`：Agent 事件 SSE，或统一 websocket channel；事件包含 id、cursor、agent_id、type、timestamp、payload。
- `POST /cases/{case_id}/agents/{agent_id}/messages`：发送用户消息。
- `POST /cases/{case_id}/agents/{agent_id}/interrupt`：中断当前 Agent。
- `GET/POST /cases/{case_id}/agents/{agent_id}/terminal`：读取终端历史并写入输入，或明确采用 WebSocket PTY。
- 所有流使用 cursor/Last-Event-ID，断线先补历史再接实时流；前端按事件 id 去重，不按时间猜顺序。
- 运行拓扑事件增加 parent/child、session/thread、task_id 和 provenance，以便把后端事件映射到图节点和会话。

### 8. 组件拆分
不继续把所有 UI 塞进 `App.tsx`，按领域拆出：

- `components/shell/`：Header、ActivityBar、Explorer、Inspector、ResizableLayout。
- `features/mission/`：任务创建和任务摘要。
- `features/agents/`：Agent 列表、Agent 状态卡、Agent session。
- `features/graph/`：OperationalGraph、KnowledgeGraph、图布局与节点详情。
- `features/terminal/`：XtermTerminal、日志搜索、连接 hook。
- `features/timeline/`：事件流与事件详情跳转。
- `state/`：Zustand store 或现有轻量状态方案，集中维护 Case/Agent/stream 状态。
- `i18n/`：key、en、zh-CN、格式化和缺键检查。

### 9. 实施顺序

#### Phase 0：基线和依赖
- 记录当前 git 状态，确认 `brain_frontend/dist/` 与 `tsconfig.tsbuildinfo` 等未跟踪产物不被误改。
- 安装 xterm 相关依赖；保留 ReactFlow/Cytoscape，先不引入大型 UI 框架。
- 为现有前端补一条 build/typecheck 基线。

#### Phase 1：先修中文与壳层
- 把 `App.tsx` 的所有裸露 UI 文案替换为 message keys。
- 扩展中英文词典，统一 Agent、状态、图谱、终端和任务模板文案。
- 增加缺键开发检查，并验证切换中文后所有主面板、侧栏、Inspector、空状态和按钮不再出现英文。

#### Phase 2：接入真实 Case 图谱和事件
- API 加载 snapshot、operational graph、knowledge graph。
- SSE 事件归并到 store，更新节点状态、runs、timeline 和 graph selection。
- 实现图谱搜索、邻居高亮、稳定布局和后端数据空状态。

#### Phase 3：xterm 与真实 Agent 会话
- 先实现只读事件流到 xterm，保证增量、ANSI、搜索和断线补流。
- 后端补 Agent session/message/interrupt/terminal 契约后，再打开输入。
- 点击 PI/分支节点进入独立会话，消息与 CLI 输出通过同一 Agent session 状态关联。

#### Phase 4：视觉打磨与验证
- 按 PentAGI 的 Flow 分层、Tab 中心、日志工具栏和响应式策略重做视觉细节，但保持 OpenTgtyLab 自有色彩和信息层级。
- 加入 loading/empty/error/offline/reconnecting/running/idle/approval 状态。
- 运行 dev server，用浏览器实际验证：中文切换、建 Case、SSE 更新、图节点点击、Agent 会话、终端搜索/输入、断线重连和移动窄屏。
- 增加组件测试、事件归并测试、i18n 完整性测试和至少一条浏览器黄金路径。

## 明确不做

- 不直接复制 PentAGI 的 GraphQL schema、业务对象或整套组件库。
- 不把 fixture 文案继续伪装成实时模型输出。
- 不把知识图谱当成进度条；Case evidence 和 timeline 仍是权威来源。
- 不在浏览器保存 API key、token 或代理凭据；连接配置只展示脱敏 profile，凭据由后端/本地适配器管理。

## 完成标准

1. 切换到中文后，主工作台所有用户可见文本均为中文，技术值除外，且测试能阻止新增裸露 UI 文案。
2. 选择真实 Case 后，两张图来自后端而非 fixture；SSE 更新能稳定反映在节点、运行状态和时间线。
3. PI 和每个分支均可点击进入独立会话；消息不会只停留在浏览器内存中。
4. 终端能增量显示对应 Agent 的 CLI/TUI 输出，支持搜索、跟随尾部和断线恢复；后端未接入时明确只读而非假装可用。
5. 浏览器黄金路径和类型检查/build 通过。
