"""Programmatic retention & AI-video production linter for DramaForge scripts."""

import re
from typing import Any, Dict, List, Tuple

from drama_forge.modes import get_mode, get_tool

# Spoken character matcher: Chinese Han chars + English words/numbers
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+")
_BRACKET_RE = re.compile(r"[\[\(（【][^\]\)）】]*[\]\)）】]")

AI_GLITCH_PATTERNS: List[Tuple[str, str]] = [
    (r"系鞋带|穿针引线|穿针|织毛衣|切菜特写|剥虾", "精细手指交互极易导致AI手部畸变，建议改用中景遮挡或道具结果镜头"),
    (r"多人混战|拳打脚踢|激烈搏斗|摔跤", "多人肢体纠缠易触发AI物理崩坏，建议用正反打/特写/剪辑声效替代"),
    (r"镜子反射|镜中倒影|对着镜子", "镜面双视角映射容易造成AI脸部与动作错位"),
    (r"当场换装|边走边换衣服|脱下外套又穿上", "连续换装过程易穿帮，建议通过切镜直接展示换装后首帧"),
    (r"人群拥挤|百人奔跑|千军万马", "密集清晰人脸易糊脸变形，建议用浅景深虚化背景人群"),
]

ABSTRACT_EMOTION_PATTERNS: List[Tuple[str, str]] = [
    (r"感到(很|非常|十分)?(伤心|悲伤|委屈|生气|开心|震惊|惊讶|绝望)", "避免抽象心理词，请改为具体微表情/动作（如“眼眶泛红、嘴唇微颤、瞳孔骤缩”）"),
    (r"内心(很|非常|十分)?(纠结|挣扎|复杂|感动|崩溃|高兴)", "AI无法直接渲染“内心状态”，请转为可见的肢体或眼神细节"),
    (r"心情(复杂|低落|激动|沉重)", "请把“心情描写”改为具体表情、呼吸节奏或道具动作"),
]

WEAK_HOOK_PATTERNS: List[str] = [
    r"大家好",
    r"欢迎来到",
    r"今天我(们)?来(聊聊|讲讲|说说)",
    r"很久很久以前",
    r"在一个风和日丽",
]

PREACHY_CLICHE_PATTERNS: List[Tuple[str, str]] = [
    (r"这个故事告诉我们", "禁止生硬小学生说教腔，请把正向道理藏在角色选择、镜头线索或自然因果里"),
    (r"由此可见我们(一定要|应该)", "避免公文/鸡汤式说教，让观众通过画面和因果自己悟出道理"),
    (r"做人一定要懂得|人生的真谛就是", "过于直白的说教会劝退观众，请改用具体生活意象无声点题"),
    (r"底层逻辑[①②③④⑤⑥⑦⑧1-9]|人生法则[①②③④⑤⑥⑦⑧1-9]|高认知结算", "严禁在台词或花字中直接喊“底层逻辑/高认知结算”上课式总结，请把道理藏进画面细节里（Show, Don't Preach）"),
]

PAYOFF_REACTION_RE = re.compile(
    r"石化|愣住|呆立|呆若木鸡|瞪大|瞳孔|脱手|掉在|洒了一地|失语|敬畏|弯腰|欠身|求带|"
    r"傻眼|目瞪口呆|拍大腿|大红花|敲锣打鼓|懵逼|变脸|惊呆|彻底服了|后悔|不可置信|掉地上"
)


def count_spoken_units(dialogue: str) -> int:
    """Estimate spoken Chinese-equivalent syllable count for lip-sync pacing checks."""
    if not dialogue:
        return 0
    cleaned = _BRACKET_RE.sub("", dialogue).strip()
    if not cleaned:
        return 0
    cjk_count = len(_CJK_RE.findall(cleaned))
    # Treat each English word/number token as ~1.5 Chinese syllables
    word_tokens = _WORD_RE.findall(cleaned)
    word_units = int(round(len(word_tokens) * 1.5))
    return cjk_count + word_units


def _add_issue(
    issues: List[Dict[str, Any]],
    severity: str,
    code: str,
    message: str,
    location: str = "global",
    suggestion: str = "",
) -> None:
    issues.append(
        {
            "severity": severity,  # "error" | "warning" | "info"
            "code": code,
            "location": location,
            "message": message,
            "suggestion": suggestion,
        }
    )


