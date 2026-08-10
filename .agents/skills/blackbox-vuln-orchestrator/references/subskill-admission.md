# 子 Skill 准入与复审标准

主编排器只把子 Skill 当作“验证流程说明”，不把它们当作对目标执行任何动作的授权。`routing-rules.json` 中的每条路线仍必须通过 `authorization_declared`、`scope_locked`、专项 capability、baseline 与 evidence gate。

## 1. 准入等级

| 等级 | 可以进入主路由 | 要求 |
|---|---|---|
| `curated` | 可以 | 独立重写；有 trigger、前置条件、最小安全验证、Oracle、停止/证据/链路出口；有脱敏 fixture 和回归测试 |
| `reference-only` | 不可以直接执行 | 仅用于查找信号、漏洞名称、厂商公告或公开案例；不复制 payload、exploit、绕过或批处理命令 |
| `blocked` | 不可以 | 无许可证、来源/修订不可追溯、要求越权/DoS/喷洒/外带/持久化，或不能定义低影响 Oracle |

所有被 `routing-rules.json` 主路由引用的 Skill 都必须按 `curated` 标准维护；离线审计会对每个被引用 Skill 检查统一章节契约。非路由参考 Skill 仍须在首次接入前完成逐篇复审。

## 2. 复审清单

1. **来源**：记录 URL、许可证、固定 revision/访问日期、用途；未知许可证只能做主题参考。
2. **触发**：能否由黑盒原始信号触发，而不是从产品名/猜测直接进入？
3. **前置**：是否列出 scope、身份、OAST、隔离窗口、回滚或测试租户？
4. **验证**：是否是最小、单变量、可回放测试，且不会接触第三方/共享用户？
5. **Oracle**：是否有稳定、服务端或浏览器可观察的成功/失败条件？HTTP 200/WAF/异常不能单独成立。
6. **停止**：是否明确禁止自动 RCE、爆破、扫描扩散、外带真实数据、跨 scope、不可回滚副作用？
7. **维护**：有没有机读路由、合成 fixture、回归和敏感信息审计？

## 3. 本地审计命令

```powershell
python .agents/skills/blackbox-vuln-orchestrator/scripts/audit_skill_suite.py
python -B .agents/skills/blackbox-vuln-orchestrator/scripts/test_routing.py
python C:\Users\l1349\.codex\skills\.system\skill-creator\scripts\quick_validate.py .agents/skills/blackbox-vuln-orchestrator
```

`audit_skill_suite.py` 离线执行：校验路由 ID、指向的本地 Skill、所有被路由 Skill 的统一结构、公共范围 gate、合成 fixture、KB 的分类级与文件级机读覆盖，以及已知私有历史目标/路径泄漏。它不扫描目标，也不会把通用占位 `Cookie`/`Bearer` 示例误报成真实凭据。

`test_routing.py` 还会为每一条路由构造最小合成 case：先证明其声明的信号、阶段和 capability 可以得到 `READY`，再证明同一假设标为 `DISPROVEN` 后会被压制。真实 fixture 则持续检查多信号竞争、全局 scope gate 与高风险前置等待。
