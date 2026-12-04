"""Programmatic retention & AI-video production linter for DramaForge scripts."""

import re
from typing import Any, Dict, List, Tuple

from drama_forge.modes import ENDING_SHAPES, FANTASTICAL_TOPIC_PATTERN, HIDDEN_CARE_LINE_PATTERN, HIDDEN_TOPIC_PATTERN, REVEAL_SHAPES, STOCK_NAMES, STORY_DEVICES, get_form, get_mode, get_tool, is_opinion_topic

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
    (r"(很|非常|十分|特别)(纠结|难过|伤心|生气|委屈|感动|绝望|无奈)", "AI无法渲染情绪形容词，请改为可见的表情、动作或道具细节"),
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
    r"傻眼|目瞪口呆|拍大腿|大红花|敲锣打鼓|懵逼|变脸|惊呆|彻底服了|后悔|不可置信|掉地上|滑跪|"
    r"僵住|僵在|噎住|捂嘴|捂住嘴|倒吸|后退半步|猛地抬头|猛抬头|手一抖|手一顿|一顿|愣在|怔住|呆住|张大嘴|嘴张开|"
    r"脸色一变|脸一白|涨红|笑出声|笑喷|喷了|呛到|手里的.{0,6}掉|松手|跌坐|瘫坐|腿一软|噗通|跪下|鞠躬|低头认错"
)

