# AI 使用指南

这是给 AI/Agent 的全局操作入口。任何任务先判断所属板块，再沿 tools、kb、reports 的链路推进。

## 任务路由

| 任务类型 | 工具入口 | 知识库 |
|---------|---------|--------|
| Web / Website / CVE | `tools/ctf-website/` | `kb/ctf-website/` |
| Android / APK / Frida | MCP `android_*` | `kb/apk-reverse/` |
| PE / 逆向 / 恶意软件 | MCP `triage_pe` / `ghidra_*` | `kb/pe-reverse/` |
| 密码学 / 协议 / 通用 | MCP 工具 | `kb/general/` |

## 默认工作流

1. **识别板块**：Web/Android/PE/通用；不确定时从 `kb/` 选择最接近的入口。
2. **查知识库**：`kb_router("<信号>")` → `kb_read_file`，获取技术文档。
3. **选工具**：按 AGENTS.md 工具优先级表选择 MCP 工具。
4. **执行**：直接调用 MCP 工具，不手动操作。
5. **落盘**：原始输出 → `exports/`，笔记 → `notes/`，报告 → `reports/`。
6. **可回放**：记录关键输入、输出路径、版本和时间。

## Web-first MCP 工具顺序

本仓库默认专精 Web/API 安全，优先按下面顺序工作：

1. **知识库**：先读 `kb/ctf-website/techniques/attack-network.md`；发现 JWT、SQLi、SSRF、XSS、GraphQL 等信号后立即用 `kb_router` / `kb_read_file`。
2. **Chrome 调试**：页面交互、DOM、JS、Console、Network、截图和性能问题使用 `chrome_mcp`。
3. **Burp 抓包**：精确 HTTP/1.1、HTTP/2、历史包、Repeater、Intruder、WebSocket 使用 `burp_mcp`；HTTP 执行优先 `send_http2_request`。
4. **Hunter 编排**：使用 `hunter_tools` 做 workspace/case、授权范围、proof action、证据、笔记和报告；遵守 `hunter_tools` 命名，不使用旧的 `hunter`。
5. **Kali CLI**：Nmap、Nuclei、ffuf、sqlmap、Subfinder、HTTPX、Katana 等通过 `kali_docker_tools` 在 `kali-tools` 容器执行。

Hunter 默认 compact：只暴露 `hunter_healthcheck` / `hunter_tool_catalog` / `hunter_tool_schema` / `hunter_run`；后端 300+ 工具不删，经 `hunter_run` 调用。不要假设会话里直接挂了全部 `hunter_*` 名。

Burp 和 Chrome 不搬进 Kali：它们依赖宿主机 Burp UI、Chrome profile、扩展和调试协议；Kali 只承载无界面的 CLI 工具。

## 跨板块联动

不同板块之间存在联动关系，发现线索后应主动联动：

- **Web → CVE**：发现版本指纹后，联动 CVE 查找和利用链生成
- **Android/PE → 加密分析**：发现加密/壳/混淆后，脚本复现放 `scripts/`，解包产物放 `samples/unpacked/`
- **恶意样本 → IOC**：分析目标是行为、IOC、检测规则和复现证据
- **漏洞 → 检测规则**：发现漏洞后自动生成 YARA/Sigma 检测规则

## 迭代模式

当任务目标是"攻破靶场 → 提取知识 → 沉淀经验"时，按此闭环推进：

```
攻破靶场        提取增量            写/改知识库           沉淀
──────────  →  ─────────  →  ──────────────────  →  ───────
MCP 工具       判断是否新增      kb/   技术文档        git commit
截图验收       仅增强有差异的     scripts/ 自动化脚本    案例不推
              无则不硬改        templates/ 模板       制品开源
```

**规则**：
1. **攻破**：用 MCP 工具攻破目标，截图验收，存 `cases/<date>-<slug>/`
2. **提取**：判断是否用到知识库未覆盖的**新技巧**。没有增量就不硬改
3. **写知识库**：在现有技术文件末尾追加或插入小节
4. **开源边界**：案例细节留私库；通用化技术写入知识库后开源

## MCP 工具速查

```
# Web
http_probe("<url>")                          # HTTP 探测
run_ctf_tool("sqlmap", "-u <url> --batch")   # SQL 注入
run_ctf_tool("dirsearch", "-u <url>")        # 目录扫描

# PE 逆向
triage_pe("<path>")                          # 一键初筛
ghidra_headless_analyze("<path>")             # Ghidra 分析
sample_full_workup("<path>")                 # 全分析流水线

# Android
android_app_baseline("<package>")            # 应用取证
android_frida_run_script("<target>", "<js>") # Frida 注入

# 知识库
kb_router("<query>")                         # 搜索技术文档
kb_read_file("<technique_path>")             # 读取文档
kb_catalog()                                 # 列出所有板块

# 样本管理
import_sample("<source>")                    # 导入样本
copy_sample_to_patches("<path>")             # 复制到 patches 修改
quarantine_sample("<path>")                  # 隔离
```


## Docker/Kali 工具

当需要网络探测、Web CLI、Recon、Forensics 或容器内命令行逆向工具时，优先使用 `kali_docker_tools`，不要在宿主机拼接 shell：

```text
kali_healthcheck()
kali_tool_catalog(category="recon")
kali_installed_tools(["nmap_scan", "httpx_probe"])
kali_run("nmap_scan", {"target": "...", "ports": "80,443", "flags": "-sV"})
kali_upload("samples/input.bin", "/tmp/input.bin")
kali_download("/tmp/result.json", "exports/<case>/result.json")
```

`kali_run` 使用白名单目录和 argv 参数；高风险工具默认关闭，只有授权隔离环境显式设置 `KALI_DOCKER_ALLOW_HIGH_RISK=1` 才会解锁。

## 目录约定

```
samples/      → 原始样本（只读，不修改）
exports/      → 分析产物
patches/      → 修改后的副本
notes/        → 分析笔记
reports/      → 最终报告
scripts/      → 自动化脚本
```

## 完成标准

一个任务不能只说"应该可以"，必须有当前状态证据：
- 文件存在：绝对路径
- 工具可用：版本输出或 healthcheck 报告
- 分析结论：对应样本 hash、地址、字符串、请求/响应
- 漏洞/CVE：指纹证据、CVE 数据、利用链验证结果
- 交付物：`reports/` 或 `notes/` 中可复查
