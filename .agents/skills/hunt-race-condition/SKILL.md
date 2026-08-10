---
name: hunt-race-condition
description: 并发与状态机竞争专项：在可回滚的自有对象上验证重复提交、一次性 token、库存/余额、审批与撤销流程的原子性。用于 checkout/coupon/invite/approval/webhook/redeem 信号；不制造真实金融、库存、邮件或可用性影响。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-race-condition

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`one_time_token`、`redeem_flow`、`coupon`、`checkout_flow`、`inventory`、`approval_workflow`、`idempotency_key`、`async_webhook`。

## 2. Preconditions

必须有自有测试账户、测试数据、明确 rollback、业务允许的并发上限、可观测状态 API/日志。先写出不变量：例如 token 仅消费一次、余额不可小于零、审批只能一次、同一 request id 幂等。

## 3. Controlled Experiment

1. 顺序执行确认 baseline 与正确状态转换。
2. 用 `hunter_auto_race` 或 Burp/HTTP2 gate 对**同一自有操作**做少量并发副本；先低次数、再逐级增加，完整记录起始/结束。
3. 每轮后读取权威状态、执行 rollback、等待异步队列稳定。不要通过客户端返回值单独判定。

## 4. Oracle / FP Gate

有效：同一不变量被服务端持久状态/审计日志明确打破，且至少两轮可复现。重复 200、异步延迟、UI 显示、单次网络重试不是证据。

## 5. Stop / Evidence

停止：会造成真实扣款、资源耗尽、邮件/邀请向他人发送、无 rollback、平台限流或状态不可观测。保存并发参数、每个请求 hash、服务器状态前后、审计日志和清理结果。业务语义先交 `hunt-business-logic`；链路影响走 `chain-review`。
