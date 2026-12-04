"""JSON Schema and Agent-native blueprint scaffolding for AI short-drama scripts."""

import random
from typing import Any, Dict, Optional

from drama_forge.modes import (
    TRACKS, draw_story_choices, gag_target_for, get_form, get_mode, get_tool, mode_for_draw, recommend_mode,
)
from drama_forge.prompts import build_system_prompt, build_task_prompt, effective_cps

SCRIPT_JSON_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-07/schema",
    "title": "DramaForgeScript",
    "type": "object",
    "required": [
        "meta",
        "strategy",
        "bible",
        "shots",
        "production_notes",
    ],
    "properties": {
        "meta": {
            "type": "object",
            "required": [
                "title",
                "topic",
                "mode",
                "target_duration_sec",
                "aspect_ratio",
                "target_tool",
            ],
            "properties": {
                "title": {"type": "string", "minLength": 2},
                "topic": {"type": "string", "minLength": 2},
                "mode": {"type": "string", "enum": ["A", "B", "C", "D", "E", "F", "G"]},
                "form": {"type": "string", "enum": ["", "gag", "skit", "story"]},
                "target_duration_sec": {"type": "number", "minimum": 15, "maximum": 210},
                "aspect_ratio": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "target_tool": {
                    "type": "string",
                    "enum": ["seedance", "kling", "oiioii", "libtv", "veo", "sora"],
                },
            },
        },
        "strategy": {
            "type": "object",
            "required": [
                "logline",
                "hook_0s",
                "twist_or_payoff",
                "meaning_core",
                "rewatch_easter_egg",
                "alt_titles",
                "hashtags",
            ],
            "properties": {
                "logline": {"type": "string"},
                "hook_0s": {"type": "string"},
                "retention_beats": {"type": "array", "items": {"type": "string"}},
                "twist_or_payoff": {"type": "string"},
                "meaning_core": {
                    "type": "object",
                    "description": "娱乐糖衣 × 正向内核：确保作品初看爽快解压，困境时回想能给观众力量与正向引导",
                    "required": [
                        "surface_pleasure",
                        "underlying_truth",
                        "afterglow_for_hard_times",
                    ],
                    "properties": {
                        "surface_pleasure": {
                            "type": "string",
                            "description": "表层娱乐爽点/笑点/代入感来源",
                        },
                        "underlying_truth": {
                            "type": "string",
                            "description": "剧情选择背后暗含的正确人生逻辑、思维规律或价值内核（严禁生硬说教）",
                        },
                        "afterglow_for_hard_times": {
                            "type": "string",
                            "description": "观众在现实遇到低谷或困难时回想起本片，能借到的一束光或清醒力量",
                        },
                    },
                },
                "rewatch_easter_egg": {"type": "string"},
                "hook_variants": {
                    "type": "array",
                    "description": "前置 3 版前 3 秒 A/B 测流开头备选（冲突直入版 / 结果倒叙版 / 反常识发问版），低成本拉升抖音完播率",
                    "minItems": 2,
                    "items": {
                        "type": "object",
                        "required": ["angle", "visual_0_3s", "dialogue_0_3s"],
                        "properties": {
                            "angle": {"type": "string"},
                            "visual_0_3s": {"type": "string"},
                            "dialogue_0_3s": {"type": "string"},
                            "image_prompt_0_3s": {"type": "string"},
                        },
                    },
                },
                "comment_bait": {
                    "type": "object",
                    "description": "低门槛高互动评论区诱饵（二选一站队 / 考据党抢答 / 痛点共鸣）",
                    "required": ["type", "prompt_in_video", "expected_comments"],
                    "properties": {
                        "type": {"type": "string"},
                        "prompt_in_video": {"type": "string"},
                        "expected_comments": {"type": "string"},
                    },
                },
                "alt_titles": {"type": "array", "items": {"type": "string"}, "minItems": 3},
                "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 2},
            },
        },
        "bible": {
            "type": "object",
            "required": ["global_style_lock", "characters", "scenes"],
            "properties": {
                "global_style_lock": {"type": "string", "minLength": 15},
                "signature_motif": {
                    "type": "object",
                    "description": "账号级标志性仪式感（让观众前1秒无需看头像就能认出你的连载IP）",
                    "properties": {
                        "opening_ritual": {"type": "string"},
                        "visual_or_audio_mark": {"type": "string"},
                        "closing_signature": {"type": "string"},
                    },
                },
                "characters": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": [
                            "id",
                            "name",
                            "appearance",
                            "outfit_lock",
                            "visual_anchor",
                            "voice_tone",
                            "reference_image_prompt",
                        ],
                        "properties": {
                            "id": {"type": "string"},
                            "name": {"type": "string"},
                            "role": {"type": "string"},
                            "appearance": {"type": "string"},
                            "outfit_lock": {"type": "string"},
                            "visual_anchor": {"type": "string"},
                            "voice_tone": {"type": "string"},
                            "voice_brief": {"type": "string", "description": "≤12字音色简述，全片逐字复用（即梦每段首次开口时写入）"},
                            "ref": {"type": "boolean", "description": "是否出参考图；第一人称POV主角、群像、只出声不出镜的角色为 false"},
                            "offscreen": {"type": "boolean", "description": "只出声不出镜（电话、对讲机、画外）；外貌字段可写“不出镜”"},
                            "reference_image_prompt": {"type": "string"},
                        },
                    },
                },
                "scenes": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["id", "name", "layout", "lighting", "reference_image_prompt"],
                        "properties": {
                            "id": {"type": "string"},
                            "name": {"type": "string"},
                            "layout": {"type": "string"},
                            "lighting": {"type": "string"},
                            "ambience": {"type": "string", "description": "室内/室外、时段、天气"},
                            "sound_bed": {"type": "string", "description": "持续底噪（各段逐字一致），如“窗外雨声”“蝉鸣与远处车流”"},
                            "ref": {"type": "boolean"},
                            "reference_image_prompt": {"type": "string"},
                        },
                    },
                },
                "key_props": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["name", "appearance", "story_function"],
                        "properties": {
                            "name": {"type": "string"},
                            "appearance": {"type": "string"},
                            "story_function": {"type": "string"},
                        },
                    },
                },
            },
        },
        "shots": {
            "type": "array",
            "minItems": 4,
            "items": {
                "type": "object",
                "required": [
                    "shot_id",
                    "start_sec",
                    "end_sec",
                    "beat",
                    "scene_id",
                    "characters",
                    "shot_size",
                    "camera_movement",
                    "visual_action",
                    "dialogue",
                    "sfx",
                    "bgm_cue",
                    "image_prompt",
                    "video_prompt",
                ],
                "properties": {
                    "shot_id": {"type": "integer", "minimum": 1},
                    "start_sec": {"type": "number", "minimum": 0},
                    "end_sec": {"type": "number", "exclusiveMinimum": 0},
                    "beat": {"type": "string"},
                    "scene_id": {"type": "string"},
                    "characters": {"type": "array", "items": {"type": "string"}},
                    "shot_size": {"type": "string"},
                    "camera_angle": {"type": "string"},
                    "camera_movement": {"type": "string"},
                    "visual_action": {"type": "string"},
                    "speaker": {"type": "string"},
                    "dialogue_tone": {"type": "string"},
                    "dialogue": {"type": "string"},
                    "sfx": {"type": "string"},
                    "bgm_cue": {"type": "string"},
                    "overlay_caption": {"type": "string"},
                    "voice_source": {"type": "string", "description": "台词从哪个设备里传出（手机、对讲机、广播），画外角色用"},
                    "image_prompt": {"type": "string"},
                    "video_prompt": {"type": "string"},
                },
            },
        },
        "segments": {
            "type": "array",
            "description": "生成段计划：把镜头打包成 4–15 秒的多镜头视频生成（即梦 Seedance 2.5 一次生成一段）",
            "items": {
                "type": "object",
                "required": ["segment_id", "shot_ids"],
                "properties": {
                    "segment_id": {"type": "integer", "minimum": 1},
                    "shot_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                    "function": {"type": "string", "description": "开场钩子/建置/对峙升级/反击/反转/揭示/情绪落点/集尾钩子"},
                    "tier": {"type": "string", "enum": ["蓄", "推", "爆", "收"]},
                    "mood": {"type": "string", "description": "本段光影质感、构图与情绪，一句"},
                },
            },
        },
        "production_notes": {
            "type": "object",
            "required": ["anti_glitch_tips", "editing_cues", "redteam_revisions"],
            "properties": {
                "anti_glitch_tips": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "editing_cues": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                "redteam_revisions": {
                    "type": "array",
                    "description": "内置正反角色扮演多轮对抗打磨记录（每次创作自动执行≥2轮，无需用户手动触发）",
                    "minItems": 2,
                    "items": {
                        "type": "object",
                        "required": ["round", "critic_role", "attack", "fix_applied"],
                        "properties": {
                            "round": {"type": "integer", "minimum": 1},
                            "critic_role": {"type": "string"},
                            "attack": {"type": "string"},
                            "fix_applied": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
}


def create_blueprint(
    topic: str,
    mode: Optional[str] = None,
    duration_sec: Optional[int] = None,
    aspect_ratio: Optional[str] = None,
    target_tool: str = "seedance",
    extra_requirements: str = "",
    series_bible: Optional[Dict[str, Any]] = None,
    form: Optional[str] = None,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Build a complete Agent-native blueprint & prompt contract for a given topic.

    Calling Agents (Claude Code, Antigravity, Codex, Cursor, etc.) can invoke this
    with ZERO external API keys, fill the JSON structure, run `lint_script`, and then
    call `export_all` to compile production-ready assets.

    Optionally pass `series_bible` (produced by `extract_series_bible`) to lock character,
    style, and tone consistency across multi-episode serialized IPs.
    """
    rec = recommend_mode(topic)
    sb = series_bible if isinstance(series_bible, dict) else {}
    chosen_mode_code = (mode or sb.get("default_mode") or rec["recommended_mode"]).strip().upper()
    mode_obj = get_mode(chosen_mode_code)
    tool_obj = get_tool(target_tool or sb.get("default_target_tool") or "seedance")

    # the router's form (and tone note) apply when its mode is the one being written
    same_as_rec = mode_obj.code == rec["recommended_mode"] and not sb.get("default_mode")
    form_id = (form or (rec.get("recommended_form") if same_as_rec else "") or mode_obj.default_form or "").strip().lower()
    form_obj = get_form(form_id) if form_id and form_id != "mode" else None
    if form_obj is not None and form_obj.id == "gag":
        default_dur = gag_target_for(topic)
    else:
        default_dur = form_obj.default_duration if form_obj else mode_obj.default_duration
    target_dur = duration_sec or default_dur
    target_aspect = aspect_ratio or sb.get("default_aspect_ratio") or mode_obj.recommended_aspect
    # a fresh random narrowing of skeleton / device / reveal / ending per blueprint (seed only for tests)
    draw = draw_story_choices(topic, form_obj.id if form_obj else "", random.Random(seed) if seed is not None else None)
    mode_obj = mode_for_draw(mode_obj, draw)

    # Compute recommended shot count assuming ~3.2s avg per shot
    est_shots = max(5, round(target_dur / 3.0))
    beat_schedule = []
    for beat in mode_obj.beats:
        s = round(target_dur * beat.ratio_range[0], 1)
        e = round(target_dur * beat.ratio_range[1], 1)
        beat_schedule.append(
            {
                "beat": beat.name,
                "time_window_sec": [s, e],
                "goal": beat.goal,
            }
        )

    skeleton = {
        "meta": {
            "title": f"《请围绕“{topic}”填写爆款剧名》",
            "topic": topic,
            "mode": mode_obj.code,
            "form": form_obj.id if form_obj else "",
            "target_duration_sec": target_dur,
            "aspect_ratio": target_aspect,
            "target_tool": tool_obj.id,
        },
        "strategy": {
            "skeleton_options": [
                {"engine": "<转折引擎名>", "skeleton": "谁想要什么 → 怎么越来越糟 → 转在哪 → 停在哪个画面"},
                {"engine": "<另一个引擎>", "skeleton": ""},
                {"engine": "<第三个引擎>", "skeleton": ""},
            ],
            "engine": "<选中的引擎名>",
            "draw": draw,
            "skeleton": draw.get("skeleton", ""),
            "ending_shape": f"<从抽到的 {' / '.join(draw['ending_shape'])} 里选一个>",
            "story_device": (f"<从抽到的 {' / '.join(draw['story_device'])} 里选一个>" if draw.get("story_device") else ""),
            "reveal_shape": (f"<从抽到的 {' / '.join(draw['reveal_shape'])} 里选一个>" if draw.get("reveal_shape") else ""),
            "logline": "",
            "hook_0s": "",
            "retention_beats": [b["beat"] for b in beat_schedule],
            "twist_or_payoff": "",
            "meaning_core": {
                "surface_pleasure": "初看让人觉得爽/好笑/高代入感的娱乐壳",
                "underlying_truth": "角色选择背后自然透出的正确道理与底层逻辑（非生硬说教）",
                "afterglow_for_hard_times": "观众日后遇到低谷或困难时，回想本片能获得的正向力量与清醒视角",
            },
            "rewatch_easter_egg": "",
            "hook_variants": [
                {
                    "angle": "版本A · 现场冲突直入（主线默认）",
                    "visual_0_3s": "",
                    "dialogue_0_3s": "",
                    "image_prompt_0_3s": "",
                },
                {
                    "angle": "版本B · 结果倒叙悬念（先闪高潮成果1.5s再切回起点）",
                    "visual_0_3s": "",
                    "dialogue_0_3s": "",
                    "image_prompt_0_3s": "",
                },
                {
                    "angle": "版本C · 反常识发问/痛点直击",
                    "visual_0_3s": "",
                    "dialogue_0_3s": "",
                    "image_prompt_0_3s": "",
                },
            ],
            "comment_bait": {
                "type": "二选一站队 / 考据党抢答",
                "prompt_in_video": "在片中或结尾自然埋设1个让观众忍不住评论区抢答或站队的锚点",
                "expected_comments": "观众大概率会争论或主动科普的内容方向",
            },
            "alt_titles": ["", "", ""],
            "hashtags": ["#AI短剧", "#AIGC", "#即梦AI"],  # topic tags are the writer's to add
        },
        "bible": {
            "global_style_lock": f"{mode_obj.visual_style_default}，{target_aspect}构图，无多余文字水印",
            "signature_motif": {
                "opening_ritual": "每集固定开场仪式动作（如POV低头看手中旧物→抬头直面质疑 / 科普3D透明玻璃沙盘展开）",
                "visual_or_audio_mark": "账号专属标志音效或视觉符号",
                "closing_signature": "每集固定克制收尾句式或定格动作",
            },
            "characters": [
                {
                    "id": "char_a",
                    "name": "主角A",
                    "role": "核心主角",
                    "appearance": "",
                    "outfit_lock": "",
                    "visual_anchor": "",
                    "voice_tone": "",
                    "voice_brief": "",
                    "ref": True,
                    "reference_image_prompt": "",
                },
                {
                    "id": "char_b",
                    "name": "对手/搭档B",
                    "role": "关键配角",
                    "appearance": "",
                    "outfit_lock": "",
                    "visual_anchor": "",
                    "voice_tone": "",
                    "voice_brief": "",
                    "ref": True,
                    "reference_image_prompt": "",
                },
            ],
            "scenes": [
                {
                    "id": "scene_1",
                    "name": "核心主场景",
                    "layout": "",
                    "lighting": "",
                    "ambience": "",
                    "sound_bed": "",
                    "ref": True,
                    "reference_image_prompt": "",
                }
            ],
            "key_props": [
                {
                    "name": "核心反转/情感道具",
                    "appearance": "",
                    "story_function": "",
                }
            ],
        },
        "shots": [
            {
                "shot_id": 1,
                "start_sec": 0.0,
                "end_sec": 3.0,
                "beat": beat_schedule[0]["beat"],
                "scene_id": "scene_1",
                "characters": ["char_a", "char_b"],
                "shot_size": "中近景",
                "camera_angle": "平视/略俯拍",
                "camera_movement": "固定机位微推",
                "visual_action": "",
                "speaker": "char_a",
                "dialogue_tone": "急切/冲突感强",
                "dialogue": "",
                "sfx": "",
                "bgm_cue": "",
                "overlay_caption": "",
                "image_prompt": "",
                "video_prompt": "",
            }
        ],
        "segments": [
            {
                "segment_id": 1,
                "shot_ids": [1],
                "function": "开场钩子",
                "tier": "推",
                "mood": "",
            }
        ],
        "production_notes": {
            "anti_glitch_tips": ["", ""],
            "editing_cues": ["", ""],
            "redteam_revisions": [
                {
                    "round": 1,
                    "critic_role": "刷走党观众 + 毒舌总编剧",
                    "attack": "（内部正反构思第1轮：写出反方打出的最致命痛点）",
                    "fix_applied": "（正方改稿：写出具体镜号如何修改升级）",
                },
                {
                    "round": 2,
                    "critic_role": "毒舌总编剧 + AI生片制片人",
                    "attack": "（内部正反构思第2轮：写出二轮复查出的说教/节奏/穿帮隐患）",
                    "fix_applied": "（正方定稿：写出二轮精修与对口型校准方案）",
                },
            ],
        },
    }

    inherited_bible = sb.get("bible") if isinstance(sb.get("bible"), dict) else None
    if inherited_bible:
        skeleton["bible"] = inherited_bible
        if sb.get("hashtags"):
            skeleton["strategy"]["hashtags"] = list(sb["hashtags"])

    extra_combined = extra_requirements.strip()
    if same_as_rec and rec.get("tone_note"):
        extra_combined = f"{rec['tone_note']}\n{extra_combined}".strip()
    if rec.get("situation_note"):
        skeleton["strategy"]["situation"] = {"want": "<谁此刻想要什么>", "obstacle": "<什么挡着>", "loss": "<做不成丢什么>"}
        extra_combined = f"{rec['situation_note']}\n{extra_combined}".strip()
    if sb.get("series_name"):
        series_note = f"本集属于连载系列《{sb['series_name']}》，必须严格沿用 skeleton.bible 中锁定的角色外貌、服装与全局画风。"
        if sb.get("signature_ending"):
            series_note += f" 系列标志收尾/调性参考：{sb['signature_ending']}"
        extra_combined = f"{series_note}\n{extra_combined}".strip()

    return {
        "workflow": [
            "Step 1: Use the user's Track & Mode if they named one; otherwise pick the best fit yourself (ask only when two tracks fit equally and would be shot very differently), then read `system_prompt`, `task_prompt`, and `constraints` below.",
            "Step 2 (Built-In Multi-Round Adversarial Thinking): Automatically perform >= 2 internal Red-Team Role-Play rounds (Draft -> 3-Persona Critic Attack -> Rewrite -> Round-2 Critic Attack -> Final Polish) BEFORE outputting the final script JSON, and record each round's attack & fix inside `production_notes.redteam_revisions` (never wait for the user to ask for critique!).",
            "Step 3: Run `lint_script` (CLI: `pov-drama-forge lint <file.json>`) + `retime_shots --auto-fit` until `passed == true` (score >= 95 and 0 errors).",
            "Step 4: Run `export_script` (CLI: `pov-drama-forge export <file.json> --out ./output`) to generate the concise 1-page Screenwriter Review Copy (`review.md`) plus all 6 production files.",
        ],
        "recommendation_context": rec,
        "series_bible_applied": bool(inherited_bible),
        "track_spec": TRACKS[mode_obj.track].to_dict(),
        "mode_spec": mode_obj.to_dict(),
        "tool_profile": tool_obj.to_dict(),
        "constraints": {
            "target_duration_sec": target_dur,
            "recommended_shot_count": est_shots,
            "shot_duration_range_sec": list(mode_obj.shot_duration_range),
            "max_scenes": form_obj.max_scenes if form_obj else mode_obj.max_scenes,
            "form": form_obj.to_dict() if form_obj else None,
            "max_chinese_chars_per_sec": effective_cps(mode_obj, tool_obj),
            "beat_schedule": beat_schedule,
        },
        "system_prompt": build_system_prompt(mode_obj, tool_obj, form_obj, draw),
        "task_prompt": build_task_prompt(
            topic=topic,
            mode=mode_obj,
            tool=tool_obj,
            duration_sec=target_dur,
            aspect_ratio=target_aspect,
            beat_schedule=beat_schedule,
            extra_requirements=extra_combined,
            form=form_obj,
        ),
        "skeleton": skeleton,
        "json_schema": SCRIPT_JSON_SCHEMA,
    }
