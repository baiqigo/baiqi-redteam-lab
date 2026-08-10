# KaliDockerMCP

`KaliDockerMCP` 是 OpenTgtyLab 的 Docker/Kali 执行后端。它面向已经运行的 `kali-tools` 容器，通过 MCP stdio 暴露白名单命令，不依赖 WSL 路径。

## 配置

`.mcp.json` 和 `.codex/config.toml` 已注册：

- Server name: `kali_docker_tools`
- Container: `kali-tools`
- Backend: Docker CLI

可通过环境变量覆盖：

- `KALI_DOCKER_CONTAINER`：容器名
- `DOCKER_BIN`：Docker 客户端路径
- `OPEN_TGTYLAB_ROOT`：工作区根目录
- `KALI_DOCKER_ALLOW_HIGH_RISK=1`：显式解锁高风险目录项
- `KALI_DOCKER_MAX_TIMEOUT`：单次命令最大秒数，默认 1800
- `KALI_DOCKER_MAX_OUTPUT`：返回 stdout/stderr 最大字符数，默认 120000
- `KALI_DOCKER_HTTP_PROXY`：每次 `docker exec` 强制注入的 HTTP(S) 代理（默认 `http://host.docker.internal:17890`）。设为空字符串可关闭代理并清掉容器里的死代理 env
- `KALI_DOCKER_NO_PROXY`：对应 `NO_PROXY`（默认 `localhost,127.0.0.1,::1,host.docker.internal`）

### 出网代理说明

容器 `Config.Env` 里可能残留不可达地址（例如旧的 WSL 网关 `172.26.208.1:17890`）。
`KaliDockerMCP` **不重建容器**，而是在每次 `docker exec` 用 `-e` 覆盖代理：

```
http_proxy/https_proxy/HTTP_PROXY/HTTPS_PROXY/ALL_PROXY
  → http://host.docker.internal:17890
```

手写 `docker exec`（不经 MCP）时自己带上同样的 `-e`，或用：

```powershell
docker exec `
  -e http_proxy=http://host.docker.internal:17890 `
  -e https_proxy=http://host.docker.internal:17890 `
  -e HTTP_PROXY=http://host.docker.internal:17890 `
  -e HTTPS_PROXY=http://host.docker.internal:17890 `
  kali-tools curl -I https://www.baidu.com
```

换代理端口（如 FlClash 7890）只改 `KALI_DOCKER_HTTP_PROXY` 即可，不必 `docker commit`。

## MCP 工具

- `kali_healthcheck()`：Docker 与容器健康检查
- `kali_tool_catalog(category="")`：目录、参数、风险和安装定义（当前 45 个目录项）
- `kali_installed_tools(names=[])`：探测命令是否在 Kali 中安装
- `kali_run(tool, parameters, timeout_seconds=120, input_text=None)`：执行目录中的工具
- `kali_upload(local_path, remote_path)`：上传工作区输入到受限容器目录
- `kali_download(remote_path, local_path)`：下载分析产物到工作区输出目录
- `kali_asset_decide(assets_json, owned_domains=[], mode="balanced")`：离线归属分层、确定性排序和下一步行动规划

`asset_decision.py` 同时提供 JSON/JSONL CLI：

```powershell
python tools/skills/mcp/KaliDockerMCP/asset_decision.py `
  --input assets.jsonl --owned-domain example.com --output decision.json --pretty
```

新增的非重复资产情报工具包括 `bbot_scan`、`naabu_scan`、`whatweb_fingerprint`、`uncover_search`、`gowitness_screenshot`、`arjun_params`、`asnmap_enum`。当前 `kali-tools` 容器已安装并验证这些二进制；可用 `kali_installed_tools` 复核。

`kali_run` 不把参数拼接到宿主 shell，而是构造成 Docker `exec` 的 argv。`flags` 可以是 shell-like 字符串或字符串数组，但不会由宿主 shell 解释。`shell_exec`、`python_exec`、Metasploit exploit、Hydra、John、Hashcat 和 Weevely 默认阻止，只有显式设置高风险环境变量才可运行。

## 本地测试

```powershell
uv run --project tools/skills/mcp/KaliDockerMCP python -c `
  "import sys; sys.path.insert(0, 'tools/skills/mcp/KaliDockerMCP'); import kali_docker_mcp as m; print(m.kali_healthcheck())"
```

如果容器是从干净的 `kalilinux/kali-rolling` 重新创建，可在容器内重新执行 `install_recon_additions.sh`；该脚本固定 BBOT/ASNMap 版本并使用独立 venv。

容器必须已经运行，例如：

```powershell
docker ps --filter name=kali-tools
```
