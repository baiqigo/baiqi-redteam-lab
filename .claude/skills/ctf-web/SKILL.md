---
name: ctf-web
description: |
  Use when solving an authorized Web CTF challenge or web-based crackme, especially when the user mentions a flag, challenge URL, localhost target, CTF platform, or asks to exploit a Web challenge. Prefer this skill over bug-bounty methodology for CTF tasks: route from observation to the shortest flag path, teach beginner-friendly decisions, validate every hypothesis with evidence, and record dead ends and next actions.
---

# Web CTF 解题路由器

本 skill 是 Web CTF 的统一入口，目标不是堆 payload，而是把每一步变成可验证的决策：

```text
题目线索 → 指纹/正常流量 → 攻击网分叉 → 最小验证 → 利用链 → flag 证据 → 复盘
```

只在授权的 CTF、靶场、本人本地服务或明确授权的练习环境中执行主动请求。不要把 CTF 的“拿 flag”标准误用到 Bug Bounty 报告上，也不要把真实目标当成 CTF 靶场。

## 0. 先确认模式，不要一上来扫描

先在笔记中写清楚：

- **模式**：Web CTF / 靶场练习。
- **目标**：完整 URL、端口、是否需要登录、是否有多个 host。
- **目标结果**：flag 格式或题目要求的证明；不要凭空猜 flag 前缀。
- **范围**：只测试题目提供的主机和题目明确允许的关联服务。
- **时间/资源**：是否允许字典、并发、浏览器、OAST、外部网络。

如果用户没有给出目标 URL 或题目材料，不要假装已经开始攻击；先输出需要的最小输入：题目描述、URL、源码/附件、已知账号和 flag 格式。

### 执行门控

在开始请求前显式设置：

```text
EXECUTION_MODE: PLAN_ONLY | EXECUTE
TARGET_CONTACTED: YES | NO
```

默认使用 `PLAN_ONLY`，直到用户明确要求执行、目标属于授权范围且 scope 已绑定。`PLAN_ONLY` 下只读题目、攻击网、代码和已有证据，不执行 Chrome 导航、Burp/Hunter HTTP 请求、目录/参数枚举、Nuclei/sqlmap/ffuf、OAST，也不创建或更新实质性 case/evidence。计划动作标记为 `[PENDING]`，不能写成已完成或 `OBSERVED`。

执行模式也必须先完成范围检查；范围、凭据或登录条件不清楚时停止并说明阻断原因，不猜账号、密码、cookie、JWT 或管理员身份。

## 1. 强制加载本地 Web CTF 知识库

开始任何 Web CTF 分析前，先读攻击网，再按信号读取技术文件。不要从记忆中编造 payload 或攻击路径。

### 必读入口

```text
kb/ctf-website/techniques/attack-network.md
```

它告诉你入口节点如何汇聚到凭据、管理员、RCE、数据库、云资源和 flag。每发现一个新信号，就重新在攻击网中问一次：

1. 这个信号是什么入口节点？
2. 它能直接通向 flag，还是先通向凭据/源码/管理员？
3. 哪个最小验证能确认这条边？
4. 如果验证失败，哪个相邻节点值得切换？

### 按信号查技术文件

优先使用项目 KB 工具，而不是全文盲读：

```text
hunter_project_kb_search(board="ctf-website", query="<信号>")
hunter_project_kb_read(board="ctf-website", technique_path="<搜索结果中的路径>")
```

若当前环境只能使用脚本且该文件存在，则使用仓库约定的路由器：

```powershell
python scripts/ctf-website/kb_router.py "<信号描述>"
```

实际文件名以搜索结果为准。常见信号包括：`JWT`、`SQLi`、`NoSQLi`、`XSS`、`SSTI`、`SSRF`、`XXE`、`LFI`、`上传`、`原型污染`、`反序列化`、`GraphQL`、`WebSocket`、`OAuth`、`SAML`、`Race`、`缓存`、`业务逻辑`。

### 工具启动顺序

按项目约定执行：

1. `hunter_project_kb_search/read`：先查方法。
2. `hunter_workspace_health`：确认 Hunter、case、KB、证据路径可用。
3. 有 case 时读取 `hunter_case_open` / `hunter_case_next_steps`。
4. `hunter_scope_set` / `hunter_scope_check`：绑定并检查范围。
5. 再进行浏览器、HTTP、枚举或漏洞验证。

HTTP 实质请求优先使用 Burp HTTP/2 或 Hunter Broker；不要为了“看起来专业”直接并发轰炸。

## 2. 初学者第一轮：只建立事实

第一轮的目标不是拿到漏洞，而是回答“应用是什么、我能控制什么、flag 可能在哪里”。每一步都保存请求、响应摘要和观察结果。

### 2.1 正常浏览器流

