---
name: hunt-auth-bypass
description: 认证与授权绕过专项：验证登录、注册、邀请、角色检查、SSO 回调和 API 身份边界是否对自有测试身份可靠生效。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-auth-bypass

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`login_endpoint`、`role_gate`、`invite_flow`、`auth_redirect`、`anonymous_api`、`privileged_ui`、`authorization_error`。

## 2. Preconditions / Discovery

建立匿名、低权和高权自有身份矩阵，记录保护资源、cookie/token、服务端角色 oracle、正常拒绝和登出后状态。不要把前端隐藏菜单当作服务端授权。

## 3. Minimal Safe Validation

用两个自有身份对单个已知资源进行正常/异常身份、方法或流程顺序的低影响差分；只读取自有 canary 或执行可逆 no-op 功能。

## 4. Oracle / False Positives

有效：未授权自有身份获得本应拒绝的受保护数据/动作，且由服务端响应、权威 GET 或审计日志证实。UI 跳转、缓存、错误页、单个 200 不成立。

## 5. Stop / Evidence / Routing

停止：管理员提升、第三方对象、密码/MFA 绕过、批量枚举。保存 identity matrix、原始请求、pre/post state、审计；对象 ID 转 `hunt-idor`，会话转 `hunt-session`，SSO/JWT 转专门 Skill。
