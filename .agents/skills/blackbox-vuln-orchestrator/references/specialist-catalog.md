# 黑盒专项 Skill 目录与维护规则

主入口始终是 `blackbox-vuln-orchestrator`。它只根据 case state 的原始信号选择最多三条路线；专项 Skill 不替代范围确认、baseline 或证据保存。

## 0. 全局流程

```text
授权 / scope
  → baseline（含软 404、WAF、认证态）
  → 资产与归属测绘
  → 浏览器 + Burp + JS/API surface
  → 技术栈 / CVE 适用性
  → 信号路由到专项验证
  → baseline → 单变量 probe → post-baseline → oracle
  → evidence → chain review / WAIT / EXHAUSTED
```

每轮使用 `scripts/next_action.py <case-state.json>`；如果前置条件缺失，先补条件或停止，不以扫描量代替证据。

## 1. 测绘与面建模

| Skill | 触发信号 | 产出 | 后续 |
|---|---|---|---|
| `web2-recon` | 新目标、攻击面未知 | 有归属/时间/scope 的资产图 | SPA/API、技术栈、CVE |
| `hunt-spa-api` | JS bundle、XHR/fetch、SPA | API host/route/method/schema/auth 图 | shadow API、IDOR、API misconfig |
| `hunt-shadow-api` | v1/v2、OpenAPI、旧移动端流量 | 版本/规范/行为差分 | IDOR、auth、input validation |
| `hunt-source-leak` | source map、公开 API 文档 | 可验证的源码/规范线索 | JS/API/CVE |
| `hunt-graphql` / `hunt-websocket` / `hunt-grpc` | 对应协议 | schema/method/message 授权图 | IDOR、auth、业务逻辑 |

## 2. 客户端、认证与身份

| Skill | 主要门槛 | 最小 Oracle |
|---|---|---|
| `hunt-dom` | browser session + DOM/message trace | source-to-sink 或敏感消息边界异常 |
| `hunt-xss` | 浏览器上下文 | 可执行上下文而非文本反射 |
| `hunt-session` | 两个自有 profile | 应失效旧会话仍受保护访问 |
| `hunt-oauth` | 自有 client + callback 域 | state/PKCE/callback/account binding 错误 |
| `hunt-saml` | 隔离 SAML tenant | 测试 SP 接受应拒绝自有断言 |
| `hunt-jwt-crypto` / `hunt-auth-bypass` / `hunt-csrf` | 已观察认证/流程 | 自有身份边界被可重复跨越 |

## 3. 输入、文件、协议与缓存

| Skill | 主要门槛 | 最小 Oracle |
|---|---|---|
| `hunt-sqli` / `hunt-nosqli` | server-side query input + baseline | 查询语义差分 |
| `hunt-ssrf` | controlled OAST | 服务端 fetch 证据 |
| `hunt-ssti` / `hunt-deserialization` | 明确模板/对象处理 | 安全 parser/处理边界异常；不直接执行 |
| `hunt-file-upload` | 自有文件 fixture + 存储/权限 baseline | 类型、存储、访问或转换边界违反；不代表执行 |
| `hunt-path-traversal` | `allowed/` / `outside-controlled/` marker 树 + rollback | 服务端可重复访问根外的**自有** marker |
| `hunt-lfi` | 自有 template/include fixture | 服务端 include/template loader 解析根外自有 marker |
| `hunt-upload-execution` | 隔离执行窗口 + server audit + 预置 no-op marker | audit 确认 marker 进入指定 handler/worker；仍不等于 RCE |
| `hunt-host-header` | 自有 reset/callback 账户 | 非 allowlisted URL 进入敏感自有流程 |
| `hunt-http-smuggling` | 明确窗口 + 隔离路径 | 可隔离的多跳解析分歧 |
| `hunt-cache-poison` | 缓存隔离窗口 + 双 profile | 未入 key marker 被缓存复用 |
| `hunt-race-condition` | 可回滚状态 + 权威状态读回 | 服务端不变量连续两轮被打破 |

## 4. 框架/CVE 分流

| Skill | 不可省略的 CVE 条件 | 不做什么 |
|---|---|---|
| `hunt-nextjs` | framework/version + exposed route + safe oracle | 不猜 action ID，不跨用户缓存 |
| `hunt-nodejs` | runtime/parser/route evidence | 不执行命令或读取环境 |
| `hunt-springboot` | version/module/exposure + vendor advisory | 不拉 heapdump/env，不碰 shutdown/JMX |
| `hunt-laravel` | version/component/config + vendor advisory | 不读 .env/log，不走历史 RCE 链 |
| `bb-methodology` + `cve-triage` | 厂商受影响范围与目标独立证据 | 不将 banner/扫描命中升级成漏洞 |

## 5. 链路与报告

确认 primitive 后先读 `triage-validation` 和主 Skill 的 `references/chain-review.md`。RCE 只能在每一跳（控制点、前置条件、最小测试、oracle、scope）都有证据时研究；SSRF、上传、读取、管理 API 或版本命中本身都不等于 RCE。

