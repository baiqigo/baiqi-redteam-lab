# 工具路由：预检、测绘、抓包、验证与证据

## 主入口的离线计划器

在执行任何目标工具前，先运行：

```powershell
python -B .agents/skills/blackbox-vuln-orchestrator/scripts/stage_workplan.py <case-state.json>
```

它把当前状态统一映射为 scope、baseline、资产、应用面建模、专项路由或证据收敛阶段；不会发请求或启动扫描。`next_action.py` 只在 surface 已建模后选择具体漏洞小 Skill。详细阶段契约见 `stage-workplan.md`。

## 0. 环境预检（每次运行）

1. 检查 Hunter workspace / case / scope 能力。
2. 检查 Chrome 与 Burp 是否可用；需要真实登录时先由操作者完成登录，再导出受控身份态。
3. 检查 Kali Docker 容器。若容器未运行、ARL 未安装或工具目录未登记，记录为环境 blocker；不得假定 ARL、FOFA、Nuclei、ffuf 或任何扫描器可用。
4. 检查速率、认证、OAST、二身份等专项前置条件。

## 1. 资产与技术测绘（已授权范围）

| 目的 | 首选工具 | 产物 / 判断 |
|---|---|---|
| Case 与 scope | Hunter `engagement_open` / `scope_set` / `scope_check` | 主机范围、case state |
| 低成本指纹 | Hunter `fast_recon` / `tech_detect` / `surface_discover` | host、服务、框架、WAF 信号 |
| 被动资产 / FOFA | 已配置且授权的资产平台或项目 KB 路线 | 来源、时间、范围标签；历史结果不是活体证据 |
| 子域/端口/目录 | Kali 受限工具目录或 Hunter 调用 | 必须限速、基线过滤、输出落盘 |
| ARL 灯塔 | 仅当 Kali 预检显示已安装、容器运行、范围已锁定 | 将 ARL 结果作为候选资产，逐条过范围与 baseline |
| JS/API | Chrome Network + `hunter_js_*` + 项目 KB | 请求图、API、source-map、回调与对象 ID |

## 2. 浏览器和 Burp 的固定顺序

1. **Chrome**：真实页面流程、DOM、console、Network、XHR/fetch、WebSocket、JS chunk、认证/权限分支。
2. **Burp**：保存原始 HTTP/2 请求、建立 Repeater baseline、比较身份/参数差异、记录 response oracle。
3. **Hunter experiment**：适合“baseline→probe→post-baseline”的受控差分；结果需回写证据。
4. **Kali**：只做已选择路线的批量辅助，禁止将原始扫描输出直接当 finding。

## 3. 专项验证工具选择

| 证据信号 | 首选专项 | 验证工具 |
|---|---|---|
| 对象 ID / tenant / resource | `hunt-idor` | Burp 双身份差分、Hunter IDOR 检测 |
| SPA bundle、XHR/fetch、dashboard | `hunt-spa-api` | Chrome Network → Burp → `hunter_js_*` → API inventory |
| API v1/v2/legacy、OpenAPI、旧移动调用 | `hunt-shadow-api` | 规范/行为差分；只比较自有请求 |
| 登录、JWT、OAuth、SAML、会话 | `hunt-session`、`hunt-oauth`、`hunt-saml`、`hunt-auth-bypass`、`hunt-jwt-crypto` | 双自有 profile/client/tenant + Burp 重放 |
| DOM sink、postMessage、Service Worker | `hunt-dom`、`hunt-xss` | DevTools source-to-sink/来源校验；隔离浏览器确认 |
| API schema、GraphQL、WebSocket、gRPC | `hunt-graphql`、`hunt-websocket`、`hunt-grpc` | schema/method/message/transport 权限对照 |
| URL fetch / webhook / import | `hunt-ssrf` | 受控 OAST 与最小请求实验 |
| XML / office / SVG | `hunt-xxe` | 格式语义与 OAST 证据 |
| DB 错误、布尔/时间语义差异 | `hunt-sqli`、`hunt-nosqli` | 单参数低频差分；扫描器仅辅助 |
| 上传 / 预览 / 文件转换 | `hunt-file-upload` | Chrome/Burp upload baseline → 无害文件 fixture → 存储/类型/ACL/转换 oracle → 删除记录 |
| 下载 / 预览路径 / 静态代理 / 归档 | `hunt-path-traversal` | 受控 `allowed/` 与 `outside-controlled/` marker hash → 单一路径语义差分 → 服务端下载/审计 oracle → cleanup |
| server include / template loader / language file | `hunt-lfi` | include baseline → 单一自有 template marker → 服务器解析/审计 oracle；不读取系统/配置文件 |
| 上传可能进入 handler / worker | `hunt-upload-execution` | upload baseline → 隔离执行窗口 + 预置 no-op marker + server audit → handler/worker oracle → 删除；不上传 webshell/脚本 |
| Host/Forwarded/绝对 URL | `hunt-host-header` | 自有 reset/callback + 单 header 差分 |
| HTTP 多跳、缓存 key、并发状态机 | `hunt-http-smuggling`、`hunt-cache-poison`、`hunt-race-condition` | 必须先有隔离窗口、双 profile/回滚和权威状态 oracle |
| 订单/优惠券/库存/审批 | `hunt-business-logic` | 状态机和账务不变量差分 |
| Next.js/Node/Spring/Laravel | 对应 `hunt-*` 框架 Skill | 指纹+版本+暴露面 → 厂商公告 → 非破坏性检测 |
| 确认 stack + version | CVE 路由 | 厂商公告/版本范围 → 非破坏性检测 → 专项流程 |

