# 上游来源与接入政策

本 Skill 不直接复制第三方的完整 payload 库、自动化 exploit 或“实战脚本”。下面来源用于工作流、术语、验证边界和后续专项资料审核；任何实质性转载前，必须复核具体文件许可证与归属要求。

| 来源 | 用途 | 当前处理 | 许可证/状态 |
|---|---|---|---|
| OWASP Web Security Testing Guide | 测试分类、验证阶段、报告术语 | 作为外部方法论参考，不复制正文 | CC-BY-SA-4.0（审核时记录） |
| OWASP Cheat Sheet Series | 安全设计/验证要点、修复映射 | 只引用主题与官方链接，不复制长文 | CC-BY-SA-4.0（审核时记录） |
| PayloadsAllTheThings | 仅用于专项 Skill 审核时理解测试类别 | 不作为主 Skill 内容来源；payload 不自动导入 | MIT（审核时记录） |
| VoltAgent awesome-agent-skills | 发现可用 agent-skill 目录 | 只作候选索引；每个候选独立审计 | MIT（审核时记录） |
| Anthropic-Cybersecurity-Skills（社区仓库） | 候选安全 Skill 清单 | 高星不代表可信；先抽样、许可证、测试与风险审计 | Apache-2.0（审核时记录） |
| Blue-Team-Notes | 检测、日志和修复思路 | 仅作为报告/防御映射候选；不用于攻击模板 | 未声明许可证；不得复制 |
| 本仓库既有 `hunt-*` / KB / Hunter MCP | 首选执行与证据路径 | 主 Skill 通过信号路由这些受控能力 | 仓库内维护 |
| 相邻训练仓库的 `.claude/skills` 候选 | 仅审核 Skill 结构、主题覆盖与安全边界 | 已逐个记录候选的本地内容指纹；根目录未发现许可证文件，因此不直接复制正文/脚本，仅以独立中文重写纳入 | 未声明许可证；仅借鉴理念 |

## 新来源准入清单

1. 固定仓库 URL、commit/tag、检索日期、许可证和文件作者；
2. 检查内容是否是教程、漏洞验证流程、payload 还是可直接攻击脚本；
3. 删除超范围资产扩展、凭据处理、社工、持久化、规避、破坏性默认行为；
4. 将可复用规则压缩为“信号、前置条件、最小验证、oracle、停止条件、证据要求”；
5. 在脱敏 fixture 上运行；仅通过后进入 `routing-rules.json`；
6. 来源未声明许可证时，只记录链接和摘要，不复制内容。

## 2026-08-08 候选专项审核结论

已审核相邻训练仓库的以下专题：`web2-recon`、SPA/Shadow API、DOM、Session、OAuth、SAML、gRPC、LFI、Host Header、HTTP Smuggling、Cache Poison、Race Condition、Next.js、Node.js、Spring Boot、Laravel。相邻仓库根目录未发现许可证文件，因此当前仓库的新增文档：

- 不复制其正文、payload、shell 命令或自动化 exploit；
- 只保留经过重新编写的：触发信号、前置门、最小安全验证、Oracle、误报规则、停止条件、证据契约和路由关系；
- 对 request smuggling、缓存、竞态、SSO、文件处理与框架 CVE 强制要求隔离窗口/测试账户/可回滚数据等附加能力；
- 所有来源细节和真实 case 一律不进入公共 fixture 或提交。


## 2026-08-08 第三轮主题审核

本轮以 OWASP WSTG/Cheat Sheet 的分类与官方产品集成/云文档作为术语和边界参考，并对 GitHub 候选仓库只进行主题与许可证审计：OWASP WSTG、PayloadsAllTheThings、VoltAgent awesome-agent-skills 与社区 security-skills 索引均未被整包复制。新增/归一化专题均为独立中文流程，未导入 payload、PoC、gadget、资源认领、凭据使用、后渗透或性能耗尽脚本。`Blue-Team-Notes` 许可证仍未声明，只保留防御性检测与修复主题，不复制内容。
