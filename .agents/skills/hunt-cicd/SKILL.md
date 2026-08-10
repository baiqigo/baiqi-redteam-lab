---
name: hunt-cicd
description: CI/CD 与部署面专项：验证范围内公开仓库、构建日志、artifact、workflow、preview 部署和 webhook 是否泄露凭据、错误授权或把不可信输入带入受控构建。用于 GitHub/GitLab/Actions/Jenkins/Argo/preview/webhook 信号；不提交代码、不触发流水线、不投递恶意依赖。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-cicd

## 0. Engagement Gate

- 仅在用户授权、范围锁定、已建立 host/身份态 baseline 后开展；专项执行前先运行主编排器确认该路线在本轮 Top 3。
- 仅使用自有账户、测试对象、回调域、测试数据和已批准速率。WAF/验证码/超时/单次异常均为 `INCONCLUSIVE`。
- 每个实验遵循 `baseline → 单变量 probe → post-baseline → oracle → evidence`；超出 scope、触及第三方、共享用户或产生不可回滚副作用立即停止。

## 1. Trigger Signals

`cicd_marker`、`build_log`、`artifact_url`、`workflow_file`、`jenkins_endpoint`、`deploy_preview`、`webhook_config`、`repository_exposure`。

## 2. Scope / Model

确认仓库、CI 组织、preview host 和 artifact 是否在明确范围内。建立源码→workflow→artifact→deployment 的只读图，记录公开/私有访问、token masking、fork/PR policy、webhook signature 和 deploy approval。

## 3. Minimal Safe Validation

只检查公开可访问的日志/artifact 是否含自有 canary 或明显已失效测试变量；对 webhook 仅验证签名/鉴权拒绝路径，不投递执行构建的 event。对 preview 以 `web2-recon` + 归属验证独立建 baseline。

## 4. Oracle / Stop

有效：未授权身份获得范围内本应私有的 artifact/config，或自有测试 webhook/preview 明确绕过授权而不触发构建。工作流文件可见、公开开源项目、普通 build metadata 不成立。停止：提交/合并、触发部署、安装依赖、读取 secrets、接触第三方 runner。

## 5. Evidence / Routing

保存资源归属、只读 URL、访问角色、artifact hash/脱敏片段、workflow 安全控制和拒绝结果。凭据/供应链链路必须经 `hunt-source-leak`、`hunt-cloud-misconfig`、`chain-review` 再推进。
