"""Multi-format production exporter for DramaForge scripts (Markdown, Prompts, CSV, SRT, Edit Cues)."""

import re
import csv
import io
import json
import os
from typing import Any, Dict, List

from drama_forge.linter import count_spoken_units, lint_script
from drama_forge.modes import get_mode, get_tool


def _fmt_mmss(sec: float) -> str:
    total = max(0.0, float(sec))
    mins = int(total // 60)
    secs = total - mins * 60
    if abs(secs - round(secs)) < 0.05:
        return f"{mins:02d}:{int(round(secs)):02d}"
    return f"{mins:02d}:{secs:04.1f}"


def _fmt_srt_time(sec: float) -> str:
    total_ms = int(round(max(0.0, float(sec)) * 1000))
    hours = total_ms // 3_600_000
    rem = total_ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1000
    ms = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def render_markdown(script: Dict[str, Any]) -> str:
    """Render a complete, human-readable industrial AI short-drama screenplay in Markdown."""
    meta = script.get("meta", {})
    strategy = script.get("strategy", {})
    bible = script.get("bible", {})
    shots = script.get("shots", [])
    notes = script.get("production_notes", {})
    report = lint_script(script)

    mode_code = str(meta.get("mode", "A")).upper()
    tool_id = str(meta.get("target_tool", "seedance")).lower()
    mode_name = get_mode(mode_code).name if mode_code in ("A", "B", "C", "D", "E", "F", "G") else mode_code
    tool_name = get_tool(tool_id).name if tool_id in ("seedance", "kling", "oiioii", "libtv", "veo", "sora") else tool_id

    lines: List[str] = []
    lines.append(f"# {meta.get('title', '未命名 AI 短剧')}")
    lines.append("")
    lines.append(
        f"> **模式**：模式 {mode_code}（{mode_name}） | "
        f"**画幅**：`{meta.get('aspect_ratio', '9:16')}` | "
        f"**总时长**：`{report['metrics'].get('total_duration_sec', meta.get('target_duration_sec', 0))}s` | "
        f"**目标工具**：{tool_name} | "
        f"**DramaForge 质检评分**：`{report['score']}/100 ({report['grade']})`"
    )
    lines.append("")

    # Section 1: Strategy
    lines.append("## 一、爆款策划与数据预期卡")
    lines.append(f"- **核心话题**：{meta.get('topic', '')}")
    lines.append(f"- **一句话故事核（Logline）**：{strategy.get('logline', '')}")
    lines.append(f"- **0秒黄金钩子**：{strategy.get('hook_0s', '')}")
    lines.append(f"- **终极反转/情绪核爆**：{strategy.get('twist_or_payoff', '')}")
    mc = strategy.get("meaning_core")
    if isinstance(mc, dict) and (mc.get("underlying_truth") or mc.get("afterglow_for_hard_times")):
        lines.append("- **娱乐糖衣 × 正向内核（初看图一乐，难时想起有光）**：")
        if mc.get("surface_pleasure"):
            lines.append(f"  - 表层娱乐爽点：{mc.get('surface_pleasure')}")
        if mc.get("underlying_truth"):
            lines.append(f"  - 底层正向逻辑：{mc.get('underlying_truth')}")
        if mc.get("afterglow_for_hard_times"):
            lines.append(f"  - 困境回响力量：{mc.get('afterglow_for_hard_times')}")
    lines.append(f"- **二刷彩蛋 / 评论区诱饵**：{strategy.get('rewatch_easter_egg', '')}")
    cb = strategy.get("comment_bait")
    if isinstance(cb, dict) and cb.get("prompt_in_video"):
        lines.append(
            f"- **低门槛评论区互动设计（{cb.get('type', '互动')}）**：{cb.get('prompt_in_video')}（预期评论：{cb.get('expected_comments', '')}）"
        )
    hook_variants = strategy.get("hook_variants") or []
    if hook_variants:
        lines.append("- **前 3 秒 A/B 测流备选开头**：")
        for hv in hook_variants:
            if isinstance(hv, dict) and (hv.get("visual_0_3s") or hv.get("dialogue_0_3s")):
                lines.append(f"  - **{hv.get('angle', '备选')}**：{hv.get('visual_0_3s', '')}｜台词：「{hv.get('dialogue_0_3s', '')}」")
    alt_titles = strategy.get("alt_titles") or []
    if alt_titles:
        lines.append("- **抖音备选标题**：")
        for idx, t in enumerate(alt_titles, 1):
            lines.append(f"  {idx}. `{t}`")
    hashtags = strategy.get("hashtags") or []
    if hashtags:
        lines.append(f"- **推荐标签**：{' '.join(hashtags)}")
    lines.append("")

    # Section 2: Bible
    lines.append("## 二、AI 视觉与听觉一致性圣经（Asset Bible）")
    lines.append(f"- **全局画风与光影锁**：`{bible.get('global_style_lock', '')}`")
    sm = bible.get("signature_motif")
    if isinstance(sm, dict) and any(str(v).strip() for v in sm.values()):
        lines.append(
            f"- **账号级标志性仪式感**：开场「{sm.get('opening_ritual', '')}」｜视听标记「{sm.get('visual_or_audio_mark', '')}」｜尾句「{sm.get('closing_signature', '')}」"
        )
    lines.append("")
    lines.append("### 1. 角色资产锁定卡")
    for ch in bible.get("characters") or []:
        lines.append(f"- **`[{ch.get('id')}]` {ch.get('name')}**（{ch.get('role', '')}）")
        lines.append(f"  - 外貌特征：{ch.get('appearance', '')}")
        lines.append(f"  - 锁定穿搭：{ch.get('outfit_lock', '')}")
        lines.append(f"  - 强视觉锚点：{ch.get('visual_anchor', '')}")
        lines.append(f"  - 音色表演基调：{ch.get('voice_tone', '')}")
        lines.append(f"  - 定妆图 Prompt：`{ch.get('reference_image_prompt', '')}`")
    lines.append("")

    lines.append("### 2. 场景与道具锁定卡")
    for sc in bible.get("scenes") or []:
        lines.append(f"- **`[{sc.get('id')}]` {sc.get('name')}**")
        lines.append(f"  - 空间布局：{sc.get('layout', '')}")
        lines.append(f"  - 光影氛围：{sc.get('lighting', '')}")
        lines.append(f"  - 场景定妆 Prompt：`{sc.get('reference_image_prompt', '')}`")
    for prop in bible.get("key_props") or []:
        lines.append(f"- **核心道具：{prop.get('name')}** — {prop.get('appearance', '')}（作用：{prop.get('story_function', '')}）")
    lines.append("")

    # Section 3: Shot table
    lines.append("## 三、逐秒工业级 AI 分镜脚本")
    lines.append("")
    lines.append("| 镜号 & 时间 | 节拍 | 景别 / 机位 / 运镜 | 具象画面动作与微表情 | 台词（字数/语速）+ 语气 | 音效(SFX) / BGM / 花字 |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for s in shots:
        sid = s.get("shot_id", "")
        t_start = _fmt_mmss(s.get("start_sec", 0))
        t_end = _fmt_mmss(s.get("end_sec", 0))
        dur = max(0.1, round(float(s.get("end_sec", 0)) - float(s.get("start_sec", 0)), 1))
        cam = " / ".join(x for x in [s.get("shot_size", ""), s.get("camera_angle", ""), s.get("camera_movement", "")] if x)
        dlg = str(s.get("dialogue") or "").strip()
        units = count_spoken_units(dlg)
        cps = round(units / dur, 1) if units else 0.0
        speaker = s.get("speaker") or ""
        tone = s.get("dialogue_tone") or ""
        if dlg:
            dlg_cell = f"**{speaker}**`[{tone}]`：“{dlg}”（{units}字 / {cps}字秒）"
        else:
            dlg_cell = "*(无台词)*"
        audio_parts = []
        if s.get("sfx"):
            audio_parts.append(f"**SFX**: {s['sfx']}")
        if s.get("bgm_cue"):
            audio_parts.append(f"**BGM**: {s['bgm_cue']}")
        if s.get("overlay_caption"):
            audio_parts.append(f"**花字**: `{s['overlay_caption']}`")
        audio_cell = "<br>".join(audio_parts)
        action_cell = str(s.get("visual_action", "")).replace("|", "\\|").replace("\n", " ")
        dlg_cell = dlg_cell.replace("|", "\\|").replace("\n", " ")
        lines.append(f"| **Shot {sid}**<br>{t_start}–{t_end} ({dur}s) | {s.get('beat', '')} | {cam} | {action_cell} | {dlg_cell} | {audio_cell} |")
    lines.append("")

    # Section 4: Copy-paste prompts
    lines.append("## 四、AI 生图 & 生视频批量 Prompt 清单")
    lines.append("")
    for s in shots:
        sid = s.get("shot_id", "")
        t_start = _fmt_mmss(s.get("start_sec", 0))
        t_end = _fmt_mmss(s.get("end_sec", 0))
        lines.append(f"### Shot {sid}（{t_start}–{t_end}）")
        lines.append(f"- **首帧生图 Prompt**：`{s.get('image_prompt', '')}`")
        lines.append(f"- **图生视频 / 音画直出 Prompt**：`{s.get('video_prompt', '')}`")
        if s.get("dialogue"):
            lines.append(f"- **对口型台词参考**：{s.get('speaker', '')}（{s.get('dialogue_tone', '')}）：「{s.get('dialogue', '')}」")
        lines.append("")

    # Section 5: Production notes
    lines.append("## 五、防穿帮提示与后期剪辑卡点")
    lines.append("### 防穿帮提示")
    for tip in notes.get("anti_glitch_tips") or []:
        lines.append(f"- {tip}")
    lines.append("")
    lines.append("### 后期剪辑卡点（剪映 / PR）")
    for cue in notes.get("editing_cues") or []:
        lines.append(f"- {cue}")
    lines.append("")
    return "\n".join(lines)


def render_review_copy(script: Dict[str, Any]) -> str:
    """Render a concise, prompt-free 1-page screenplay tailored for fast human screenwriter review."""
    meta = script.get("meta", {})
    strategy = script.get("strategy", {})
    bible = script.get("bible", {})
    shots = script.get("shots", [])
    report = lint_script(script)

    mode_code = str(meta.get("mode", "A")).upper()
    mode_obj = get_mode(mode_code) if mode_code in ("A", "B", "C", "D", "E", "F", "G") else get_mode("A")

    char_names = {}
    for c in (bible.get("characters") or []):
        if isinstance(c, dict):
            cid = str(c.get("id", ""))
            raw_name = str(c.get("name", cid))
            # Strip parenthetical technical notes for clean literary reading
            short_name = raw_name.split("（")[0].split("(")[0].strip() or raw_name
            char_names[cid] = short_name

    scene_names = {
        str(sc.get("id", "")): str(sc.get("name", sc.get("id", "")))
        for sc in (bible.get("scenes") or [])
        if isinstance(sc, dict)
    }

    dur_sec = report["metrics"].get("total_duration_sec", meta.get("target_duration_sec", 0))
    dur_str = f"{int(dur_sec // 60)}分{dur_sec % 60:04.1f}秒" if dur_sec >= 60 else f"{dur_sec:.1f}秒"

    lines: List[str] = [
        f"# {meta.get('title', '未命名短剧')} — 编剧审稿本（极简版）",
        "",
        f"- **类型与规格**：模式 {mode_obj.code}（{mode_obj.name}） | 画幅 `{meta.get('aspect_ratio', '9:16')}` | 约 **{dur_str}**（{len(shots)} 镜）",
        f"- **一句话梗概**：{strategy.get('logline', '')}",
        "",
        "---",
        "",
    ]

    current_scene = None
    for s in shots:
        sid = s.get("shot_id", "")
        sc_id = str(s.get("scene_id") or "")
        if sc_id and sc_id != current_scene:
            current_scene = sc_id
            if lines and lines[-1] != "":
                lines.append("")
            lines.append(f"### {scene_names.get(sc_id, sc_id)}")
            lines.append("")

        t_start = _fmt_mmss(s.get("start_sec", 0))
        t_end = _fmt_mmss(s.get("end_sec", 0))
        action = str(s.get("visual_action") or "").strip()
        bgm = str(s.get("bgm_cue") or "").strip()
        climax_tag = " 【BGM骤停】" if re.search(r"(?<!准备)(?<!即将)(?<!将要)(骤停|戛然而止)", bgm) else ""
        lines.append(f"{sid}. `{t_start}–{t_end}` {action}{climax_tag}")

        dlg = str(s.get("dialogue") or "").strip()
        if dlg:
            sp_raw = str(s.get("speaker") or "")
            sp_label = char_names.get(sp_raw, sp_raw or "旁白")
            if sp_raw and sp_raw not in (s.get("characters") or []):
                src = str(s.get("voice_source") or "").strip()
                sp_label += f"（{src}里）" if src else "（画外）"
            lines.append(f"   **{sp_label}**：“{dlg}”")
        else:
            lines.append("   *(无台词)*")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Optional 3-second A/B hook variants for quick editor/director decision
    hook_variants = strategy.get("hook_variants") or []
    valid_hvs = [h for h in hook_variants if isinstance(h, dict) and (h.get("visual_0_3s") or h.get("dialogue_0_3s"))]
    if valid_hvs:
        lines.append("### 附：前 3 秒 A/B 测流开头备选（投流测完播用）")
        for hv in valid_hvs:
            lines.append(f"- **{hv.get('angle', '备选')}**：{hv.get('visual_0_3s', '')}｜「{hv.get('dialogue_0_3s', '')}」")
        lines.append("")

    # Track-tailored 3 crisp review questions
    lines.append("### 编剧审稿只需看 3 件事（直接标镜号反馈即可）")
    if mode_obj.track == "payoff":
        lines.append("1. **够不够爽**：每次反转/选对后，结果兑现和对方打脸反应的力度够不够？")
    elif mode_obj.track == "emotion":
        skeleton = str(((script.get("strategy") or {}).get("draw") or {}).get("skeleton") or "")
        callback = "旧物回收" if skeleton in ("", "物件回扣") else "最后那个动作"
        lines.append(f"1. **戳不戳心**：情绪铺垫与结尾暖心动作/{callback}够不够自然、有没有硬煽情？")
    else:
        lines.append("1. **够不够抓人**：前 3 秒悬念够不够反常识？原理讲透了吗、结尾有没有“原来如此”的获得感？")
    lines.append("2. **台词顺不顺**：出声念一遍，有没有拗口、像书面语或说教腔的地方？")
    lines.append("3. **节奏快不快**：有没有拖沓发平的段落，或需要拉长留白的镜头？")
    lines.append("")
    return "\n".join(lines)


def render_prompts(script: Dict[str, Any]) -> str:
    """Render a tool-tailored copy-paste prompt sheet ready for Seedance / Kling / OiiOii / Veo / Sora."""
    meta = script.get("meta", {})
    bible = script.get("bible", {})
    shots = script.get("shots", [])
    tool_id = str(meta.get("target_tool", "seedance")).lower()
    tool_obj = get_tool(tool_id) if tool_id in ("seedance", "kling", "oiioii", "libtv", "veo", "sora") else get_tool("seedance")

    out: List[str] = []
    out.append(f"=== DRAMAFORGE BATCH PROMPTS | {meta.get('title', '')} ===")
    out.append(
        f"Mode: {meta.get('mode', 'A')} | Aspect: {meta.get('aspect_ratio', '9:16')} | "
        f"Target Tool: {tool_obj.name} ({tool_obj.id}) | Max Clip: {tool_obj.max_clip_seconds}s"
    )
    out.append("Tool Tips: " + " / ".join(tool_obj.prompt_tips))
    out.append("")
    out.append("--- [0] GLOBAL STYLE LOCK ---")
    out.append(str(bible.get("global_style_lock", "")))
    out.append("")
    out.append("--- [1] CHARACTER REFERENCE PROMPTS ---")
    for ch in bible.get("characters") or []:
        out.append(f"[{ch.get('id')}] {ch.get('name')}:")
        out.append(str(ch.get("reference_image_prompt", "")))
        out.append("")
    out.append("--- [2] SCENE REFERENCE PROMPTS ---")
    for sc in bible.get("scenes") or []:
        out.append(f"[{sc.get('id')}] {sc.get('name')}:")
        out.append(str(sc.get("reference_image_prompt", "")))
        out.append("")
    out.append(f"--- [3] PER-SHOT PROMPTS (OPTIMIZED FOR {tool_obj.name.upper()}) ---")
    for s in shots:
        sid = s.get("shot_id", "")
        dur = round(float(s.get("end_sec", 0)) - float(s.get("start_sec", 0)), 1)
        out.append(f"### SHOT {sid:02d} ({_fmt_mmss(s.get('start_sec', 0))}-{_fmt_mmss(s.get('end_sec', 0))}, {dur}s) | {s.get('beat', '')}")
        out.append(f"IMAGE_PROMPT: {s.get('image_prompt', '')}")
        vid_p = str(s.get("video_prompt", ""))
        if tool_obj.id == "seedance":
            audio_hint = "；".join(x for x in [s.get("sfx", ""), f"台词语气：{s.get('dialogue_tone', '')}" if s.get("dialogue_tone") else ""] if x)
            out.append(f"SEEDANCE_VIDEO_PROMPT: {vid_p}" + (f"（音画参考：{audio_hint}）" if audio_hint else ""))
        elif tool_obj.id == "kling":
            out.append(f"KLING_MOTION_PROMPT: [运镜：{s.get('camera_movement', '固定机位')}] {vid_p}")
        elif tool_obj.id in ("veo", "sora"):
            out.append(f"VIDEO_PROMPT: {vid_p} [Camera: {s.get('shot_size', '')}, {s.get('camera_movement', '')}, aspect {meta.get('aspect_ratio', '9:16')}]")
        else:
            out.append(f"VIDEO_PROMPT: {vid_p}")
        if s.get("dialogue"):
            out.append(f"DIALOGUE ({s.get('speaker', '')} | {s.get('dialogue_tone', '')}): {s.get('dialogue', '')}")
        if s.get("sfx") or s.get("bgm_cue"):
            out.append(f"AUDIO: SFX={s.get('sfx', '')} | BGM={s.get('bgm_cue', '')}")
        out.append("")
    return "\n".join(out)


def render_manifest(script: Dict[str, Any]) -> str:
    """Render a machine-readable manifest.json for ComfyUI / automated AI video pipelines."""
    meta = script.get("meta", {})
    bible = script.get("bible", {})
    shots = script.get("shots", [])
    report = lint_script(script)
    payload = {
        "schema": "drama-forge/manifest@1",
        "meta": meta,
        "lint_score": report["score"],
        "lint_passed": report["passed"],
        "global_style_lock": bible.get("global_style_lock", ""),
        "characters": bible.get("characters", []),
        "scenes": bible.get("scenes", []),
        "shots": [
            {
                "shot_id": s.get("shot_id"),
                "clip_name": f"shot_{int(s.get('shot_id', 0)):02d}",
                "start_sec": s.get("start_sec"),
                "end_sec": s.get("end_sec"),
                "duration_sec": round(float(s.get("end_sec", 0)) - float(s.get("start_sec", 0)), 2),
                "scene_id": s.get("scene_id"),
                "characters": s.get("characters", []),
                "shot_size": s.get("shot_size", ""),
                "camera_movement": s.get("camera_movement", ""),
                "image_prompt": s.get("image_prompt", ""),
                "video_prompt": s.get("video_prompt", ""),
                "speaker": s.get("speaker", ""),
                "dialogue": s.get("dialogue", ""),
                "dialogue_tone": s.get("dialogue_tone", ""),
                "sfx": s.get("sfx", ""),
                "bgm_cue": s.get("bgm_cue", ""),
                "overlay_caption": s.get("overlay_caption", ""),
            }
            for s in shots
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_csv(script: Dict[str, Any]) -> str:
    """Render storyboard CSV importable by Excel / Feishu / Notion / automation pipelines."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "shot_id",
            "start_sec",
            "end_sec",
            "duration_sec",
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
            "spoken_units",
            "sfx",
            "bgm_cue",
            "overlay_caption",
            "image_prompt",
            "video_prompt",
        ]
    )
    for s in script.get("shots") or []:
        dur = round(float(s.get("end_sec", 0)) - float(s.get("start_sec", 0)), 2)
        dlg = str(s.get("dialogue") or "")
        writer.writerow(
            [
                s.get("shot_id", ""),
                s.get("start_sec", 0),
                s.get("end_sec", 0),
                dur,
                s.get("beat", ""),
                s.get("scene_id", ""),
                ",".join(s.get("characters") or []),
                s.get("shot_size", ""),
                s.get("camera_angle", ""),
                s.get("camera_movement", ""),
                s.get("visual_action", ""),
                s.get("speaker", ""),
                s.get("dialogue_tone", ""),
                dlg,
                count_spoken_units(dlg),
                s.get("sfx", ""),
                s.get("bgm_cue", ""),
                s.get("overlay_caption", ""),
                s.get("image_prompt", ""),
                s.get("video_prompt", ""),
            ]
        )
    return buf.getvalue()


def render_srt(script: Dict[str, Any]) -> str:
    """Render timecoded SRT subtitles directly importable into CapCut / JianYing / Premiere."""
    blocks: List[str] = []
    idx = 1
    for s in script.get("shots") or []:
        dlg = str(s.get("dialogue") or "").strip()
        if not dlg:
            continue
        start_ts = _fmt_srt_time(s.get("start_sec", 0))
        end_ts = _fmt_srt_time(s.get("end_sec", 0))
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{dlg}\n")
        idx += 1
    return "\n".join(blocks)


def render_edit_cues(script: Dict[str, Any]) -> str:
    """Render post-production CapCut / JianYing audio, caption, and beat-drop cue sheet."""
    meta = script.get("meta", {})
    notes = script.get("production_notes", {})
    lines = [
        f"# 后期剪辑卡点与音画同步表 — {meta.get('title', '')}",
        "",
        "## 时间轴音画卡点清单",
        "",
        "| 时间点 | 镜号 | 关键音效 (SFX) | BGM 情绪与卡点 | 屏幕花字贴片 |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for s in script.get("shots") or []:
        t_start = _fmt_mmss(s.get("start_sec", 0))
        t_end = _fmt_mmss(s.get("end_sec", 0))
        lines.append(
            f"| {t_start}–{t_end} | Shot {s.get('shot_id', '')} | "
            f"{s.get('sfx', '-') or '-'} | {s.get('bgm_cue', '-') or '-'} | "
            f"{s.get('overlay_caption', '-') or '-'} |"
        )
    lines.append("")
    lines.append("## 核心剪辑实操提示")
    for cue in notes.get("editing_cues") or []:
        lines.append(f"- {cue}")
    lines.append("")
    lines.append("## AI 生片防穿帮提醒")
    for tip in notes.get("anti_glitch_tips") or []:
        lines.append(f"- {tip}")
    lines.append("")
    return "\n".join(lines)


def export_all(script: Dict[str, Any], out_dir: str, jimeng: bool = True) -> Dict[str, str]:
    """Export all 7 production deliverables to `out_dir` and return generated file paths.

    With `jimeng=True` (default) it also writes `out_dir/jimeng/`: a 即梦 project folder whose
    `shots/E01.md` sections are paste-ready Seedance 2.5 multi-shot prompts.
    """
    os.makedirs(out_dir, exist_ok=True)
    files = {
        "script_md": os.path.join(out_dir, "script.md"),
        "review_md": os.path.join(out_dir, "review.md"),
        "prompts_txt": os.path.join(out_dir, "prompts.txt"),
        "manifest_json": os.path.join(out_dir, "manifest.json"),
        "storyboard_csv": os.path.join(out_dir, "storyboard.csv"),
        "subtitles_srt": os.path.join(out_dir, "subtitles.srt"),
        "edit_cues_md": os.path.join(out_dir, "edit_cues.md"),
    }
    contents = {
        "script_md": render_markdown(script),
        "review_md": render_review_copy(script),
        "prompts_txt": render_prompts(script),
        "manifest_json": render_manifest(script),
        "storyboard_csv": render_csv(script),
        "subtitles_srt": render_srt(script),
        "edit_cues_md": render_edit_cues(script),
    }
    for key, path in files.items():
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(contents[key])
    if jimeng:
        from drama_forge.jimeng import export_jimeng_project

        jm_dir = os.path.join(out_dir, "jimeng")
        export_jimeng_project(script, jm_dir)
        files["jimeng_dir"] = jm_dir
        files["jimeng_shots_md"] = os.path.join(jm_dir, "shots", "E01.md")
    return files