HEALING_WARM_RE = re.compile(
    r"摸头|撑伞|递过|递给|擦眼泪|擦掉|拥抱|微笑|阳光|暖光|暖金|小画|糖果|纸条|礼物|围巾|善意|温柔|解围|安心"
)
HARSH_REVENGE_RE = re.compile(r"打脸|暴打|羞辱|滚出去|跪下|踩在脚下|碾压")
GAME_UI_POLLUTION_RE = re.compile(r"\[A\]|\[B\]|选项\s*[AB12]|评级\s*[SABCD]\+?|关卡\s*\d+/\d+|系统提示：|解锁成就")
SCIENCE_LECTURE_RE = re.compile(r"今天(我们)?来(科普|了解|认识)一下|众所周知|接下来我给大家讲")
SCIENCE_CONCRETE_HOOK_RE = re.compile(r"\d+|为什么|竟然|其实|以为|千万别|99%|真相|到底|几分|三件事|3件")
TEXT_IN_IMAGE_RE = re.compile(r"密密麻麻.*(文字|公式|数据|图表)|清晰显示.*汉字|完整公式|柱状图文字|复杂数据表格")
AHA_PAYOFF_RE = re.compile(r"原来|真相|本质|难怪|背后|这就是为什么|反转|其实|藏着|才发现|每天都在|顿悟")
MENTOR_INTERACT_RE = re.compile(r"点头|倾听|思考|若有所思|微愣|停筷|记笔记|看向|对坐|并肩|同行")
RECITATION_CLICHE_RE = re.compile(
    r"风浪越大.*鱼越贵|打江山.*守江山|命运的齿轮|时代的洪流|人生就是一场|把.*交给时间|"
    r"岁月静好|星辰大海|逆天改命|唯有.*方能|万物皆有|时间会证明|站在风口|成王败寇"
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


_LAYOUT_PEOPLE_RE = re.compile(r"坐满|站满|挤满|围坐|排队的|同事们?|顾客|乘客|学生们|路人|人群|一群人|几个人|有人在|人来人往")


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


def _check_segment_plan(script: Dict[str, Any], shots: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    """Validate `segments` (the multi-shot generation plan). Returns (code, message, suggestion) tuples."""
    plan = script.get("segments")
    if not isinstance(plan, list) or not plan:
        return [(
            "MISSING_SEGMENT_PLAN",
            "缺少 `segments` 生成段计划，导出时将按场景/节拍自动分段（反转揭示和第一反应可能被拆到两段）。",
            "按出片工程规范填写 segments：同场连续镜头合成 4–15 秒一段，钩子与反转各自成段。",
        )]
    out: List[Tuple[str, str, str]] = []
    by_id = {int(s.get("shot_id", i + 1)): s for i, s in enumerate(shots) if isinstance(s, dict)}
    seen: List[int] = []
    for seg in plan:
        if not isinstance(seg, dict):
            continue
        sid = seg.get("segment_id", "?")
        ids = []
        for x in seg.get("shot_ids") or []:
            try:
                ids.append(int(x))
            except (TypeError, ValueError):
                pass
        seen.extend(ids)
        group = [by_id[i] for i in ids if i in by_id]
        if not group:
            out.append(("SEGMENT_EMPTY", f"段 {sid} 没有有效镜头。", "删掉空段或补上 shot_ids。"))
            continue
        scenes = {str(s.get("scene_id") or "") for s in group}
        if len(scenes) > 1:
            out.append((
                "SEGMENT_SPANS_SCENES",
                f"段 {sid} 跨了 {len(scenes)} 个场景：一段只能挂一张场景图。",
                "在换场处拆段。",
            ))
        dur = sum(float(s.get("end_sec", 0)) - float(s.get("start_sec", 0)) for s in group)
        most = max(2, int(dur / 2.2 + 1e-6))  # 6.6 // 2.2 is 2.0 in floating point
        if len(group) > most:
            out.append(("SEGMENT_TOO_MANY_SHOTS", f"段 {sid}（{dur:.1f}s）有 {len(group)} 个镜头（≤ 秒数÷2.2 = {most}：更短的机位会被模型吞掉）。", "拆成两段或合并机位。"))
        if dur > 15.5:
            out.append(("SEGMENT_TOO_LONG", f"段 {sid} 计划 {dur:.1f}s，超过 15 秒建议上限。", "在叙事节拍处拆段。"))
        lines = sum(1 for s in group if str(s.get("dialogue") or "").strip())
        if lines > most:
            out.append((
                "SEGMENT_TOO_TALKY",
                f"段 {sid}（{dur:.1f}s）有 {lines} 句台词：一个机位最多一句、平均每句至少 2.2 秒，这一段最多 {most} 句。",
                "拆段或把句子挪到相邻段。",
            ))
        order = [int(s.get("shot_id", 0)) for s in group]
        if order != sorted(order) or (order and order[-1] - order[0] + 1 != len(order)):
            out.append(("SEGMENT_NOT_CONTIGUOUS", f"段 {sid} 的镜头不连续或乱序：{order}。", "一段只装连续的镜头。"))
        # the reveal and its first (silent) reaction belong in one generation, or the reaction loses its cause
        nxt = by_id.get(max(order) + 1) if order else None
        if (str(seg.get("tier") or "").strip() == "爆" and str(group[-1].get("dialogue") or "").strip()
                and nxt is not None and not str(nxt.get("dialogue") or "").strip()
                and nxt is not by_id.get(max(by_id))  # the film's last shot may close on its own
                and str(nxt.get("scene_id") or "") == str(group[-1].get("scene_id") or "")):
            out.append((
                "REVEAL_SPLIT_FROM_REACTION",
                f"爆点段 {sid} 以台词结束，紧跟的无台词反应镜（Shot {nxt.get('shot_id')}）却分到了下一段。",
                f"把 Shot {nxt.get('shot_id')} 并进段 {sid}（揭示和第一反应放同一段）。",
            ))
    # What the 即梦 exporter will actually generate: segments stretched so every line fits at the drama's pace.
    try:
        from drama_forge.jimeng import plan_segments
        for seg in plan_segments(script):
            if seg["duration"] > 15:
                out.append((
                    "SEGMENT_EXPORT_TOO_LONG",
                    f"段 {seg['key']}（镜头 {[x.get('shot_id') for x in seg['shots']]}）导出时要 {seg['duration']}s 才念得完台词，超过 15 秒。",
                    "拆段，或删几个字。",
                ))
    except Exception:  # never let the export preview break linting
        pass
    missing = sorted(set(by_id) - set(seen))
    dupes = sorted({i for i in seen if seen.count(i) > 1})
    if missing or dupes:
        out.append((
            "SEGMENT_PLAN_INCOMPLETE",
            f"segments 没有恰好覆盖每个镜头一次（缺 {missing or '无'}，重复 {dupes or '无'}），导出时会改为自动分段。",
            "让每个 shot_id 恰好出现在一个段里。",
        ))
    return out


# appearance words that describe a state rather than a look: they leak a reveal or go stale
_PROP_STATE_RE = r"空着|空的|空了|塞满|装满|关不上|没关严|打开着|开着口|敞着|露出|藏着|里面(?:有|是|装|夹|躺)|少了|缺了|只剩"

_TIMECODE_IN_ACTION_RE = re.compile(r"(?<![\d.])(?:0(?:\.\d+)?|\d+(?:\.\d+)?)\s*秒(?:内|钟)?(?:变脸|定格|滑跪|石化|切|闪)|(?<![\d.])0(?:\.\d+)?秒")
_PRONOUN_RE = re.compile(r"(?<![其吉])[他她](?!乡|日|处|国|山)|对方")


_OTS_RE = re.compile(r"过肩|OTS|越肩|背对镜头[^，。；]{0,8}(?:前景|虚化)|(?:前景|虚化)[^，。；]{0,10}背对镜头|后脑勺", re.I)


def _check_staging(shots: List[Dict[str, Any]], out: List[Tuple[str, str, str]]) -> None:
    """Variety of setups and the first second, from the reference rhythm study (a line per setup, a word in the first second)."""
    real = [s for s in shots if isinstance(s, dict)]
    if not real:
        return
    first = real[0]
    if not str(first.get("dialogue") or "").strip() and not str(first.get("sfx") or "").strip():
        out.append(("SILENT_OPENING", "Shot 1 没有台词也没有事件音：参考爆款第 1 秒就有人开口或有带声音的动作。",
                    "让第一句台词落在 Shot 1，或给 Shot 1 一个看得见的发声动作。"))
    if len(real) < 8:
        return
    ots = [s.get("shot_id") for s in real
           if _OTS_RE.search(" ".join(str(s.get(k) or "") for k in ("camera_angle", "shot_size", "visual_action")))]
    if len(ots) > len(real) / 3:
        out.append(("SAME_SETUP_OVERUSE", f"{len(ots)}/{len(real)} 个镜头是过肩/背影前景机位（Shot {ots}）：全片超过 1/3 就显得每场都一个拍法。",
                    "换成正面单人、侧面双人、前后纵深、低角度、插入道具或反应特写。"))
    sigs: Dict[str, List[Any]] = {}
    for s in real:
        sig = f"{str(s.get('shot_size') or '').strip()}|{str(s.get('camera_angle') or '').strip()}"
        sigs.setdefault(sig, []).append(s.get("shot_id"))
    sig, ids = max(sigs.items(), key=lambda kv: len(kv[1]))
    if len(ids) > len(real) * 0.4:
        out.append(("SAME_SETUP_OVERUSE", f"{len(ids)}/{len(real)} 个镜头是同一景别+角度（{sig.replace('|', ' · ')}）。",
                    "按台词分量换景别：开场中景、对话中近景、指控近景、最高点特写、插入道具。"))


def _check_jimeng_hygiene(
    script: Dict[str, Any],
    shots: List[Dict[str, Any]],
    characters: List[Any],
    scenes: List[Any],
    tool: Any,
    out: List[Tuple[str, str, str]],
) -> None:
    """Rules that decide whether a shot compiles into a clean 即梦 multi-shot prompt. Aggregated per rule."""
    hits: Dict[str, List[Any]] = {}

    def hit(code: str, sid: Any) -> None:
        hits.setdefault(code, []).append(sid)

    names = {}
    for ch in characters:
        if isinstance(ch, dict) and ch.get("id"):
            nm = re.sub(r"[（(][^）)]*[）)]", "", str(ch.get("name") or "")).strip()
            if len(nm) >= 2:
                names[ch["id"]] = nm
    cap = getattr(tool, "speech_cps", 0.0) or 0.0
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        sid = shot.get("shot_id", i + 1)
        action = str(shot.get("visual_action") or "")
        line = str(shot.get("dialogue") or "").strip()
        if re.search(r"[“”\"]", action):
            hit("QUOTE_IN_ACTION", sid)
        if _TIMECODE_IN_ACTION_RE.search(action):
            hit("TIMECODE_IN_ACTION", sid)
        tone = str(shot.get("dialogue_tone") or "").strip()
        if line and 0 < len(re.sub(r"[^\u4e00-\u9fff]", "", tone)) < 2:
            hit("TONE_TOO_SHORT", sid)
        if _PRONOUN_RE.search(action) or _PRONOUN_RE.search(str(shot.get("dialogue_tone") or "")):
            hit("PRONOUN_IN_ACTION", sid)
        in_shot = set(shot.get("characters") or [])
        stray = [nm for cid, nm in names.items() if cid not in in_shot and nm in action]
        if stray:
            hit("OFFSCREEN_NAME_IN_ACTION", f"{sid}「{'、'.join(stray)}」")
        if line and shot.get("speaker") in in_shot and re.search(r"背对镜头", action):
            spk = names.get(shot.get("speaker"), "")
            # 背对镜头 belongs to the clause's subject: the first character named in that clause
            all_names = [nm for nm in names.values() if nm]
            for part in re.split(r"[。；;]", action):
              for clause in re.split(r"[，,]", part):
                if "背对镜头" not in clause:
                    continue
                pos = [(clause.find(nm), nm) for nm in all_names if 0 <= clause.find(nm) < clause.find("背对镜头")]
                subject = min(pos)[1] if pos else ""
                # an object turned away to hide its text (屏幕背对镜头) is not the speaker's back
                if not subject and re.search(r"(屏幕|手机|照片|本子|纸|信封|卡片?|牌子?|证件?|电脑|平板|相框|书)[^，,]{0,2}背对镜头", clause):
                    continue
                if not subject:  # the subject is the last character named earlier in this ；-part
                    head = part[: part.find(clause)]
                    named = [(head.rfind(nm), nm) for nm in all_names if nm in head]
                    subject = max(named)[1] if named else ""
                if not spk or subject == spk:
                    hit("SPEAKER_BACK_TO_CAMERA", sid)
                    break
        if line and count_spoken_units(line) > 18:
            hit("LONG_LINE", sid)
        try:
            dur = float(shot.get("end_sec", 0)) - float(shot.get("start_sec", 0))
        except (TypeError, ValueError):
            dur = 0
        if cap and line and dur > 0 and count_spoken_units(line) / dur > cap + 0.15:
            hit("SPEECH_RATE_FOR_TOOL", sid)

    msgs = {
        "QUOTE_IN_ACTION": ("visual_action 里用了中文引号（Shot {ids}）：引号只留给台词，画内文字会被画成乱码。",
                            "关键文字拍背面/遮挡后期加字卡；非关键的最多一处 2–4 字大字。"),
        "TIMECODE_IN_ACTION": ("visual_action 里写了“0.5秒变脸”这类时间控制（Shot {ids}），视频模型不兑现。",
                               "写动作本身（“瞬间换上谄媚笑脸”），定格节奏写进 bgm_cue / editing_cues。"),
        "TONE_TOO_SHORT": ("dialogue_tone 只有一个字（Shot {ids}）：导出成“用急的语气”这种病句。", "写成两个字以上的形容词短语（着急、压低声音）。"),
        "PRONOUN_IN_ACTION": ("visual_action 或 dialogue_tone 用了他/她/对方（Shot {ids}）：多人镜头里会被当成新人物。", "改用角色名。"),
        "OFFSCREEN_NAME_IN_ACTION": ("visual_action 点名了不在本镜 characters 里的角色（Shot {ids}），模型会把人画进来。",
                                     "把该角色加进 characters，或改写成“画面外”“门外方向”。"),
        "SPEAKER_BACK_TO_CAMERA": ("说台词的人背对镜头（Shot {ids}），做不出口型。", "切到说话人面朝镜头的机位，或改成画外声。"),
        "LONG_LINE": ("单句台词超过 18 字（Shot {ids}），即梦口型容易乱。", "拆成两句、两个机位。"),
        "SPEECH_RATE_FOR_TOOL": (f"台词超过 {tool.name} 的语速预算 {cap:.1f} 字/秒（Shot {{ids}}，容差 0.15），导出时整段会被拉长。",
                                 "精简台词或把镜头拉长（retime --auto-fit）。"),
    }
    for code, (msg, sugg) in msgs.items():
        if hits.get(code):
            out.append((code, msg.format(ids=hits[code]), sugg))

    no_voice = [ch.get("name") for ch in characters if isinstance(ch, dict) and not str(ch.get("voice_brief") or "").strip()
                and ch.get("ref", True) is not False]
    if no_voice:
        out.append(("MISSING_VOICE_BRIEF", f"角色 {no_voice} 没写 voice_brief，各段音色会漂。", "写一句 ≤12 字音色，全片复用。"))
    no_bed = [sc.get("name") for sc in scenes if isinstance(sc, dict)
              and not (str(sc.get("ambience") or "").strip() or str(sc.get("sound_bed") or "").strip())]
    if no_bed:
        out.append(("MISSING_SCENE_AMBIENCE", f"场景 {no_bed} 没写 ambience / sound_bed。", "写室内外、时段、天气和持续底噪。"))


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
            f"未知模式 `{mode_code}`，应为 A/B/C/D/E/F/G 之一。",
            location="meta.mode",
        )
        mode = get_mode("A")
        score -= 10

    form = None
    if str(meta.get("form") or "").strip():
        try:
            form = get_form(str(meta.get("form")))
        except ValueError:
            form = None
    max_scenes = form.max_scenes if form else mode.max_scenes
    mode_duration_range = form.duration_range if form else mode.duration_range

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

    # 3-second A/B hook variants check
    hook_variants = strategy.get("hook_variants") or []
    valid_hooks = [
        h for h in hook_variants
        if isinstance(h, dict) and (str(h.get("visual_0_3s") or "").strip() or str(h.get("dialogue_0_3s") or "").strip())
    ]
    if len(valid_hooks) < 2:
        _add_issue(
            issues,
            "warning",
            "MISSING_HOOK_VARIANTS",
            "建议在 strategy.hook_variants 中前置至少 2–3 版前 3 秒 A/B 测流开头（冲突版/倒叙版/反常识版），便于低成本拉高完播率。",
            "strategy.hook_variants",
            "补充 2–3 套 0–3 秒开头备选画面与台词。",
        )
        score -= 2

    # Concrete low-friction comment bait check
    comment_bait = strategy.get("comment_bait")
    if not (isinstance(comment_bait, dict) and str(comment_bait.get("prompt_in_video") or "").strip()):
        _add_issue(
            issues,
            "warning",
            "MISSING_COMMENT_BAIT",
            "建议在 strategy.comment_bait 中设计具体的低门槛评论区互动锚点（如二选一站队或考据党抢答细节）。",
            "strategy.comment_bait",
        )
        score -= 2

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

    # Scene layouts become EMPTY-set reference plates: people written into them contradict the sheet.
    for idx, sc in enumerate(scenes):
        if isinstance(sc, dict) and _LAYOUT_PEOPLE_RE.search(str(sc.get("layout") or "")):
            _add_issue(
                issues,
                "warning",
                "SCENE_LAYOUT_HAS_PEOPLE",
                f"场景「{sc.get('name') or sc.get('id')}」的 layout 写了人（{_LAYOUT_PEOPLE_RE.search(str(sc.get('layout'))).group(0)}）：layout 会原样进空场景参考图，图里不能有人。",
                f"bible.scenes[{idx}].layout",
                "layout 只写空房间的结构和陈设（如「两侧各一排黑色会议椅」），人写进镜头的 visual_action。",
            )
            score -= 2

    # Key props reach the 即梦 prompt only in segments whose action/dialogue names them.
    from drama_forge.jimeng import _mentions as _jimeng_mentions  # lazy: jimeng imports the linter's neighbours
    shot_text = " ".join(
        f"{s.get('visual_action', '')} {s.get('dialogue', '')}" for s in (script.get("shots") or []) if isinstance(s, dict)
    )
    for idx, pr in enumerate(bible.get("key_props") or []):
        nm = str(pr.get("name") or "").strip() if isinstance(pr, dict) else ""
        if isinstance(pr, dict) and re.search(_PROP_STATE_RE, str(pr.get("appearance") or "")):
            _add_issue(
                issues, "warning", "PROP_STATE_IN_APPEARANCE",
                f"道具「{nm}」的 appearance 写了会变的状态（「{re.search(_PROP_STATE_RE, str(pr.get('appearance'))).group(0)}」）："
                "它会原样进每一段点到它的 prompt，状态变了以后、或反转之前都会露馅。",
                f"bible.key_props[{idx}].appearance",
                "appearance 只写不变的样子；状态写进当镜的 visual_action，或用 appearance_by_shot：[{\"from_shot\": N, \"appearance\": \"…\"}]。",
            )
            score -= 2
        if nm and not _jimeng_mentions(nm, shot_text, pr.get("aliases") if isinstance(pr, dict) else (),
                                        str(pr.get("appearance") or "") if isinstance(pr, dict) else ""):
            _add_issue(
                issues,
                "warning",
                "PROP_NEVER_NAMED",
                f"道具「{nm}」没有在任何镜头的 visual_action / 台词里按名字出现，即梦导出不会带上它的外观描述。",
                f"bible.key_props[{idx}]",
                f"在用到它的镜头里写出「{nm}」或它的后两个字。",
            )
            score -= 2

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
        # A voice-only character (offscreen) is never drawn: no look to lock.
        lock_fields = () if ch.get("offscreen") else ("outfit_lock", "visual_anchor", "reference_image_prompt")
        if ch.get("ref") is False:  # crowd / first-person hands: no reference sheet is drawn
            lock_fields = tuple(f for f in lock_fields if f != "reference_image_prompt")
        bare = re.sub(r"[（(][^）)]*[）)]", "", str(ch.get("name") or "")).strip()
        if 0 < len(bare) < 2 and bare != "我":  # 我 is the first-person POV protagonist
            _add_issue(
                issues, "warning", "CHAR_NAME_TOO_SHORT",
                f"角色 `{cid}` 的名字「{bare}」只有一个字：镜头检查认不出它（背对镜头、画外点名都会漏判）。",
                f"bible.characters[{cid}].name",
                "用 2–4 字的称呼（妈→妈妈，爸→老爸）。",
            )
            score -= 2
        for req_f in lock_fields:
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

    if len(scenes) > max_scenes:
        _add_issue(
            issues,
            "error",
            "TOO_MANY_SCENES",
            f"模式 {mode.code}（{mode.name}{'·' + form.name if form else ''}）限制最多 {max_scenes} 个场景，当前定义了 {len(scenes)} 个场景。",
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
        r"(西装|衬衫|夹克|风衣|大衣|毛衣|卫衣|旗袍|棉袄|T恤|眼镜|围巾|书包|工牌|腕表|背头|马尾|短发|白发|"
        r"围裙|开衫|马甲|背心|外套|羽绒服|冲锋衣|雨衣|头盔|帽|裙|裤|睡衣|校服|制服|工装|护士服|白大褂|墨镜|"
        r"项链|耳环|手表|手镯|发卡|发箍|丸子头|卷发|长发|光头|胡子|胡茬|拐杖|口罩|手套|领带|袖套|雨披|围脖|毛线帽|"
        r"POLO衫|polo衫|Polo衫|衬衣|T 恤|布鞋|球鞋|拖鞋|高跟鞋|皮鞋|挎包|背包|帆布包|胸针|红绳|手串|刘海|麻花辫|寸头|雀斑|痣|疤)"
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
    # "late in the film" is measured on the film as cut, not on the writer's planned length
    _ends = [float(s_.get("end_sec") or 0) for s_ in shots if isinstance(s_, dict)]
    climax_ref = max(_ends) if _ends and max(_ends) > 0 else float(target_dur or 0)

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
        close_up = bool(re.search(r"特写|大特写|极特写|插入", str(shot.get("shot_size") or "")))
        if len(img_prompt) >= 25 and shot_chars and not close_up:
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
        if climax_ref > 0 and start_s >= climax_ref * 0.55:
            if re.search(r"骤停|戛然而止|静音|drop|重低音|高潮|定格|燃|爆发|变调|升华|落泪", bgm_cue + " " + beat_text, re.I):
                late_audio_climax_found = True

    # 5. Total duration check
    if total_duration > 0:
        min_mode_d, max_mode_d = mode_duration_range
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

    # Structural Satisfaction Lock 1: Payoff Track (A/C/F) — Anti "只播种不收割"
    if mode.code in ("A", "C", "F") and len(shots) >= 6:
        if payoff_reaction_shots == 0:
            _add_issue(
                issues,
                "warning",
                "LOW_PAYOFF_DENSITY",
                "全片未检测到具象的「打脸/震惊/滑跪/敬畏反应镜头（Reaction Shot）」，容易只铺垫不收割、爽感不足。",
                "shots",
                "在主角做出关键选择或反转后，加入质疑者石化/物品脱手/滑跪/弯腰敬畏等具象反应特写，让爽感当场兑现。",
            )
            score -= 5
        elif len(shots) >= 16 and mid_payoff_reaction_shots < 2:
            _add_issue(
                issues,
                "warning",
                "DELAYED_PAYOFF_ONLY",
                f"长短剧（{len(shots)} 镜）前 80% 篇幅中仅检测到 {mid_payoff_reaction_shots} 处即时收割/反派打脸反应，容易陷入“只播种不收割”的平淡流水账。",
                "shots",
                ("在中段至少 2–3 个重场节点插入“几年后即时收割 + 当年嘲讽者石化震惊”的爽感兑现镜。" if mode.code == "F"
                 else "每次转折落地后紧跟一个对方的大反应镜（猛地抬头、手里东西一顿、后退半步、笑出声），别把反应全攒到结尾。"),
            )
            score -= 4

    # Mode F specific: keep cinematic POV pure (no tacky [A]/[B] game UI popups)
    if mode.code == "F":
        for shot in shots:
            if not isinstance(shot, dict):
                continue
            ui_text = f"{shot.get('visual_action', '')} {shot.get('overlay_caption', '')} {shot.get('image_prompt', '')}"
            if GAME_UI_POLLUTION_RE.search(ui_text):
                _add_issue(
                    issues,
                    "warning",
                    "GAME_UI_POLLUTION",
                    f"Shot {shot.get('shot_id')} 出现廉价游戏选项/系统HUD弹窗，会破坏模式 F 纯电影级第一人称沉浸感。",
                    f"shots[{shot.get('shot_id')}]",
                    "去掉 [A]/[B]/评级HUD 贴纸，改用纯电影主观镜头线索和动作推进。",
                )
                score -= 3
                break

    # Mode B specific (Emotion Track — 3D Healing Pet): Healing warmth arc & no harsh revenge tone
    if mode.code == "B" and shots:
        all_text_b = " ".join(
            f"{s.get('visual_action', '')} {s.get('dialogue', '')} {s.get('video_prompt', '')}"
            for s in shots if isinstance(s, dict)
        )
        if not HEALING_WARM_RE.search(all_text_b):
            _add_issue(
                issues,
                "warning",
                "MISSING_HEALING_ARC",
                "模式 B（3D治愈萌宠）未检测到具象的善意解围动作或温暖视觉信物闭环（如摸头/撑伞/递糖/画作/暖光）。",
                "shots",
                "在后半段加入具体善意动作和温暖道具特写，避免只虐不暖。",
            )
            score -= 4
        if HARSH_REVENGE_RE.search(all_text_b):
            _add_issue(
                issues,
                "warning",
                "TONE_MISMATCH_HARSH",
                "模式 B（治愈萌宠）中出现了偏暴戾的打脸报复词汇，容易破坏温柔治愈调性。",
                "shots",
                "改为温柔解围与被善意接住的治愈释放，严禁串味成打脸爽剧。",
            )
            score -= 3

    # Mode D specific (Emotion Track — Absurd Sci-Fi + Emotional Knife): Core prop callback in final 40%
    draw_skeleton = str(((script.get("strategy") or {}).get("draw") or {}).get("skeleton") or "") if isinstance(script.get("strategy"), dict) else ""
    if mode.code == "D" and shots and draw_skeleton in ("", "物件回扣"):
        key_props = bible.get("key_props") if isinstance(bible.get("key_props"), list) else []
        prop_names = [str(p.get("name", "")).strip() for p in key_props if isinstance(p, dict) and str(p.get("name", "")).strip()]
        if prop_names:
            tail_start = max(0, int(len(shots) * 0.6))
            tail_text = " ".join(
                f"{s.get('visual_action', '')} {s.get('image_prompt', '')} {s.get('dialogue', '')}"
                for s in shots[tail_start:] if isinstance(s, dict)
            )
            # Check if any prop name (or its 2-char core noun) returns in final 40%
            if not any((pn in tail_text or (len(pn) >= 2 and pn[-2:] in tail_text)) for pn in prop_names):
                _add_issue(
                    issues,
                    "warning",
                    "MISSING_EMOTIONAL_CALLBACK",
                    f"模式 D 尾段（后 40%）未回扣核心情感道具（{', '.join(prop_names[:2])}），容易头重脚轻缺少情感一刀。",
                    "shots",
                    "在最后 2–3 镜给核心情感旧物特写或微异动，完成双重反转与情感留白。",
                )
                score -= 4

    # Mode E specific (Knowledge Track — Mentor Wisdom): Concrete hook + two-person interaction
    if mode.code == "E" and shots:
        first_two_dlg = " ".join(str(s.get("dialogue") or "") for s in shots[:2] if isinstance(s, dict))
        if first_two_dlg and not SCIENCE_CONCRETE_HOOK_RE.search(first_two_dlg):
            _add_issue(
                issues,
                "warning",
                "LOW_HOOK_CONCRETENESS",
                "模式 E 前 2 镜台词缺乏具体数字或具体反常识生活切口，容易显得像空洞鸡汤。",
                "shots[1]",
                "开场直接抛出带具体数字或具体饭局/处世场景的反常识铁律。",
            )
            score -= 3
        all_visual_e = " ".join(
            f"{s.get('visual_action', '')} {s.get('video_prompt', '')}"
            for s in shots if isinstance(s, dict)
        )
        if len(shots) >= 6 and not MENTOR_INTERACT_RE.search(all_visual_e):
            _add_issue(
                issues,
                "warning",
                "MONOLOGUE_FATIGUE",
                "模式 E 全片未检测到倾听者微表情/点头思考/对坐并肩互动，容易沦为枯燥单人口播。",
                "shots",
                "每 2–3 镜切入一次倾听者点头/微愣反应或边走边聊移动镜头。",
            )
            score -= 3

    # Mode G specific (Knowledge Track — Visual Pop-Science): Anti-lecture hook, anti-text-glitch, Aha payoff
    if mode.code == "G" and shots:
        first_two_dlg_g = " ".join(str(s.get("dialogue") or "") for s in shots[:2] if isinstance(s, dict))
        if SCIENCE_LECTURE_RE.search(first_two_dlg_g):
            _add_issue(
                issues,
                "error",
                "WEAK_SCIENCE_HOOK",
                "模式 G（视觉化科普）开场出现枯燥课堂腔（如“今天我们来科普/了解一下”），前 3 秒极易划走。",
                "shots[1]",
                "删除课堂开场白，第 1 镜直接用反常识疑问、震撼数字或日常痛点炸屏开钩。",
            )
            score -= 8
        elif first_two_dlg_g and not SCIENCE_CONCRETE_HOOK_RE.search(first_two_dlg_g):
            _add_issue(
                issues,
                "warning",
                "WEAK_SCIENCE_HOOK",
                "模式 G 前 2 镜未检测到明显反常识疑问、悬念或具体数字钩子。",
                "shots[1]",
                "在开篇抛出“为什么…/其实你以为…/数字反差”制造认知缺口。",
            )
            score -= 3

        for shot in shots:
            if not isinstance(shot, dict):
                continue
            if TEXT_IN_IMAGE_RE.search(str(shot.get("image_prompt") or "")):
                _add_issue(
                    issues,
                    "warning",
                    "TEXT_IN_IMAGE_RISK",
                    f"Shot {shot.get('shot_id')} 的 image_prompt 强求 AI 生成复杂文字/图表/公式，极易产生乱码废片。",
                    f"shots[{shot.get('shot_id')}]",
                    "画面只画具象 3D 视觉类比，文字/数字卡片统一交由剪映后期叠加。",
                )
                score -= 3
                break

        tail_start_g = max(0, int(len(shots) * 0.55))
        tail_text_g = " ".join(
            f"{s.get('dialogue', '')} {s.get('beat', '')} {s.get('visual_action', '')}"
            for s in shots[tail_start_g:] if isinstance(s, dict)
        )
        if not AHA_PAYOFF_RE.search(tail_text_g):
            _add_issue(
                issues,
                "warning",
                "MISSING_AHA_PAYOFF",
                "模式 G 后半段未检测到明显的认知翻转/现实关联顿悟（Aha Moment），科普容易显得平铺直叙。",
                "shots",
                "在 70%-85% 处把底层原理拉回观众日常切身体验，制造“原来如此”的顿悟高潮。",
            )
            score -= 3

    # Structural Wave Pacing Lock (Anti-metronome monotonous duration)
    if len(shot_durations) >= 12:
        from collections import Counter
        # Setups cut on the speaker change sit at the floor by design (short lines, --tighten): that is the
        # reference shorts' own rhythm, not a metronome, so the floor (2.2 s, or the mode's own minimum) is not counted.
        floor = max(2.2, float(mode.shot_duration_range[0]))
        varied = [d for d in shot_durations if abs(d - floor) > 0.05]
        most_common_dur, freq = Counter(varied).most_common(1)[0] if varied else (0.0, 0)
        if varied and freq / len(shot_durations) >= 0.72:
            _add_issue(
                issues,
                "warning",
                "MONOTONOUS_DURATION_RHYTHM",
                f"全片 {freq}/{len(shot_durations)} 镜时长完全相同（均为 {most_common_dur}s），节拍过于平均像流水账。",
                "shots",
                "采用「重场+快切」波浪节奏：在冲击/反应镜头用 2.0–2.5s 凌厉快切，在高潮余韵镜头留 4.5–5.0s 呼吸空间。",
            )
            score -= 3

    # Craft Lock A: Audio Breathing Space (Silent ASMR/Visual-Only ratio)
    silent_shot_count = sum(
        1 for s in shots if isinstance(s, dict) and not str(s.get("dialogue") or "").strip()
    )
    silent_shot_ratio = round(silent_shot_count / len(shots), 3) if shots else 0.0
    if len(shots) >= 12 and mode.code != "E" and silent_shot_ratio < 0.08:
        _add_issue(
            issues,
            "warning",
            "AUDIO_BREATHING_DEFICIT",
            f"长短视频（{len(shots)} 镜）仅 {silent_shot_count} 镜无台词（占比 {silent_shot_ratio*100:.0f}%），全程高密度口播易引发听觉疲劳。",
            "shots",
            "刻意留出 15%–25% 纯画面+极致拟真音效（ASMR/反应特写）的无台词留白镜，停顿 2.5s 会让下一句台词杀伤力倍增。",
        )
        score -= 3
    elif mode.code == "B" and len(shots) >= 8 and silent_shot_count < 2:
        _add_issue(
            issues,
            "warning",
            "AUDIO_BREATHING_DEFICIT",
            f"模式 B（3D治愈萌宠）全片仅 {silent_shot_count} 镜无台词，动物频繁开口容易嘴型鬼畜且削弱眼神共情。",
            "shots",
            "至少保留 2–3 镜纯眼神、动作与光影叙事的无台词镜头。",
        )
        score -= 3

    # Craft Lock B: Anti-Recitation Tone (70% relaxed conversational speech + 30% peak punchlines)
    recitation_hits = sum(
        1 for s in shots
        if isinstance(s, dict) and RECITATION_CLICHE_RE.search(str(s.get("dialogue") or ""))
    )
    if recitation_hits >= 4:
        _add_issue(
            issues,
            "warning",
            "RECITATION_TONE_OVERUSE",
            f"检测到 {recitation_hits} 镜集中堆砌预告片式排比金句/朗诵腔，容易削弱真实松弛代入感。",
            "shots",
            "采用「70% 带停顿的真人大白话 + 30% 高潮核弹金句」配比，把金句省到最高潮处再砸出。",
        )
        score -= 3

    # 6. Production notes & built-in multi-round Red-Team debate check
    anti_tips = prod_notes.get("anti_glitch_tips") or []
    edit_cues = prod_notes.get("editing_cues") or []
    redteam_revs = prod_notes.get("redteam_revisions") or []
    if len([x for x in anti_tips if str(x).strip()]) < 1:
        _add_issue(issues, "warning", "MISSING_ANTI_GLITCH_TIPS", "缺少防穿帮建议（production_notes.anti_glitch_tips）。", "production_notes")
        score -= 2
    if len([x for x in edit_cues if str(x).strip()]) < 1:
        _add_issue(issues, "warning", "MISSING_EDIT_CUES", "缺少剪辑卡点建议（production_notes.editing_cues）。", "production_notes")
        score -= 2

    valid_redteam_rounds = [
        r for r in redteam_revs
        if isinstance(r, dict)
        and len(str(r.get("attack") or "").strip()) >= 8
        and len(str(r.get("fix_applied") or "").strip()) >= 8
        and "（内部正反构思" not in str(r.get("attack") or "")
    ]
    if len(valid_redteam_rounds) < 2:
        _add_issue(
            issues,
            "warning",
            "MISSING_REDTEAM_PASS",
            f"内置正反角色扮演对抗打磨记录不足（当前有效轮次 {len(valid_redteam_rounds)}/2），存在直接交付未打磨初稿的风险。",
            "production_notes.redteam_revisions",
            "创作时默认自动执行至少 2 轮「刷走党/毒舌编剧/AI制片人反方挑刺 → 正方手术改稿」，并记录每轮具体 attack 与 fix_applied。",
        )
        score -= 5

    # 7. Multi-shot generation segment plan (tools that render 4–30 s segments, e.g. 即梦 Seedance 2.5)
    segment_count = 0
    if tool.max_clip_seconds >= 10 and shots:
        seg_issues = _check_segment_plan(script, shots)
        segment_count = len(script.get("segments") or []) if isinstance(script.get("segments"), list) else 0
        for code, msg, sugg in seg_issues:
            _add_issue(issues, "warning", code, msg, "segments", sugg)
        score -= min(8, 2 * len(seg_issues))
        _check_jimeng_hygiene(script, shots, characters, scenes, tool, issues_out := [])
        for code, msg, sugg in issues_out:
            _add_issue(issues, "warning", code, msg, "shots", sugg)
        score -= min(10, 2 * len(issues_out))
        _check_staging(shots, issues_out2 := [])
        for code, msg, sugg in issues_out2:
            _add_issue(issues, "warning", code, msg, "shots", sugg)
        score -= min(6, 3 * len(issues_out2))
        bgm_leaks = [
            s.get("shot_id")
            for s in shots
            if isinstance(s, dict) and re.search(r"BGM|配乐|背景音乐|Beat Drop", str(s.get("visual_action") or ""), re.I)
        ]
        if bgm_leaks:
            _add_issue(
                issues,
                "warning",
                "BGM_IN_ACTION",
                f"Shot {bgm_leaks} 的 visual_action 写了 BGM/配乐：视频模型每段各生成一段音乐，拼接处会断开。",
                "shots",
                "BGM 只写在 bgm_cue，成片阶段统一加。",
            )
            score -= 2

    dialogue_chars = sum(count_spoken_units(str(s.get("dialogue") or "")) for s in shots if isinstance(s, dict))
    export_seconds = 0
    if tool.max_clip_seconds >= 10:
        try:
            from drama_forge.jimeng import plan_segments
            export_seconds = sum(seg["duration"] for seg in plan_segments(script))
        except Exception:
            export_seconds = 0
    # Reference shorts: 164/242/304 spoken chars per minute (p25/median/p75); twist gags 173-336, stories 130-185, skits 77-92% speaking.
    floor_cpm = {"gag": 170, "skit": 200, "story": 125}.get(form.id if form else "", 0)
    if floor_cpm and total_duration > 0 and 60 * dialogue_chars / total_duration < floor_cpm:
        _add_issue(
            issues,
            "warning",
            "LOW_DIALOGUE_DENSITY",
            f"全片台词 {dialogue_chars} 字 / {total_duration:.0f}s = {60 * dialogue_chars / total_duration:.0f} 字/分钟，"
            f"低于参考爆款下限 {floor_cpm}（中位 242）：节奏会显得空。",
            "shots",
            "一个机位一句、换人就切，台词写满镜头秒数 × 4.4；无台词镜头只留给反应和揭示。",
        )
        score -= 4
    strategy_obj = script.get("strategy") if isinstance(script.get("strategy"), dict) else {}
    opts = [o for o in (strategy_obj.get("skeleton_options") or []) if isinstance(o, dict) and str(o.get("skeleton") or "").strip()]
    engines = {str(o.get("engine") or "").strip() for o in opts} - {""}
    if len(opts) < 3 or len(engines) < 3 or not str(strategy_obj.get("engine") or "").strip():
        _add_issue(
            issues,
            "warning",
            "MISSING_SKELETON_OPTIONS",
            f"strategy.skeleton_options 需要 3 条用不同转折引擎的骨架、并在 strategy.engine 写明选了哪个（现在 {len(opts)} 条、{len(engines)} 个引擎）。",
            "strategy",
            "先比三种拍法再动笔：不比，剧本会滑回同一个“身份揭晓”套路。",
        )
        score -= 4
    spoken = [str(s.get("dialogue") or "").strip() for s in shots if isinstance(s, dict) and str(s.get("dialogue") or "").strip()]
    if spoken and re.match(r"^(合着|原来|所以说|敢情|闹了半天)", spoken[-1]):
        _add_issue(
            issues,
            "warning",
            "CLICHE_ENDING",
            f"最后一句台词「{spoken[-1]}」是总结式吐槽收尾，这个生成器的剧本最常这样结束。",
            "shots",
            "停在一个动作、一个新问题或反差画面上；吐槽可以有，但不要用“合着/原来/所以说”开头做总结。",
        )
        score -= 3
    score -= _check_machine_tells(script, shots, spoken, issues)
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
            "max_cps_limit": min(mode.max_cps, tool.speech_cps) if tool.speech_cps else mode.max_cps,
            "cps_violations": cps_violations,
            "has_constructive_core": has_constructive_core,
            "payoff_reaction_shots": payoff_reaction_shots,
            "mid_payoff_reaction_shots": mid_payoff_reaction_shots,
            "silent_shot_count": silent_shot_count,
            "silent_shot_ratio": silent_shot_ratio,
            "recitation_hits": recitation_hits,
            "segment_count": segment_count,
            "form": form.id if form else "",
            "dialogue_chars": dialogue_chars,
            "chars_per_min": round(60 * dialogue_chars / total_duration, 1) if total_duration else 0.0,
            "speaking_share_est": round(min(1.0, dialogue_chars / 5.4 / total_duration), 2) if total_duration else 0.0,
            "export_seconds": export_seconds,
        },
        "issues": issues,
    }