### 文件处理的分流边界

- 普通文件上传、扩展名/MIME、对象存储 ACL、预览/转换 → `hunt-file-upload`；上传成功或公开 URL 不是执行证据。
- 下载、预览、静态代理、归档解压的路径语义/符号链接 → `hunt-path-traversal`；只准读取 `outside-controlled/` 的自有 marker。
- 服务器端 `include`、`template`、语言包或 loader → `hunt-lfi`；它与客户端文件下载不同。
- 上传对象可能到解释器、模板或 worker → `hunt-upload-execution`；必须有隔离窗口、预置 no-op marker 和 server audit。它只证明 handler 边界，不能替代 `hunt-rce` 的链路复核。


## 6. 维护 SOP

1. 新增/改造前：记录来源、许可证、固定 revision、适用边界；高 Star 不是可信或可直接导入的理由。
2. 每个 Skill 必须有：触发信号、前置条件、工具顺序、最小验证、Oracle、FP/停止条件、证据契约、链路/分流。
3. 把长 payload、易变 CVE 细节放到项目 KB/厂商公告引用，不塞入主 Skill；不得导入社工、规避、持久化、数据外带或未审核脚本。
4. 同步添加主路由规则和脱敏 fixture，并运行结构/路由回归。
5. 公共提交前移除真实目标、账号、cookie、token、请求响应、样本和绝对用户路径，运行 release check（若该仓库提供脚本）。

## 6. 第二轮独立专题（输入、流程、前端策略、云与 AI）

这些专项只在主路由的信号与 capability 同时满足时才进入；都要求 `baseline → 单变量 probe → post-baseline → oracle → evidence`，不因“最终目标是 RCE”跳过中间证据。

| Skill | 触发信号 | 关键前置条件 | 最小 Oracle | 后续分流 |
|---|---|---|---|---|
| `hunt-command-injection` | task/diagnostic/converter 输入 | 自有任务与无害执行 marker | 任务/审计显示额外解析 | `hunt-rce` + `chain-review`，但不执行命令 |
| `hunt-prototype-pollution` | deep merge、query parser、Node JSON | 自有对象与干净 session | 新自有对象继承无害 marker | `hunt-nodejs` / API misconfig |
| `hunt-ldap-injection` | directory search/login/group filter | 隔离目录 tenant、测试账号 | filter 改变自有对象匹配/授权语义 | auth / chain review |
| `hunt-crlf-injection` | header、redirect、download name | 隔离路径与原始 header baseline | 可重复 response-header 分裂/误解析 | cache / redirect review |
| `hunt-http-parameter-pollution` | 重复/数组参数、proxy-backend 差异 | 自有对象、可回滚状态 | 服务端安全语义与单参数不同 | IDOR / auth / business logic |
| `hunt-cache-deception` | 认证动态页 + CDN/路径后缀 | 缓存隔离窗口、两个自有身份 | B 收到 A 的动态 canary | `chain-review` |
| `hunt-password-recovery` | reset/recovery/email-change | 两个自有账户/邮箱 | token/绑定/失效跨账户错误 | session / auth |
| `hunt-mfa-flow` | MFA、OTP、pre-MFA session | 两个自有账户与测试因子 | 未完成 MFA 访问 step-up 资源 | session / auth |
| `hunt-rate-limit` | 429、attempt、captcha、敏感入口 | 低频批准窗口、自有账户 | 缺服务端节流/锁定/风险控制 | auth / recovery（不暴力） |
| `hunt-clickjacking` | 可 frame 页面、缺 frame policy | 可逆自有 UI 操作 | 外部自有 frame 完成实际可逆动作 | CSP / CSRF / business logic |
| `hunt-csp` | CSP、Trusted Types、nonce | 浏览器会话与 baseline | 浏览器实际执行边界偏离策略 | DOM / XSS / clickjacking |
| `hunt-aspnet` | IIS/ASP.NET/ViewState/aspx | 框架服务端证据 | 独立版本/模块/路由适用性 | deserialization / upload / CVE |
| `hunt-cloud-misconfig` | bucket/serverless/presigned URL | 资源归属与 cloud canary | 非应有角色访问范围内 canary | SSRF / CORS / source leak |
| `hunt-cicd` | workflow/artifact/log/preview/webhook | 只读 CI scope 与归属 | 非授权身份读私有 artifact/config 或 webhook 拒绝失效 | source leak / cloud / chain review |
| `hunt-llm-ai` | chat/agent/tool calling | 自有 LLM tenant / no-op tool | 实际未授权工具调用或跨 tenant canary | IDOR / XSS / RAG |
| `hunt-rag-vector` | knowledge-base/vector/retrieval | 两个 tenant、可删除 canary collection | 跨 tenant retrieval 或 ACL 删除残留 | LLM / IDOR |

## 7. 新 Skill 维护 SOP

