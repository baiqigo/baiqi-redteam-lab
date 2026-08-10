## Skill 同步

编写或修改 `SKILL.md`、`AGENTS.md`、`CLAUDE.md` 等 Agent 指令文档时，先使用 `writing-for-agents` skill。
该 skill 的仓库源目录是 `.claude/skills/writing-for-agents/`，Codex 项目副本位于 `.agents/skills/writing-for-agents/`，当前用户级 skill 位于 `$HOME/.agents/skills/`。仓库内所有 Claude skills 都通过统一脚本同步到 Codex 项目目录。修改后执行：

```powershell
python scripts/misc/sync_codex_project_skills.py
python scripts/misc/sync_codex_project_skills.py --check
```

# Agent 协议（强制）

## 会话启动

```
1. 读 cases/<slug>/state.json → 从 next_steps 继续
2. 声明目标： "本次我要拿到______"
3. 声明工具选择理由： "用 http_probe 因为______"
4. 查知识库： kb_router("<信号>") → kb_read_file
```

## 工具优先级（必须遵守）

| 能做 | 用这个 | 禁止 |
|------|--------|------|
| HTTP 请求 | Burp `send_http2_request` > `http_probe` | curl / wget |
| 读 JS 源码 | `search_in_sources` | 下载文件 |
| 二进制分析 | `triage_pe` > `ghidra_headless_analyze` | strings / file |
| Android | `android_frida_run_script` | adb shell |
| 查壳 | `die_scan` | 手动查签名 |
| 样本分析 | `sample_full_workup` | 一步步手动 |

## 执行规则

- **正确 > 容易**：选难的但对的，口头声明
- **死胡同修 ≥2 次**才记录 blocker
- **并行 ≥2 条**路径（用 Agent）
- **知识库优先**：任何任务先 `kb_router` 查技术文档，再动手

## 完成标准

- [ ] 拿到实质结果（数据/权限/PoC）
- [ ] case state.json 已更新
- [ ] 每条结论有证据
- [ ] 输出落盘到 exports/notes/reports

## 知识库

Codex 与 Claude 共用仓库根目录下的 `kb/`；不要复制知识库或 case/evidence/runtime 数据到 skill 目录。按 `kb_router("<信号>") → kb_read_file` 路由到对应 board。知识库目录与技术篇目以实际 `kb/` 树为准。