def _check_machine_tells(
    script: Dict[str, Any], shots: List[Dict[str, Any]], spoken: List[str], issues: List[Dict[str, Any]]
) -> int:
    """Habits a blind panel used to pick out every generated script among real ones. Returns the score penalty."""
    penalty = 0
    bible = script.get("bible") if isinstance(script.get("bible"), dict) else {}
    strategy = script.get("strategy") if isinstance(script.get("strategy"), dict) else {}
    names = [str(c.get("name") or "").strip() for c in (bible.get("characters") or []) if isinstance(c, dict)]
    stock = [n for n in names if n in STOCK_NAMES]
    if stock:
        _add_issue(
            issues, "warning", "STOCK_NAME",
            f"角色名 {'、'.join(stock)} 是这个生成器的惯用名，盲测评委靠它认出机器稿。",
            "bible.characters",
            "能用身份叫就用身份（妈妈、老板、保安）；非起名不可就换一个不常见的姓。",
        )
        penalty += 2
    if len(spoken) >= 5:
        shouty = sum(1 for line in spoken if re.search(r"[！!]$", line))
        if shouty > len(spoken) / 3:
            _add_issue(
                issues, "warning", "SHOUTY_LINES",
                f"{shouty}/{len(spoken)} 句台词以感叹号结尾：句句都喊，听起来像念稿。",
                "shots",
                "感叹号最多三分之一；让一部分台词用平常的口气说，喊留给真正的爆点。",
            )
            penalty += 2
    shape = str(strategy.get("ending_shape") or "").strip()
    if not shape:
        _add_issue(
            issues, "warning", "MISSING_ENDING_SHAPE",
            f"strategy.ending_shape 没写：结尾要从 {' / '.join(ENDING_SHAPES)} 里选一种，不然会滑回“开头原话收尾”。",
            "strategy",
            "选一种写进 strategy.ending_shape，并按它写最后两镜。",
        )
        penalty += 2
    if spoken and re.match(r"^嗯[，,。…]", spoken[-1]):
        _add_issue(
            issues, "warning", "SOFT_EN_ENDING",
            f"最后一句「{spoken[-1]}」以“嗯，”开头：这是生成稿最常见的收尾口头禅。",
            "shots",
            "换成一个动作、一句全新的话，或者直接切。",
        )
        penalty += 2
    form = str((script.get("meta") or {}).get("form") or "")
    draw = strategy.get("draw") if isinstance(strategy.get("draw"), dict) else {}
    off = [f"{key}={str(strategy.get(key) or '').strip() or '空'}（抽到的是 {' / '.join(map(str, draw[key]))}）"
           for key in ("ending_shape", "story_device", "reveal_shape")
           if isinstance(draw.get(key), list) and draw[key] and str(strategy.get(key) or "").strip() not in draw[key]]
    if draw.get("skeleton") and str(strategy.get("skeleton") or "").strip() != draw["skeleton"]:
        off.append(f"skeleton={str(strategy.get('skeleton') or '').strip() or '空'}（抽到的是 {draw['skeleton']}）")
    if off:
        _add_issue(
            issues, "warning", "OFF_DRAW",
            "没按 blueprint 这次抽到的选：" + "；".join(off) + "。抽签是为了让每条片子不一样，自己挑会滑回同一个套路。",
            "strategy",
            "从 strategy.draw 里选；抽到的都不合适就重新 blueprint 抽一次，不要改 draw。",
        )
        penalty += 3
    topic_text = str((script.get("meta") or {}).get("topic") or "")
    if is_opinion_topic(topic_text):
        situation = strategy.get("situation") if isinstance(strategy.get("situation"), dict) else {}
        missing = [k for k in ("want", "obstacle", "loss") if len(str(situation.get(k) or "").strip()) < 2 or "<" in str(situation.get(k))]
        if missing:
            _add_issue(
                issues, "warning", "OPINION_NO_SITUATION",
                f"选题「{topic_text[:20]}」是一个看法或现象，strategy.situation 缺 {' / '.join(missing)}：不先变成一件事，写出来就是两个人辩论。",
                "strategy.situation",
                "写清谁此刻想要什么（want）、什么挡着（obstacle）、做不成丢什么（loss），再按它写。",
            )
            penalty += 3
    if form in ("skit", "story"):
        device = str(strategy.get("story_device") or "").strip()
        if device not in STORY_DEVICES:
            _add_issue(
                issues, "warning", "MISSING_STORY_DEVICE",
                f"strategy.story_device 要从 {' / '.join(STORY_DEVICES)} 里选一个（现在是「{device or '空'}」）。",
                "strategy",
                "先定整部片靠什么往前走，再写分镜：不定，故事会滑回同一个“奇幻办事员+规定”。",
            )
            penalty += 2
        topic = str((script.get("meta") or {}).get("topic") or "")
        rule_talk = sum(len(re.findall(r"规定|按规矩|条例", line)) for line in spoken)
        if (device == "奇幻来客定规则" or rule_talk >= 3) and not re.search(FANTASTICAL_TOPIC_PATTERN, topic):
            _add_issue(
                issues, "warning", "RULE_CLERK_DEVICE",
                f"选题「{topic[:20]}」不是脑洞/科幻，故事却用了“来客拿着规定上门、最后把规定弯一下”"
                f"（story_device={device or '未写'}，台词里提到规定 {rule_talk} 次）：这是本生成器写悲伤题材的默认套路。",
                "strategy.story_device",
                "换一个写实装置（写实执拗、物件串场、两条时间线、瞒不住的秘密），让选题里的人自己推着故事走。",
            )
            penalty += 4
        reveal = str(strategy.get("reveal_shape") or "").strip()
        if reveal not in REVEAL_SHAPES:
            _add_issue(
                issues, "warning", "MISSING_REVEAL_SHAPE",
                f"strategy.reveal_shape 要从 {' / '.join(REVEAL_SHAPES)} 里选一个（现在是「{reveal or '空'}」）。",
                "strategy",
                "先定最后那一下靠什么打动人：不定，结尾会滑回“原来对方早就知道”。",
            )
            penalty += 2
        care_lines = [ln for ln in spoken if re.search(HIDDEN_CARE_LINE_PATTERN, ln)]
        if (reveal == "早就知道" or care_lines) and not re.search(HIDDEN_TOPIC_PATTERN, topic):
            _add_issue(
                issues, "warning", "HIDDEN_CARE_REVEAL",
                f"选题「{topic[:20]}」没有“瞒着/不敢说”，结尾却落在“原来对方早就知道、一直在默默做”"
                f"（reveal_shape={reveal or '未写'}{'，台词：「' + care_lines[0] + '」' if care_lines else ''}）：这是本生成器写情感题材的默认落点。",
                "strategy.reveal_shape",
                "换一个落点（看错了自己、得到了别的、当场决定、被接住、笑着收、反过来），让主角自己完成最后那一下。",
            )
            penalty += 3
    total = max((float(s.get("end_sec", 0) or 0) for s in shots if isinstance(s, dict)), default=0.0)
    if form == "gag" or (total and total < 30):
        talkers = []
        for s in shots:
            if isinstance(s, dict) and str(s.get("dialogue") or "").strip() and s.get("speaker") not in talkers:
                talkers.append(s.get("speaker"))
        if len(talkers) > 3:
            _add_issue(
                issues, "warning", "GAG_TOO_MANY_SPEAKERS",
                f"{total:.0f} 秒里有 {len(talkers)} 个人开口：只听台词分不清谁是谁，包袱也会分成两条线。",
                "shots",
                "30 秒以内最多三个人说话，一条线：把第四个人的话并给别人，或删掉那条支线。",
            )
            penalty += 4
        if spoken and re.search(r"[？?]$", spoken[-1]) and re.search(r"几|多少|谁|哪|什么|啥|怎么|为什么|吗|呢", spoken[-1]):
            _add_issue(
                issues, "warning", "GAG_ENDS_ON_QUESTION",
                f"最后一句「{spoken[-1]}」是在问问题：段子停在一个没人回答的问题上，最后一下没有砸下来。",
                "shots",
                "最后一句是全片最重的一下，最好接住开头五秒里的一句话或一个数字；问题留给评论区，不留给结尾。",
            )
            penalty += 3
    if form == "gag":
        run = longest = 0.0
        for s in shots:
            if not isinstance(s, dict):
                continue
            d = float(s.get("end_sec", 0)) - float(s.get("start_sec", 0))
            run = 0.0 if str(s.get("dialogue") or "").strip() else run + d
            longest = max(longest, run)
        if longest > 3.6:
            _add_issue(
                issues, "warning", "SILENT_STRETCH",
                f"段子里有一段连续 {longest:.1f} 秒没人说话：只听声音的观众会在这里丢掉包袱。",
                "shots",
                "反转要听得懂：用一句台词点出发生了什么，无声画面只留一个反应镜。",
            )
            penalty += 2
    penalty += _check_by_ear(script, shots, strategy, spoken, issues)
    return penalty


