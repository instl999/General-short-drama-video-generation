# AGENTS.md — Universal Agent Guide for POV-Drama-Forge (`v0.9.0`)

This repository (`pov-drama-forge`) is a zero-dependency Python 3.9+ screenplay engine covering **3 Core Tracks × 7 Pre-Tuned Modes (`A–G`)**, with a **Built-In Mandatory Multi-Round Adversarial Red-Team Role-Play Pipeline (default ON, ≥ 2 rounds automatically)**, **6 director-level craft gates** (`AUDIO_BREATHING_DEFICIT`, `RECITATION_TONE_OVERUSE`, `MISSING_HOOK_VARIANTS`, `MISSING_COMMENT_BAIT`, realistic antagonist motivation, and `signature_motif` IP continuity), programmatic retention & AI-readiness linter, surgical post-editor, 7-format exporter, and native 11-tool MCP server.

> CLI commands support both `pov-drama-forge` (primary) and `drama-forge` (backward-compatible alias).

## 3 Tracks × 7 Modes Overview
- **Track 1 `payoff`（爽感反转赛道）**: `F` First-Person POV Cinema | `A` Rapid-Twist Micro-Comedy | `C` Character-Driven Episodic Sitcom
- **Track 2 `emotion`（治愈情感赛道）**: `B` 3D Cozy Healing Pet Drama | `D` Absurd Sci-Fi / Concept Emotional Film
- **Track 3 `knowledge`（知识科普赛道）**: `G` Visual Pop-Science & Explainer Cinema | `E` Mentor Wisdom Vignette

## Quick Commands for Any Coding Agent

Without `pip install -e .`, replace `pov-drama-forge` with `PYTHONPATH=src python3 -m drama_forge` in every command below.

```bash
# 0. Fresh clone: one command checks everything (Python 3.9+, writable output/, full self-test)
PYTHONPATH=src python3 -m drama_forge doctor

# 1. Inspect all 3 tracks x 7 modes (A-G) & 6 AI video tool profiles
pov-drama-forge modes --json

# 2. Interactive selector wizard (Track -> Mode -> Topic -> Tool)
pov-drama-forge create

# 3. Auto-recommend track & mode (with full selector menu if topic is open-ended)
pov-drama-forge recommend --topic "为什么熬夜放不下手机 多巴胺科普" --json

# 4. Generate a zero-API-key blueprint tailored to the chosen mode
pov-drama-forge blueprint --topic "为什么熬夜放不下手机" --mode G --tool seedance --json

# 5. Programmatic lint + Adversarial 3-Persona Red-Team Role-Play critique
pov-drama-forge lint examples/life_sim_1977_2023_demo.json --json
pov-drama-forge critique examples/life_sim_1977_2023_demo.json --json

# 6. Surgical post-edit tools: auto-fit CPS timeline, patch a shot, extract series bible
pov-drama-forge retime script.json --auto-fit --in-place
pov-drama-forge patch script.json --shot 3 --set '{"dialogue": "新台词"}' --in-place
pov-drama-forge bible script.json --out series_bible.json

# 7. Export all 7 production files (including concise 1-page review.md)
pov-drama-forge export script.json --out ./output --json

# 7a. Select, don't veto: three candidates ranked blind among reference transcripts by three fresh readers
pov-drama-forge select prompt c1.json c2.json c3.json --out work/select --round 1
pov-drama-forge select record work/select/select_r1_key.json --answer a1.json --answer a2.json --answer a3.json

# 7b. Fresh-reader gates: check refuses a folder without a selection record and current gate records
pov-drama-forge gate prompt cold script.json      # also: opening, room, lines
pov-drama-forge gate record cold script.json --answer answer.json
pov-drama-forge gate record room script.json --answer r1.json --answer r2.json --answer r3.json
pov-drama-forge gate status script.json --json

# 8. Start the zero-dependency 11-tool stdio MCP server
pov-drama-forge mcp
```

