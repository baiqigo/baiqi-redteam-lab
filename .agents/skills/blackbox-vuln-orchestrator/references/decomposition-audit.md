# 专项拆分审计：独立漏洞类别与共享流程边界

> 审计目标：尽量使每个**可由黑盒信号触发、可低影响验证、可定义独立 Oracle** 的漏洞类别拥有独立专项 Skill；不把产品名、业务场景、攻击链末端或无法安全验证的动作机械拆成“子 Skill”。

## 审计结论（2026-08-08）

- 路由器有 **77** 条规则，指向 **76** 个不同的本地专项 Skill；所有 route 均通过“最小满足 → READY / 标为 `DISPROVEN` → suppressed”的离线契约测试。
- 已按独立 Oracle 拆开的代表性类别包括：SQLi / NoSQLi、IDOR、Mass Assignment、Request Signature、SSRF、SSTI、XXE、Command Injection、Prototype Pollution、LDAP/CRLF/HPP、Path Traversal、LFI include、文件上传与上传执行边界、XSS/DOM/XS-Leaks、OAuth/SAML/Session/MFA、GraphQL/gRPC/WebSocket、缓存、竞态、框架/CVE 适用性、云/API/AI 专题。
- 余下较宽的 Skill 均经过下列“是否值得拆分”判定；当前不再为了表面粒度新增没有独立低影响 Oracle 的路线。

## 判断标准

新增或继续拆分某个专题，必须同时满足：

1. 有明确的原始黑盒信号，而不是只因产品名、历史 CVE 或“最终想拿 RCE”触发；
2. 前置条件与能力与现有 Skill 有实质差异；
3. 能定义单变量、可回滚、不会读取真实数据/影响共享服务的最小验证；
4. 有不同于现有专项的权威 Oracle、误报模型和停止条件；
5. 能在 `routing-rules.json`、脱敏 fixture、离线回归和 Skill 结构审计中独立维护。

若只是同一状态机/同一权限模型下的业务对象名称变化、同一框架的 CVE 条目变化，或需要危险动作才能区分，则维持为现有专项的分流/KB 条目，不新增默认可执行 Skill。

## 已拆分并保留的边界

| 原先易混淆的面 | 当前独立路线 | 为什么必须独立 |
|---|---|---|
| SQL 查询与 JSON/文档查询 | `hunt-sqli` / `hunt-nosqli` | 触发输入、语义差分和误报模型不同。 |
| 通用 API schema 与自动绑定 | `hunt-api-misconfig` / `hunt-mass-assignment` | Mass Assignment 需要可回滚自有对象和权威读回，不能由普通 schema 错误代替。 |
| HMAC/签名覆盖与一般认证 | `hunt-request-signature` / `hunt-jwt-crypto` / `hunt-auth-bypass` | 签名覆盖、token 信任和流程绑定拥有不同的 server audit/双身份 Oracle。 |
| 上传、下载路径、服务器 include、执行 handler | `hunt-file-upload` / `hunt-path-traversal` / `hunt-lfi` / `hunt-upload-execution` | 存储边界、路径根、loader 解析和 handler/worker 进入是四种不同事实；都不自动升级为 RCE。 |
| SPA/API、遗留 API、协议面 | `hunt-spa-api` / `hunt-shadow-api` / `hunt-graphql` / `hunt-grpc` / `hunt-websocket` | 请求发现、版本差异和协议授权图不同。 |
| 客户端脚本、执行、跨源侧信道 | `hunt-dom` / `hunt-xss` / `hunt-web-crypto` / `hunt-xs-leaks` | source-to-sink、可执行上下文、加密数据流和浏览器状态 Oracle 不可互换。 |
| 订阅、支付、并发 | `hunt-paywall-entitlement` / `hunt-payment-workflow` / `hunt-race-condition` | entitlement、账务不变量和并发可重复性需要各自的 sandbox/ledger/rollback 证据。 |

## 保持共享而不机械拆分的专题

| 当前专项 | 结论 | 原因与分流原则 |
|---|---|---|
| `hunt-auth-bypass` | 保持共享 | 注册、邀请、角色切换、恢复流程都会落在“认证/授权状态机 + 两自有身份 + 权威受保护资源读回”的同一证据模型。密码恢复与 MFA 已有独立 Skill；发现 OAuth/SAML/JWT 信号则转对应专项。 |
| `hunt-business-logic` | 保持共享 | 优惠、审批、库存、邀约等对象名不同，但都必须建立业务状态机、不可变量和可回滚 ledger。支付已因独立资金/账务 Oracle 分出 `hunt-payment-workflow`。 |
| `hunt-api-abuse` | 保持共享 | batch/export/昂贵 API 的共同前置是批准性能窗口、隔离路径与监控；继续细分容易把高成本/DoS 行为常规化。 |
| `hunt-cloud-misconfig` / `hunt-kubernetes-exposure` | 保持条件性共享 | IAM、metadata、RBAC/exec 等差异化验证需要高风险或真实凭据，不能成为默认黑盒动作；只保留归属、公开性、低权 canary 或只读 audit 证据。 |
| `hunt-nextjs` / `hunt-nodejs` / `hunt-springboot` / `hunt-laravel` / `hunt-aspnet` | 按框架保持 | 这是“产品/组件确认 + 版本/暴露面 + 厂商公告适用性”的分流层，而不是把每个 CVE 变成一个常驻 exploit Skill。CVE 条目应在项目 KB/厂商公告中维护。 |
| `hunt-rce` | 保持链路复核入口 | RCE 是影响结论，不是默认漏洞类型。只有前一跳 primitive、隔离环境、预置 no-op marker、server audit 和书面批准都齐备时才进入；不产生任意命令、持久化或外带动作。 |

## 维护触发器

出现以下任一情况时，重开拆分审计：

- 新项目 KB 分类或技术文件出现，且其低影响验证不能合理落入现有 route；
- 现有 Skill 的信号、前置、Oracle 或 stop 条件出现互相矛盾；
- 某一条路线需要三次以上依赖“特例说明”才能区分不同漏洞事实；
- 厂商/协议变更产生可验证的新攻击面，但不应将临时 payload 或 CVE exploit 写进 Skill。

候选专项先按 `subskill-admission.md` 记录来源/许可证/修订与风险，再独立重写、添加 route 与 fixture，最后运行 `test_routing.py`、`audit_skill_suite.py` 和全量 `quick_validate.py`。
