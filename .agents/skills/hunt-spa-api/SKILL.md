---
name: hunt-spa-api
description: SPA/API 发现专项：从范围内浏览器网络、JS bundle、source map 和公开规范提取实际 endpoint、方法、参数、身份与调用来源。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-spa-api

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`javascript_bundle`、`xhr_fetch`、`spa_framework`、`source_map`、`swagger_openapi`、`api_base_url`。

## 2. Preconditions / Discovery

先建立浏览器会话和 Burp 流量，再区分 first-party API、CDN、analytics、第三方 SDK 与 out-of-scope hostname。仅保存 URL、方法、字段名、调用关系等最小证据。

## 3. Minimal Safe Validation

对当前范围内 bundle/公开 map/schema 进行只读提取，并用一次真实浏览器请求验证 endpoint 存在、方法和身份态；不使用发现的 key/token，不爬取第三方。

## 4. Oracle / False Positives

有效：提取结果与当前浏览器流量一致，并形成 endpoint/method/parameter/auth/object-ID 图。字符串命中、死代码、历史 source map、第三方 host 不成立。

## 5. Stop / Evidence / Routing

停止：凭据使用、范围扩张、大量爬取。保存资源 hash、network trace、scope 标签；版本差异转 `hunt-shadow-api`，对象/输入信号转专项。
