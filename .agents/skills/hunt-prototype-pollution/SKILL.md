---
name: hunt-prototype-pollution
description: JavaScript 原型污染专项：验证 Node.js/前端状态合并、query parser 和 JSON merge 是否把自有嵌套字段错误写入对象原型，并区分客户端状态问题与服务端安全影响。用于 __proto__/constructor/prototype、深合并、对象配置或 qs parser 信号；不通过 gadget 执行代码。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-prototype-pollution

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`prototype_merge`、`json_body`、`deep_merge`、`query_parser`、`config_object_input`、`nodejs_marker`、`client_state_merge`。

## 2. Preconditions

确认 parser/merge 在服务器还是浏览器执行；准备自有对象和应用允许的无害属性 marker。必须能在请求后通过响应、自有对象状态、浏览器 console 或受控测试端点验证属性来源；仅提交字段被接受不构成污染。

## 3. Minimal Safe Validation

对一个字段层级做单变量比较：普通未知字段 vs 嵌套保留名称的无害 marker。检查新建的**自有对象**是否继承了未显式赋值的 marker，并以干净会话/进程 baseline 排除缓存。服务端不得使用权限、模板、路径、命令或网络配置字段来证明影响。

## 4. Oracle

有效：污染后的新对象继承 marker，且不含该 marker 的控制请求不继承；或服务端安全相关对象发生可证实的非预期继承。对象回显、客户端 devtools 手改状态、一次性异常不是证据。

## 5. Stop / Evidence / Routing

停止：需要寻找 RCE gadget、修改共享配置、污染管理员/其他用户对象、重启进程或读 secrets。保存 parser/merge 证据、两组脱敏请求、对象创建时序与恢复确认。后续影响必须经过 `hunt-api-misconfig` / `hunt-nodejs` / `chain-review` 单独证明。
