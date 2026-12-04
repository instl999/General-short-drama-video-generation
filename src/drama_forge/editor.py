"""Non-destructive script editing utilities: shot patching, timeline retiming, and Series Bible extraction."""

import copy
import math
from typing import Any, Dict, Optional, Tuple

from drama_forge.linter import count_spoken_units, lint_script
from drama_forge.modes import get_mode, get_tool

STORY_BREATH_SEC = 0.5  # extra air per spoken setup in story-length films


def retime_shots(
    script: Dict[str, Any],
    auto_fit_dialogue: bool = False,
    target_cps: Optional[float] = None,
    tighten: bool = False,
) -> Dict[str, Any]:
    """Recompute contiguous start_sec/end_sec across all shots without gaps or overlaps.

    When `auto_fit_dialogue=True`, shots whose spoken dialogue exceeds safe CPS are
    automatically extended (within the tool/mode clip cap) and all subsequent shots shift cleanly.
    With `tighten=True`, every talking shot is set to
    exactly its line at the trusted pace (never under 2.2 s): the reference shorts cut on the change of speaker.
    """
    updated = copy.deepcopy(script)
    meta = updated.get("meta") or {}
    mode = get_mode(str(meta.get("mode", "A")))
    tool = get_tool(str(meta.get("target_tool", "seedance")))

    from drama_forge.prompts import effective_cps

    # The tool's real speaking rate wins over the mode's pace (即梦 reads ~3.5 字/秒 at most).
    cps_cap = float(target_cps or effective_cps(mode, tool))
    min_dur = mode.shot_duration_range[0]
    max_dur = min(mode.shot_duration_range[1], float(tool.max_clip_seconds))

    cursor = 0.0
    story = str((updated.get("meta") or {}).get("form") or "") == "story"
    shots = updated.get("shots") or []
    for idx, shot in enumerate(shots, 1):
        shot["shot_id"] = idx
        orig_dur = float(shot.get("end_sec", 0)) - float(shot.get("start_sec", 0))
        dur = orig_dur if orig_dur > 0 else 3.5

        if auto_fit_dialogue:
            units = count_spoken_units(str(shot.get("dialogue") or ""))
            if units > 0:
                needed = math.ceil((units / max(1.0, cps_cap)) * 2 - 1e-9) / 2.0  # round UP to 0.5 s
                dur = max(dur, needed)
                if tighten:
                    # exactly what the line needs at the drama's pace, on a 0.1 s grid: setups vary with their lines.
                    # 4.4 字/秒 is already slower than the 5.2–5.8 the references deliver; that slack is the breath.
                    # Story-length films breathe more between lines (reference stories: 130–185 字/分钟).
                    need = units / max(1.0, cps_cap) + (STORY_BREATH_SEC if story else 0.0)
                    dur = max(2.2, math.ceil(need * 10 - 1e-9) / 10.0)
            elif tighten:
                dur = max(2.2, dur)  # silent setups too: the segment rule counts every setup at ≥ 2.2 s

        # 0.1 s grid: a plain retime (and every patch) keeps the writer's / --tighten timings instead of snapping to 0.5 s
        grid = 10.0
        dur = max(min_dur, min(max_dur, math.ceil(dur * grid - 1e-9) / grid))
        shot["start_sec"] = round(cursor, 2)
        cursor = round(cursor + dur, 2)
        shot["end_sec"] = cursor

    # Keep the writer's target so DURATION_DRIFT can still flag a retime that ran long; --tighten defines
    # the length from the lines, so it sets the target to what it produced.
    if "meta" in updated and isinstance(updated["meta"], dict) and (tighten or not updated["meta"].get("target_duration_sec")):
        updated["meta"]["target_duration_sec"] = round(cursor, 1)
    return updated