1. 先以现有 KB 和公开厂商/OWASP 原始资料定义一个可观察信号；不要把博客 payload 直接当工作流。
2. 写明必须 capability、最小安全 probe、可重复 Oracle、误报条件、停止条件、证据字段和允许的链路出口。
3. 在 `routing-rules.json` 增加规则；高风险路线必须缺 capability 时返回 `WAIT_FOR_PREREQUISITES`。
4. 添加脱敏 fixture，更新 `scripts/test_routing.py`；运行 `quick_validate.py`、JSON 解析和路由回归。
5. 更新 `tool-routing.md`、`coverage-matrix.md` 和上游审计记录；不得将真实目标、账号、cookie、token、请求响应、样本和绝对用户路径提交到公共仓库。


## 8. 第三轮路由补全

| 主题 | 专项 | 只在满足条件时可得出的最小结论 |
|---|---|---|
| redirect/CORS/CSRF | `hunt-open-redirect`、`hunt-cors`、`hunt-csrf` | 自有 callback 或双 profile 下的真实浏览器控制/状态 oracle |
| token/serialization/template/XML/NoSQL | `hunt-jwt-crypto`、`hunt-deserialization`、`hunt-ssti`、`hunt-xxe`、`hunt-nosqli` | server-side 解析、拒绝或授权边界，而非回显或 error |
| artifact/DNS/API/socket | `hunt-source-leak`、`hunt-subdomain`、`hunt-api-misconfig`、`hunt-websocket` | 当前 scope、可复现、由权威读回/审计支持的最小事实 |
| mail/webhook/payment/mobile | `hunt-email-dns`、`hunt-webhook-signature`、`hunt-payment-workflow`、`hunt-mobile-bridge` | 自有域、sender/receiver、支付沙箱或测试 APK 下的 no-op 流程差异 |
| performance/Kubernetes/RCE | `hunt-redos`、`hunt-kubernetes-exposure`、`hunt-rce` | 隔离窗口的监控/audit 证据；不能替代 exploit 或后渗透 |

## 9. 第四轮独立专题：客户端、供应链、云/API、数据与可用性

这些路线都由机读 `routing-rules.json` 注册，并通过合成 fixture 证明「条件不足时等待」。详细的 KB 分类→路由对应关系以 `kb-coverage.json` 为准；逐篇材料→route/状态以 `technique-coverage.json` 为准。

| Skill | 触发信号 | 必需 capability | 最小 Oracle | 明确停止 |
|---|---|---|---|---|
| `hunt-web-crypto` | Web Crypto、客户端签名/加密、key storage | 自有身份 + browser session | 服务端错误接受自有 crypto/signature canary | key 提取、token 伪造 |
| `hunt-xs-leaks` | cross-origin frame、状态/时间差异 | 双自有身份 + controlled callback | 攻击 origin 稳定区分两种自有受保护状态 | 真实用户画像、第三方站点 |
| `hunt-dependency-confusion` | manifest、内部包名、registry/CI 配置 | 已归属 namespace + readonly CI | 本地解析模型与自有构建配置显示错误 registry 选择 | 发布/抢注包、触发构建 |
| `hunt-iac-secret-exposure` | Terraform state、IaC/deploy manifest | asset ownership + readonly artifact | 当前公开 artifact 被 owner 确认为不应公开 | 使用 secret、云 API |
| `hunt-serverless-exposure` | API Gateway/function route | 自有身份 + cloud canary | 低权身份读取不应暴露的 function canary | IAM/env、函数更新 |
| `hunt-api-abuse` | batch/export/expensive action | 批准隔离性能窗口 + monitoring | 低成本边界请求被错误接受 | DoS、并发耗尽 |
| `hunt-paywall-entitlement` | paywall/entitlement/subscription | 自有免费/付费 sandbox + content canary | 免费身份读取仅付费 canary 且 ledger 未授权 | 真正付费内容、支付绕过 |
| `hunt-database-exposure` | backup/log/config/dump URL | asset ownership + readonly artifact | 公开当前资源暴露不应公开 DB metadata/config | DB 连接、凭据使用 |
| `hunt-http2-limits` | HTTP/2 SETTINGS/continuation/stream hint | 批准隔离性能窗口 + boundary window | 监控/日志证明限制失效或公告前置满足 | stream flood、连接耗尽 |
| `hunt-api-key-exposure` | public config/client key/key scope hint | cloud canary + test identity | sandbox audit 证明 key 越过设计边界 | 生产/第三方 key、猜测/爆破 |
| `hunt-mass-assignment` | writable sensitive field/model binding/nested JSON | 两自有身份 + 测试对象 + 权威读回 | 低权限身份持久写入本应由 allowlist 拒绝的无害 canary | 角色/owner/tenant/资金字段、批量修改 |
| `hunt-request-signature` | HMAC/canonical request/signed query/timestamp/nonce | 自有 client + 可审计服务端 + 无害请求 | 服务端接受本应被签名覆盖/时效校验拒绝的自有单变量请求 | 提取/猜测 key、批量重放、真实写入 |

