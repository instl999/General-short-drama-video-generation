# AGENTS.md — Universal Agent Guide for DramaForge

This repository (`drama-forge`) is a zero-dependency Python 3.9+ screenplay engine, programmatic retention & AI-readiness linter, multi-format exporter, and native MCP server for AI short-drama video production.

## Quick Commands for Any Coding Agent

```bash
# 1. Inspect the 5 viral AI short-drama modes & 6 AI video tool profiles
drama-forge modes --json

# 2. Auto-recommend the best mode for a rough topic
drama-forge recommend --topic "打工人以为被裁员结果反转" --json

# 3. Generate a zero-API-key blueprint (rules + constraints + JSON schema + skeleton)
drama-forge blueprint --topic "打工人以为被裁员结果反转" --tool seedance --json

# 4. Programmatically lint a generated script JSON (exits 0 on pass, 1 on fail)
drama-forge lint examples/layoff_twist_demo.json --json

# 5. Export to Markdown, Seedance/Kling batch prompts, CSV, CapCut SRT & edit cues
drama-forge export examples/layoff_twist_demo.json --out ./output --json

# 6. Start the zero-dependency stdio MCP server
drama-forge mcp
```

## Architecture Overview
- `src/drama_forge/modes.py`: 5 viral modes (`A`–`E`) and 6 tool profiles (`seedance`, `kling`, `oiioii`, `libtv`, `veo`, `sora`).
- `src/drama_forge/schema.py`: `SCRIPT_JSON_SCHEMA` and `create_blueprint(...)`.
- `src/drama_forge/prompts.py`: Dynamic System Prompt & Task Prompt compiler.
- `src/drama_forge/linter.py`: Deterministic 0–100 retention & AI-video production linter (CPS lip-sync limits, timeline continuity, 0s hook, character/scene bible integrity, AI glitch landmines).
- `src/drama_forge/exporter.py`: Compiles script JSON to `script.md`, `prompts.txt`, `storyboard.csv`, `subtitles.srt`, and `edit_cues.md`.
- `src/drama_forge/mcp_server.py`: Zero-dependency JSON-RPC 2.0 MCP server over `stdio`.
- `src/drama_forge/generator.py`: Optional standalone OpenAI-compatible API generator with auto-lint repair loop.

## Running Tests
```bash
python3 -m unittest discover -s tests -v
```

## Contribution Rules
- Keep runtime dependencies strictly at **zero** (Python 3.9+ standard library only) so any agent environment can run `drama-forge` without dependency failures.
- All CLI subcommands must preserve `--json` machine-readable output.
