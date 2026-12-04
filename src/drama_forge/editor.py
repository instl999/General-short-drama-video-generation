"""Non-destructive script editing utilities: shot patching, timeline retiming, and Series Bible extraction."""

import copy
from typing import Any, Dict, Optional, Tuple

from drama_forge.linter import count_spoken_units, lint_script
from drama_forge.modes import get_mode, get_tool


def retime_shots(
    script: Dict[str, Any],
    auto_fit_dialogue: bool = False,
    target_cps: Optional[float] = None,
) -> Dict[str, Any]:
    """Recompute contiguous start_sec/end_sec across all shots without gaps or overlaps.

    When `auto_fit_dialogue=True`, shots whose spoken dialogue exceeds safe CPS are
    automatically extended (within the tool/mode clip cap) and all subsequent shots shift cleanly.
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
    shots = updated.get("shots") or []
    for idx, shot in enumerate(shots, 1):
        shot["shot_id"] = idx
        orig_dur = float(shot.get("end_sec", 0)) - float(shot.get("start_sec", 0))
        dur = orig_dur if orig_dur > 0 else 3.5

        if auto_fit_dialogue:
            units = count_spoken_units(str(shot.get("dialogue") or ""))
            if units > 0:
                needed = round((units / max(1.0, cps_cap)) * 2) / 2.0  # snap to 0.5s
                dur = max(dur, needed)

        dur = max(min_dur, min(max_dur, round(dur * 2) / 2.0))
        shot["start_sec"] = round(cursor, 2)
        cursor = round(cursor + dur, 2)
        shot["end_sec"] = cursor

    # Keep the writer's target so DURATION_DRIFT can still flag a retime that ran long;
    # only fill it in when the script never had one.
    if "meta" in updated and isinstance(updated["meta"], dict) and not updated["meta"].get("target_duration_sec"):
        updated["meta"]["target_duration_sec"] = round(cursor, 1)
    return updated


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
    for key, val in updates.items():
        if key not in allowed_fields:
            raise ValueError(f"Unsupported shot field '{key}'. Allowed: {sorted(allowed_fields)}")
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
