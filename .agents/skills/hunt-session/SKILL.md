---
name: hunt-session
description: 认证会话专项：验证 cookie/token 生命周期、登录/登出、密码/权限变更、设备会话、固定和撤销是否由服务器强制。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-session

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`session_cookie`、`login_flow`、`logout_endpoint`、`remember_me`、`session_rotation`、`password_change`、`device_session`。

## 2. Preconditions / Discovery

准备两个自有 profile，记录 cookie 属性、session ID rotation、刷新/撤销端点、关键安全事件与服务端身份 oracle。不要从 Set-Cookie 缺单项属性直接断定 ATO。

## 3. Minimal Safe Validation

对自有会话执行正常登录、登出或可逆安全事件，验证旧 session/new session 对受保护 canary 的实际访问；仅在测试账户内做 fixation/rotation 对照。

## 4. Oracle / False Positives

有效：应失效/应轮换的旧会话仍访问服务端受保护资源，或未授权固定会话在测试流程中被服务器接受。客户端 cookie 观察、缓存页面不成立。

## 5. Stop / Evidence / Routing

停止：真实用户 session、token export、设备踢出第三方。保存 profile、cookie 属性脱敏摘要、时间线、受保护请求和审计；JWT 转 `hunt-jwt-crypto`，MFA 转 `hunt-mfa-flow`。
