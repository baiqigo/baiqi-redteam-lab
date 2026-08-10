# 黑盒 Web/API Skill 覆盖矩阵

> 目的：说明主编排器当前能根据哪些范围内、可观察的信号选择专项验证路线；不是“所有漏洞/CVE 都已自动覆盖”的声明。任何规则都先受授权、scope、baseline、专项 capability、最小验证与证据 gate 约束。

## 覆盖状态

| 项目 KB 分类 | 主入口/专项 Skill | 主要触发信号 | 路由状态 | 边界 / 未自动化部分 |
|---|---|---|---|---|
| `00-workflow` | `blackbox-vuln-orchestrator`, `bb-methodology`, `triage-validation` | case、scope、baseline、evidence | 已覆盖 | 仅输出候选行动；不替代人工授权 |
| `01-recon` | `web2-recon`, `asset-intel-decision`, `recon-scope-triage` | live host、asset source、soft-404 | 已覆盖 | FOFA/ARL/Kali 依赖运行时预检与范围标签 |
| `02-auth` | `hunt-auth-bypass`, `hunt-session`, `hunt-password-recovery`, `hunt-mfa-flow`, `hunt-jwt-crypto`, `hunt-csrf` | login/session/reset/MFA/JWT | 已覆盖 | 不做撞库、OTP 猜测或真实账户操作 |
| `03-injection` | `hunt-sqli`, `hunt-nosqli`, `hunt-ssti`, `hunt-xxe`, `hunt-command-injection`, `hunt-prototype-pollution`, `hunt-ldap-injection`, `hunt-crlf-injection` | query/template/XML/task/merge/filter/header | 已覆盖主要入口 | 需要服务端 Oracle；不以错误/WAF 当证据 |
| `04-ssrf` | `hunt-ssrf`, `chain-review` | URL fetch/webhook/import | 已覆盖 | 必须 controlled OAST；不访问内网/metadata |
| `05-deserialization` | `hunt-deserialization` | object serialization/framework parser | 已覆盖 | 只做安全解析/适用性验证，不投递 gadget |
| `06-file-attacks` | `hunt-file-upload`, `hunt-upload-execution`, `hunt-path-traversal`, `hunt-lfi`, `hunt-source-leak` | upload/preview/conversion、execution handler、download/path/archive、server include/source map | 已覆盖 | 无 webshell、无真实文件读取、无 handler/服务器配置修改；四类 Oracle 不互相升级 |
| `07-client` | `hunt-spa-api`, `hunt-dom`, `hunt-xss`, `hunt-csp`, `hunt-clickjacking` | JS/XHR/DOM/CSP/frame | 已覆盖 | XSS/DOM 必须浏览器执行 oracle；不影响其他用户 |
| `08-infra` | `hunt-host-header`, `hunt-http-smuggling`, `hunt-cache-poison`, `hunt-cache-deception`, `hunt-http-parameter-pollution` | proxy/cache/host/duplicate parameter | 已覆盖主要入口 | 多跳/共享缓存只在隔离窗口，禁止默认扫描 |
| `09-cve` | `cve-triage`, `hunt-nextjs`, `hunt-nodejs`, `hunt-springboot`, `hunt-laravel`, `hunt-aspnet` | stack/version/route/advisory | 已覆盖适用性流程 | CVE 不是版本 banner；没有精确版本/前置条件不验证 exploit |
| `10-cloud` | `hunt-cloud-misconfig`, `hunt-cors`, `hunt-ssrf`, `hunt-source-leak` | bucket/serverless/presigned URL | 已覆盖主要入口 | 不读取 IAM/metadata/跨账户资源 |
| `11-dos`, `22-dos` | `hunt-redos` | regex/parser/performance signal | 条件覆盖 | 仅书面性能窗口、隔离路径和阈值监控；不做生产耗尽 |
| `11-supply-chain` | `hunt-cicd`, `hunt-source-leak`, `chain-review` | workflow/artifact/preview/webhook | 已覆盖只读入口 | 不触发构建、依赖投毒或部署 |
| `12-payment` | `hunt-payment-workflow`, `hunt-business-logic`, `hunt-race-condition` | checkout/coupon/ledger/state transition | 已覆盖 | 仅支付沙箱、可回滚自有订单和权威账务 oracle |
| `13-signature` | `hunt-jwt-crypto`, `hunt-webhook-signature`, `hunt-oauth`, `hunt-saml` | token/signature/callback/webhook | 已覆盖 | 专有签名仅以自有 sender/receiver/no-op event 验证 |
| `14-idor` | `hunt-idor` | object ID / tenant / ownership | 已覆盖 | 强制双自有身份和对象；不枚举第三方 |
| `15-mass-assignment` | `hunt-mass-assignment`, `hunt-api-misconfig`, `hunt-http-parameter-pollution`, `hunt-prototype-pollution` | writable fields/model binding/schema/duplicate keys | 已覆盖主要入口 | 仅无害 canary；权限变化必须在可回滚自有对象上验证 |
| `16-rate-limit` | `hunt-rate-limit` | 429/attempt/captcha/sensitive endpoint | 已覆盖 | 仅批准低频、自有输入集；不做喷洒 |
| `17-api-attacks` | `hunt-spa-api`, `hunt-shadow-api`, `hunt-graphql`, `hunt-grpc`, `hunt-websocket`, `hunt-api-misconfig`, `hunt-http-parameter-pollution`, `hunt-rag-vector` | OpenAPI/version/protocol/schema/API action | 已覆盖主要入口 | 新协议需先建请求/授权图 |
| `18-cors-csp-advanced` | `hunt-cors`, `hunt-csp`, `hunt-clickjacking`, `hunt-host-header` | Origin/CSP/frame/absolute URL | 已覆盖 | 跨源影响需双自有 profile/callback 证明 |
| `19-dns-email` | `hunt-email-dns`, `hunt-subdomain`, `hunt-password-recovery`, `hunt-host-header` | DNS/mail/reset/callback | 条件覆盖 | 仅自有测试域和 mailbox；不伪造或对外投递 |
| `20-oauth-deep` | `hunt-oauth`, `hunt-saml`, `hunt-session` | authorize/callback/PKCE/state/SSO | 已覆盖主要入口 | 限自有 client、callback、tenant |
| `21-mobile-bridge` | `hunt-mobile-bridge`, `hunt-spa-api`, `hunt-shadow-api`, `hunt-grpc`, `hunt-websocket` | mobile API/deep link/bridge | 条件覆盖 | WebView/bridge 由自有 APK/测试设备验证；原生细节转 APK board，不在 Web 默认流程 |
| `23-paywall-bypass` | `hunt-business-logic`, `hunt-session`, `hunt-idor` | entitlement/plan/checkout | 部分覆盖 | 必须自有订阅/测试租户、可回滚交易 |
| `24-database` | `hunt-sqli`, `hunt-nosqli`, `hunt-ldap-injection` | DB/directory query semantics | 已覆盖主要入口 | 数据导出/盲注提取不作为默认路线 |
| AI/Agent（跨分类） | `hunt-llm-ai`, `hunt-rag-vector` | chat/tool call/connector/vector retrieval | 已覆盖基础边界 | 不接触真实 connector、客户语料或不可逆 agent action |

