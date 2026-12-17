# 见微片场 · Jianwei Studio

[English](README.md) · 本页为可选中文译本。如有差异，以英文版为准。

**把科学问题拍成一场看得懂的实验。**

一个为中文科普短片设计的 Codex Skill，也是一套可以单独运行的本地制片工具。用一份制作单串起实验设计、分镜、旁白、声音和字幕，改一段时能找到受影响的镜头和前后接缝。

> 同一根绳，变成圆就能多围出一块地吗？

随附的[虚构示例](skills/jianwei-studio/references/实验示例.md)用 9 个镜头演示这道题。先在纸上留下正方形的印迹，再把绳子变成圆。四个角缩了进去，四条边却向外撑开。到这里再说“面积多了约 27%”，观众已经知道该往哪儿看。

## 安装与兼容性

推荐在目标 Git 项目中用 GitHub CLI 安装。以 Codex 为例，其他工具将 `codex` 换成表中的 `--agent` 值。只想用 Python 试跑，可直接看[一分钟跑通](#一分钟跑通)。

```sh
gh skill install stan270/jianwei-studio jianwei-studio --agent codex --scope project
```

不指定版本时优先取最新 Release，暂无 Release 时取默认分支的最新提交。`--scope project` 只装到当前项目，改为 `--scope user` 则装到用户主目录，供多个项目使用。

2026-12-14 使用 `gh` 2.102.0 在六个独立 Git 项目中分别安装本地源码。运行时触发单独验证。

| Agent | `--agent` | 项目级实测落点 | `gh` 安装实测 | 运行时触发 |
|---|---|---|---|---|
| Claude Code | `claude-code` | `.claude/skills/jianwei-studio/` | `--from-local` 通过 | 未验 |
| Codex | `codex` | `.agents/skills/jianwei-studio/` | `--from-local` 通过 | 0.177.1 在提示词未点名时自动选中并读取 `SKILL.md` |
| Gemini CLI | `gemini-cli` | `.agents/skills/jianwei-studio/` | `--from-local` 通过 | 未验 |
| GitHub Copilot | `github-copilot` | `.agents/skills/jianwei-studio/` | `--from-local` 通过 | 未验 |
| Cursor | `cursor` | `.agents/skills/jianwei-studio/` | `--from-local` 通过 | 未验 |
| OpenCode | `opencode` | `.agents/skills/jianwei-studio/` | `--from-local` 通过 | 未验 |

手动安装时，把整个 [`skills/jianwei-studio/`](skills/jianwei-studio/) 文件夹复制到项目的 `.claude/skills/` 或 `.agents/skills/` 下，最终路径见上表。也可以让 Agent 直接读取 [SKILL.md](skills/jianwei-studio/SKILL.md) 及其引用的文件。

## 在 Codex 中使用

在安装了这个 Skill 的项目中，可以这样向 Codex 提问。

> 用 $jianwei-studio 做一期《为什么影子有时比人高？》。先给三个开头，选一个最值得拍的，再做逐镜稿和旁白。把最难讲的那一步设计成一个静音也能看懂的动作。

只想改一个片段时，给出基准版本、要改的范围和要保留的内容。先看前后各带一镜的试片，再决定是否替换全片。

## 一分钟跑通

生成分镜、声音点位和字幕只需 Python 3.10 或以上，无需额外的 Python 包、账号或 API 密钥。

使用源码时，从本仓库根目录执行下面两行。已安装的用户可进入上表对应的 Skill 目录，跳过 `cd`。下文所有 Python 命令都在 `SKILL.md` 所在目录运行。

```sh
cd skills/jianwei-studio
python3 scripts/film.py plan examples/rope --strict --out work/rope
```

打开 `work/rope/执行单.md`。目录中还有分镜表、事实表、录音稿、声音点位、逐帧字幕与可供渲染代码读取的 `timeline.json`。示例台词按估时编排，不含录音和成片。

## 自己做一期

```sh
python3 scripts/film.py new work/shadow --title "为什么影子有时比人高？" --seconds 40 --fps 24
python3 scripts/film.py plan work/shadow
```

编辑 `work/shadow/episode.json` 补充材料和镜头，重新运行 `plan`。九个节拍可以拆分或合并。补齐后加 `--strict` 做结构检查。

| 制作阶段 | 工具 | 结果 |
|---|---|---|
| 开题与分镜 | `new`、`plan` | 项目目录、制作记录、分镜和时间线 |
| 局部返修 | `revise`、`diff` | 新版本、变化原因和相邻镜头 |
| 准备画面 | `extract`、`preview` | 每镜样帧、带镜号的静帧预演 |
| 检查接缝 | `proof` | 根据镜号截取的带声段落 |
| 成片交付 | `export`、`qc` | 高清、手机预览、剪辑版、字幕和文件检查 |

视频命令需 FFmpeg、FFprobe、libx264、libass 和可用的中文字体。运行 `python3 scripts/film.py doctor` 检查工具。故事、场景、动态渲染、录音与混音由创作者完成。程序不会自动调用配音服务或发布作品。

## 读手册

- [制作手册](skills/jianwei-studio/references/制作手册.md) 介绍怎样找悬念、做实验、排镜头、选声与复盘。
- [同一根绳的实验](skills/jianwei-studio/references/实验示例.md) 展示如何让绳圈变形时保持周长，以及怎样复算结果。
- [工程操作](skills/jianwei-studio/references/工程操作.md) 包含字段说明、命令示例、交付规格与返修方式。
- [空白制作单](skills/jianwei-studio/assets/episode.json) · [制作记录](skills/jianwei-studio/assets/制作记录.md) · [填好的示例](skills/jianwei-studio/examples/rope/episode.json)

## 测试与隐私

```sh
python3 -B -m unittest discover -s tests -v
```

把环境变量 `JIANWEI_TEST_MEDIA` 设为 `1` 再执行测试，可用程序生成的三秒素材验证预演、导出和检查。若要指定字体，可设置 `JIANWEI_TEST_FONT`。

项目只跟踪工具、文档和示例目录中明确列出的文件。请将真实项目放在独立工作目录中。分享前检查制作单、字幕、分轨和导出记录，尤其是素材名称、授权备注与未发布内容。

[MIT License](LICENSE)
