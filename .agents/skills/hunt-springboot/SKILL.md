---
name: hunt-springboot
description: Spring Boot/Spring 生态专项：确认应用、Actuator、错误页、配置、路由和版本后进行只读暴露与公告适用性验证。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-springboot

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`springboot_marker`、`actuator_endpoint`、`whitelabel_error`、`spring_stack_trace`、`management_port`、`spring_version_hint`。

## 2. Preconditions / Discovery

确认 server-side Spring 证据、management/base path、可访问模块、版本与身份保护。随机探测 Actuator 路径前必须有 scope/baseline，禁止把不同服务端口自动加入范围。

## 3. Minimal Safe Validation

优先读取已公开且允许的健康/版本元数据和自有 canary 路由，比较匿名/低权访问；CVE 仅确认版本、模块和暴露接口。

## 4. Oracle / False Positives

有效：范围内服务暴露本不应公开的自有配置/management 信息，或产品、版本、模块、接口满足公告条件。Whitelabel 字样、port scan、scanner hit 不成立。

## 5. Stop / Evidence / Routing

停止：env/heapdump/secret 读取、management 写操作、JNDI/反序列化链。保存 endpoint/auth/version evidence；具体输入/文件/SSRF 转专项，CVE 转 `bb-methodology`。
