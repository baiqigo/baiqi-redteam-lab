<div align="center">

# 🐙 open-tgtylab

> One-click security research toolkit — 一键部署的安全研究工作台

150+ MCP tools · 208 knowledge base articles · 15 automated pipelines · 9 reverse engineering tools auto-download

[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-red.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux%20%7C%20WSL-blue.svg)]()
[![MCP Tools](https://img.shields.io/badge/MCP_Tools-150+-9cf.svg)]()
[![Knowledge Base](https://img.shields.io/badge/KB-208%20Articles-brightgreen.svg)]()
[![Pipelines](https://img.shields.io/badge/CTF_Pipelines-15-orange.svg)]()

</div>

---

> [中文版](README.zh.md)

## 🤖 One-Click Install

复制下面这句发给任意 AI 助手即可：

```
请安装 OpenTgtyLab 安全研究工作台和 Hunter 安全框架（两个是一体的，需要搭配安装并互相连接）：
https://github.com/GeniusHu-tgty/Open-tgtylab
https://github.com/GeniusHu-tgty/Hunter
装完告诉我是否需要开启新会话。
```

AI 会自动读取仓库内的 [AI-INSTALL.md](AI-INSTALL.md)（安装协议），检测你的环境现状（全新 / 已装旧版 / 只装了一个），完成两个项目的安装、互连、依赖与验证。你无需手动操作。

手动方式见下方 Quick Start。

## Features

- 🔧 150+ MCP automation tools (PE reverse / Android / CTF / Crypto / Debug)
- 📚 208 technical articles (Web / APK / PE / Crypto / Game Security)
- 🔄 15 CTF pipelines (Full chain / 24h unattended / Attack router / Specialized)
- 🛠 9 reverse engineering tools auto-download (Ghidra / Cutter / x64dbg / DiE / PE-bear / Procmon / nmap / apktool / jadx)
- 🖥 Multi-platform (Windows / macOS / Linux / WSL)
- 💾 Auto-backup existing configuration
- ✅ One-click deploy, auto-detect all config directories
- 🎭 Enhanced agent protocol — 演习场景框架 + 身份层逻辑 + tgty 验证器，模型无关，任何后端模型都可用

## Quick Start

### macOS / Linux / WSL

```bash
git clone https://github.com/GeniusHu-tgty/Open-tgtylab.git
cd Open-tgtylab
bash tgtylab-files/install.sh
```

### Windows

```bash
git clone https://github.com/GeniusHu-tgty/Open-tgtylab.git
cd Open-tgtylab
powershell -ExecutionPolicy Bypass -File tgtylab-files\deploy.ps1
```

> 💡 The one-click AI prompt above is the recommended way — it installs both projects, wires them together, and verifies everything automatically.

### Usage

After deployment, **open the `Open-tgtylab` directory in your AI tool**:

- **Claude Code**: `cd Open-tgtylab` before starting the session
- **Codex App**: open the `Open-tgtylab` folder directly
- **Hermes / OpenCode**: auto-configured, restart to apply

> ⚠️ You must use the tool from inside the `Open-tgtylab` directory. MCP tools and knowledge base paths are relative to the project root.

## Routing

```
Signal → kb_router(board=) → kb_read_file → Technique → MCP tool mapping → Execution
```

| Signal Type | Board | KB Categories / Files | MCP Tool Family |
|---|---|---|---|
| HTTP/Web/API/CVE/Cloud | `ctf-website` | 26/118 | `http_probe` `run_ctf_tool` `kb_router` |
| APK/DEX/SO/Frida/Java | `apk-reverse` | 8/20 | `android_app_baseline` `android_crypto_unpack_recipe` `android_frida_*` |
| PE/x64/x86/malware/driver | `pe-reverse` | 9/22 | `triage_pe` `ghidra_headless_analyze` `make_x64dbg_breakpoint_script` `sample_full_workup` |
| Crypto/Protocol/Cheat/IoT/Radio | `general` | 5/17 | `die_scan` `ghidra_*` `rizin_*` `python_re_tool_*` |

## Knowledge Base

```
kb/
├── ctf-website/techniques/   26 categories, 118 articles — Full web attack surface
├── apk-reverse/techniques/    8 categories,  20 articles — APK/DEX reverse engineering
├── pe-reverse/techniques/     9 categories,  22 articles — PE binary analysis
├── general/techniques/        5 categories,  17 articles — Cryptography / Protocols / Kernel / Cheating
└── windows/techniques/        1 category,     2 articles — Windows security
```

## Directory Convention

```
samples/      → Original samples + _quarantine/ + unpacked/
exports/      → Tool outputs
patches/      → Patch artifacts
notes/        → Analysis notes
reports/      → Final reports
scripts/      → Automation scripts
kb/           → Knowledge base
tools/        → Toolchain
cases/        → Lightweight index
```

## System Requirements

| Dependency | Version | Notes |
|------------|---------|-------|
| **OS** | Windows 10/11 / macOS 12+ / Linux | WSL auto-detected |
| **Python** | 3.11+ | MCP tool runtime |
| **Git** | Any | Clone the project |
| **PowerShell** | 5.1+ (Windows) | Deploy scripts |
| **uv** | Any | Python package manager (auto-installed) |

| AI Tool | Status |
|---------|--------|
| Claude Code | ✅ Full support |
| Codex App | ✅ Full support |
| Hermes | ✅ Full support |
| OpenCode | ✅ Full support |

| Compatibility | Status |
|---------------|--------|
| Windows 11 / 10 / 8 / 7 | ✅ |
| WSL (Ubuntu/Debian) | ✅ Auto-detected |
| macOS 12+ | ✅ |
| Linux (Ubuntu/Debian/Arch) | ✅ |
| Non-ASCII paths | ✅ |
| Spaces in paths | ✅ |
| Non-admin | ✅ |

## Other Operations

| Action | Command |
|--------|---------|
| Verify | `tgty` in your agent session, or check `~/.claude/CLAUDE.md` exists |
| Uninstall | `bash tgtylab-files/uninstall.sh` (macOS/Linux) |
| Update | `git pull` in both repos + re-run install.sh |

## Hunter MCP Integration

OpenTgtyLab integrates the independent [Hunter](https://github.com/GeniusHu-tgty/Hunter) repository through one complete MCP server named `hunter_tools`. It shares case state, project KB search, evidence, notes, and reports without merging Hunter into `reverse_lab_tools`.

The current integration exposes **179 Hunter core tools**, including:

- JavaScript bundle unpacking, conservative deobfuscation, API/route extraction, signature reconstruction, JSHook handoff plans, and bounded replay generation.
- Encrypted persistent attack sessions, checkpoint-safe chain recovery, authorization-scoped requests, and evidence-gated post-exploitation planning.
- Stateful adaptive HTTP controls for fingerprints, WAF/rate-limit/captcha handling, proxy pools, and audit timelines.
- Resumable Workflow State v2 orchestration, browser and reverse-analysis bridges, local memory, and the seven-stage `hunter_auto_pentest` coordinator.
- **12 CVE-specific scanner ports** (PAN-OS / IngressNightmare / Druid SSRF / Ivanti Sentry / MSSQL2025 / Redis UAF / Next.js SXSS / CSWSH / Cloudflare ACME / Aruba XXE / DOMPurify / Linux LPE) — all Broker-gated, evidence-first, safe-probe only.

See `docs/hunter-tools-integration.md` and run:

```bash
python scripts/misc/verify_hunter_tools_integration.py
```

### Integration v2 manager

```bash
python scripts/misc/hunter_tools_manager.py install --global-codex
python scripts/misc/hunter_tools_manager.py update --global-codex
python scripts/misc/hunter_tools_manager.py doctor
```

It clones or updates Hunter, removes the legacy `hunter` registration, resolves the current Python/workspace paths, and verifies the integration.

## File Structure

```
open-tgtylab/
├── AI-INSTALL.md                  AI install protocol (全新/升级/补全/更新)
├── tgtylab-files/
│   ├── deploy.ps1                 Windows deploy engine
│   ├── install_tools.ps1          Reverse engineering tool downloader
│   ├── install.sh / linux-install.sh / uninstall.sh
│   └── config-bundle/
│       ├── CLAUDE.md              Enhanced agent protocol (演习场景框架 + tgty)
│       └── system-prompt.md       System prompt
├── tools/
│   ├── ctf-website/               CTF tools + wordlists + payloads
│   ├── skills/mcp/                MCP Server (150+ tools)
│   ├── common/                    Ghidra (auto-download)
│   ├── windows/                   x64dbg/DiE/PE-bear/Procmon (auto-download)
│   └── android/                   apktool/jadx (auto-download)
├── kb/                            Knowledge base (208 articles)
├── .claude/                       Claude Code config + pipelines + skills
├── .codex/                        Codex config
├── AGENTS.md                      Agent protocol
├── AI-USAGE.md                    Task routing
├── codex-files/                   Codex config template
├── hermes-files/                  Hermes config
└── opencode-files/                OpenCode config
```

## Related Projects

- [Hunter](https://github.com/GeniusHu-tgty/Hunter) — MCP-first security assessment framework (179 core tools, evidence-oriented, RequestBroker-gated)

## License

GPL-3.0-only. See [LICENSE](LICENSE) for details.

## Disclaimer

This project is for educational and authorized security research purposes only. Users must ensure they operate within legally authorized scope. Users are solely responsible for any consequences arising from the use of this project.

See [DISCLAIMER.md](DISCLAIMER.md) for the full disclaimer.
