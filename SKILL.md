---
name: pov-drama-forge
description: Universal Agent-native AI short-video screenplay engine (3 Tracks x 7 Modes A-G: Payoff/POV, Healing/Emotion, Visual Pop-Science/Wisdom) with Adversarial Red-Team Role-Play critic, programmatic retention/AI-readiness linter, surgical shot patcher, and 7-file production exporter.
---

# POV-Drama-Forge Skill（v0.8.0）

When the user wants to plan, write, polish, or export an AI short video / short drama script (for Seedance, Kling, OiiOii, LibTV, Veo, or Sora), follow this exact industrial workflow — **with built-in multi-round Adversarial Red-Team Role-Play AND all 6 million-view craft laws ALWAYS ON automatically (audio breathing space, 70/30 anti-recitation conversational dialogue, realistic antagonist motivation, 3-second A/B hook variants, low-friction comment bait, and account-level signature motif)**:

## Step 1: Let the User Pick the Track & Mode (3 Tracks × 7 Modes A–G)
Never silently force every topic into one genre! Inspect the user's request and either confirm the clearly requested mode or present the 3 core tracks cleanly so the user chooses what they want to make:

- **赛道 1 · 爽感反转 (`payoff`)**：
  - `F` **沉浸式第一人称抉择 POV 爽剧**（60–165s，9:16）：纯电影感第一人称视角、零穿越零游戏UI、即时收割+打脸反应镜、波浪节奏。
  - `A` **极速强反转轻喜剧**（20–35s，9:16）：单场景死锁、0秒冲突、尾段神反转+0.5s喜剧滑跪定格。
  - `C` **强人设连载情景喜剧**（75–150s，16:9）：极致反差主角、高频吐槽花字、切镜变装/实力反杀。
- **赛道 2 · 治愈情感 (`emotion`)**：
  - `B` **3D 治愈萌宠漫剧**（35–55s，9:16）：皮克斯风、固定配饰锚点、冷暖情绪弧、具象善意解围+暖心信物闭环（严禁打脸戾气）。
  - `D` **荒诞脑洞 + 情感一刀短片**（75–165s，1:1）：写实×荒诞0秒并置、黑色幽默藏刀、核心旧物尾段双重反转。
- **赛道 3 · 知识科普 (`knowledge`)**：
  - `G` **视觉化硬核科普短视频**（45–95s，9:16）：0秒反常识疑问/数字钩子、一镜一3D具象视觉类比、剥洋葱顿悟Aha瞬间、严禁AI生乱码图表。
  - `E` **大佬/导师金句情景短剧**（30–50s，16:9）：0秒带数字反常识铁律、双人情景互动+倾听者微表情反应、收藏级尾句。

Use `pov-drama-forge recommend --topic "<topic>" --json` (or MCP `recommend_mode`) to check keywords and surface the track menu.

## Step 2: Generate a Mode-Specific Blueprint
```bash
pov-drama-forge blueprint --topic "<topic>" --mode <A-G> --tool seedance --out blueprint.json --json
```
Read `system_prompt`, `task_prompt`, `mode_spec.structural_locks`, and `constraints` carefully. Each mode has its own anti-flatness rules and zero cross-genre contamination.

## Step 3 & 4 (Built-In Mandatory): Automatic ≥ 2-Round 正反角色扮演构思 + Programmatic Lint Loop
**NEVER deliver a first draft to the user, and NEVER wait for the user to ask for critique!** Every single script in any mode (`A–G`) MUST automatically go through at least **2 full internal Adversarial Red-Team Role-Play rounds** before finalizing `script.json`:
1. **Round 1（正方初稿 → 反方「刷走党观众 + 毒舌总编剧」狠批 → 正方重构）**：Attack your own draft ruthlessly on 0–3s hook, payoff/emotion/aha delivery, pacing flatness, and preachy tone; rewrite the weak shots.
2. **Round 2（二轮稿 → 反方「毒舌总编剧 + AI生片制片人」排雷 → 正方定稿）**：Attack spoken rhythm, lip-sync CPS, character outfit/face drift, text-in-image glitches, and callback closure; polish to final draft.
3. **Mandatory Audit Trail**: Log both rounds' concrete `attack` and `fix_applied` inside `production_notes.redteam_revisions` (scripts with `< 2` genuine rounds fail the `MISSING_REDTEAM_PASS` linter check!).
4. Run `pov-drama-forge retime script.json --auto-fit --in-place` and `pov-drama-forge lint script.json` until `passed == true`, `0 errors`, and score `>= 95 (Grade S)`.

## Step 5: Export All 7 Production Deliverables
```bash
pov-drama-forge export script.json --out ./output --json
```
This also writes `./output/jimeng/`, a 即梦 project whose `shots/E01.md` `## S01` sections are paste-ready Seedance 2.5 multi-shot prompts (fill `segments` in the script so hooks and reveals get their own segments). Deliverables include the concise 1-page human screenwriter review copy (`review.md`), full production script (`script.md`), tool-tailored `prompts.txt`, `manifest.json`, `storyboard.csv`, CapCut `subtitles.srt`, and `edit_cues.md`.
