# Jianwei Studio · 见微片场

[简体中文](README.zh-CN.md) is an optional translation. English is canonical if the two differ.

**Turn a science question into an experiment viewers can follow.**

Jianwei Studio is a Codex skill for Chinese science short films and a set of standalone local production tools. One episode plan connects the experiment design, storyboard, narration, sound and subtitles. When you revise a passage, you can find the affected shots and the cuts on either side.

> 同一根绳，变成圆就能多围出一块地吗？

Can the same rope enclose more land if you make it a circle? The [fictional example](skills/jianwei-studio/references/实验示例.md) explores this question in 9 shots. Trace the square on paper, then reshape the rope into a circle. The four corners draw in while the four sides bow out. By the time the narrator says the area has grown by about 27%, viewers know where to look.

## Installation and compatibility

We recommend installing with GitHub CLI inside the target Git project. This example uses Codex. For another tool, replace `codex` with its `--agent` value below. To try Python directly, skip to the [one-minute walkthrough](#one-minute-walkthrough).

```sh
gh skill install stan270/jianwei-studio jianwei-studio --agent codex --scope project
```

Without a version, installation prefers the latest Release and falls back to the latest commit on the default branch when no Release exists. Use `--scope project` for this project only or `--scope user` to install in your home directory for use across projects.

On 2026-12-14, local source installs were tested in six separate Git projects using `gh` 2.102.0. Runtime activation was checked separately.

| Agent | `--agent` | Observed project install path | Tested `gh` install | Runtime activation |
|---|---|---|---|---|
| Claude Code | `claude-code` | `.claude/skills/jianwei-studio/` | `--from-local` passed | Untested |
| Codex | `codex` | `.agents/skills/jianwei-studio/` | `--from-local` passed | 0.177.1 automatically selected the skill and read `SKILL.md` without the prompt naming it |
| Gemini CLI | `gemini-cli` | `.agents/skills/jianwei-studio/` | `--from-local` passed | Untested |
| GitHub Copilot | `github-copilot` | `.agents/skills/jianwei-studio/` | `--from-local` passed | Untested |
| Cursor | `cursor` | `.agents/skills/jianwei-studio/` | `--from-local` passed | Untested |
| OpenCode | `opencode` | `.agents/skills/jianwei-studio/` | `--from-local` passed | Untested |

To install manually, copy the entire [`skills/jianwei-studio/`](skills/jianwei-studio/) folder into the project's `.claude/skills/` or `.agents/skills/` directory as shown above. You can also ask the agent to read [SKILL.md](skills/jianwei-studio/SKILL.md) and its references directly.

## Using Codex

In a project with the skill installed, try this Chinese prompt. It asks for three openings, a shot-by-shot script and narration, and an action that explains the hardest step even on mute.

> 用 $jianwei-studio 做一期《为什么影子有时比人高？》。先给三个开头，选一个最值得拍的，再做逐镜稿和旁白。把最难讲的那一步设计成一个静音也能看懂的动作。

To revise just one passage, specify the base version, the scope of the edit and what must stay. Review a proof with one shot on either side before deciding whether to replace the passage in the full film.

## One-minute walkthrough

Generating a storyboard, sound cues and subtitles requires only Python 3.10 or later. No additional Python packages, accounts or API keys are needed.

From source, run both lines at the repository root. If already installed, enter the skill directory listed above and skip `cd`. Run all subsequent Python commands from the directory containing `SKILL.md`.

```sh
cd skills/jianwei-studio
python3 scripts/film.py plan examples/rope --strict --out work/rope
```

Open `work/rope/执行单.md`. The directory also contains a shot list, fact sheet, recording script, sound cues, frame-timed subtitles and a `timeline.json` for rendering code. The example uses estimated dialogue timing and includes no recordings or finished film.

## Make your own episode

```sh
python3 scripts/film.py new work/shadow --title "为什么影子有时比人高？" --seconds 40 --fps 24
python3 scripts/film.py plan work/shadow
```

Edit `work/shadow/episode.json` to add material and shots, then run `plan` again. Split or merge the nine beats as needed. Once complete, add `--strict` to check the structure.

| Production stage | Tools | Result |
|---|---|---|
| Brief and storyboard | `new`, `plan` | Project directory, production notes, storyboard and timeline |
| Local revisions | `revise`, `diff` | New version, reasons for changes and neighboring shots |
| Picture preparation | `extract`, `preview` | One still per shot and a still preview with shot IDs |
| Checking cuts | `proof` | Clip with sound selected by shot ID |
| Delivery | `export`, `qc` | HD film, phone preview, editing copy, subtitles and file checks |

Video commands require FFmpeg, FFprobe, libx264, libass and an available Chinese font. Run `python3 scripts/film.py doctor` to check the tools. The creator supplies the story, scenes, motion renders, recordings and mix. The program never calls a voice service or publishes work automatically.

## Guides

- The [production handbook](skills/jianwei-studio/references/制作手册.md) covers suspense, experiments, shot sequencing, voice selection and review.
- The [rope experiment](skills/jianwei-studio/references/实验示例.md) shows how to preserve perimeter during the transformation and check the calculation.
- The [operations guide](skills/jianwei-studio/references/工程操作.md) covers fields, commands, delivery specifications and revisions.
- [Blank episode plan](skills/jianwei-studio/assets/episode.json) · [Production notes](skills/jianwei-studio/assets/制作记录.md) · [Completed example](skills/jianwei-studio/examples/rope/episode.json)

## Tests and privacy

```sh
python3 -B -m unittest discover -s tests -v
```

Set `JIANWEI_TEST_MEDIA` to `1` before running the tests to verify previews, export and checks with three seconds of generated media. Set `JIANWEI_TEST_FONT` to choose a font.

The project tracks only explicitly listed files in the tool, documentation and example directories. Keep real productions in separate working directories. Before sharing, inspect episode plans, subtitles, stems and export records, especially media names, licensing notes and unpublished content.

[MIT License](LICENSE)
