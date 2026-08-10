---
name: secknowledge-skill
description: |
  Web 安全测试知识库（仅 Web 部分）。融合 WooYun 案例 + 先知 L1-L4 方法论 + OWASP WSTG。
  TRIGGER when 任务是实战 Web 安全测试：渗透测试、漏洞挖掘/利用、红队 Web 面、安全审计 (DAST)、
  CTF Web 题。用户明确给出测试目标 (URL/接口/代码片段) 且意图是"测试/审计/挖漏洞/利用"。
  DO NOT trigger:
  - 安全概念讨论（"什么是 XSS"、"SQL 注入原理是什么"）→ 普通问答
  - 非安全性质的 code review / debug / 性能优化
  - 修复语法错误 / 业务逻辑 bug → 普通编程协助
  - 纯 Web 白盒代码审计（完整项目目录 / Source-Sink 污点分析）→ code-audit-skill
  - 仅引用 CVE 编号查文档 → WebSearch
  - AI/LLM/Agent/MCP/越狱专项 → 本安装刻意不包含 AI references
  边界细则: CTF 短代码片段 + 利用思路 → 本 Skill；完整项目目录 + 系统白盒审计 → code-audit-skill
metadata:
  version: 2.2.0-web-only
  source: https://github.com/Pa55w0rd/secknowledge-skill
  scope: web-only
---

# Web 安全测试知识库（Web-only）

> 知识源: WooYun × 先知 × OWASP WSTG
> 架构: SKILL.md（路由）→ references/（按场景加载）
> 本安装仅含 Web 部分；AI/GAARM/Claw 矩阵未安装。

## 触发条件

**触发（AND）**：
1. 用户意图是**执行** Web 安全测试（渗透/挖洞/利用/审计）— 非讨论/学习
2. 提供了**具体目标**：URL、接口、代码片段 — 非抽象问题
3. 任务涉及：SQL 注入 / XSS / 命令执行 / 越权 / 文件上传 / SSRF / 反序列化 / XXE / GraphQL / HTTP 走私 / 路径遍历 / 信息泄露 / 部署与供应链

**不触发**：
- 概念讲解："什么是…"、"…原理"、"…怎么防御" → 普通问答
- 非安全 code review / 业务 bug → 普通协助
- 深度白盒 Source-Sink → code-audit-skill
- AI/LLM/Agent/MCP/越狱专项 → 本包无 AI reference，标注 UNABLE TO CITE 或改用其他 skill

**歧义处理**：目标和意图不明时，先问："目标 URL/接口是什么？授权范围？要做渗透还是只分析？"

## 行为准则

1. 所有 Payload/CVE 必须引用 `references/web-*.md` 或 `testing-methodology.md` 具体章节；未命中标 `UNABLE TO CITE`，禁止编造。
2. 假设 vs 确认分级：未验证的只写假设；可复现的才写确认。
3. 授权边界：CTF/授权渗透/本人环境才给可执行利用链；无授权只给分析。
4. Payload 示例 ≤ 5 条/漏洞类型；完整列表指向 reference。
5. 先加载 reference，再给结论；禁止凭印象写 payload。

## 使用流程（三步）

**Step 1: 分类 + 定位 reference 列表 L1**
- 判断漏洞类型 / 业务逻辑 / 现代协议 / 部署面
- 按"场景导航索引"生成 `L1`
- 信息不足 → 先澄清，不默认乱分类

**Step 2: 懒加载 L2 ⊆ L1**
- 每次加载 1 个文件；大文件（`testing-methodology.md`、`web-logic-auth.md`）用 offset/limit 或 Grep
- 禁止加载不在 L1 的文件

**Step 3: 基于 L2 输出**
- 攻击面 → 测试用例 → payload（带引用）→ 验证建议
- 引用集合必须 ⊆ L2

## 场景导航索引

### 方法论

| 场景 | reference |
|------|----------|
| L1-L4 思维金字塔 + WooYun 漏洞公式 | `references/testing-methodology.md` |
| 实战经验教训 | `references/lessons.md` |

### Web 漏洞类型

| 场景 | reference |
|------|----------|
| SQL 注入（含 SQLMap 速查） | `references/web-sqli.md` |
| XSS 跨站脚本 | `references/web-xss.md` |
| 命令执行（RCE） | `references/web-rce.md` |
| XXE | `references/web-xxe.md` |
| 反序列化 | `references/web-deser.md` |
| 文件上传（含 Webshell 免杀） | `references/web-upload.md` |
| 文件遍历 / 文件包含 | `references/web-traversal.md` |
| 信息泄露 | `references/web-leak.md` |
| SSRF / 配置错误 / CMS+URL 附录 | `references/web-ssrf-misc.md` |
| 越权 / 支付 / 密码重置 / 会话 / API 鉴权 | `references/web-logic-auth.md` |
| CORS / GraphQL / HTTP 走私 / WebSocket / OAuth | `references/web-modern-protocols.md` |
| 供应链 / 云配置 / 容器 / CI/CD / 框架 CVE | `references/web-deployment-security.md` |

### Payload 速查

| 场景 | reference |
|------|----------|
| SQL 注入 | `references/web-sqli.md` |
| XSS | `references/web-xss.md` |
| RCE | `references/web-rce.md` |
| 反序列化 / XXE | `references/web-deser.md` / `references/web-xxe.md` |
| 上传 / 路径遍历 | `references/web-upload.md` / `references/web-traversal.md` |
| SSRF | `references/web-ssrf-misc.md` |
| 现代协议 | `references/web-modern-protocols.md` |

## 零结果处理

| 情况 | 动作 |
|------|------|
| Grep 未命中 | `UNABLE TO CITE` + 建议 WebSearch 或补 reference |
| 目标不可达 | `UNABLE TO ASSESS`，不靠 URL 结构猜洞 |
| 无授权 | 只分析，不给完整武器化链 |
| AI 场景 | 本安装无 AI 语料 → `UNABLE TO CITE: AI refs not installed` |

## 与其他 Skill 的路由

| 诉求 | 路由 |
|------|------|
| Web 渗透 / CTF Web / 挖洞 | **本 Skill** |
| 已有可执行脚本（sqli/xss/auth） | `web-pentest`（本仓库脚本 skill） |
| 深度白盒 Source-Sink | code-audit-skill |
| AI/LLM 安全 | 未安装；需要完整 secknowledge 或专用 AI skill |

---

*v2.2.0-web-only | source: Pa55w0rd/secknowledge-skill | refs: web-* + testing-methodology + lessons*