## 扩展准入标准

只有同时满足以下条件，才新增独立专项：

1. 存在可观察的黑盒触发信号，不依赖猜测技术栈；
2. 能定义低影响、单变量、可回滚的最小验证与稳定 Oracle；
3. 可明确列出误报、停止条件、scope/身份/环境 capability；
4. 能通过脱敏 fixture 证明缺前置条件时路由器会等待，而不是生成攻击动作；
5. 不把 DoS、爆破、CAPTCHA 绕过、供应链投毒、持久化、真实 secrets 外带或跨目标攻击设为默认步骤。


## 第三轮独立专题（协议、供应链、支付、移动与条件性基础设施）

| Skill | 信号 | 必要 capability | 结论 Oracle | 明确禁止 |
|---|---|---|---|---|
| `hunt-open-redirect` | redirect/callback/Location | 自有 callback domain | 浏览器实际跳到自有非 allowlist origin | token capture/phishing |
| `hunt-cors` / `hunt-csrf` | CORS header / state mutation | 两自有身份、可回滚对象 | 浏览器读到 canary / 跨站动作被权威读回 | 第三方对象和敏感动作 |
| `hunt-jwt-crypto` / `hunt-deserialization` | JWT / serialized object | test IdP 或隔离 parser | 服务端错误接受边界测试对象 | 伪造身份、gadget、密钥读取 |
| `hunt-ssti` / `hunt-xxe` / `hunt-nosqli` | render/XML/JSON query | 受控 marker/OAST/自有对象 | 服务端解析或授权语义 oracle | 文件、内网、命令、枚举 |
| `hunt-source-leak` / `hunt-subdomain` | build artifact/DNS binding | 当前 scope/ownership | 公开资源或未绑定状态被独立证据确认 | 凭据使用、资源认领、DNS 改动 |
| `hunt-mass-assignment` / `hunt-api-misconfig` / `hunt-websocket` | model binding/field allowlist/schema/socket | 双身份、自有对象与权威读回 | 无害 canary 被服务端错误持久化或 audit 确认 | 提权、广播、洪泛 |
| `hunt-webhook-signature` / `hunt-payment-workflow` | signed callback/ledger | 自有 sender/receiver、sandbox | audit/ledger 不变量失效 | 真正业务事件/款项 |
| `hunt-email-dns` / `hunt-mobile-bridge` | mail/DNS/WebView | 自有域/mailbox 或 APK/device | 应用审计/设备日志 | 对外投递、其他 app/真实设备数据 |
| `hunt-redos` / `hunt-kubernetes-exposure` | regex/parser/K8s | 性能窗口或只读 canary cluster | 监控或 audit/RBAC diff | 耗尽、secret/token、exec、RBAC 修改 |
| `hunt-rce` | confirmed primitive | 隔离窗口、no-op marker、证据 | 预置 marker 的 server audit | 任意命令、持久化、后渗透 |

