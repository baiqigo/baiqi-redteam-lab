---
name: hunt-oauth
description: OAuth 2.0/OIDC 专项：对自有 client、redirect URI、PKCE、state/nonce、token audience 与账户绑定做证据化验证。用于 authorize/callback、OIDC discovery、social login 或授权码流；不使用第三方 client、钓鱼 redirect 或真实用户 token。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-oauth

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`oauth_flow`、`oidc_discovery`、`authorize_endpoint`、`callback_endpoint`、`pkce`、`state_parameter`、`redirect_uri`、`social_login`。

## 2. 先建协议模型

记录 issuer、client_id、grant type、response_mode、redirect URI allowlist、state/nonce、PKCE challenge/method、token audience/issuer、账户链接与取消授权流程。通过 Chrome/Burp 捕获一次自有正常授权流；不要用猜测参数代替实测。

## 3. 最小验证

仅使用自建或明确授权的测试 client 和回调域：

- 改变一个已注册 callback 的路径/编码/fragment 变体，检查是否被严格拒绝；
- 在两个独立自有会话中验证 state/nonce/PKCE 是否绑定发起会话与 code；
- 对自有 resource server 验证 audience、issuer、redirect 处理和 account-linking 的拒绝逻辑。

## 4. Oracle / Stop

有效：未注册的可控回调被接受，或 code/token/账户绑定跨自有会话错误完成，且能重复。公开 client_id、通用登录错误或允许的精确 redirect URI 不算漏洞。停止：要求外部受害者授权、未持有测试 client、需要 token 外带或跨 scope IdP。

## 5. 证据与分流

保存脱敏 authorization timeline、注册配置的许可证明、每个参数单变量差分与服务器拒绝/接受证据。SAML SSO 转 `hunt-saml`，会话失效转 `hunt-session`，open redirect 仅在链路前置条件满足时转 `hunt-open-redirect`。
