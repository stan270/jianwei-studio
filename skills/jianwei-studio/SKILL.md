---
name: jianwei-studio
description: Design visible experiments, storyboards and original narration for Chinese science short films. Plan frame-level timelines, previews, sound and subtitles, check finished films and revise individual passages. Use for short, accessible stories about mathematical derivations, structural principles and counterintuitive phenomena.
license: MIT
---

# Jianwei Studio · 见微片场

First establish whether the task covers topic selection, a shot-by-shot script, a proof, a complete film or a local revision. Follow the project's approved frame dimensions, frame rate, voice, characters and visual conventions. Stop at the requested stage for planning-only tasks. Write narration and dialogue subtitles in Chinese.

## Production workflow

1. Follow the [production handbook](references/制作手册.md) to describe the audience's intuition, the experiment, the conclusion and exceptions. Verify each number's source, units and conditions. Consult new sources and recalculate independently when needed.
2. Find an action that makes sense on mute. Show changes using the same scale and reference object. Test the hardest shot first, then add one shot on either side. For a demonstration, see the [rope experiment](references/实验示例.md) and [sample episode plan](examples/rope/episode.json).
3. Schedule shots, narration and sound events separately on a shared integer-frame timeline. Mark estimates when recordings are unavailable. Once recorded, adjust breath pauses and keep subtitles, readouts and audio tracks replaceable. For a limited revision, save the base version first and list affected material and adjoining cuts.
4. Follow the [operations guide](references/工程操作.md) to run `scripts/film.py` from this skill directory. Maintain an `episode.json` in a separate working directory per episode. Review the generated tables. The general scripts handle scheduling, still previews, video assembly and checks. Create assets, 3D motion, recordings and music separately for each topic.
5. Review muted visuals, audio alone, clips with sound and final output in that order. Watch on the target device. Distinguish measurements, subjective judgments and unverified items. Wait for publication data to test traffic hypotheses.

## Delivery and privacy

Lead with the readable or playable result for this stage. List key times in seconds and source files. Explain the supporting evidence, limits of illustrations, voice source, measured results and constraints. If audio is unavailable, a clearly labeled silent preview is acceptable.

Use assets within project permissions. Verify authorization separately for external submissions, additional costs, processing real people's voices and public release. Demonstrate procedures only with generic examples. Keep personal recordings, account information, real project paths and unpublished material out of shared templates and public repositories.
