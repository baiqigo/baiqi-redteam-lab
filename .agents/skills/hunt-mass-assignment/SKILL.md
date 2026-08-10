---
name: hunt-mass-assignment
description: API 批量赋值（mass assignment / autobinding）专项：验证自有测试对象的服务端 allowlist、敏感字段可写性与嵌套绑定边界；用于 schema、可写敏感字段、unexpected JSON field 或 model binding 信号。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-mass-assignment

## 0. Engagement Gate

- 仅在授权、scope、host/身份 baseline 与主编排器路由齐备时执行；本 Skill 不提供提权或真实账户操作授权。
- 只使用两个自有身份、一个可回滚测试对象和无害 canary 字段；WAF、验证码、超时、HTTP 200、字段 echo 或客户端状态都只能是 `INCONCLUSIVE`。
- 固定执行 `baseline → 单字段/单层级 probe → post-baseline → 权威状态或服务端 audit → evidence`。不得尝试 role、owner、tenant、payment、email、MFA、权限或真实业务配置字段。

## 1. Trigger Signals

`mass_assignment_candidate`、`writable_sensitive_field`、`openapi_schema`、`unexpected_json_field`、`json_model_binding`、`nested_object_binding`、`patch_profile_endpoint`。

## 2. Preconditions / Discovery

从真实自有请求建立 endpoint、method、documented writable fields、响应 schema、嵌套对象和角色边界；选择一个事先部署且**不改变权限/身份/资金**的 profile 或 feature canary。必须具备两个自有身份、目标对象的权威读取/API audit，以及清理/回滚能力。

## 3. Minimal Safe Validation

先发送仅含 documented fields 的 baseline 请求；再仅增加一个未文档 canary 字段，或在同一字段中改变一个嵌套层级。使用低权限自有身份发起，随后由独立的权威 GET、审计日志或数据库测试镜像读取结果。每轮只测试一个字段与一个对象，完成后回滚并重新做 baseline。

## 4. Oracle / False Positives

有效：服务端持久接受本应被 allowlist 拒绝的无害 canary，并由权威状态/audit 证明该值可由低权限身份写入；或服务端错误将 canary 绑定到不应可写的模型属性。响应回显、客户端缓存、未知字段被静默丢弃、validation error、SDK 序列化差异或单次 2xx 均不成立。

## 5. Stop / Evidence / Routing

停止：涉及权限、角色、对象 owner、tenant、资金、凭据、邮箱、MFA、批量对象或第三方数据；缺少独立权威读取；无法回滚。保存 schema/文档差异、双身份、对象 ID（脱敏）、单变量请求 shape、pre/post 权威状态、audit、回滚和重新开启条件。对象越权转 `hunt-idor`；重复参数语义转 `hunt-http-parameter-pollution`；通用 method/schema 控制转 `hunt-api-misconfig`；业务状态机转 `hunt-business-logic`。