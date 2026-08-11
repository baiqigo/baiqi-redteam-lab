# Repository map (Baiqi)

Local directory name and GitHub names are aligned on **Baiqi** product repos. Upstream OpenTgtyLab is attribution only — see [SOURCE.md](SOURCE.md).

## Remotes in this checkout

```powershell
git remote -v
# origin        https://github.com/baiqigo/baiqi-redteam-lab.git
# attack-graph  https://github.com/baiqigo/baiqi-attack-graph-rag.git
```

| Remote | Repo | Use |
|---|---|---|
| `origin` | [baiqi-redteam-lab](https://github.com/baiqigo/baiqi-redteam-lab) | Default. Full lab tree, Brain, dashboard, Hunter glue. `git pull` / `git push` here. |
| `attack-graph` | [baiqi-attack-graph-rag](https://github.com/baiqigo/baiqi-attack-graph-rag) | Multi-agent core package. Fetch/compare; publish curated subsets intentionally. |

## Day-to-day

```powershell
# lab work (this tree)
git fetch origin
git switch main                    # tracks origin/main
git switch feat/multi-agent-attack-brain
git push -u origin HEAD            # first push of a feature branch

# inspect multi-agent companion
git fetch attack-graph
git log --oneline attack-graph/main -5
```

## Local path

Canonical local folder name:

```text
E:\baiqi-redteam-lab
```

Right now the working tree may still live at `E:\Open-tgtylab` if Windows has the directory locked by an open Claude/terminal session. After closing those handles:

```powershell
powershell -ExecutionPolicy Bypass -File E:\Open-tgtylab\scripts\rename-local-to-baiqi.ps1
```

Then reopen the project from `E:\baiqi-redteam-lab`. Do not keep the upstream directory name long-term.

## What is not renamed (yet)

Python/Go **package import paths** such as `opentgtylab_orchestrator` and `opentgtylab/braind` stay as technical identifiers until a dedicated cutover. Product name, clone URL, and git remotes are Baiqi.
