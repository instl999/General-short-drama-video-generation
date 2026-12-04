"""POV-Drama-Forge: Universal Agent-native AI short-video screenplay engine (3 Tracks x 7 Modes A-G)."""

__version__ = "0.9.0"

from drama_forge.critic import critique_script
from drama_forge.editor import extract_series_bible, patch_shot, retime_shots
from drama_forge.exporter import (
    export_all,
    render_edit_cues,
    render_manifest,
    render_markdown,
    render_prompts,
    render_review_copy,
    render_srt,
)
from drama_forge.jimeng import export_jimeng_project, plan_segments
from drama_forge.linter import lint_script
from drama_forge.modes import MODES, TARGET_TOOLS, TRACKS, get_mode, get_track, recommend_mode
from drama_forge.schema import create_blueprint

__all__ = [
    "__version__",
    "TRACKS",
    "MODES",
    "TARGET_TOOLS",
    "get_track",
    "get_mode",
    "recommend_mode",
    "create_blueprint",
    "lint_script",
    "critique_script",
    "retime_shots",
    "patch_shot",
    "extract_series_bible",
    "export_all",
    "export_jimeng_project",
    "plan_segments",
    "render_markdown",
    "render_review_copy",
    "render_prompts",
    "render_manifest",
    "render_srt",
    "render_edit_cues",
]