def _check_by_ear(script: Dict[str, Any], shots: List[Dict[str, Any]], strategy: Dict[str, Any], spoken: List[str],
                  issues: List[Dict[str, Any]]) -> int:
    """What a listener needs and a reader does not: one addressee per line, clock times with day or night, the
    ending's object said aloud, and a first line that is the incident, not two facts of setup."""
    from drama_forge.gates import DAYPART_RE, cast_names, clock_mentions, vocative

    penalty = 0
    if spoken:
        first = spoken[0]
        chars = len(re.sub(r"[^\u4e00-\u9fff0-9A-Za-z]", "", first))
        stops = len(re.findall(r"[。！？!?]", first.rstrip("。！？!?…—")))
        if chars > 18 or stops >= 2:
            _add_issue(
                issues, "warning", "FIRST_LINE_SETUP",
                f"第一句「{first}」{chars} 字、{stops + 1} 句：开口就在交代（谁、几点、为什么），不是出事。",
                "shots[0]",
                "第一句就是事故本身，或一句没法平静回答的话（「这场我不上了」「我一个月工资发家族群了！」）；背景放到冲突里漏出来。",
            )
            penalty += 3
    names = cast_names(script)
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            continue
        line = str(s.get("dialogue") or "").strip()
        if not line:
            continue
        opener = vocative(line, names)
        parts = [p for p in re.split(r"(?<=[。！？!?])", line) if p.strip()]
        switch = []
        for k in range(1, len(parts)):
            v = vocative(parts[k], names)
            before = "".join(parts[:k])
            # a call picked up mid-line, a second person called after the first, or someone spoken about and then to
            if v == "喂" or (v and opener and v != opener) or (v and v in before):
                switch.append(v)
        if switch:
            _add_issue(
                issues, "warning", "ADDRESSEE_SWITCH",
                f"第 {i + 1} 镜「{line}」一句话里换了说话对象（{'、'.join(switch)}）：只听声音分不清哪半句是对谁说的。",
                f"shots[{i}]",
                "一句台词只对一个人说；转头接电话、喊另一个人，另起一镜、以「喂」或名字开头。",
            )
            penalty += 2
    for i, s in enumerate(shots):
        if not isinstance(s, dict):
            continue
        line = str(s.get("dialogue") or "").strip()
        times = clock_mentions(line)
        if not times:
            continue
        near = " ".join(str(x.get("dialogue") or "") for x in shots[max(0, i - 3): i + 1] if isinstance(x, dict))
        if not DAYPART_RE.search(near):
            _add_issue(
                issues, "warning", "CLOCK_NO_DAYPART",
                f"第 {i + 1} 镜说了「{'、'.join(times)}」，前后台词里听不出是白天还是晚上：只听一遍的人会把时间算错。",
                f"shots[{i}]",
                "在这句里带上早上 / 下午 / 晚上 / 凌晨；同一件事的时间全片只用一种说法。",
            )
            penalty += 1
    obj = str(strategy.get("turn_object") or "").strip()
    form = str((script.get("meta") or {}).get("form") or "")
    if not obj and form in ("skit", "story"):
        _add_issue(
            issues, "warning", "MISSING_TURN_OBJECT",
            "strategy.turn_object 没写：结尾那一下落在哪样东西上（没有就写「无」）。",
            "strategy",
            "写下结尾转折靠的那样东西；它要在台词里被叫出名字。",
        )
        penalty += 1
    elif obj and obj not in ("无", "none", "-"):
        props = [p for p in ((script.get("bible") or {}).get("key_props") or []) if isinstance(p, dict)]
        words = {obj}
        for p in props:
            pname = str(p.get("name") or "")
            if pname and (pname in obj or obj in pname):
                words |= {pname, pname[-2:]} | {str(a) for a in p.get("aliases") or []}
        if len(obj) >= 3:
            words.add(obj[-2:])
        if not any(w and w in " ".join(spoken) for w in words):
            _add_issue(
                issues, "warning", "TURN_OBJECT_UNSAID",
                f"结尾转在「{obj}」上，可台词里一次也没叫出它的名字：只听声音的人不知道最后那一下落在什么上。",
                "strategy.turn_object",
                "让一个人在结尾前至少说一次它的名字（对一个不知道的人说，或吵架时说出来），不靠画面交代。",
            )
            penalty += 3
    return penalty
