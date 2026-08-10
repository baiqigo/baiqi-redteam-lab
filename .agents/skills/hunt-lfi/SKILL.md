---
name: hunt-lfi
description: 本地文件包含与服务端模板 loader 专项：验证范围内 template/include/language file 是否跨越受控 include root；仅使用自有 marker，不读取真实敏感文件、不探测系统凭据或跨越授权目录。
metadata:
  maintained_by: OpenTgtyLab
  design: evidence-gated-specialist-route
---

# hunt-lfi

## 0. Engagement Gate

- 仅在授权、scope 已锁定且本轮目标在 scope 内时执行；先读取 `blackbox-vuln-orchestrator` 的当前行动建议。
- 先建立 host / 身份态 / 路径的 baseline；验证码、WAF、限流、登录墙或第三方跳转均是 `INCONCLUSIVE`，不是漏洞。
- 只使用自有测试账户、对象、回调域和可回滚数据。不得凭撞库、批量枚举第三方对象、社工或破坏性负载获得“证据”。

## 1. Trigger Signals

`template_name`、`language_file`、`file_include`、`server_side_include`、`template_loader_hint`。

## 2. Preconditions

创建服务端 include root 下的自有模板/marker 与 root 外的对照 marker；必须明确 include/template loader 的预期 allowlist、缓存与重新加载策略。

## 3. Minimal Safe Validation

一次只改变一个 include 语义：允许模板名、相对引用、模板 alias、loader prefix 或受控 root 外 marker。观察服务端是否在 include/render 阶段严格拒绝越界，而不是用系统文件内容作为 oracle。

## 4. Oracle / FP Gate

有效：应用返回、包含、覆盖或可访问测试根目录外的**自有 marker**，并可复现且排除 CDN/缓存映射。错误页、文件不存在、路径字符串回显和静态 Web 服务器默认 404 不是证明。

## 5. Stop / Evidence / Routing

停止：只能读取真实系统/用户文件；模板变更会影响共享内容；无隔离 marker。保存 template root、测试 marker hash、单变量请求、响应位置与审计记录。纯路径下载/预览转 `hunt-path-traversal`；若形成受控执行 primitive，只在 `chain-review` 证明每一步前置条件后才考虑 `hunt-rce`。
