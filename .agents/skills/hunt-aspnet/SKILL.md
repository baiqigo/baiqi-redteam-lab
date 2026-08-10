---
name: hunt-aspnet
description: ASP.NET/IIS 专项：在确认 ASP.NET、IIS、.NET 版本与公开模块后审计错误页、调试配置、路由、反序列化/文件上传/认证与历史 CVE 适用性。用于 ASP.NET headers、ViewState、IIS error、.aspx/.ashx、Blazor 或 .NET stack trace；不生成 gadget、webshell 或执行性 ViewState payload。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-aspnet

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`aspnet_marker`、`iis_marker`、`dotnet_stacktrace`、`viewstate`、`aspx_endpoint`、`blazor_marker`、`dotnet_version_confirmed`。

## 2. Safe Triage

建立 server/framework/module/version 证据、customErrors/debug、认证模式、路由/handler、文件处理和公开文档。对 ViewState 仅审计 MAC/encryption/用户绑定配置证据与错误处理，不构造可执行对象。对历史 CVE 逐项要求准确版本、模块、暴露 endpoint、厂商公告和非破坏性 Oracle。

## 3. Minimal Validation

通过自有低权限账号验证错误页/管理面授权差异、上传/下载自有文件的路径/类型边界、认证态与 antiforgery 拒绝行为。所有反序列化/远程执行可能性先用测试环境配置审计而不是 gadget 触发。

## 4. Oracle / Stop

有效：敏感调试/管理信息被不应拥有的自有身份访问，或确认版本和暴露面满足安全检测条件。异常堆栈、`__VIEWSTATE` 存在、IIS banner 不等于漏洞。停止：写文件、执行 payload、读取配置密钥、非测试 ViewState。

## 5. Evidence / Routing

保存 framework/version/module/route 证据、身份差分和安全拒绝/接受。反序列化转 `hunt-deserialization`，文件转 `hunt-file-upload`/`hunt-lfi`，CVE 转主路由。
