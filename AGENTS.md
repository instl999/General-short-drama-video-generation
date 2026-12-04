# AGENTS.md — Universal Agent Guide for POV-Drama-Forge

This repository (`pov-drama-forge`) is a zero-dependency Python 3.9+ screenplay engine, programmatic retention & satisfaction linter, multi-format exporter, and native MCP server specialized for **First-Person High-Immersion POV** AI short-drama video production.

> CLI commands support both `pov-drama-forge` (primary) and `drama-forge` (backward-compatible alias).

## Quick Commands for Any Coding Agent

```bash
# 1. Inspect the 6 viral AI short-drama modes (Mode F First-Person POV default) & 6 AI video tool profiles
pov-drama-forge modes --json

# 2. Auto-recommend the best mode for a rough topic (defaults to Mode F for POV stories)
pov-drama-forge recommend --topic "1977到2023普通人抓住时代风口" --json

# 3. Generate a zero-API-key blueprint (POV structural locks + rules + JSON schema + skeleton)
pov-drama-forge blueprint --topic "1977到2023普通人抓住时代风口" --mode F --tool seedance --json

# 4. Programmatically lint a generated script JSON (exits 0 on pass, 1 on fail)
pov-drama-forge lint examples/life_sim_1977_2023_demo.json --json

# 5. Surgical post-edit tools: auto-fit CPS timeline, patch a shot, or extract a series asset bible
pov-drama-forge retime examples/life_sim_1977_2023_demo.json --auto-fit --json
pov-drama-forge bible examples/life_sim_1977_2023_demo.json --json

# 6. Export all 7 production files (script.md, review.md, prompts.txt, manifest.json, storyboard.csv, subtitles.srt, edit_cues.md)
pov-drama-forge export examples/life_sim_1977_2023_demo.json --out ./output --json

# 7. Start the zero-dependency stdio MCP server
pov-drama-forge mcp
```

## Architecture Overview
- `src/drama_forge/modes.py`: 6 viral modes (`F` First-Person POV highest-priority default, plus `A`–`E`) and 6 AI video tool profiles (`seedance`, `kling`, `oiioii`, `libtv`, `veo`, `sora`).
- `src/drama_forge/schema.py`: `SCRIPT_JSON_SCHEMA` (with `meaning_core` underwater constructive theme support) and `create_blueprint(...)`.
- `src/drama_forge/prompts.py`: Dynamic System Prompt & Task Prompt compiler with **4 Structural Satisfaction Locks** (instant payoff + mocker reaction shots, physical spring-compression actions, wave pacing, tactile prop progression ladder) and zero-preachy `Show, Don't Preach` rules.
- `src/drama_forge/linter.py`: Deterministic 0–100 retention, payoff, & AI-video production linter (CPS lip-sync limits, timeline continuity, 0s hook, `PREACHY_CLICHE`, `LOW_PAYOFF_DENSITY`, `DELAYED_PAYOFF_ONLY`, `MONOTONOUS_DURATION_RHYTHM`, `CONSISTENCY_ANCHOR_DRIFT`, `REPETITIVE_SHOT_PATTERN`, AI glitch landmines).
- `src/drama_forge/editor.py`: Surgical script helpers (`retime_shots`, `patch_shot`, `extract_series_bible`).
- `src/drama_forge/exporter.py`: Compiles script JSON to 7 deliverables: `script.md`, `review.md` (clean human screenwriter copy), tool-tailored `prompts.txt`, `manifest.json`, `storyboard.csv`, `subtitles.srt`, and `edit_cues.md`.
- `src/drama_forge/mcp_server.py`: Zero-dependency JSON-RPC 2.0 MCP server over `stdio` exposing 9 tools.
- `src/drama_forge/generator.py`: Optional standalone OpenAI-compatible API generator with auto-lint repair loop.

## Running Tests
```bash
python3 -m unittest discover -s tests -v
```

## Contribution Rules
- Keep runtime dependencies strictly at **zero** (Python 3.9+ standard library only) so any agent environment can run `pov-drama-forge` without dependency failures.
- All CLI subcommands must preserve `--json` machine-readable output.