def lint_script(script: Dict[str, Any]) -> Dict[str, Any]:
    """Audit a DramaForge script JSON for viral retention and AI-video readiness.

    Returns a detailed report with `passed`, `score` (0-100), `summary`, `metrics`,
    and actionable per-shot `issues`.
    """
    issues: List[Dict[str, Any]] = []
    score = 100

    if not isinstance(script, dict):
        return {
            "passed": False,
            "score": 0,
            "error_count": 1,
            "warning_count": 0,
            "metrics": {},
            "issues": [
                {
                    "severity": "error",
                    "code": "INVALID_ROOT",
                    "location": "root",
                    "message": "剧本根节点必须是 JSON 对象。",
                    "suggestion": "请参考 create_blueprint 输出的 json_schema。",
                }
            ],
        }

    # 1. Top-level required blocks
    for section in ("meta", "strategy", "bible", "shots", "production_notes"):
        if section not in script or not script[section]:
            _add_issue(
                issues,
                "error",
                "MISSING_SECTION",
                f"缺少核心模块 `{section}`。",
                location=section,
                suggestion=f"补全 `{section}` 模块，确保可直接用于 AI 生片与后期剪辑。",
            )
            score -= 15

    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    strategy = script.get("strategy") if isinstance(script.get("strategy"), dict) else {}
    bible = script.get("bible") if isinstance(script.get("bible"), dict) else {}
    shots = script.get("shots") if isinstance(script.get("shots"), list) else []
    prod_notes = script.get("production_notes") if isinstance(script.get("production_notes"), dict) else {}

    # Resolve mode & tool
    mode_code = str(meta.get("mode", "A")).upper()
    tool_id = str(meta.get("target_tool", "seedance")).lower()
    try:
        mode = get_mode(mode_code)
    except ValueError:
        _add_issue(
            issues,
            "error",
            "INVALID_MODE",
            f"未知模式 `{mode_code}`，应为 A/B/C/D/E 之一。",
            location="meta.mode",
        )
        mode = get_mode("A")
        score -= 10

    try:
        tool = get_tool(tool_id)
    except ValueError:
        _add_issue(
            issues,
            "warning",
            "UNKNOWN_TOOL",
            f"未知目标工具 `{tool_id}`，将按 seedance 默认规格检查。",
            location="meta.target_tool",
        )
        tool = get_tool("seedance")
        score -= 3

    target_dur = float(meta.get("target_duration_sec") or mode.default_duration)
    aspect_ratio = str(meta.get("aspect_ratio") or mode.recommended_aspect)

    # 2. Strategy checks
    if not strategy.get("hook_0s"):
        _add_issue(issues, "error", "MISSING_HOOK_DESIGN", "strategy.hook_0s 不能为空。", "strategy.hook_0s")
        score -= 8
    if not strategy.get("twist_or_payoff"):
        _add_issue(issues, "error", "MISSING_TWIST", "strategy.twist_or_payoff 不能为空。", "strategy.twist_or_payoff")
        score -= 8

    # Constructive Core ("娱乐糖衣 × 正向内核") check
    meaning_core = strategy.get("meaning_core") if isinstance(strategy.get("meaning_core"), dict) else None
    has_constructive_core = False
    if not meaning_core:
        _add_issue(
            issues,
            "error",
            "MISSING_MEANING_CORE",
            "缺少正向内核定义 `strategy.meaning_core`（禁止产出无营养的空洞流量垃圾）。",
            "strategy.meaning_core",
            "补全 surface_pleasure（表层娱乐爽点）、underlying_truth（底层正向道理）与 afterglow_for_hard_times（困境时回想能给的力量）。",
        )
        score -= 10
    else:
        ut = str(meaning_core.get("underlying_truth") or "").strip()
        af = str(meaning_core.get("afterglow_for_hard_times") or "").strip()
        sp = str(meaning_core.get("surface_pleasure") or "").strip()
        if len(ut) < 8 or len(af) < 8:
            _add_issue(
                issues,
                "error",
                "WEAK_MEANING_CORE",
                "`strategy.meaning_core` 的 `underlying_truth` 或 `afterglow_for_hard_times` 过于敷衍。",
                "strategy.meaning_core",
                "写清本片娱乐外衣下藏着哪条正确人生逻辑，以及观众低谷时想起它能获得什么正向力量。",
            )
            score -= 8
        else:
            has_constructive_core = True
        if not sp:
            _add_issue(
                issues,
                "warning",
                "MISSING_SURFACE_PLEASURE",
                "建议补充 `strategy.meaning_core.surface_pleasure`，明确表层娱乐爽点与代入感来源。",
                "strategy.meaning_core.surface_pleasure",
            )
            score -= 2

    if not strategy.get("rewatch_easter_egg"):
        _add_issue(
            issues,
            "warning",
            "MISSING_EASTER_EGG",
            "未设计二刷彩蛋/评论区诱饵（strategy.rewatch_easter_egg），会损失二刷与互动流量。",
            "strategy.rewatch_easter_egg",
            "在开头或道具细节埋一个前后呼应的小彩蛋。",
        )
        score -= 4

    alt_titles = strategy.get("alt_titles") or []
    if len([t for t in alt_titles if str(t).strip()]) < 3:
        _add_issue(
            issues,
            "warning",
            "FEW_TITLES",
            "建议提供至少 3 个高点击率备选标题用于抖音测流。",
            "strategy.alt_titles",
        )
        score -= 2

    hashtags = strategy.get("hashtags") or []
    if len([h for h in hashtags if str(h).strip()]) < 4:
        _add_issue(
            issues,
            "warning",
            "FEW_HASHTAGS",
            "建议提供至少 4 个精准流量标签（Hashtags）。",
            "strategy.hashtags",
        )
        score -= 2

    # 3. Bible consistency lock checks
    global_style = str(bible.get("global_style_lock") or "").strip()
    if len(global_style) < 12:
        _add_issue(
            issues,
            "error",
            "WEAK_STYLE_LOCK",
            "bible.global_style_lock 过短，无法保证跨镜头画风与光影一致。",
            "bible.global_style_lock",
            "补充画风质感、镜头焦段、光影色调与画幅构图描述。",
        )
        score -= 8

    characters = bible.get("characters") if isinstance(bible.get("characters"), list) else []
    scenes = bible.get("scenes") if isinstance(bible.get("scenes"), list) else []

    char_ids = set()
    for idx, ch in enumerate(characters):
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("id") or "").strip()
        if not cid:
            _add_issue(issues, "error", "MISSING_CHAR_ID", f"第 {idx+1} 个角色缺少 `id`。", f"bible.characters[{idx}]")
            score -= 6
            continue
        char_ids.add(cid)
        for req_f in ("outfit_lock", "visual_anchor", "reference_image_prompt"):
            if not str(ch.get(req_f) or "").strip():
                _add_issue(
                    issues,
                    "error",
                    "INCOMPLETE_CHAR_LOCK",
                    f"角色 `{cid}` 缺少 `{req_f}`，会导致 AI 换脸或换衣穿帮。",
                    f"bible.characters[{cid}].{req_f}",
                )
                score -= 4

    scene_ids = set()
    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or "").strip()
        if not sid:
            _add_issue(issues, "error", "MISSING_SCENE_ID", f"第 {idx+1} 个场景缺少 `id`。", f"bible.scenes[{idx}]")
            score -= 5
            continue
        scene_ids.add(sid)
        if not str(sc.get("lighting") or "").strip():
            _add_issue(
                issues,
                "warning",
                "MISSING_SCENE_LIGHTING",
                f"场景 `{sid}` 缺少 `lighting` 光影定义。",
                f"bible.scenes[{sid}].lighting",
            )
            score -= 2

    if len(scenes) > mode.max_scenes:
        _add_issue(
            issues,
            "error",
            "TOO_MANY_SCENES",
            f"模式 {mode.code}（{mode.name}）限制最多 {mode.max_scenes} 个场景，当前定义了 {len(scenes)} 个场景。",
            "bible.scenes",
            "合并多余场景以保证 AI 画面一致性和快节奏。",
        )
        score -= 10

    # 4. Per-shot timeline, pacing, CPS, and AI-readiness checks
    if len(shots) < 4:
        _add_issue(
            issues,
            "error",
            "TOO_FEW_SHOTS",
            f"分镜数量过少（当前 {len(shots)} 镜），无法形成抖音快节奏正反打与情绪递进。",
            "shots",
            "按每镜 2–5 秒拆解，至少设计 5 个以上镜头。",
        )
        score -= 15

    # Build character anchor token map for drift detection
    char_anchor_tokens: Dict[str, List[str]] = {}
    _CLOTHING_CUE_RE = re.compile(
        r"(西装|衬衫|夹克|风衣|大衣|毛衣|卫衣|旗袍|棉袄|T恤|眼镜|围巾|书包|工牌|腕表|背头|马尾|短发|白发)"
    )
    for ch in characters:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("id") or "").strip()
        if not cid:
            continue
        raw_desc = f"{ch.get('outfit_lock', '')} {ch.get('visual_anchor', '')}"
        # Skip multi-era POV evolving descriptions (contains '→' or 'POV')
        if "→" in raw_desc or "POV" in raw_desc.upper():
            continue
        tokens = list(dict.fromkeys(_CLOTHING_CUE_RE.findall(raw_desc)))
        if tokens:
            char_anchor_tokens[cid] = tokens

    total_duration = 0.0
    prev_end = 0.0
    max_cps_seen = 0.0
    cps_violations = 0
    late_audio_climax_found = False
    used_scenes = set()
    recent_cam_signatures: List[str] = []
    repetitive_cam_warned = False
    shot_durations: List[float] = []
    payoff_reaction_shots = 0
    mid_payoff_reaction_shots = 0

    min_shot_s, max_shot_s = mode.shot_duration_range
    effective_max_shot = min(max_shot_s, float(tool.max_clip_seconds))

    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        sid_num = shot.get("shot_id", i + 1)
        loc = f"shots[{sid_num}]"

        try:
            start_s = float(shot.get("start_sec", -1))
            end_s = float(shot.get("end_sec", -1))
        except (TypeError, ValueError):
            _add_issue(issues, "error", "INVALID_TIMESTAMP", f"Shot {sid_num} 时间戳格式非法。", loc)
            score -= 8
            continue

        dur = round(end_s - start_s, 2)
        if i == 0 and abs(start_s - 0.0) > 0.05:
            _add_issue(
                issues,
                "error",
                "TIMELINE_START",
                f"Shot 1 必须从 0.0 秒开始（当前为 {start_s}s）。",
                loc,
            )
            score -= 5
        elif i > 0 and abs(start_s - prev_end) > 0.11:
            _add_issue(
                issues,
                "error",
                "TIMELINE_GAP",
                f"Shot {sid_num} 起始时间 {start_s}s 与上一镜结束时间 {prev_end}s 未衔接。",
                loc,
                f"将 Shot {sid_num} 的 start_sec 调整为 {prev_end}。",
            )
            score -= 5

        if dur <= 0:
            _add_issue(issues, "error", "NON_POSITIVE_DURATION", f"Shot {sid_num} 时长必须大于 0。", loc)
            score -= 8
            continue

        prev_end = end_s
        total_duration = end_s
        shot_durations.append(dur)

        # Count concrete payoff / reaction shots (anti "只播种不收割")
        reaction_text = f"{shot.get('visual_action', '')} {shot.get('video_prompt', '')} {shot.get('beat', '')}"
        if PAYOFF_REACTION_RE.search(reaction_text):
            payoff_reaction_shots += 1
            if target_dur > 0 and start_s < target_dur * 0.8:
                mid_payoff_reaction_shots += 1

        # Shot duration window check
        if dur < min_shot_s - 0.5:
            _add_issue(
                issues,
                "warning",
                "SHOT_TOO_SHORT",
                f"Shot {sid_num} 时长 {dur}s 偏短（建议 ≥ {min_shot_s}s），动作可能来不及展开。",
                loc,
            )
            score -= 2
        elif dur > effective_max_shot + 0.5:
            _add_issue(
                issues,
                "error",
                "SHOT_TOO_LONG",
                f"Shot {sid_num} 时长 {dur}s 超过 {tool.name} 稳定单镜窗口（≤ {effective_max_shot}s），易发生画面崩坏。",
                loc,
                f"请将 Shot {sid_num} 拆分为两个 2.5–4 秒的正反打或特写镜头。",
            )
            score -= 6

        # 0-second hook checks on Shot 1
        dialogue = str(shot.get("dialogue") or "").strip()
        visual_action = str(shot.get("visual_action") or "").strip()
        if i == 0:
            if dur > 3.5:
                _add_issue(
                    issues,
                    "warning",
                    "SLOW_HOOK_SHOT",
                    f"首镜 Shot 1 时长为 {dur}s，建议控制在 ≤ 3.0s 以加速 0 秒开钩。",
                    loc,
                )
                score -= 4
            for pat in WEAK_HOOK_PATTERNS:
                if re.search(pat, dialogue):
                    _add_issue(
                        issues,
                        "error",
                        "WEAK_HOOK_DIALOGUE",
                        f"首镜台词出现低留存寒暄词（匹配 `{pat}`），极易导致前 3 秒划走。",
                        loc,
                        "直接删去寒暄，用冲突台词或反常识动作 0 秒切入。",
                    )
                    score -= 10
            if not dialogue and len(visual_action) < 15:
                _add_issue(
                    issues,
                    "error",
                    "EMPTY_HOOK",
                    "首镜既无台词也缺乏强视觉动作描述，无法构成 0 秒钩子。",
                    loc,
                )
                score -= 10

        # Lip-sync CPS check
        spoken_units = count_spoken_units(dialogue)
        cps = round(spoken_units / dur, 2) if dur > 0 else 0.0
        max_cps_seen = max(max_cps_seen, cps)
        max_allowed_chars = int(dur * mode.max_cps)
        if spoken_units > 0 and cps > mode.max_cps + 0.35:
            cps_violations += 1
            _add_issue(
                issues,
                "error",
                "LIPSYNC_OVERFLOW",
                f"Shot {sid_num} 台词过密：{spoken_units}字 / {dur}s = {cps}字/秒（上限 {mode.max_cps}字/秒），AI对口型会鬼畜或来不及念完。",
                loc,
                f"请将台词精简至 ≤ {max_allowed_chars} 字，或延长镜头至 {round(spoken_units / mode.max_cps, 1)}s（且拆镜）。",
            )
            score -= 6

        # Scene & Character references
        sc_ref = str(shot.get("scene_id") or "").strip()
        if sc_ref:
            used_scenes.add(sc_ref)
            if scene_ids and sc_ref not in scene_ids:
                _add_issue(
                    issues,
                    "error",
                    "UNDECLARED_SCENE",
                    f"Shot {sid_num} 引用了未在 bible.scenes 中声明的场景 `{sc_ref}`。",
                    loc,
                )
                score -= 5

        shot_chars = shot.get("characters") or []
        for ch_ref in shot_chars:
            if char_ids and ch_ref not in char_ids:
                _add_issue(
                    issues,
                    "error",
                    "UNDECLARED_CHARACTER",
                    f"Shot {sid_num} 引用了未在 bible.characters 中锁定的角色 `{ch_ref}`。",
                    loc,
                )
                score -= 5

        # Prompt readiness checks
        img_prompt = str(shot.get("image_prompt") or "").strip()
        vid_prompt = str(shot.get("video_prompt") or "").strip()
        if len(img_prompt) < 25:
            _add_issue(
                issues,
                "error",
                "WEAK_IMAGE_PROMPT",
                f"Shot {sid_num} 的 `image_prompt` 过短（{len(img_prompt)}字），缺少画风锁、穿搭锚点或光影细节，无法直接生图。",
                loc,
            )
            score -= 5
        if len(vid_prompt) < 15:
            _add_issue(
                issues,
                "error",
                "WEAK_VIDEO_PROMPT",
                f"Shot {sid_num} 的 `video_prompt` 过短（{len(vid_prompt)}字），缺少运镜或微表情动态描述。",
                loc,
            )
            score -= 5

        # Consistency anchor drift check (character outfit/anchor presence in image_prompt)
        if len(img_prompt) >= 25 and shot_chars:
            for ch_ref in shot_chars:
                tokens = char_anchor_tokens.get(ch_ref)
                if tokens and not any(tok in img_prompt for tok in tokens):
                    _add_issue(
                        issues,
                        "warning",
                        "CONSISTENCY_ANCHOR_DRIFT",
                        f"Shot {sid_num} 出场了角色 `{ch_ref}`，但 `image_prompt` 未复用其任何锁定锚点词（{', '.join(tokens[:4])}），跨镜易换衣穿帮。",
                        loc,
                        f"在 Shot {sid_num} 的 image_prompt 中显式补入角色 `{ch_ref}` 的锁定穿搭/配饰锚点。",
                    )
                    score -= 2
                    break

        # Repetitive camera rhythm check (4+ consecutive identical shot_size + camera_movement)
        cam_sig = f"{str(shot.get('shot_size') or '').strip()}|{str(shot.get('camera_movement') or '').strip()}"
        if cam_sig != "|":
            recent_cam_signatures.append(cam_sig)
            if (
                not repetitive_cam_warned
                and len(recent_cam_signatures) >= 4
                and len(set(recent_cam_signatures[-4:])) == 1
            ):
                repetitive_cam_warned = True
                _add_issue(
                    issues,
                    "warning",
                    "REPETITIVE_SHOT_PATTERN",
                    f"截至 Shot {sid_num} 已连续 4 镜重复相同景别与运镜（`{cam_sig}`），视觉节奏偏平。",
                    loc,
                    "穿插特写、过肩正反打或中全景变化以增强电影呼吸感。",
                )
                score -= 2

        # AI landmine & abstract emotion scan
        combined_visual = f"{visual_action} {img_prompt} {vid_prompt}"
        for pat, tip in AI_GLITCH_PATTERNS:
            if re.search(pat, combined_visual):
                _add_issue(
                    issues,
                    "warning",
                    "AI_GLITCH_RISK",
                    f"Shot {sid_num} 命中 AI 易穿帮画面模式（`{pat}`）。",
                    loc,
                    tip,
                )
                score -= 3

        for pat, tip in ABSTRACT_EMOTION_PATTERNS:
            if re.search(pat, visual_action):
                _add_issue(
                    issues,
                    "warning",
                    "ABSTRACT_ACTION",
                    f"Shot {sid_num} 的 `visual_action` 含有抽象心理描写（`{pat}`）。",
                    loc,
                    tip,
                )
                score -= 2

        # Anti-preachy check: keep constructive meaning implicit & natural (in both dialogue and overlay captions)
        spoken_and_caption = f"{dialogue} {str(shot.get('overlay_caption') or '')}"
        for pat, tip in PREACHY_CLICHE_PATTERNS:
            if re.search(pat, spoken_and_caption):
                _add_issue(
                    issues,
                    "warning",
                    "PREACHY_CLICHE",
                    f"Shot {sid_num} 台词或花字出现生硬说教腔（`{pat}`），会破坏娱乐沉浸感。",
                    loc,
                    tip,
                )
                score -= 4

        # Check climax BGM cue in final 40% of video
        bgm_cue = str(shot.get("bgm_cue") or "")
        beat_text = str(shot.get("beat") or "")
        if target_dur > 0 and start_s >= target_dur * 0.55:
            if re.search(r"骤停|戛然而止|静音|drop|重低音|高潮|定格|燃|爆发|变调|升华|落泪", bgm_cue + " " + beat_text, re.I):
                late_audio_climax_found = True

    # 5. Total duration check
    if total_duration > 0:
        min_mode_d, max_mode_d = mode.duration_range
        if abs(total_duration - target_dur) > max(6.0, target_dur * 0.25):
            _add_issue(
                issues,
                "warning",
                "DURATION_DRIFT",
                f"实际分镜总时长 {total_duration:.1f}s 偏离目标时长 {target_dur:.1f}s（模式 {mode.code} 推荐 {min_mode_d}–{max_mode_d}s）。",
                "shots",
            )
            score -= 4

    if not late_audio_climax_found and shots:
        _add_issue(
            issues,
            "warning",
            "MISSING_CLIMAX_AUDIO_CUE",
            "尾段（后 40% 时长）未检测到明确的 BGM 情绪突变/骤停/Beat Drop 卡点标记。",
            "shots",
            "在反转揭晓瞬间加入“BGM戛然而止”，并在收尾高潮句加入“重低音Beat Drop/定格”。",
        )
        score -= 5

    # Structural Satisfaction Lock 1: Anti "只播种不收割" (Payoff & Reaction density)
    if mode.code in ("A", "C", "F") and len(shots) >= 6:
        if payoff_reaction_shots == 0:
            _add_issue(
                issues,
                "warning",
                "LOW_PAYOFF_DENSITY",
                "全片未检测到具象的「打脸/震惊/敬畏反应镜头（Reaction Shot）」，容易只铺垫不收割、爽感不足。",
                "shots",
                "在主角做出关键选择或反转后，加入质疑者石化/物品脱手/弯腰敬畏等具象反应特写，让爽感当场兑现。",
            )
            score -= 5
        elif len(shots) >= 16 and mid_payoff_reaction_shots < 2:
            _add_issue(
                issues,
                "warning",
                "DELAYED_PAYOFF_ONLY",
                f"长短剧（{len(shots)} 镜）前 80% 篇幅中仅检测到 {mid_payoff_reaction_shots} 处即时收割/反派打脸反应，容易陷入“只播种不收割”的平淡流水账。",
                "shots",
                "在中段至少 2–3 个重场节点插入“几年后即时收割 + 当年嘲讽者石化震惊”的爽感兑现镜。",
            )
            score -= 4

    # Structural Satisfaction Lock 2: Wave pacing (Anti-metronome monotonous duration)
    if len(shot_durations) >= 12:
        from collections import Counter
        most_common_dur, freq = Counter(shot_durations).most_common(1)[0]
        if freq / len(shot_durations) >= 0.72:
            _add_issue(
                issues,
                "warning",
                "MONOTONOUS_DURATION_RHYTHM",
                f"全片 {freq}/{len(shot_durations)} 镜时长完全相同（均为 {most_common_dur}s），节拍过于平均像流水账。",
                "shots",
                "采用「重场+快切」波浪节奏：在反应打脸/冲击镜头用 2.0–2.5s 凌厉快切，在高潮余韵镜头留 4.5–5.0s 呼吸空间。",
            )
            score -= 3

    # 6. Production notes check
    anti_tips = prod_notes.get("anti_glitch_tips") or []
    edit_cues = prod_notes.get("editing_cues") or []
    if len([x for x in anti_tips if str(x).strip()]) < 1:
        _add_issue(issues, "warning", "MISSING_ANTI_GLITCH_TIPS", "缺少防穿帮建议（production_notes.anti_glitch_tips）。", "production_notes")
        score -= 2
    if len([x for x in edit_cues if str(x).strip()]) < 1:
        _add_issue(issues, "warning", "MISSING_EDIT_CUES", "缺少剪辑卡点建议（production_notes.editing_cues）。", "production_notes")
        score -= 2

    score = max(0, min(100, score))
    error_count = sum(1 for x in issues if x["severity"] == "error")
    warning_count = sum(1 for x in issues if x["severity"] == "warning")
    passed = error_count == 0 and score >= 80

    return {
        "passed": passed,
        "score": score,
        "grade": "S" if score >= 95 else "A" if score >= 85 else "B" if score >= 75 else "C",
        "error_count": error_count,
        "warning_count": warning_count,
        "metrics": {
            "mode": mode.code,
            "target_tool": tool.id,
            "aspect_ratio": aspect_ratio,
            "shot_count": len(shots),
            "total_duration_sec": round(total_duration, 2),
            "target_duration_sec": target_dur,
            "avg_shot_duration_sec": round(total_duration / len(shots), 2) if shots else 0.0,
            "declared_scenes": len(scenes),
            "used_scenes": len(used_scenes),
            "declared_characters": len(characters),
            "max_cps_observed": max_cps_seen,
            "max_cps_limit": mode.max_cps,
            "cps_violations": cps_violations,
            "has_constructive_core": has_constructive_core,
            "payoff_reaction_shots": payoff_reaction_shots,
            "mid_payoff_reaction_shots": mid_payoff_reaction_shots,
        },
        "issues": issues,
    }