### 文件处理的固定证据顺序

1. 用 Chrome/Burp 录制正常上传、下载、预览或转换的原始 flow，并保存同身份、同路径深度的 baseline。
2. 根据接口语义只选择一个专项：类型/存储是 `hunt-file-upload`，路径/归档是 `hunt-path-traversal`，服务器 include 是 `hunt-lfi`，handler/worker 边界是 `hunt-upload-execution`。
3. 每轮只改变一个无害 fixture、路径语义或平台预置 marker；以 marker hash、服务端审计或权威下载/处理结果做 Oracle。
4. 任何公开 URL、2xx、扩展名、Content-Type、文件名回显、扫描器命中、错误栈或浏览器侧预览都不足以证明执行。
5. 需要上传脚本/webshell/宏、读取真实文件、修改 handler/服务器配置、影响共享 worker 时立即停止并记录为不可执行前置条件。

## 4. 不可接受的工具行为

- 在没有明确范围/基线时跑大范围端口、目录、模板或暴力扫描；
- 用历史 FOFA/搜索引擎结果直接判断当前漏洞；
- 用 WAF/验证码/超时作为漏洞证据；
- 未建立专项前置条件时，跳到 SSRF→RCE、上传→webshell、SQLi→RCE 等链路末端；
- 自动接触第三方、共享基础设施、部署拓扑中出现的其他主机。

## 3A. 第二轮信号 → 专项验证（均先过范围与 capability）

| 证据信号 | 首选专项 | 验证工具 / 固定顺序 |
|---|---|---|
| 诊断、转换、批处理、任务参数 | `hunt-command-injection` | Chrome/Burp baseline → 单变量无害 marker → 自有任务/日志 oracle；没有 marker 不试命令语法 |
| JSON deep merge、query parser、Node 对象 | `hunt-prototype-pollution` | Burp 单对象比较 → 干净 session 新对象 → 无害属性继承 Oracle |
| LDAP 搜索、登录、组查询 | `hunt-ldap-injection` | 两个自有目录对象 → Burp filter 转义差分 → 匹配/授权 oracle |
| redirect、header、下载文件名回显 | `hunt-crlf-injection` | Burp raw response header baseline → 隔离路径单变量 diff → post-baseline |
| 重复 query/body 参数、数组参数 | `hunt-http-parameter-pollution` | 单参数 vs 重复参数 → 权威对象状态读回；可回滚才执行 |
| 认证动态 URL、路径后缀、CDN | `hunt-cache-deception` | 双自有 Chrome profile → cache-header timeline → 有 purge/TTL 控制的隔离验证 |
| password reset、account recovery、email change | `hunt-password-recovery` | 双自有账户/邮箱 → Burp token/绑定/过期差分 → 登录与会话后置确认 |
| MFA、OTP、step-up、recovery code | `hunt-mfa-flow` | 双自有账户 + 测试因子 → pre/post MFA 权限对照；禁止猜码/爆破 |
| 429/retry-after/attempt counter/captcha | `hunt-rate-limit` | 已批准低频窗口 → 少量自有输入时间线 → 后续正确请求确认；禁止喷洒 |
| 可 frame 页、缺 X-Frame-Options/frame-ancestors | `hunt-clickjacking` | Chrome 自有 frame → 可逆自有 UI 操作 → header 与实际行为双证据 |
| CSP/Trusted Types/nonce/report-only | `hunt-csp` | DevTools policy + execution trace → 隔离 profile 验证；不对其他用户执行内容 |
| ASP.NET/IIS/ViewState/.aspx | `hunt-aspnet` | Burp/Chrome server-side fingerprint → 版本/模块证据 → 厂商公告适用性；不提交危险 ViewState |
| bucket、serverless、presigned URL、cloud hostname | `hunt-cloud-misconfig` | 归属确认 → 两角色自有 canary 访问对比 → policy/响应 evidence；不读 metadata/IAM |
| workflow、artifact、build log、preview、webhook | `hunt-cicd` | 只读 inventory → access role diff → preview 再 scope-check；不触发 build/deploy |
| chat、agent、function/tool call、connector | `hunt-llm-ai` | 自有 tenant → no-op tool/audit log → 实际调用与租户 canary oracle |
| RAG、knowledge-base upload、vector search | `hunt-rag-vector` | 双 tenant canary 文档 → retrieval/source 对比 → deletion/ACL 时间线 |