先用浏览器完成一次普通用户流程：打开首页、注册/登录（若题目提供）、查看主要功能、提交一个合法输入。记录：

- 页面标题、错误信息、跳转链和 cookie 属性。
- 表单字段、HTTP method、Content-Type、隐藏字段和 CSRF token。
- 页面中出现的对象 ID、用户名、角色、价格、回调 URL、文件名。
- 前端请求的 API、GraphQL operation、WebSocket 地址。
- 页面提示的角色差异、管理员 bot、审核、预览、导入、导出、支付、上传和 webhook。

推荐先确保真实浏览器可用，再抓取网络流量；如果遇到登录墙或验证码，进入 HITL 流程，不要盲猜 cookie。

### 2.2 低成本 HTTP 观察（仍属于主动请求）

只有在 `EXECUTION_MODE: EXECUTE`、scope 已绑定、目标可达且用户没有要求 dry-run 时，才在范围内完成低成本观察。下面的工具都会发起网络请求，不是离线分析：

```text
hunter_tech_detect(target="<URL>")
hunter_surface_discover(target="<URL>")
hunter_fast_recon(target="<URL>")
```

若仍处于 `PLAN_ONLY`，只列出这些 `[PENDING]` 动作，不执行它们。

关注但不要立即下结论：

- `Server`、框架错误页、默认路由、API 版本、静态资源路径。
- `Set-Cookie` 的 session/JWT、`SameSite`、`HttpOnly`、`Secure`。
- JS bundle、source map、OpenAPI/Swagger、GraphQL introspection 线索。
- `/admin`、`/debug`、`/api`、`/internal`、备份文件、容器/云环境线索。
- 参数位置：query、path、JSON、form、header、cookie、WebSocket message。

状态码、长度变化或 WAF 页面只能算信号；必须用对照请求证明应用行为发生了有意义的变化。

### 2.3 找 flag 的可能落点

按成本从低到高建立候选，不要默认一定要 RCE：

1. 页面正文、注释、JSON-LD、静态 JS、source map、下载文件。
2. API 响应、导出/预览接口、错误堆栈、调试接口。
3. 数据库记录、配置文件、环境变量、内部服务。
4. 管理面板、后台 bot、模板/插件/上传功能。
5. 服务器命令执行、容器/K8s、云元数据或题目提供的外部服务。

每个候选写出“为什么可能有 flag”和“最小只读验证”，先验证直达路径。

## 3. 信号 → 路由：一次只选 1–2 条主线

不要把所有漏洞类型一起扫。根据真实观察选择最短的 1–2 条路径，并保留一个备选。下面的映射用于决定下一份 skill/KB，而不是替代证据。

| 观察信号 | 先问的问题 | 下一步路由 |
|---|---|---|
| 页面反射输入、DOM sink、管理员 bot | 输入在哪个上下文？谁会打开它？能否形成可观测效果？ | `hunt-xss`；必要时再看 `hunt-csrf`、`hunt-websocket`、SSRF/admin-bot 链 |
| `id`、`user_id`、`file_id`、对象 UUID 可替换 | 换成同级对象或高权限对象，响应/状态是否改变？ | `hunt-idor`；按权限差异再看 `hunt-auth-bypass` |
| JWT、角色字段、算法/密钥线索 | token 是否只在客户端信任？签名是否真正校验？ | `hunt-jwt-crypto`；结合 `hunt-auth-bypass` |
| 登录、重置密码、注册、邀请、2FA 流程异常 | 能否跳步、重放、混用 token 或改变角色？ | `hunt-auth-bypass`、`hunt-csrf` |
| 查询参数/JSON 进入数据库，出现 SQL 错误或布尔差异 | 错误是否稳定？能否用无害的真假对照确认？ | `hunt-sqli`；若是 Mongo/Redis 等，转 `hunt-nosqli` |
| `{{ }}`、模板预览、邮件/文档渲染 | 输入是在客户端模板还是服务端模板？能否只做算术回显验证？ | `hunt-ssti`；确认后再看 `hunt-rce` |
| URL、图片、PDF、webhook、回调、导入地址由用户控制 | 服务端是否代请求？响应内容/时间/回调能否证明？ | `hunt-ssrf`；XML/Office/SVG 解析则看 `hunt-xxe` |
| 文件上传、解压、文件名或 MIME 可控 | 文件在哪里存储/解析/访问？扩展名校验在哪一层？ | `hunt-file-upload`；XML 文档另看 `hunt-xxe` |
| `../`、文件读取、日志、语言包、模板路径 | 能否先读取无敏感的已知文件，再逐步定位配置/flag？ | `hunt-source-leak` 与本地 CTF KB 的 LFI/Traversal 技术文件 |
| GraphQL schema、批量请求、节点 ID、字段权限 | 是否存在对象级权限缺失、批量绕过或参数注入？ | `hunt-graphql`，必要时转 `hunt-idor`/`hunt-sqli` |
| WebSocket、socket.io、Origin、房间/消息 ID | 握手和每条消息是否分别鉴权？ | `hunt-websocket`；结合 `hunt-csrf`/`hunt-idor` |
| CORS、postMessage、OAuth/OIDC、redirect URI | 能否读取敏感响应或窃取 code/token？ | `hunt-cors`、`hunt-open-redirect`、`hunt-auth-bypass` |
| 价格、数量、优惠券、退款、竞态、签名回调 | 服务端是否重新计算金额/状态？能否跳过状态机？ | `hunt-business-logic`，必要时使用 race/签名相关 KB |
| 反序列化标记、pickle、Java/.NET/Ruby 对象 | 输入是否进入反序列化边界？是否能先证明类型处理？ | `hunt-deserialization`；确认后再看 `hunt-rce` |
| Node.js 合并对象、`__proto__`、模板/子进程调用 | 污染是否到达安全敏感 sink？ | 本地 CTF KB 的 prototype pollution/Node 技术文件 |
| Host、Forwarded、CRLF、缓存键、方法差异 | 哪个组件信任了代理头或不一致解析？ | `hunt-auth-bypass`、`hunt-open-redirect`、本地 KB 的 HTTP/cache 技术 |

