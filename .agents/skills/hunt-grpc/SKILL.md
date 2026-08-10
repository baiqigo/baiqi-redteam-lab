---
name: hunt-grpc
description: gRPC、gRPC-Web、Connect 与 JSON-transcoding 专项：验证 service/method、metadata、消息 schema 与对象授权边界。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-grpc

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`grpc_endpoint`、`grpc_web`、`protobuf_message`、`connect_rpc`、`grpc_reflection`、`json_transcoding`。

## 2. Preconditions / Discovery

从真实客户端流量确认 transport、service/method、protobuf/JSON schema、metadata auth、stream 类型和服务端错误映射；不要根据端口或 header 猜协议。

## 3. Minimal Safe Validation

用自有 test method/object 做一次正常调用和单变量 metadata/message 差分，比较服务端返回、审计和权威对象读回。reflection 仅在明确允许时最小使用。

## 4. Oracle / False Positives

有效：低权自有身份调用了不应调用的 service/method 或读写了不应访问的自有对象，且服务端证据确认。HTTP 转码错误、客户端 stub 异常不成立。

## 5. Stop / Evidence / Routing

停止：reflection 扩散、流洪泛、第三方数据、敏感 admin RPC。保存 proto 线索、method、metadata 脱敏摘要、identity matrix；对象转 `hunt-idor`，资源问题转 `hunt-redos`/API abuse。