## 3B. 第三轮专题工具顺序

| 信号 | 专项 | 固定工具顺序 |
|---|---|---|
| redirect / CORS / CSRF | `hunt-open-redirect` / `hunt-cors` / `hunt-csrf` | Chrome profile baseline → Burp HTTP/2 replay → self-hosted callback/no-op page → 权威状态或浏览器读取 oracle → evidence |
| JWT / serialization / template / XML / JSON query | 对应解析专项 | 原始请求/格式证据 → Hunter experiment 的低影响对照 → 服务器日志或 controlled OAST → post-baseline → evidence |
| source map / DNS / schema / socket | `hunt-source-leak` / `hunt-subdomain` / `hunt-api-misconfig` / `hunt-websocket` | current asset baseline → scope/ownership tag → Browser/Burp protocol trace → two-identity/self-object differential → evidence |
| webhook / payment / email / mobile | 条件业务专项 | 自有 sender/receiver、sandbox/domain 或 APK/device baseline → no-op test → server audit/ledger/device log → rollback evidence |
| ReDoS / Kubernetes / RCE | 高风险条件专项 | 书面窗口/readonly scope + monitor/audit → preflight → one bounded canary → immediate post-baseline → stop threshold/evidence |

工具名是路由顺序，不等于授权。需要 HTTP 执行时优先 Burp HTTP/2；Hunter scanner、Nuclei、Xray 或 Kali/ARL 的候选结果都只作为 `candidate`，必须回到本表的 Oracle。

## 3C. 第四轮专项工具顺序

| 信号 | 专项 | 固定工具顺序与证据门 |
|---|---|---|
| Web Crypto / cross-origin state | `hunt-web-crypto` / `hunt-xs-leaks` | Chrome DevTools data-flow/profile baseline → Burp HTTP/2 replay → 双自有身份/controlled callback 的单变量测试 → browser/server Oracle → evidence |
| package manifest / IaC / serverless / public client key | `hunt-dependency-confusion` / `hunt-iac-secret-exposure` / `hunt-serverless-exposure` / `hunt-api-key-exposure` | scope/ownership tag → 只读本地配置或当前公开 artifact → 自有 canary → cloud/CI audit Oracle → evidence；不发布包、不用 secret |
| paywall / subscription / backup / DB config | `hunt-paywall-entitlement` / `hunt-database-exposure` | 自有 sandbox/account/artifact baseline → Burp 单变量对照 → ledger/owner/publicity Oracle → evidence；不连库、不读真实 premium data |
| HTTP/2 limit / expensive API / batch export | `hunt-http2-limits` / `hunt-api-abuse` | 书面性能窗口 + isolated path + monitoring → 协议/成本 preflight → 单次低成本边界请求 → immediate post-baseline → monitoring Oracle；不做 flood/并发耗尽 |
| API model binding / writable sensitive field / HMAC canonical request | `hunt-mass-assignment` / `hunt-request-signature` | Chrome/Burp 正常请求 baseline → 单字段/单层级或单签名覆盖字段差分 → 独立权威 GET/server audit → 回滚/evidence；不用 role/owner/tenant/资金字段，不提取或猜测 key、不批量重放 |

ARL、FOFA、Kali、Nuclei、Xray 或其他资产/扫描工具只能扩大「候选信号」集合；候选必须回到浏览器/Burp 原始流量、scope、baseline 和各专项 Oracle 才可能成为证据。