**路由规则：**

- 只对观察到的信号调用对应的专项 skill；没有信号时先做被动枚举和正常流量。
- 先做最小证明，再做完整利用；不要一开始上传 webshell、跑 dump 或高并发。
- 一个入口能通向多个节点时，优先选择离 flag 最近、破坏性最低、证据最清楚的边。
- 两次独立验证都没有差异，就记录为 dead end，切换到相邻节点，不要无限改 payload。

## 4. 最小验证与对照实验

每个假设都写成一个可比较的实验：

```text
假设：<输入/权限边界>可能影响<目标行为>
基线：合法请求 + 原始响应摘要
探针：只改变一个变量
后基线：重复合法请求，确认没有偶然状态变化
Oracle：比较状态码、响应字段、长度、时间、身份、持久化效果或 OAST 回调
结论：CONFIRMED / LIKELY / INCONCLUSIVE / REJECTED
下一步：若确认，沿攻击网走哪条边；若失败，切换哪个节点
```

实战中优先用：

- 双请求真假对照，而不是单次“看起来像成功”。
- 两个账号/两个角色的差分，而不是只看自己的数据。
- 只读、无害、可回滚的 payload；先证明解析/权限/数据流，再升级。
- 浏览器复现前先确认服务器响应；浏览器只用于验证 DOM、bot、跨域和交互行为。
- WAF、验证码、限流、连接失败标为 `INCONCLUSIVE`，不能当成漏洞或安全结论。

Hunter 中可用结构化实验：

```text
hunter_experiment_run(
  target="<URL>",
  hypothesis="<可证伪假设>",
  mode="readonly",
  probe_template="<仅改变一个变量的模板>"
)
```

若需要两账户差分、浏览器验证、OAST 或 race，先读对应专项 skill/KB 和工具映射，再执行受控实验。

## 5. 从漏洞到 flag：始终继续收敛

CTF 的“发现漏洞”通常不是终点。每次确认一个入口，都要继续问：

```text
这个入口能得到什么？
  → flag 直接在响应/文件中？
  → 凭据、session、JWT、API key？
  → 源码、配置、数据库密码？
  → 普通用户升级为 admin？
  → 内网访问、模板编辑、上传或命令执行？
```

优先参考本地攻击网的这些收敛模式：

```text
信息泄露 → 凭据/密钥 → 管理 API → flag
IDOR/权限绕过 → 管理对象/导出 → flag
SQLi → 数据库/配置 → flag 或管理员登录
LFI/源码泄露 → .env/密钥/源码 → 数据库或后台 → flag
SSRF → 内部 API/metadata → 凭据或管理面 → flag
XSS/admin bot → 管理上下文/CSRF token → 后台或内部服务 → flag
上传/SSTI/反序列化 → RCE → 读取 flag
业务逻辑/支付 → 状态或直接奖励 → flag
```

如果目标是容器或 Linux，命令执行确认后只读定位优先级通常是：题目提示的路径、环境变量、应用目录和配置、数据库、最后才是广泛文件搜索。不要把破坏系统当成解题目标。

## 6. 证据、case 和 flag 判定

### 6.1 观察与推测分开

题目描述、用户口述和功能名称是输入线索，不是漏洞证据。笔记中使用以下标签：

- `INPUT`：用户或题目提供、但尚未由目标响应验证的事实。
- `OBSERVED`：原始请求/响应或截图直接显示。
- `HYPOTHESIS`：基于信号的推测，尚未验证。
- `CONFIRMED`：重复实验得到稳定、可解释的结果。
- `INCONCLUSIVE`：被 WAF、登录墙、限流、网络或权限条件阻断。
- `DEAD_END`：在合理边界内验证失败并已记录原因。

