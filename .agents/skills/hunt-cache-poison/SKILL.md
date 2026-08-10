---
name: hunt-cache-poison
description: Web 缓存键与响应变异专项：验证 CDN/反代/应用缓存是否把受控、无害响应变体错误地复用给同一自有用户。用于 Cache-Control、Age、X-Cache、Vary、URL 重写、Host/forwarded/查询参数信号；不污染共享缓存或投递跨用户内容。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-cache-poison

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`cacheable_response`、`x_cache_header`、`age_header`、`vary_header`、`cdn`、`url_rewrite`、`absolute_url_generation`、`unkeyed_input`。

## 2. Preconditions

需要书面允许的 cache 测试窗口、可区分的自有测试路径/tenant、短 TTL 或可清理机制、两个自有浏览器 profile。没有隔离条件时仅记录缓存配置风险，不做主动 poison 测试。

## 3. Minimal Safe Validation

先做 `MISS → HIT` baseline，确认 key 与正常变体。然后对一个可能未入 key 的输入加入**无害、仅对自有路径可识别**的 marker，立即用干净请求与第二自有 profile 比较。每次只变一个候选维度，并等待/清除 TTL 后复测。

## 4. Oracle / Stop

有效：干净请求在独立自有 profile 中稳定获得由未入 key 输入引入的受控 marker，且 cache headers/时间线证明是缓存复用。简单反射、同一连接记忆、浏览器缓存、服务端个性化或单次 HIT 不成立。停止：共享首页/公共对象、marker 可能影响他人、TTL 不可控、发现异常立即 purge/等待并停止。

## 5. Evidence

保存 cache key 假设、请求序列、各次 Age/X-Cache/Vary、profile 标识、TTL/清理记录。若可影响 reset/OAuth 等敏感链接，还须加载 `hunt-host-header` / `hunt-oauth` 并分别证明链路。
