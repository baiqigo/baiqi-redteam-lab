---
name: hunt-nodejs
description: Node.js/Express/Fastify/NestJS 专项：确认服务端运行时、路由、parser、静态文件、任务和依赖版本后进行边界验证。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-nodejs

## 0. Engagement Gate

- 仅在授权已声明、scope 已锁定并建立了 host / 身份 / 路径 baseline 后进入；主编排器只把本 Skill 作为候选流程，不构成对目标执行动作的授权。
- 只使用自有账户、对象、域名、测试数据和批准速率。WAF、验证码、超时、单次错误、扫描器命中均为 `INCONCLUSIVE`。
- 每一步保持 `baseline → 单变量 probe → post-baseline → server/browser oracle → evidence`；越界、第三方数据、共享用户或不可回滚副作用立即停止。

## 1. Trigger Signals

`nodejs_marker`、`express_header`、`fastify_marker`、`nest_marker`、`package_metadata`、`node_stack_trace`。

## 2. Preconditions / Discovery

通过服务器响应、公开构建 artifact、错误栈或官方部署元数据确认框架/version；建立 JSON/query/body parser、静态路径、模板、child-process 类功能图。

## 3. Minimal Safe Validation

只做版本/配置适用性和自有对象的 parser/path/authorization 差分；把 prototype、command、SSTI、上传和依赖问题交给专门 Skill。

## 4. Oracle / False Positives

有效：确认的 Node stack 与特定公开接口共同满足已记录的配置/版本前置，或无害 server-side oracle 显示边界失效。npm 包名猜测、前端 JS、scan hit 不成立。

## 5. Stop / Evidence / Routing

停止：安装依赖、命令执行、污染全局共享对象、读取环境变量。保存 stack/version/route evidence；相关 primitive 转对应专项，CVE 转 `bb-methodology`。