不要因为 200、内容长度变化、异常堆栈或“疑似 flag”字符串就宣布成功。

### 6.2 保存最小、可复现证据

实质结果写入 case evidence，而不是只留在对话中：

```text
hunter_evidence_save(
  case_slug="<case>",
  relative_path="<finding>/step-01-request-response.md",
  content="<已脱敏的请求、响应、观察和结论>"
)
hunter_evidence_register(
  case_slug="<case>",
  source="<工具或文件>",
  evidence_type="http|browser|file|oast|flag",
  confidence="observed|confirmed",
  path_or_url="<证据路径或 URL>",
  summary="<一句话说明证据证明了什么>"
)
```

cookie、Bearer token、真实账号、个人信息和外部目标标识必须脱敏；不要把 secret 写入报告、skill、Git 仓库或共享日志。

### 6.3 Flag 成功条件

只有同时满足以下条件，才将状态写成 `DONE`：

1. flag 来自目标授权环境，而不是模型猜测或题目文本中的示例。
2. 能指出获取 flag 的完整请求/命令/文件路径和前置条件。
3. 至少有一次可重复验证，或有足够的原始响应/文件证据。
4. 已保存脱敏证据，并记录从入口到 flag 的攻击链。

如果只确认了漏洞但没拿到 flag，状态仍是 `CONTINUE`；如果所有合理分支都被证据排除，才是 `EXHAUSTED`。

## 7. 初学者卡住时的固定动作

按顺序执行，避免随机换 payload：

- 没有凭据时只观察公开页面和显式注册链接；必须登录才可继续时进入 HITL，等待用户提供凭据或完成人工登录。
- 不猜测账号/密码，不伪造 cookie/JWT，不把登录墙、验证码或限流当成认证绕过。
- “管理员审核 bot”“文件预览”“支付”等功能只是 `INPUT` 线索；先确认提交入口、参数来源、渲染位置和访问方，再路由到 XSS、SSRF、LFI、业务逻辑等专项路线。

1. 回到正常请求，确认方法、编码、cookie、CSRF 和真实参数名。
2. 对照客户端显示与服务器响应：哪些字段只是 UI 限制？
3. 查看 JS、source map、错误页面、路由和 API 版本差异。
4. 从攻击网当前节点列出两个相邻节点，只选择成本最低者验证。
5. 对同一假设最多做两轮有意义的变体；仍无差异就标记 `DEAD_END`。
6. 检查是否遗漏认证、角色、Host、Origin、文件路径、内容类型或状态机前置条件。
7. 若存在登录墙、验证码或人工审核，调用 `hunter_hitl_raise`，等待用户完成操作后再 `hunter_hitl_clear`。
8. 更新 `next_actions` 和 `dead_ends`，让下一轮从证据继续，而不是从零开始。

不要把“扫描结果为空”当成“没有漏洞”：先确认目标可达、范围正确、身份正确、请求真的到达应用，并区分 `INCONCLUSIVE` 与 `REJECTED`。

## 8. 每轮输出协议

每轮结束都用下面的紧凑格式，方便恢复长跑或交接：

```text
STATUS: CONTINUE | DONE | EXHAUSTED
MODE: Web CTF
TARGET: <脱敏目标或 case 标识>
EXECUTION_MODE: PLAN_ONLY | EXECUTE
TARGET_CONTACTED: YES | NO
OBSERVED:
- <本轮新增事实>
HYPOTHESIS:
- <当前最有价值的假设>
ROUTE:
- <攻击网入口> → <中间节点> → <flag 落点>
ACTIONS:
- <已执行动作和关键参数变化>
EVIDENCE:
- <证据路径、响应摘要、复现条件>
FLAG:
- <只有确认时填写；否则 NONE>
DEAD_ENDS:
- <已排除路线和原因>
NEXT_ACTIONS:
1. <下一步最小实验>
2. <备选实验>
```

`DONE` 只用于已经取得并验证 flag；`CONTINUE` 用于仍有可证伪的路线；`EXHAUSTED` 必须列出已覆盖的入口、阻断条件和为什么没有合理下一步。

## 9. 任务结束后的复盘

至少回答：

- 初始线索是什么，哪个观察真正改变了路线？
- 哪个假设被证实，证据 oracle 是什么？
- 哪些 payload/路线无效，失败原因是什么？
- 哪个节点把入口连接到 flag？是否存在更短、更低风险的路径？
- 下次遇到同类技术栈，应该先看哪个路由和 KB 文件？

复盘应更新 case 状态和本地笔记，不要把真实目标、flag、请求响应或凭据写回公开 skill。


