# Baiqi lab / Hunter 多 Agent 路径清单（示例）

更新时间：2026-08-12

> 这是**示例**路径表。复制后改成你本机路径。正式 Git 身份见 [REPOS.md](../REPOS.md) / [SOURCE.md](../SOURCE.md)。

## 正式 Git 仓库

- Hunter：`C:\Users\<you>\.agents\skills\hunter`
- **baiqi-redteam-lab**（本机工作树）：`E:\baiqi-redteam-lab`
  - origin → https://github.com/baiqigo/baiqi-redteam-lab
  - attack-graph → https://github.com/baiqigo/baiqi-attack-graph-rag
- **baiqi-attack-graph-rag**（可选独立 clone）：`E:\baiqi-attack-graph-rag`

## 核心实现

- Hunter MCP 入口：`~\.agents\skills\hunter\mcp_server.py`
- Hunter Workflow Kernel：`~\.agents\skills\hunter\core\workflow`
- Hunter 集成契约：`~\.agents\skills\hunter\integration-contract.json`

- Workflow State v2 Schema：`E:\baiqi-redteam-lab\schemas\workflow-state-v2.schema.json`
- Workflow Event v1 Schema：`E:\baiqi-redteam-lab\schemas\workflow-event-v1.schema.json`
- Workflow State/Event 工具：`E:\baiqi-redteam-lab\scripts\misc\workflow_state.py`
- Brain CLI：`E:\baiqi-redteam-lab\scripts\brain.py`
- Go control plane：`E:\baiqi-redteam-lab\braind\`

## 本机运行与配置

- Codex 全局配置：`~\.codex\config.toml`
- 全局 Agent Skills：`~\.agents\skills`
- Lab 项目 MCP：`E:\baiqi-redteam-lab\.mcp.json`
- Lab 项目 Skills：`E:\baiqi-redteam-lab\.agents\skills`
- Cases / KB / exports：`E:\baiqi-redteam-lab\cases` 等（勿推送证据）

## 环境变量

- `OPEN_TGTYLAB_ROOT` → 指向 `E:\baiqi-redteam-lab`（名字保留兼容，值已是 Baiqi lab 根）
