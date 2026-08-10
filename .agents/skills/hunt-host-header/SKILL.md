---
name: hunt-host-header
description: Host、X-Forwarded-* 与绝对 URL 生成边界专项：验证反向代理/应用对主机名、scheme、端口和可信代理链的解析一致性。用于 password-reset 链接、绝对重定向、多租户 Host、反代信号；不向第三方 Host 投递邮件/请求或污染共享缓存。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-host-header

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`host_header_used`、`absolute_url_generation`、`password_reset_flow`、`proxy_headers`、`multi_tenant_host`、`redirect_location`、`cache_key`。

## 2. 建模

捕获自有正常请求，记录入口 CDN/反代、`Host`、`:authority`、`X-Forwarded-Host`、`X-Forwarded-Proto`、`Forwarded` 与生成的 Location/link。首先确认应用是否会信任这些值、哪些 proxy header 被边缘层剥离、哪些 host 是 scope 内的已注册 host。

## 3. Minimal Safe Validation

在自有测试环境或自有回调 host 上每次只变更一个 header，优先 `HEAD`、非发送动作或自有邮箱的 reset preview。验证生成链接是否被 allowlist 固定，是否保留原始可信 host。不要引发真实邮件、重置或跨租户跳转。

## 4. Oracle / Stop

有效：服务器产生可控、非 allowlisted 的绝对 URL，且该 URL 进入敏感流程的证据在自有账户中可重现。纯 HTTP Host 反射、被 CDN 拒绝、Location 不可控或不在敏感路径都不是漏洞。停止：需要第三方收件人、共享缓存写入或影响真实租户。

## 5. Evidence

记录代理链、请求头差分、生成 URL、allowlist 配置证据和自有账户事件时间线。链到 reset/OAuth 前先分别满足 `hunt-session` / `hunt-oauth` 的前置条件。
