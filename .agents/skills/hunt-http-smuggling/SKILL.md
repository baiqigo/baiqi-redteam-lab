---
name: hunt-http-smuggling
description: HTTP 请求边界差异专项：对明确授权的多跳 HTTP/1.1↔HTTP/2→代理→后端架构，以低频、无污染的解析一致性检查识别潜在 request desynchronization。用于 CL/TE、H2 downgrade、代理与后端指纹不一致；不执行队列污染、缓存投毒、跨用户响应窃取或 DoS。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-http-smuggling

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`reverse_proxy`、`http1_http2_downgrade`、`multiple_hops`、`transfer_encoding`、`content_length_behavior`、`cdn_origin_split`。

## 2. Preconditions

必须有书面允许的边界测试窗口、单独测试路径/租户、低并发限制、可识别的自有 marker，且理解前端与后端的连接复用策略。没有这些条件时只做版本/配置审计。

## 3. Safe Differential Method

1. 建立 H1/H2 正常请求 baseline，记录 connection reuse 与 proxy headers。
2. 用短、无状态、仅自有 marker 的单请求解析差分检查；优先由 Burp 的受控 Repeater 和 `hunter_auto_smuggling` 的安全检测模式执行。
3. 每次实验后发送干净 baseline，确认没有残留副作用；任何超时/连接异常立即停止并记录 `INCONCLUSIVE`。

## 4. Oracle / False Positives

有效：在允许窗口内，前后端对同一安全请求边界产生可重复、可隔离的解析分歧，且干净对照能说明不是网络抖动/WAF。单次 timeout、502、CDN error 或速度变化绝不是证据。

## 5. Stop / Evidence

停止：无隔离测试路径；出现影响他人响应、跨会话数据、性能退化；或需要发第二个污染请求。保存原始脱敏 wire evidence、时间线、代理/后端版本和清理 baseline。后续风险链须交 `chain-review`，不能直接声称 cache poison/ATO。
