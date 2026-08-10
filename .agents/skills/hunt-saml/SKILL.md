---
name: hunt-saml
description: SAML SSO 专项：在已授权 IdP/SP 测试租户中建模 metadata、签名覆盖范围、Audience/Recipient/时间窗口与账户映射。用于 SAMLResponse、ACS、metadata、企业 SSO 信号；不生成攻击性签名绕过样本，不触碰生产 IdP 或真实用户断言。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-saml

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`saml_flow`、`saml_response`、`acs_endpoint`、`idp_metadata`、`sp_metadata`、`enterprise_sso`、`xml_signature`。

## 2. 建模与前置条件

必须有自有 IdP/SP 测试 tenant、可回滚账户和已捕获的自有成功断言。记录 EntityID、ACS、binding、签名对象、证书、Audience、Recipient、InResponseTo、NotBefore/NotOnOrAfter 与 NameID/role 映射。

## 3. 安全验证边界

优先做配置/解析一致性审计：SP 是否要求响应/断言签名、是否严格验证 issuer/audience/recipient/时钟与请求关联、metadata/证书轮换是否受控。若需测试 parser 差异或 XML 签名覆盖，先创建本地镜像/测试 SP，并由专门、已审计的测试方案在本地完成；生产只验证预期拒绝路径。

## 4. Oracle 与停止

有效：自有测试 SP 接受一个按规范应拒绝的、可重复且未被正确绑定的自有断言。XML 格式错误、测试 IdP 配置错、证书过期均不是漏洞。停止：没有隔离 tenant；需要伪造第三方 IdP/管理员；会改变真实 SSO 配置。

## 5. 证据

保存 metadata hash、断言字段摘要（去除 PII/签名）、验证日志、预期与实际拒绝差异。账号映射/会话后果与 `hunt-auth-bypass`、`hunt-session` 交叉复核。
