---
name: hunt-email-dns
description: 邮件与 DNS 信任边界专项：验证自有域的 DNS、邮件认证、reset/callback 绑定及接收策略；不向真实收件人投递或伪造邮件。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-email-dns

## 0. Engagement Gate

- 只在记录了授权、锁定 scope、host/身份态 baseline 后执行；先用主入口确认此路线进入本轮候选。
- 只使用自有账户、对象、域名、回调和可回滚测试数据；WAF、验证码、超时和单次异常均为 `INCONCLUSIVE`。
- 固定节奏为 `baseline → 单变量 probe → post-baseline → oracle → evidence`。第三方资产、共享用户、生产副作用或超出书面窗口时立即停止。

## 1. Trigger Signals

`mail_domain`、`mx_record`、`spf_record`、`dkim_record`、`dmarc_record`、`reset_email_flow`、`email_callback`。

## 2. Preconditions / Discovery

确认域名组织归属、DNS 记录时间线、自有测试 mailbox、邮件/回调服务与 password-reset 绑定关系。DNS 缺记录不自动等于可利用。

## 3. Minimal Safe Validation

在自有测试域、mailbox 与 no-op reset flow 中检查 sender/recipient/return-path 对齐、token 绑定和 expiration；DNS 只读查询与应用日志交叉验证。

## 4. Oracle / False Positives

有效：可重复地证明自有测试账户的 reset/callback 被错误绑定到另一自有身份或自有域 policy 与实际接收处理不一致。单个 DNS lint、未投递消息、外部域名均不成立。

## 5. Stop / Evidence / Routing

停止：真实投递、spoof、第三方邮箱、密码重置实际接管。保存 DNS 答案、邮件/应用审计、测试身份、时间线。子域挂接转 `hunt-subdomain`，token flow 转 `hunt-password-recovery`。
