# Tooling Inventory and Web-first Migration Decision

更新时间：2026-08-08

## 结论

本仓库现在按 **Web/API 安全优先** 配置。默认启动的 MCP 只有四类：

1. `hunter_tools`：Web/API 研究主引擎、知识库路由、case/evidence/report 生命周期。
2. `burp_mcp`：Burp Suite 抓包、HTTP/2 请求、历史记录、Repeater/Intruder 和 WebSocket。
3. `chrome_mcp`：Google Chrome 页面交互、Network/Console、JS 执行、截图和性能调试。
4. `kali_docker_tools`：通过 Docker `exec` 调用 `kali-tools` 容器中的 Web/Recon CLI。

`reverse_lab_tools`、`GhidraMCP`、`JSReverser-MCP` 不再默认启动，但源码保留作按需扩展；Hunter 当前会合并 OpenTgtyLab 的 reverse 工具，因此没有必要再启动独立的 `reverse_lab_tools`。

## 当前 MCP 清单

| 名称 | 来源 | 当前状态 | 已验证规模 | 决策 |
|---|---|---:|---:|---|
| `hunter_tools` | 外部 `GeniusHu-tgty/Hunter`，安装到用户 `~/.agents/skills/hunter`；默认经 `hunter_mcp_compact_gateway.py` 暴露 | 默认启用 | 后端 303 个工具（合同最低 198）；模型面默认 4 个 gateway 工具 | **保留**，Web 主引擎；compact 默认防 350 上限 |
| `burp_mcp` | 用户本机 Burp MCP gateway，连接 `127.0.0.1:9876` | 默认启用 | 24 个工具 | **保留**，抓包/重放主入口 |
| `chrome_mcp` | 用户本机 Chrome MCP bridge + 扩展 | 默认启用 | 27 个工具 | **保留**，浏览器调试主入口 |
| `kali_docker_tools` | 本仓库 `tools/skills/mcp/KaliDockerMCP` | 默认启用 | 7 个 MCP 工具，45 个目录项 | **保留并扩展**，容器化 CLI + 资产决策层 |
| `reverse_lab_tools` | 本仓库 | 默认关闭 | 约 105 个工具 | 源码保留；由 Hunter 合并，避免重复 |
| `GhidraMCP` | 本仓库 | 未注册 | 约 27 个工具 | 源码保留，不作为 Web 默认能力 |
| `JSReverser-MCP` | 本仓库 | 未注册 | TypeScript 约 110 个 `defineTool` | 源码保留；Chrome MCP 已覆盖浏览器调试 |

> “默认关闭”表示不会被 `.mcp.json`、`.codex/config.toml` 或 `settings.local.json` 自动拉起，不表示删除源码。

## 启动稳定性

四类 MCP 都通过 `scripts/misc/mcp_stdio_launcher.py` 启动：Hunter 和 Kali 优先使用已存在的项目/技能 `.venv`，只有在没有可用虚拟环境时才回退到 `uv`，避免冷启动解析导致超时。Burp 在 SSE 服务可用时转发到原有 gateway；当 `127.0.0.1:9876` 暂不可用时，会降级为仍可完成 MCP `initialize` 的只读 `burp_status` 服务，不再阻塞其他 MCP 启动。恢复 Burp 后重启该 MCP 进程即可切回完整工具集。

### Hunter compact surface（默认）

Claude Code / cc-switch 等对单次请求的 tools 数量有硬上限（常见 350）。Hunter 后端单独就有约 303 个工具（含合并的 `re_*`），再叠加 Burp/Chrome/Kali 与内置工具会触发：

```text
Maximum tools limit reached. 457 tools have been provided but the maximum is 350.
```

默认 `HUNTER_MCP_SURFACE=compact`（launcher 写入）时：

- 后端仍完整加载 Hunter + reverse_lab，**不删工具**；
- 模型只看到 4 个入口：`hunter_healthcheck` / `hunter_tool_catalog` / `hunter_tool_schema` / `hunter_run`；
- 任意原 `hunter_*` / `re_*` 仍可通过 `hunter_run(tool_name, arguments)` 调用。

需要调试原始 300+ 工具列表时：

```powershell
$env:HUNTER_MCP_SURFACE = "full"
```

然后重启 Claude Code / Codex 会话中的 MCP。

启动回归检查：

```bash
python scripts/misc/mcp_startup_check.py --timeout 45
```

该检查只发送 `initialize`，不会执行目标探测或 Kali 高风险命令。

## Skills 清单与删减

当前 `.claude/skills/` 有 **32 个 skill 目录**：在原有 Web/安全、方法论和工具 skill 基础上新增 `asset-intel-decision`。全部 32 个目录已同步到 Codex 项目发现路径 `.agents/skills/`，供 Claude Code 与 Codex 共同使用。

## 本次删减的 skills

从先前迁移的 33 个 skill 中删除 4 个非 Web 核心目录：

- `.claude/skills/apk-redteam-pipeline/`
- `.claude/skills/crack-keygen/`
- `.claude/skills/exploit-dev/`
- `.claude/skills/reverse-engineering/`

