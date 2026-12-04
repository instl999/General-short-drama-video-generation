---
name: pov-drama-forge
description: Turn a rough topic, mood, news line or pasted copy into a finished, linted AI short-drama script plus a 即梦 Seedance 2.5 project folder (also Kling/Veo/Sora prompts). Zero dependencies, Python 3.9+.
---

# POV-Drama-Forge（v0.9.0）

The working skill is **`.claude/skills/drama/SKILL.md`**. Follow that file step by step; this page only points to it so agents that look for a root `SKILL.md` land on the same workflow.

Short version:

```bash
PYTHONPATH=src python3 -m drama_forge doctor                      # one-command environment check
PYTHONPATH=src python3 -m drama_forge work start --topic "<topic>" # hidden staging folder, retry/give-up handled
# write script.json from: blueprint --form {gag,skit,story} → lint → retime --auto-fit --tighten → export → check
PYTHONPATH=src python3 -m drama_forge work finish --topic "<topic>" --name <short-name>
```

- Do not ask the user to pick a track or mode: the skill routes the topic itself (mode A–G, form gag / skit / story) and states the angle it took.
- `pip install -e .` is optional; it adds the `pov-drama-forge` / `drama-forge` commands.
