---
name: hunt-nextjs
description: Next.js/React SSR 框架专项：确认构建、路由、数据请求、缓存与版本后验证公开数据、server action 和已知公告前置。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-nextjs

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`nextjs_marker`、`__next_data__`、`react_server_component`、`next_route`、`next_cache_header`、`server_action_hint`。

## 2. Preconditions / Discovery

从真实页面/网络确认 Next 构建与版本线索，记录 SSR/ISR/cache、route handler、server action、middleware 和身份态。客户端 React 代码不等于 server action。

## 3. Minimal Safe Validation

只读取范围内公开构建/route 元数据并用自有 request 比较缓存、数据授权和错误处理；CVE 仅做版本/暴露适用性检查，不进行 cache poisoning 或 server action exploit。

## 4. Oracle / False Positives

有效：服务端数据/缓存/route 对自有身份出现可重复的非预期边界，或版本与官方受影响条件均确认。RSC 文本、framework banner、历史版本线索不成立。

## 5. Stop / Evidence / Routing

停止：共享缓存污染、第三方内容、server action 写入、RCE payload。保存页面/headers/route/version evidence；缓存转 `hunt-cache-*`，CVE 转 `bb-methodology`，XSS 转 `hunt-xss`。