## 6A. 文件攻击的 Oracle 不可互换

1. `hunt-file-upload` 证明类型、存储、访问或转换边界；它不证明路径越界、服务器包含或执行。
2. `hunt-path-traversal` 只用自有目录树验证路径/归档/符号链接的根目录边界；不得读取系统、配置或用户文件。
3. `hunt-lfi` 只验证服务器端 include/template loader 对自有 marker 的解析；不得将下载/预览误归为 LFI。
4. `hunt-upload-execution` 只在隔离实例中用平台预置 no-op marker 和 server audit 确认 handler/worker 边界；不上传 webshell、脚本、宏，不改 handler/.htaccess/服务器配置。
5. 上述任一事实如要进入受控执行研究，仍须经 `hunt-rce` 与 `chain-review` 对每一跳单独取证。

## 机读覆盖清单（当前维护基线）

`kb-coverage.json` 是本表的可验证来源：审计器会枚举 `kb/ctf-website/techniques/` 的全部顶层分类，要求每个分类声明 topic、状态和 route ID；任何失联的路由或新增未登记 KB 分类都会使离线审计失败。

`technique-coverage.json` 是文件级补充：它必须逐篇列出该目录下每个 Markdown 技术文件，并把它标为 `covered`、`conditional`、`reference-only` 或 `workflow`。`covered` / `conditional` 必须指向真实 route；后两类明确说明为何不能被默认攻击化。审计器对真实文件集合做严格比对，避免“分类已覆盖”掩盖单篇材料漏接入。

| 项目 KB 分类 | 新 route / 专项 | 判定方式 | 默认不做 |
|---|---|---|---|
| `07-client` | `web-crypto`、`xs-leaks` | 前端数据流 + 双自有 profile/browser Oracle | key 提取、真实用户跨站画像 |
| `10-cloud` | `iac-secret-exposure`、`serverless-exposure`、`api-key-exposure` | 当前公开自有 artifact/function/key scope 的只读 canary | 使用凭据、环境变量/IAM 修改 |
| `11-supply-chain` | `dependency-confusion` | 本地 resolver 模型 + readonly CI 配置 | 发布或认领 package |
| `17-api-attacks` / `22-dos` | `api-abuse`、`http2-limits` | 受控可用性窗口、低成本单变量与监控 Oracle | flood、并发耗尽 |
| `23-paywall-bypass` | `paywall-entitlement` | 免费/付费自有 sandbox 身份与 content canary | 读取真实付费内容、支付绕过 |
| `24-database` | `database-exposure` | 当前公开 backup/log/config 的归属与公开性确认 | DB 登录、导出、盲注提取 |
| `15-mass-assignment` / `13-signature` | `mass-assignment`、`request-signature` | 双自有身份/测试对象或自有 client 的单变量权威 state/audit 差分 | 角色/owner/tenant/资金字段、key 提取/猜测、批量重放 |

`09-cve`、可用性、支付、DNS/email、移动端、供应链与 `99-bingo-import` 保持条件性或 reference-only：它们需要专项 capability，或必须先通过正常证据路径复验，绝不会因目录/扫描器命中自动执行高影响操作。

