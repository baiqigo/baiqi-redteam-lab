---
name: hunt-ssrf
description: SSRF/服务端 URL fetch 专项：验证应用是否代表服务器解析和访问受控 URL；仅用自有 OAST 与最小回调，不访问内网/metadata。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-ssrf

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`url_fetch_input`、`webhook_url`、`import_url`、`image_proxy`、`pdf_url`、`server_side_fetch_error`。

## 2. Preconditions / Discovery

确认 URL 真正由服务器消费、异步任务/重试/DNS 行为、允许协议/host 校验、回调归属和可区分的 server-side oracle。浏览器自行请求和前端预览不构成 SSRF。

## 3. Minimal Safe Validation

以单一受控 HTTPS/DNS OAST canary 对照正常 URL，验证服务端到达、解析/重定向/host allowlist 行为；不使用 loopback、私网、link-local、file/gopher 等目的地。

## 4. Oracle / False Positives

有效：受控 OAST 在时间、请求指纹和任务 ID 上可归属地收到服务器端回调，且可重复。客户端请求、DNS 缓存、错误文本、WAF/timeout 不成立。

## 5. Stop / Evidence / Routing

停止：内网扫描、metadata/IAM、端口探测、协议升级、重定向到第三方。保存 input、task ID、OAST 时间线、baseline；影响链必须进 `chain-review`，不自动转 RCE。
