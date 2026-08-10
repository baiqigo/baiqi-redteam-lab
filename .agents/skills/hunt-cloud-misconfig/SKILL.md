---
name: hunt-cloud-misconfig
description: 云服务与对象存储配置专项：基于已确认、范围内的云域名、bucket、函数/API gateway、metadata 代理或 IAM 暴露，验证公开读取、CORS、权限边界与日志/密钥暴露。用于 S3/blob/GCS、serverless、cloudfront、metadata、IAM config 信号；不枚举账户、不修改 ACL/IAM、不访问非授权云资源。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-cloud-misconfig

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`cloud_storage_url`、`bucket_reference`、`serverless_endpoint`、`cloudfront_marker`、`metadata_proxy`、`iam_config_leak`、`cloud_console_link`。

## 2. Scope and Ownership

云 hostname、共享 CDN、第三方 SaaS 和公共 bucket 必须逐项确认 owner/scope；DNS 名称相似或 app JS 引用不是授权。优先用项目/组织提供的测试 bucket、只读 list policy 证据或自有 canary object。

## 3. Minimal Safe Validation

对自有 canary object 比较匿名/低权/授权读取、写入拒绝、CORS 和 presigned URL 绑定；对 metadata 仅在 `hunt-ssrf` 的 controlled OAST/明确授权条件下证明 fetch，不直接访问真实 metadata IP。对 serverless/API gateway 仅重放已观察的自有请求。

## 4. Oracle / False Positives

有效：不应拥有权限的自有身份读取/写入范围内 canary，或 serverless 配置造成可复现授权边界失效。公开静态内容、预期 public asset、403、过期签名 URL 不成立。

## 5. Stop / Evidence / Routing

停止：账户级枚举、IAM/ACL 修改、真实凭据、跨 tenant、metadata 凭据读取。保存资源归属、policy/响应类别、canary hash、身份态与时间。SSRF、CORS、source leak、CI/CD 各自交专项 Skill 与 `chain-review`。
