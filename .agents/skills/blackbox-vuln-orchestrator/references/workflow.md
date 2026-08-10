# 黑盒编排状态机与证据契约

## 状态

`INTAKE → SCOPE_LOCKED → BASELINE_READY → ASSET_MAPPED → SURFACE_MODELED → HYPOTHESES_RANKED → VALIDATION_RUNNING → {PROVEN | INCONCLUSIVE | NEEDS_OPERATOR | WAIT_FOR_NEW_SIGNAL | EXHAUSTED}`

状态只能向前推进；发现范围、身份、WAF 或证据问题时允许退回补齐相应前置状态。不得用推测越过状态。

## 每阶段最小交付

| 状态 | 最小输入 | 最小产物 | 退出条件 |
|---|---|---|---|
| `SCOPE_LOCKED` | 授权、目标、允许账户与限制 | scope + case meta | 主机/路径可判定是否在范围内 |
| `BASELINE_READY` | 每 host/身份的基础请求 | 软 404、重定向、WAF、频率基线 | 后续响应可与对照比较 |
| `ASSET_MAPPED` | 被动/主动测绘 | host/port/stack/来源/范围标签 | 非范围资产已隔离 |
| `SURFACE_MODELED` | 浏览器/Burp/API/JS 证据 | endpoint、method、parameter、auth、object-id 图 | 至少一项可检验假设 |
| `HYPOTHESES_RANKED` | signals + capabilities | 排名行动队列与前置条件 | 选定最多三项低副作用实验 |
| `VALIDATION_RUNNING` | baseline、probe、oracle | 可回放证据或明确否定 | 结论写入 case state |

## 通用证据门

1. **范围门**：新 IP、子域、CDN 后端、第三方回调地址不自动加入范围。
2. **软 404 门**：路径必须在状态、长度、哈希、特征文本或语义上区别于同深度随机路径的对照。
3. **身份门**：IDOR、权限和多租户结论需要合法双身份或自有对象对照；没有对照只可记为假设。
4. **版本门**：CVE 必须有确认产品/版本/暴露接口与受影响范围的证据；仅 banner 或搜索引擎历史结果不足。
5. **副作用门**：默认只验证最小影响。修改状态、并发、上传、出网、命令/模板执行或对内部网络的探测，需要单独授权和明确 oracle。
6. **结论门**：拦截页、超时、WAF、验证码、限流、无回连均为不确定，不得作为正向漏洞证据。

## case state 更新约定

- 每次工具输出先保存到既有 case evidence 目录，再在 `evidence` 列表写入相对路径与摘要。
- 每轮给 `observations` 写入原子、可验证的 signal，例如 `"graphql_endpoint"`、`"object_id_parameter"`、`"soft_404_baseline_ready"`。
- 每条 `attempted_hypotheses` 至少包含 `id`、`result`、`reason`、`reopen_if`。
- 若没有满足前置条件的候选项，状态改为 `WAIT_FOR_NEW_SIGNAL`，并写明需要的最小新信号；不要伪造新的攻击动作。
