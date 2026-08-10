---
name: hunt-laravel
description: Laravel/PHP 框架专项：在确认路由、版本和公开模块后检查 debug、配置、队列、文件处理、session 与厂商公告适用性。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-laravel

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`laravel_marker`、`php_stack_trace`、`artisan_hint`、`laravel_cookie`、`debug_page`、`composer_metadata`。

## 2. Preconditions / Discovery

以响应、静态资源、错误页或部署元数据确认框架和版本；记录暴露路由、debug 状态、session/file/queue 功能。不要把 PHP 页面或 header 当作 Laravel 结论。

## 3. Minimal Safe Validation

优先使用厂商公告的无害版本/配置核对与自有 debug canary；对文件/模板/队列按专门 Skill 的低影响验证，不提交链式 exploit。

## 4. Oracle / False Positives

有效：独立证据确认受影响 Laravel 版本与暴露前置条件，或自有 canary 显示配置边界失效。stack trace、scanner finding、泛 PHP 错误不成立。

## 5. Stop / Evidence / Routing

停止：反序列化 gadget、secret/APP_KEY 使用、队列命令、真实 debug 数据。保存 version/route/config evidence；对应的 deserialization/upload/session 路径转专项，CVE 转 `bb-methodology`。
