---
name: web2-recon
description: 授权黑盒 Web/API 测绘专项：在范围和软404基线后构建带来源、归属、状态、技术栈和攻击面标签的主机/路径/API 图。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# web2-recon

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`live_http_host`、`authorized_asset_source`、`browser_session_available`、`soft_404_baseline_ready`、`new_in_scope_asset`。

## 2. Preconditions / Discovery

记录资产来源、发现时间、apex/owner、scope 决策、TLS/HTTP 状态、软404、认证状态和第三方依赖。FOFA/ARL/Kali/搜索结果只作候选，不能自动扩大 scope。

## 3. Minimal Safe Validation

按低成本顺序执行：范围内 host availability → 软404 → 主页/robots/security 联系点 → 浏览器网络 → JS/API surface；对每个新 host 先 scope-check 再探测。

## 4. Oracle / False Positives

有效：每一资产具备可重现来源、当前可达性、scope 标签和至少一种基础 HTTP/浏览器证据。历史结果、DNS 解析、端口开放但无归属不成立。

## 5. Stop / Evidence / Routing

停止：跨组织子域、CDN/back-end、第三方 SaaS、未批准全端口/目录爆破。保存资产图、baseline、scope 决策；JS/API 转 `hunt-spa-api`，stack/CVE 转 `bb-methodology`。