def cut_shot(script: Dict[str, Any], shot_id: int) -> Dict[str, Any]:
    """Cut one beat: remove the shot, renumber the rest, and keep `segments` and the shot numbers in
    `production_notes.editing_cues` pointing at the same shots (a cue only about the cut shot goes with it)."""
    import re

    updated = copy.deepcopy(script)
    shots = updated.get("shots") or []
    ids = [int(s.get("shot_id") or i) for i, s in enumerate(shots, 1)]
    if shot_id not in ids:
        raise ValueError(f"no shot {shot_id}")
    pos = ids.index(shot_id)
    del shots[pos]

    def new_id(old: int) -> Optional[int]:
        if old == shot_id:
            return None
        return old - 1 if old > shot_id else old

    segs = []
    for seg in updated.get("segments") or []:
        if not isinstance(seg, dict):
            continue
        keep = [n for n in (new_id(int(x)) for x in seg.get("shot_ids") or []) if n is not None]
        if keep:
            segs.append(dict(seg, shot_ids=keep))
    if updated.get("segments") is not None:
        for k, seg in enumerate(segs, 1):
            seg["segment_id"] = k
        updated["segments"] = segs
    notes = updated.get("production_notes")
    if isinstance(notes, dict) and isinstance(notes.get("editing_cues"), list):
        pat = re.compile(r"(Shot\s*|第\s*|镜头\s*)(\d+)(\s*镜)?", re.I)
        cues = []
        for cue in notes["editing_cues"]:
            text = str(cue)
            nums = [int(m.group(2)) for m in pat.finditer(text)]
            if nums and all(n == shot_id for n in nums):
                continue
            cues.append(pat.sub(lambda m: f"{m.group(1)}{new_id(int(m.group(2))) or int(m.group(2))}{m.group(3) or ''}", text))
        notes["editing_cues"] = cues
    return retime_shots(updated)


def patch_shot(
    script: Dict[str, Any],
    shot_id: int,
    updates: Dict[str, Any],
    auto_retime: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Surgically update one shot by `shot_id`, optionally retime, and return `(updated_script, lint_report)`."""
    updated = copy.deepcopy(script)
    shots = updated.get("shots") or []
    target = None
    for s in shots:
        if int(s.get("shot_id", -1)) == int(shot_id):
            target = s
            break
    if target is None:
        raise ValueError(f"Shot {shot_id} not found in script (available: 1..{len(shots)}).")

    allowed_fields = {
        "start_sec",
        "end_sec",
        "beat",
        "scene_id",
        "characters",
        "shot_size",
        "camera_angle",
        "camera_movement",
        "visual_action",
        "speaker",
        "dialogue_tone",
        "dialogue",
        "sfx",
        "bgm_cue",
        "overlay_caption",
        "voice_source",
        "image_prompt",
        "video_prompt",
    }
    for key in updates:
        if key not in allowed_fields:
            raise ValueError(f"Unsupported shot field '{key}'. Allowed: {sorted(allowed_fields)}")
    # A new visual_action also replaces the old one where image/video prompts quoted it verbatim.
    # Quoted whole, or without its closing punctuation.
    old_action = str(target.get("visual_action") or "").strip()
    new_action = updates.get("visual_action")
    tail = "。.；;，, "
    if old_action and isinstance(new_action, str) and new_action.strip() != old_action:
        for pf in ("image_prompt", "video_prompt"):
            text = str(target.get(pf) or "")
            if pf in updates:
                continue
            if old_action in text:
                target[pf] = text.replace(old_action, new_action.strip())
            elif old_action.rstrip(tail) and old_action.rstrip(tail) in text:
                target[pf] = text.replace(old_action.rstrip(tail), new_action.strip().rstrip(tail))
    for key, val in updates.items():
        target[key] = val

    if auto_retime:
        updated = retime_shots(updated, auto_fit_dialogue=("dialogue" in updates))

    report = lint_script(updated)
    return updated, report


def extract_series_bible(
    script: Dict[str, Any],
    series_name: Optional[str] = None,
    signature_ending: str = "",
) -> Dict[str, Any]:
    """Extract a reusable Series Bible JSON from a validated script for multi-episode IP consistency."""
    meta = script.get("meta") or {}
    bible = script.get("bible") or {}
    strategy = script.get("strategy") or {}

    return {
        "series_name": series_name or meta.get("title", "Untitled Series"),
        "default_mode": meta.get("mode", "F"),
        "default_aspect_ratio": meta.get("aspect_ratio", "9:16"),
        "default_target_tool": meta.get("target_tool", "seedance"),
        "signature_motif": copy.deepcopy(bible.get("signature_motif") or {}),
        "signature_ending": signature_ending or strategy.get("rewatch_easter_egg", ""),
        "hashtags": strategy.get("hashtags") or [],
        "bible": copy.deepcopy(bible),
    }
