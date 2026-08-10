# 主编排阶段工作计划

`stage_workplan.py` 是主 Skill 的离线“先做什么工具、何时停止”输出器。它只读取脱敏 case-state，**不发 HTTP 请求、不启动 ARL/Kali/扫描器、不生成 payload**。它解决的是漏洞专项路由之前的统一流程问题：先范围、再 baseline、再资产、再浏览器/Burp/JS/API 面建模，最后才调用 `next_action.py` 选择小 Skill。

## 使用方式

```powershell
python -B .agents/skills/blackbox-vuln-orchestrator/scripts/stage_workplan.py <case-state.json> --format markdown
```

阶段映射：

| Case phase | 离线决策 | 固定顺序 |
|---|---|---|
| scope/authorization 缺失 | `NEEDS_SCOPE_OR_AUTHORIZATION` | case/scope gate；不产生目标请求 |
| `INTAKE` | `LOCK_SCOPE_AND_CASE` | workspace/case/scope → 限制记录 |
| `SCOPE_LOCKED` | `RUN_BASELINE` | 环境预检 → Chrome/Burp baseline → 软 404/WAF/身份对照 |
| `BASELINE_READY` | `MAP_AUTHORIZED_ASSETS` | 被动候选（FOFA 等，若已配置/授权）→ scope/baseline → 有界确认；ARL/Kali 只在预检通过后提供候选 |
| `ASSET_MAPPED` | `MODEL_APPLICATION_SURFACE` | Chrome Network → Burp HTTP/2 → JS/API/协议图 → stack/CVE facts |
| `SURFACE_MODELED` / `HYPOTHESES_RANKED` | `ROUTE_EVIDENCE_TO_SPECIALIST` | `next_action.py` → 读取对应小 Skill → 依照其 Oracle/stop 条件验证 |
| `VALIDATION_RUNNING` | `CAPTURE_EVIDENCE_AND_UPDATE_CASE` | baseline → 单变量 probe → post-baseline → evidence/case update → chain review |
| 终止/等待状态 | `NO_AUTOMATIC_ACTION` | 保留证据、明确 reopen condition；不重复扩展扫描 |

## 工具语义

- **FOFA、ARL、Nuclei、Xray、Kali 目录/端口工具**只扩充候选资产/信号，不能作为漏洞证据。每个候选都必须回到 scope、baseline、浏览器/Burp 原始流量和专项 Oracle。
- **Chrome + Burp**是应用面建模的固定中心：Chrome 说明真实流程/JS/协议，Burp 说明可回放的原始请求与响应差分。
- **Hunter**负责 case、scope、证据、低影响实验和项目 KB；目标执行优先使用既有 Hunter/Burp 工具，而不是由该脚本偷偷发请求。
- 当工具不在本机、用户未登录、遇到验证码、目标不可达、速率窗口不足或 scope 不清晰时，输出 blocker，不能用替代扫描掩盖前置条件。

## 维护规则

新增一个阶段或工具时，同时更新：本文件、`stage_workplan.py`、其回归测试和 `references/tool-routing.md`。新增漏洞类别仍走 `subskill-admission.md`、`routing-rules.json`、fixture 与 `next_action.py`，不要把专项 payload/PoC 塞进阶段计划。
