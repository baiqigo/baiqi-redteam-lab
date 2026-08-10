---
name: hunt-sqli
description: SQL 注入专项：验证范围内参数、ORM/查询构造与数据库错误/布尔/时间语义是否在低频自有输入下出现可重复的服务端差异；不导出数据或写库。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-sqli

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`sql_error`、`query_parameter`、`filter_parameter`、`sort_parameter`、`database_marker`、`boolean_oracle_hint`、`time_oracle_hint`。

## 2. Preconditions / Discovery

先锁定单个参数、正常值、数据类型、响应 oracle、身份/对象所有权、速率和数据库/ORM 线索。只因参数名或 500 不得假设 SQLi。

## 3. Minimal Safe Validation

使用最小的、无害的语法/类型/逻辑边界对照，一次只改变一个变量；若无稳定服务器端 oracle，记录假设并停止。禁止多语句、文件、延时耗尽、UNION 数据提取或 sqlmap 自动写入。

## 4. Oracle / False Positives

有效：同一自有对象/过滤器在单变量输入下持续表现出数据库层特有、可重现的语义差异，并排除缓存、WAF和应用校验。错误文本、延迟抖动、HTTP 200 不成立。

## 5. Stop / Evidence / Routing

停止：数据枚举、凭据/flag 读取、写入、stacked query、DB 网络连接。保存 baseline/probe/post-baseline、参数类型、响应/日志 evidence；仅在授权的独立数据环境按 `chain-review` 评估影响。
