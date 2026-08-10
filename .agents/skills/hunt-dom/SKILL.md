---
name: hunt-dom
description: DOM、postMessage、Service Worker 与客户端信任边界专项：验证浏览器端 source-to-sink、origin 校验和存储/导航边界。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-dom

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`dom_sink`、`postmessage_listener`、`service_worker`、`client_side_router`、`local_storage_token`、`unsafe_url_sink`。

## 2. Preconditions / Discovery

从 DevTools/静态 bundle/真实交互确认 source、变换、sink、origin check、浏览器上下文和是否能影响实际安全边界。纯字符串反射不等于 DOM 漏洞。

## 3. Minimal Safe Validation

在隔离浏览器和自有 origin 中使用无害 canary，验证消息来源/数据模式、DOM 渲染或 worker scope 是否与安全预期偏离；不读取真实 localStorage/token。

## 4. Oracle / False Positives

有效：浏览器实际执行或处理了不受信任的自有 canary，且 DevTools trace 显示完整 source-to-sink。静态 grep、控制台错误、HTML 文本反射不成立。

## 5. Stop / Evidence / Routing

停止：其他用户、token/exfiltration、持久化 worker、真实跨域数据。保存 source/sink trace、浏览器版本、input/output；执行上下文转 `hunt-xss`，消息授权转 `hunt-websocket`/`hunt-cors`。