## Architecture Overview
- `src/drama_forge/modes.py`: 3 Tracks (`TRACKS`), 7 Modes (`MODES` A–G, each with isolated `structural_locks`, `redteam_attack_angles`, and `example_premises`), and 6 AI tool profiles.
- `src/drama_forge/prompts.py`: Track & mode-aware System/Task prompt compiler (zero cross-genre contamination).
- `src/drama_forge/linter.py`: Deterministic 0–100 retention, AI-readiness & mode-scoped quality linter (`LOW_PAYOFF_DENSITY`, `DELAYED_PAYOFF_ONLY`, `GAME_UI_POLLUTION`, `MISSING_HEALING_ARC`, `TONE_MISMATCH_HARSH`, `MISSING_EMOTIONAL_CALLBACK`, `LOW_HOOK_CONCRETENESS`, `MONOLOGUE_FATIGUE`, `WEAK_SCIENCE_HOOK`, `TEXT_IN_IMAGE_RISK`, `MISSING_AHA_PAYOFF`, `MONOTONOUS_DURATION_RHYTHM`, `PREACHY_CLICHE`, etc.).
- `src/drama_forge/critic.py`: Adversarial 3-Persona Red-Team Role-Play critic engine (`critique_script`).
- `src/drama_forge/editor.py`: Surgical helpers (`retime_shots`, `patch_shot`, `extract_series_bible`).
- `src/drama_forge/jimeng.py`: 即梦 Seedance 2.5 compiler — packs shots into 4–15 s multi-shot segments (`segments` plan or auto, ≤1 setup per 2.2 s), times them at the drama pace (prompts ask 1.4× everyday, timing trusts ≈4.4 字/秒), writes a jimeng-drama project (`shots/E01.md` sections are the submitted prompts). Reference-sheet templates are built in (`jimeng_templates.py`).
- `src/drama_forge/selection.py`: Blind selection — candidates' spoken lines shuffled among reference transcripts (`refpool/`, kept apart from outside judges' transcripts), ranked by fresh readers on hook / escalation / payoff / aloud / keep_watching; best mean rank wins (`meta.selection`, `selection_log.jsonl`); also the comparative opening test.
- `src/drama_forge/gates.py`: Fresh-reader gates (`cold` listener with a clock/amount table and who-could-know question, `opening` ranked among reference openings, `room` = picture + dialogue read by three directors with 2-of-3 counting, `lines` = every line changed since selection heard alone): blind text (a new addressee or 喂 starts a new turn), fixed questionnaires, mechanical verdicts (`LISTENER_CONTRADICTION`, `LISTENER_LOST`, `LISTENER_CLOCK`, `LISTENER_AMOUNT`, `LISTENER_CANNOT_KNOW`, `GAG_*`, `STORY_*`, `OPENING_BOTTOM`, `ROOM_*`, `LINE_FOR_AUDIENCE`), records hashed into `meta.gates` and appended to `gate_log.jsonl`; after four rounds failed gates become named flaws instead of a give-up.
- Per-blueprint draw (`modes.draw_story_choices`): a random skeleton (`SKELETONS`), 3 devices, 3 reveals and 2 endings in `strategy.draw`; lint `OFF_DRAW`. Opinion / phenomenon topics get `situation_note` and must fill `strategy.situation` (lint `OPINION_NO_SITUATION`).
- `src/drama_forge/modes.py` routing: `recommend` reports `decided_by` (`shape` / `keywords` / `fallback`) and a `tone_note`; long topics can come from `--topic-file`.
- `src/drama_forge/workflow.py`: `doctor` (fresh-environment self-test), `check` (finished-folder + segment timing check), `work start/note/finish/abort` (hidden staging folder per topic; a dead run is retried once with a rephrased topic, then given up cleanly).
- `.claude/skills/drama/SKILL.md`: `/drama <topic>` — topic → finished, linted, exported script in Claude Code.
- `src/drama_forge/exporter.py`: Compiles script JSON to 7 deliverables (`review.md` concise 1-page screenwriter copy, `script.md`, `prompts.txt`, `manifest.json`, `storyboard.csv`, `subtitles.srt`, `edit_cues.md`).
- `src/drama_forge/mcp_server.py`: Zero-dependency JSON-RPC 2.0 MCP server over `stdio` exposing 11 tools.
- `src/drama_forge/generator.py`: Optional standalone OpenAI-compatible API generator with auto-lint repair loop.

## Running Tests
```bash
python3 -m unittest discover -s tests -v
```

## Contribution Rules
- Keep runtime dependencies strictly at **zero** (Python 3.9+ standard library only).
- Every mode must keep isolated structural locks & linter rules so genres never bleed into each other.
- All CLI subcommands must preserve `--json` machine-readable output.