保留的 skill 主要集中在：Web 漏洞类别、Recon、Bug Bounty 方法论、证据卫生、网络测试、OSINT、验证与安全工具编排。原有 `.claude/skills/frontend-design/` 保留，不作为 Web 安全默认路径。

## 本次新增/接入

### Docker/Kali MCP

`tools/skills/mcp/KaliDockerMCP/` 提供：

- `kali_healthcheck`
- `kali_tool_catalog`
- `kali_installed_tools`
- `kali_run`
- `kali_upload`
- `kali_download`
- `kali_asset_decide`：离线 JSON/JSONL 资产归属、去重、排序和 `next_actions`

执行参数通过 Docker argv 传递，不拼接宿主 shell。Metasploit exploit、Hydra、John、Hashcat、Weevely、任意 `shell_exec`/`python_exec` 默认关闭。

### Asset intelligence decision layer

新增 `.claude/skills/asset-intel-decision/`（已同步到 `.agents/skills/`），不再重复实现扫描器，专门处理资产收集后的决策缺口：

- `confirmed / unverified / third_party / brand_collision / soft_404 / stale / out_of_scope` 归属分层；
- 统一 URL/主机、去重、确定性评分；
- 输出 `ranked_assets` 与 `next_actions`，把 `asnmap → naabu → httpx/whatweb → gowitness/arjun` 串成可审计队列；
- 强制在主动探测前复核 Hunter scope，避免把品牌碰撞或第三方资产当成目标。

Kali 新增的工具封装：`bbot_scan`、`naabu_scan`、`whatweb_fingerprint`、`uncover_search`、`gowitness_screenshot`、`arjun_params`、`asnmap_enum`。BBOT 用于事件驱动递归外部攻击面发现；ASNMap 用于组织/域名到 ASN/CIDR 富化；其他工具只补本地原有链路没有覆盖的端口、深度指纹、视觉校验和参数发现能力。

### Burp MCP

配置使用本机已安装的 Burp gateway：

- SSE：`http://127.0.0.1:9876`
- Server name：`burp_mcp`
- 24 个工具已通过 stdio `initialize` / `tools/list` 验证

### Chrome MCP

配置使用本机 Chrome MCP bridge：

- Server name：`chrome_mcp`
- 27 个工具已通过 stdio `initialize` / `tools/list` 验证
- 当前 `mcp-chrome-bridge doctor --json` 的安装检查通过，但 connectivity 会在扩展未点击 **Connect** 时告警（`127.0.0.1:12306` 未监听）
- 页面控制需要 Chrome MCP 扩展处于 Connect 状态；这不是把 Chrome 搬进 Kali 可以解决的问题

### Codex project skills

Claude Code 的源目录是 `.claude/skills/`，Codex 的项目发现目录是 `.agents/skills/`。两者通过以下脚本保持同步：

```powershell
python scripts/misc/sync_codex_project_skills.py
python scripts/misc/sync_codex_project_skills.py --check
```

同步脚本只管理与 `.claude/skills/` 对应的项目拥有文件：会补齐缺失/漂移的镜像，但会保留目标目录中由其他集成提供的 skill。它不会修改用户级 `$HOME/.agents/skills/`。`writing-for-agents` 仍保留在用户级安装目录中，用于编辑 Agent 消费的文档和 skill。知识库 `kb/` 是 Claude/Codex 共用的单一项目资源，不复制到 `.agents/skills/`。

## Web 调试工具顺序

1. 知识库：先读 `kb/ctf-website/techniques/attack-network.md`，再按信号调用 `kb_router` / `kb_read_file`。
2. 浏览器：需要页面行为、JS、Console、Network、截图时使用 `chrome_mcp`。
3. HTTP：需要精确请求/响应、HTTP/2、历史包、Repeater 时使用 `burp_mcp`；Hunter 的 HTTP 工具负责生成 proof/evidence 计划。
4. CLI：需要 Nmap、Nuclei、ffuf、sqlmap、Subfinder、HTTPX、Katana 等时使用 `kali_docker_tools`。
5. 证据：写入 `exports/evidence/<case>/`，再由 Hunter 的 note/report 工具整理。

## 配置文件

- `.mcp.json`：项目 MCP 注册。
- `.codex/config.toml`：Codex 项目 MCP 注册。
- `settings.local.json`：Claude 权限与默认启用列表。
- `tools/skills/mcp/KaliDockerMCP/README.md`：Kali MCP 运行边界。
- `docs/hunter-tools-integration.md`：Hunter 外部依赖和验证。

## 验证命令

```powershell
# Hunter（使用其 uv 环境）
uv run --project "$HOME/.agents/skills/hunter" --with pyyaml python scripts/misc/verify_hunter_tools_integration.py

# Kali MCP
uv run --project tools/skills/mcp/KaliDockerMCP `
  python -m unittest tests.test_kali_docker_mcp -v

# 配置与格式
git diff --check
```

Hunter 与 Burp/Chrome 属于宿主机运行组件；Kali CLI 才迁移到 `kali-tools` 容器。把 Burp/Chrome 全部搬入 Kali 会失去 Burp UI/扩展/Chrome profile 和浏览器调试能力，因此不搬迁这两个 MCP。
