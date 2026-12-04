"""Compile a DramaForge script into a 即梦 (jimeng-novel CLI / Seedance 2.5) project folder.

Seedance 2.5 renders one 4–30 s *segment* per generation, with several cuts inside it,
native dialogue + lip-sync, and up to 30 reference images bound in the prompt as
``{{别名}}``. So instead of one 3-second clip per shot (the old image→video workflow),
shots are packed into multi-shot segments and each segment becomes one paste-ready
prompt. The folder layout follows the jimeng-drama skill:

    README.md          项目卡（比例、风格句、单集时长、模型）
    story/E01.md       剧本审稿本
    cast/<名字>.md      角色 / 场景设定 + 出参考图用的 prompt 小节
    shots/E01.md       分段表 + 每段一个 ## S01 小节（小节正文 = 提交给视频模型的 prompt）
    NEXT.md            下一步怎么出图、出片（命令只列出，不执行，不花积分）

Nothing here calls the network or spends credits.
"""

import math
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from drama_forge.jimeng_templates import builtin_template
from drama_forge.modes import FORMS, get_mode

DEFAULT_VIDEO_MODEL = "Seedance_2.5"
SEG_MIN_SEC = 4  # Seedance 2.5 duration floor (`jimeng-novel model describe`)
SEG_MAX_SEC = 15  # a setup every 2.2 s at most on average: ≤6 setups (5 hard cuts) in 15 s
# Speech timing mirrors the jimeng-drama checker (count_chars.py): fast/slow reading rates,
# a pause per ellipsis/dash, a gap per speaker change, +0.5 s to close the segment.
CHAR_RATE = (3.5, 2.8)  # Chinese chars (and digits) per second: fast, slow
WORD_RATE = (2.5, 2.2)  # English words per second
PAUSE_SEC = (0.3, 0.6)  # per … or —
TURN_GAP_SEC = (0.3, 0.6)  # per speaker change
CLOSE_SEC = 0.5
# The references (and Jimeng takes asked for it) speak at ~1.4x everyday pace, 5.2–5.8 字/秒 while talking.
# Prompts ask for 1.4x; timing trusts 1.27x of the checker's fast rate (≈4.4 字/秒) to leave a margin.
PACE_ASK = 1.4
CLOSE_SEC_PACED = 0.3  # let the last word land before the cut
PACE_TRUST = 1.27
SETUP_MIN_SEC = 2.2  # average setup length floor: shorter setups tend to be dropped by the model
_PAUSE_MARK_RE = re.compile(r"(…+|\.{3,}|—+|-{2,})")

# Reference-sheet templates are built in (drama_forge.jimeng_templates) so every machine writes the same files;
# set DRAMA_FORGE_JIMENG_TEMPLATES (or pass template_dir) to read cast-*.md files from a folder instead.
TEMPLATE_ENV = "DRAMA_FORGE_JIMENG_TEMPLATES"

# Words that only waste attention in a video prompt, or render as artifacts.
_JUNK_TOKEN_RE = re.compile(
    r"\b(?:8k|4k|uhd|ue5|unreal engine|masterpiece|best quality|raw photo|raw|hdr|"
    r"cinematic realistic|photorealistic|hyper[- ]?realistic|cinematic|realistic)\b",
    re.IGNORECASE,
)
_FADE_RE = re.compile(r"[^，。；！]*(?:淡出|渐暗|入黑|黑场|暗角收拢)[^，。；！]*[，。；！]?")
_TIMECODE_RE = re.compile(r"(?<![\d.])0(?:\.\d+)?秒(?:内)?")  # "0秒入局" / "0.5秒变脸": models can't time this
_PAREN_RE = re.compile(r"[（(][^）)]*[）)]")
_ALIAS_BAD_CHARS_RE = re.compile(r"[\s{}#/\\:：=，,。;；!！?？\"'“”‘’<>|*]")


# --------------------------------------------------------------------------- helpers


_PROSE_QUOTE_RE = re.compile(r"[“\"]([^”\"]{1,12})[”\"]")


def _clean(text: str) -> str:
    """Strip image-generator junk tokens, fade-outs and hype punctuation from prompt prose.

    Quotes stay reserved for dialogue: a quoted 2–4 character word in prose becomes 【】 (one big
    in-picture word, which jimeng allows); longer quoted text just loses its quote marks.
    """
    t = str(text or "")
    t = _PROSE_QUOTE_RE.sub(lambda m: ("【" + m.group(1) + "】") if len(m.group(1)) <= 4 else m.group(1), t)
    t = t.replace("“", "").replace("”", "")
    t = _JUNK_TOKEN_RE.sub("", t)
    t = _FADE_RE.sub("", t)
    t = _TIMECODE_RE.sub("", t)
    t = t.replace("！", "。").replace("!", "。")
    t = re.sub(r"\s*,\s*", "，", t)
    t = re.sub(r"[，、]\s*[，、]+", "，", t)
    t = re.sub(r"[，、]\s*([。；])", r"\1", t)
    t = re.sub(r"。{2,}", "。", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip(" ，,、")


_EDIT_WORD_RE = re.compile(r"[^，。；]*(?:定格|BGM|配乐|背景音乐|Beat ?Drop|卡点|慢动作回放)[^，。；]*[，。；]?", re.I)


def _strip_edit_words(text: str) -> str:
    """Freeze frames, BGM hits and edit points belong to the edit (bgm_cue / editing_cues), not the video prompt."""
    return _EDIT_WORD_RE.sub("", str(text or "")).strip(" ，,；;")


def _sentence(text: str) -> str:
    t = _clean(text)
    if t and t[-1] not in "。；？…”":
        t += "。"
    return t


def _alias(name: str) -> str:
    """Turn a display name into a reference alias usable in `{{别名}}` and file names."""
    base = _PAREN_RE.sub("", str(name or "")).strip()
    base = base.split("：")[0].split(":")[0]
    base = _ALIAS_BAD_CHARS_RE.sub("", base)
    return base or "未命名"


def style_sentence(style_lock: str) -> str:
    """The project 风格句: the style lock minus aspect-ratio and watermark clauses (and junk tokens)."""
    parts = re.split(r"[，,]", _clean(style_lock))
    kept = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if re.search(r"\d+\s*:\s*\d+|竖屏|横屏|构图$|水印|文字|字幕|严禁|禁止|不要|无多余", p):
            continue
        kept.append(p)
    s = "，".join(kept)
    return s + ("。" if s and not s.endswith("。") else "")


def detect_medium(style_lock: str) -> str:
    s = str(style_lock or "")
    if re.search(r"3D|三维|皮克斯|迪士尼|CG|三渲二", s, re.IGNORECASE):
        return "cg3d"
    if re.search(r"动漫|二次元|漫画|赛璐璐|国漫|anime", s, re.IGNORECASE):
        return "anime2d"
    return "photoreal"


_MEDIUM_RESTATE = {
    "photoreal": "整张图是写实真人电影摄影质感。",
    "cg3d": "整张图是三维动画电影渲染质感。",
    "anime2d": "整张图是二维动漫插画质感。",
}

_TEXT_ONLY_HINT_RE = re.compile(r"第一人称|POV|群像|群演|路人们|众人")
_POV_RE = re.compile(r"第一人称|POV", re.IGNORECASE)
_ANIMAL_RE = re.compile(r"动物|宠物|猫|狗|犬|鸟|八哥|鹦鹉|兔|仓鼠|鸡|鸭|鹅|猪|羊|马|鱼|龟|蛇|鼠|猴|熊|狐狸|松鼠|刺猬")


def _is_animal(ch: Dict[str, Any]) -> bool:
    """An animal speaker: `kind: animal`, or a name/role that names an animal (unless `kind` says otherwise)."""
    kind = str(ch.get("kind") or "").strip().lower()
    if kind:
        return kind in ("animal", "动物", "pet", "宠物")
    return bool(_ANIMAL_RE.search(f"{ch.get('name', '')} {ch.get('role', '')}"))


def _uses_reference(entity: Dict[str, Any]) -> bool:
    """Whether an entity gets its own reference image. POV hands and crowd groups are written as text."""
    flag = entity.get("ref")
    if isinstance(flag, bool):
        return flag
    if entity.get("offscreen"):
        return False
    probe = f"{entity.get('name', '')} {entity.get('role', '')}"
    return not _TEXT_ONLY_HINT_RE.search(probe)


def _voice_brief(ch: Dict[str, Any]) -> str:
    """≤20-char voice description, reused verbatim so the voice stays the same across segments."""
    v = str(ch.get("voice_brief") or "").strip()
    if not v:
        v = _PAREN_RE.sub("", re.split(r"[，,；;。]", str(ch.get("voice_tone") or ""))[0]).strip()
    v = re.sub(r"\s*[，,；;]\s*", "、", v).strip("、。")  # it is joined to the line's tone with 、
    if len(v) > 20:
        cut = v.rfind("、", 0, 20)
        v = v[:cut] if cut > 0 else v[:20]
    return v


# --------------------------------------------------------------------------- segmenting


def _shot_dur(shot: Dict[str, Any]) -> float:
    try:
        return max(0.5, float(shot.get("end_sec", 0)) - float(shot.get("start_sec", 0)))
    except (TypeError, ValueError):
        return 3.0


def _auto_pack(shots: List[Dict[str, Any]], max_sec: int) -> List[List[Dict[str, Any]]]:
    """Fallback packing when the script has no `segments`: same scene, beat boundaries, ≤max_sec, ≤1 setup per 2.2 s."""
    segs: List[List[Dict[str, Any]]] = []
    cur: List[Dict[str, Any]] = []
    for shot in shots:
        if cur:
            cur_dur = sum(_shot_dur(s) for s in cur)
            new_scene = shot.get("scene_id") != cur[-1].get("scene_id")
            new_beat = shot.get("beat") != cur[-1].get("beat") and cur_dur >= SEG_MIN_SEC
            trial = cur + [shot]
            trial_dur = max(cur_dur + _shot_dur(shot), _speech_need(trial))
            too_long = trial_dur > max_sec
            too_talky = _line_count(trial) > _max_lines(trial_dur)
            too_many = len(trial) > _max_lines(trial_dur)
            if new_scene or new_beat or too_long or too_talky or too_many:
                segs.append(cur)
                cur = []
        cur.append(shot)
    if cur:
        segs.append(cur)
    return segs


def _explicit_pack(script: Dict[str, Any], shots: List[Dict[str, Any]]) -> Optional[List[List[Dict[str, Any]]]]:
    plan = script.get("segments")
    if not isinstance(plan, list) or not plan:
        return None
    by_id = {int(s.get("shot_id", i + 1)): s for i, s in enumerate(shots)}
    packed: List[List[Dict[str, Any]]] = []
    seen = set()
    for seg in plan:
        ids = [int(x) for x in (seg.get("shot_ids") or []) if str(x).strip().lstrip("-").isdigit()]
        group = [by_id[i] for i in ids if i in by_id and i not in seen]
        seen.update(ids)
        if group:
            packed.append(group)
    if seen != set(by_id):
        return None  # incomplete plan → fall back to auto packing
    return packed


def speech_seconds(text: str) -> Tuple[float, float]:
    """(fast, slow) seconds to say one line, using the jimeng checker's rates."""
    han = digits = words = 0
    in_word = False
    for ch in str(text or ""):
        cat = unicodedata.category(ch)
        if cat == "Lo" or cat == "Nd":
            if in_word:
                words += 1
                in_word = False
            if cat == "Lo":
                han += 1
            else:
                digits += 1
        elif cat.startswith("L"):
            in_word = True
        elif in_word and not (cat.startswith("M") or ch in "'’"):
            words += 1
            in_word = False
    if in_word:
        words += 1
    pauses = len(_PAUSE_MARK_RE.findall(str(text or "")))
    chars = han + digits
    fast = chars / CHAR_RATE[0] + words / WORD_RATE[0] + pauses * PAUSE_SEC[0]
    slow = chars / CHAR_RATE[1] + words / WORD_RATE[1] + pauses * PAUSE_SEC[1]
    return fast, slow


def paced_seconds(text: str) -> float:
    """Seconds to say one line at the drama's pace (1.4x asked, 1.27x trusted)."""
    return speech_seconds(text)[0] / PACE_TRUST


def _speech_need(shots: List[Dict[str, Any]]) -> float:
    """Seconds a segment needs for its dialogue at the trusted pace, plus a short close-out.

    No turn gaps: the trusted pace (≈4.4 字/秒) is already ~20% slower than what Jimeng delivers when asked for
    1.4x (5.2–5.6), and that slack is where the pauses between speakers go.
    """
    need = sum(paced_seconds(str(s.get("dialogue") or "")) for s in shots if str(s.get("dialogue") or "").strip())
    if not need:
        return 0.0
    return need + CLOSE_SEC_PACED


def _line_count(shots: List[Dict[str, Any]]) -> int:
    return sum(1 for s in shots if str(s.get("dialogue") or "").strip())


def _max_lines(seconds: float) -> int:
    """Setups (and so lines: one line per setup) a segment of this length holds."""
    return max(2, int(seconds / SETUP_MIN_SEC + 1e-6))  # avoid 6.6 // 2.2 == 2.0


def _integer_split(durs: List[float], total: int, weights: List[float]) -> List[int]:
    """Split `total` whole seconds across shots in proportion to `durs`, each ≥1, summing exactly."""
    n = len(durs)
    if n == 0:
        return []
    base_sum = sum(durs) or float(n)
    raw = [d / base_sum * total for d in durs]
    out = [max(1, int(math.floor(r))) for r in raw]
    # hand out the remainder by largest fractional part (ties → heavier speech weight)
    order = sorted(range(n), key=lambda i: (raw[i] - math.floor(raw[i]), weights[i]), reverse=True)
    k = 0
    while sum(out) < total:
        out[order[k % n]] += 1
        k += 1
    while sum(out) > total:
        idx = max(range(n), key=lambda i: out[i])
        if out[idx] <= 1:
            break
        out[idx] -= 1
    return out


def plan_segments(
    script: Dict[str, Any],
    max_sec: int = SEG_MAX_SEC,
    min_sec: int = SEG_MIN_SEC,
) -> List[Dict[str, Any]]:
    """Group shots into generation segments with whole-second timings.

    Uses the writer's `segments` plan when it covers every shot, otherwise auto-packs.
    Each segment is stretched (never shrunk) so its dialogue fits Seedance's natural
    speech rate; the stretch is reported so the edit can be checked.
    """
    shots = [s for s in (script.get("shots") or []) if isinstance(s, dict)]
    plan_meta = {}
    for seg in script.get("segments") or []:
        if isinstance(seg, dict) and seg.get("shot_ids"):
            plan_meta[tuple(int(x) for x in seg["shot_ids"] if str(x).strip().lstrip("-").isdigit())] = seg

    groups = _explicit_pack(script, shots)
    source = "script" if groups else "auto"
    if not groups:
        groups = _auto_pack(shots, max_sec)

    result: List[Dict[str, Any]] = []
    for idx, group in enumerate(groups, 1):
        durs = [_shot_dur(s) for s in group]
        planned = sum(durs)
        need = _speech_need(group)
        total = int(math.ceil(max(planned, need, float(min_sec)) - 1e-6))
        weights = [paced_seconds(str(s.get("dialogue") or "")) for s in group]
        # Speech-heavy shots absorb the stretch: a shot is never shorter than its own line.
        if need > planned:
            durs = [max(d, w + 0.3) for d, w in zip(durs, weights)]
        ints = _integer_split(durs, total, weights)
        meta = plan_meta.get(tuple(int(s.get("shot_id", 0)) for s in group), {})
        warnings = []
        if total > max_sec:
            warnings.append(f"段长 {total}s 超过建议上限 {max_sec}s（Seedance 2.5 最长 30s，但超过 15s 镜头更容易被跳过）")
        if len(group) > _max_lines(total):
            warnings.append(f"{total}s 里 {len(group)} 个镜头（每个机位至少 2.5s，最多 {_max_lines(total)} 个），短的会被模型吞掉")
        elif _line_count(group) > _max_lines(total):
            warnings.append(f"{total}s 里 {_line_count(group)} 句台词（一个机位一句，最多 {_max_lines(total)} 句），建议拆段")
        if total - planned >= 1.0 and need > planned:
            warnings.append(f"台词需要约 {need:.1f}s，原计划 {planned:.1f}s，已拉长到 {total}s")
        scenes = list(dict.fromkeys(str(s.get("scene_id") or "") for s in group))
        if len(scenes) > 1:
            warnings.append("一段里跨了多个场景：每段只挂一张场景图，建议拆段")
        result.append(
            {
                "segment_id": idx,
                "key": f"S{idx:02d}",
                "shots": group,
                "shot_seconds": ints,
                "duration": total,
                "planned_duration": round(planned, 1),
                "speech_need": round(need, 1),
                "function": str(meta.get("function") or group[0].get("beat") or ""),
                "tier": str(meta.get("tier") or ""),
                "mood": str(meta.get("mood") or ""),
                "scene_ids": scenes,
                "source": source,
                "warnings": warnings,
            }
        )
    return result


# --------------------------------------------------------------------------- prompt compiler


class _Cast:
    def __init__(self, script: Dict[str, Any]):
        bible = script.get("bible") or {}
        self.ratio = str((script.get("meta") or {}).get("aspect_ratio") or "9:16")
        self.vertical = self.ratio == "9:16"
        self.main_view = self.ratio != "16:9"  # scene master is 16:9; any other ratio gets a 主机位 version in its own ratio
        self.style = style_sentence(bible.get("global_style_lock", ""))
        self.medium = detect_medium(bible.get("global_style_lock", ""))
        self.chars: Dict[str, Dict[str, Any]] = {}
        used_aliases: Dict[str, int] = {}
        for ch in bible.get("characters") or []:
            if not isinstance(ch, dict) or not ch.get("id"):
                continue
            alias = _alias(ch.get("name") or ch["id"])
            if alias in used_aliases:
                used_aliases[alias] += 1
                alias = f"{alias}{used_aliases[alias]}"
            else:
                used_aliases[alias] = 1
            self.chars[ch["id"]] = {
                **ch,
                "alias": alias,
                "use_ref": _uses_reference(ch),
                "pov": bool(_POV_RE.search(f"{ch.get('name', '')} {ch.get('role', '')}")) and not _uses_reference(ch),
                "animal": _is_animal(ch),
                "offscreen": bool(ch.get("offscreen")),
                "voice": _voice_brief(ch),
            }
        self.scenes: Dict[str, Dict[str, Any]] = {}
        for sc in bible.get("scenes") or []:
            if not isinstance(sc, dict) or not sc.get("id"):
                continue
            alias = _alias(sc.get("name") or sc["id"])
            if alias in used_aliases:
                used_aliases[alias] += 1
                alias = f"{alias}{used_aliases[alias]}"
            else:
                used_aliases[alias] = 1
            tod = _scene_header_bits(sc)[0]  # 日 / 夜: the reference picture is drawn at the scene's own time of day
            self.scenes[sc["id"]] = {**sc, "alias": alias, "use_ref": _uses_reference(sc), "tod": tod,
                                     "base_key": tod, "main_key": f"{tod}·主机位"}
        self.props = [p for p in (bible.get("key_props") or []) if isinstance(p, dict) and p.get("name")]

        # Name → {{alias}} substitution table (only for characters with reference images).
        pairs: List[Tuple[str, str]] = []
        for ch in self.chars.values():
            if not ch["use_ref"]:
                continue
            for nm in {str(ch.get("name") or ""), ch["alias"]}:
                nm = nm.strip()
                if len(nm) >= 2:
                    pairs.append((nm, ch["alias"]))
        # Prop and scene names that merely contain a character name (会员卡, 健身房前台) stay as they are.
        words = [str(p.get("name") or "").strip() for p in self.props]
        words += [str(sc.get("name") or "").strip() for sc in self.scenes.values()] + [sc["alias"] for sc in self.scenes.values()]
        names = [p[0] for p in pairs]
        pairs += [(w, "") for w in set(words) if w and w not in names and any(n in w for n in names)]
        pairs.sort(key=lambda p: len(p[0]), reverse=True)
        self._name_map = dict(pairs)
        self._name_re = re.compile("|".join(re.escape(p[0]) for p in pairs)) if pairs else None

    def tag(self, text: str) -> str:
        if not self._name_re:
            return text
        def swap(m: "re.Match[str]") -> str:
            alias = self._name_map[m.group(0)]
            return "{{" + alias + "}}" if alias else m.group(0)

        return self._name_re.sub(swap, text)

    def who(self, cid: str) -> str:
        ch = self.chars.get(cid)
        if not ch:
            return cid
        return "{{" + ch["alias"] + "}}" if ch["use_ref"] else str(ch["alias"])


_INSERT_SHOT_RE = re.compile(r"插入|手部|物件特写|道具特写|脚部")
# an action that opens on a hand or an object close-up is an insert even when the framing fields do not say so
_INSERT_ACTION_RE = re.compile(r"\s*(?:插入镜?[:：]?|手部(?:插入|特写)|道具特写|物件特写)")
_HAND_CLOSEUP_RE = re.compile(r"\s*(?:[^，。；]{1,8}?的(?:左|右|双)?手(?!机)|一只[^，。；]{0,6}的?手)")
_BACK_VIEW_RE = re.compile(r"([^，,。；;\s]{0,8})背影")


def _quoted(line: str) -> str:
    """“line”。 — without a second full stop when the line already ends in one (……。”。)."""
    line = line.strip()
    return f"“{line}”" if re.search(r"[。！？!?…~～]$", line) else f"“{line}”。"


# a different modifier right before the head noun names a different object (黑色手机, 大红塑料袋, 铁皮箱)
_COLOUR_CHARS = set("色红黑白蓝绿黄粉灰紫金银新旧大小铁木布皮塑瓷玻")


def _mentions(name: str, text: str, aliases: Any = (), look: str = "") -> bool:
    """True if the prop is named: its full name, an alias, or a 3-character run / 2-character head noun of it
    (玻璃糖罐 → 糖罐) that is not part of a different object (黑色手机 is not 粉壳旧手机, 大红塑料袋 is not 三角塑料袋).
    A modifier the prop's own `look` uses (棕色 for a 棕色牛皮纸袋) does not make it a different object."""
    name = _PAREN_RE.sub("", name).strip()
    if not name:
        return False
    if name in text or any(str(a).strip() and str(a).strip() in text for a in (aliases or ())):
        return True
    parts = [name[i : i + 3] for i in range(max(0, len(name) - 2))]
    if len(name) >= 3 and re.fullmatch(r"[\u4e00-\u9fff]{2}", name[-2:]):
        parts.append(name[-2:])
    for part in parts:
        for m in re.finditer(re.escape(part), text):
            # grow the match backwards along the name (料袋 in 大红塑料袋 → 塑料袋), then judge what precedes it
            i, start = name.find(part), m.start()
            while i > 0 and start > 0 and text[start - 1] == name[i - 1]:
                i, start = i - 1, start - 1
            before = text[start - 1] if start else ""
            if before == "的":  # 满满的糖罐 is the jar; 黑色的手机 is another phone
                ahead = text[max(0, start - 3) : start - 1]
                if not any(c in _COLOUR_CHARS and c not in name and c not in look for c in ahead):
                    return True
                continue
            if before not in _COLOUR_CHARS or before in name[:i] or before in look:
                return True
    return False


def _prop_look(prop: Dict[str, Any], first_shot: int) -> str:
    """The prop's appearance as of a segment's first shot: `appearance_by_shot` entries override the base look."""
    look = str(prop.get("appearance") or "")
    for st in sorted((x for x in (prop.get("appearance_by_shot") or []) if isinstance(x, dict)),
                     key=lambda x: int(x.get("from_shot", 0) or 0)):
        try:
            if int(st.get("from_shot", 0)) <= first_shot:
                look = str(st.get("appearance") or look)
        except (TypeError, ValueError):
            continue
    return look


def _sfx_tags(sfx: str) -> str:
    parts = [p.strip() for p in re.split(r"[+＋、/]|\s{2,}", str(sfx or "")) if p.strip()]
    return "".join(f"<{p}>" for p in parts)


def _shot_line(cast: _Cast, shot: Dict[str, Any], k: int, secs: int, spoken: set, voices: set) -> str:
    size = str(shot.get("shot_size") or "").strip()
    angle = str(shot.get("camera_angle") or "").strip()
    head = cast.tag("，".join(x for x in (size, angle) if x))
    action = cast.tag(_sentence(shot.get("visual_action", "")))
    move = cast.tag(_sentence(_strip_edit_words(_clean(shot.get("camera_movement", "")))))

    on_screen = [c for c in (shot.get("characters") or []) if c in cast.chars]
    speaker = str(shot.get("speaker") or "").strip()
    dialogue = str(shot.get("dialogue") or "").strip()
    # an insert of hands or an object shows no mouth at all: no lip-sync, no "lips closed" for anyone
    act = str(shot.get("visual_action") or "")
    insert = bool(_INSERT_SHOT_RE.search(f"{size} {angle}") or _INSERT_ACTION_RE.match(act)
                  or ("特写" in size and "大特写" not in size and _HAND_CLOSEUP_RE.match(act)))
    tone = re.sub(r"\s*[/／|，,；;]\s*", "、", str(shot.get("dialogue_tone") or "").strip()).strip("、")

    speech = ""
    if dialogue:
        ch = cast.chars.get(speaker)
        name = cast.who(speaker) if ch else (speaker or "画外人声")
        voice = ch["voice"] if ch else ""
        first_time = speaker not in spoken
        spoken.add(speaker)
        voice_words = [w for w in re.split(r"[、，,]", voice) if len(w) >= 2] if voice else []
        tone_parts = []
        for t in tone.split("、"):
            if first_time:
                for w in voice_words:
                    t = t.replace(w, "")
            t = re.sub(r"(地|的)$", "", t.strip("、，, "))  # it is wrapped as “用___的语气”
            if t and t not in tone_parts and not (first_time and voice and t in voice):
                tone_parts.append(t)
        manner = "、".join(x for x in ([voice] if first_time and voice else []) + tone_parts if x)
        # Lip-sync only for someone visibly in frame; a POV protagonist never shows their mouth.
        lip_ok = bool(ch) and speaker in on_screen and not ch["pov"]
        # an insert of hands or an object shows no mouth: the line plays over it as the speaker's voice
        framing = f"{shot.get('shot_size', '')} {shot.get('camera_angle', '')}"
        if lip_ok and insert:
            lip_ok = False
        # a back view is the speaker's own only when it names no one else (过肩: the back in front is the listener's)
        back = _BACK_VIEW_RE.search(framing)
        if lip_ok and back and "过肩" not in framing:
            others = [c for c in on_screen if c != speaker and cast.chars.get(c)]
            if not any(str(cast.chars[c].get("name") or "") in back.group(1) for c in others):
                lip_ok = False
        source = cast.tag(_clean(shot.get("voice_source") or ""))
        if lip_ok:
            how = f"用{manner}的语气，" if manner else ""
            mouth = "嘴" if ch["animal"] else "嘴唇"
            # a mask over the mouth (worn in the action or in the costume, not taken off here): no lips to draw
            worn = f"{action} {ch.get('costume', '')} {ch.get('appearance', '')} {ch.get('outfit', '')}"
            masked = not ch["animal"] and "口罩" in worn and not re.search(r"(摘|拉|扯|褪)(下|掉|开)[^，。]{0,4}口罩|口罩(摘|拉|扯|褪)(下|掉|开)", action)
            if masked:
                speech = f"{name}{how}戴着口罩说话，口罩随每个字轻轻起伏，口罩一直戴着、不露嘴，说：{_quoted(dialogue)}"
            elif ch["animal"]:
                speech = f"{name}{how}{mouth}随每个字清晰地一张一合，说：{_quoted(dialogue)}说完{mouth}合拢。"
            else:
                speech = f"{name}{how}嘴唇随每个字清晰地一开一合，说：{_quoted(dialogue)}说完嘴唇合拢。"
            voices.add("角色台词")
        elif source:
            desc = f"（{manner}）" if manner else ""
            speech = f"{source}里传出{name}的声音{desc}：{_quoted(dialogue)}"
            voices.add("画外人声")
        else:
            desc = f"（{manner}）" if manner else ""
            speech = f"画外响起{name}的声音{desc}：{_quoted(dialogue)}"
            voices.add("画外人声")
        listeners = [] if insert else [c for c in on_screen if cast.chars[c]["use_ref"] and (c != speaker or not lip_ok)]
        already_closed = "嘴唇紧闭" in action or "闭着嘴" in action
        quiet = [c for c in listeners if not (already_closed and cast.who(c) in action)]
        if quiet:
            speech += "".join(f"{cast.who(c)}{'不出声' if cast.chars[c]['animal'] else '嘴唇紧闭不说话'}。" for c in quiet)

    body = "".join(x for x in (action, move, speech) if x)
    sfx = _sfx_tags(shot.get("sfx", ""))
    lead = f"分镜{k}：{secs}秒：" + (f"{head}。" if head else "")
    return lead + body + sfx


def compile_segment_prompt(cast: _Cast, seg: Dict[str, Any]) -> Tuple[str, List[Tuple[str, str]]]:
    """Return (prompt body, refs) for one segment. refs = [(alias, relative image path)] in prompt order."""
    shots = seg["shots"]
    refs: List[Tuple[str, str]] = []
    ref_lines: List[str] = []

    # Characters fully on screen in this segment, in order of first appearance.
    char_order: List[str] = []
    for s in shots:
        for c in s.get("characters") or []:
            if c in cast.chars and c not in char_order:
                char_order.append(c)
    for cid in char_order:
        ch = cast.chars[cid]
        if ch["use_ref"]:
            refs.append((ch["alias"], f"cast/{ch['alias']}.默认.png"))
            ref_lines.append(f"{{{{{ch['alias']}}}}} 是角色{ch['alias']}的形象参考（长相、发型、服装以此为准）。")

    scene = cast.scenes.get(seg["scene_ids"][0]) if seg["scene_ids"] else None
    scene_decl = ""
    if scene:
        if scene["use_ref"]:
            version = scene["main_key"] if cast.main_view else scene["base_key"]
            refs.append((scene["alias"], f"cast/{scene['alias']}.{version}.png"))
            ref_lines.append(f"{{{{{scene['alias']}}}}} 是场景参考（空间结构、陈设、光线以此为准）。")
            scene_decl = f"本片段场景设定在：{{{{{scene['alias']}}}}}。"
        else:
            desc = _clean(f"{scene.get('layout', '')}，{scene.get('lighting', '')}")
            scene_decl = f"本片段场景设定在：{scene['alias']}，{desc}。"
        env = _clean(scene.get("ambience") or "")
        if env:
            scene_decl += cast.tag(_sentence(env))

    seg_text = " ".join(f"{s.get('visual_action', '')} {s.get('dialogue', '')}" for s in shots)
    first_id = int(shots[0].get("shot_id", 0) or 0) if shots else 0
    for p in cast.props:
        if _mentions(str(p["name"]), seg_text, p.get("aliases"), str(p.get("appearance") or "")):
            look = _prop_look(p, first_id)
            if look.strip():
                scene_decl += f"{p['name']}：{cast.tag(_sentence(look))}"

    # text-only characters on screen (POV hands, crowds) get one descriptive line
    for cid in char_order:
        ch = cast.chars[cid]
        if not ch["use_ref"]:
            desc = _clean(f"{ch.get('appearance', '')}")
            if desc:
                scene_decl += f"{ch['alias']}：{_sentence(desc)}"

    mood = _strip_edit_words(_clean(seg.get("mood") or ""))
    if mood:
        scene_decl += f"整体电影感基调：{cast.tag(_sentence(mood))}"
    scene_decl += f"生成一个由以下{len(shots)}个分镜组成的视频。"

    spoken: set = set()
    voices: set = set()
    shot_lines = [
        _shot_line(cast, s, k, secs, spoken, voices)
        for k, (s, secs) in enumerate(zip(shots, seg["shot_seconds"]), 1)
    ]

    bed = _clean((scene or {}).get("sound_bed") or "")
    if bed and shot_lines:
        shot_lines[0] += f"<{bed}，持续>"

    # A {{name}} with no reference attached is rejected by jimeng-novel, and a named person who
    # is not in frame tends to get drawn in. Keep the binding only for this segment's references.
    ref_aliases = {a for a, _ in refs}
    stray = set()

    def _untag(m: "re.Match[str]") -> str:
        if m.group(1) in ref_aliases:
            return m.group(0)
        stray.add(m.group(1))
        return m.group(1)

    scene_decl = re.sub(r"\{\{([^}]+)\}\}", _untag, scene_decl)
    shot_lines = [re.sub(r"\{\{([^}]+)\}\}", _untag, ln) for ln in shot_lines]
    # A device named after its owner ("王总桌上的手机") only names them: not worth a warning when they are off-segment.
    device_names = set()
    for s_ in shots:
        device_names |= set(re.findall(r"\{\{([^}]+)\}\}", cast.tag(_clean(s_.get("voice_source") or ""))))
    # A voice from a phone / off screen names its speaker in the exporter's own words ("手机里传出X的声音"):
    # that is the intended staging, not a stray person, unless the action also puts them in the picture.
    voice_only = {
        cast.chars[s_["speaker"]]["alias"] for s_ in shots
        if s_.get("speaker") in cast.chars and str(s_.get("dialogue") or "").strip()
        and s_.get("speaker") not in (s_.get("characters") or [])
    }
    device_names |= voice_only
    stray -= {n for n in device_names if not any(n in cast.tag(_clean(s_.get("visual_action") or "")) for s_ in shots)}
    if stray:
        seg.setdefault("warnings", []).append(
            f"提到了不在本段画面里的角色：{'、'.join(sorted(stray))}（已去掉参考绑定；模型仍可能把人画进来，能删就删）"
        )

    tail_voices = "、".join(v for v in ("角色台词", "画外人声") if v in voices)
    lines = [f"基础视觉风格：{cast.style}", "", "画面具体需要展示的内容："]
    lines += ref_lines
    lines.append(scene_decl)
    lines += shot_lines
    if not voices:
        lines.append("画面中所有出镜角色全程不说话。")
    elif "角色台词" in voices:
        lines.append(f"所有台词语速偏快，约日常说话的{PACE_ASK:g}倍，一句接一句，换人说话时不留长停顿。")
    if seg.get("tier") == "爆":
        lines.append("这一段的反应演得大而清楚：听到要紧的话，眉眼和嘴先变，再带动肩和手；反应紧跟在上一句之后，不拖；脸不变形，不看镜头。")
    lead = f"声音只有{tail_voices}、环境声和动作音效" if tail_voices else "声音只有环境声和动作音效"
    lines.append(f"{lead}；不要生成 BGM，不要生成旁白字幕、台词字幕或对白字幕。")
    return "\n".join(lines), refs


# --------------------------------------------------------------------------- cast / scene files


def _template_section(template_dir: str, filename: str, heading: str) -> Optional[str]:
    text = ""
    path = os.path.join(template_dir, filename) if template_dir else ""
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as fp:
            text = fp.read()
    else:
        text = builtin_template(filename)
    if not text:
        return None
    m = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return m.group(1).strip("\n") if m else None


def _fill_fixed_blocks(section: str, style: str, subject: str, anchors: List[str]) -> str:
    """Fill a jimeng template section: style line, subject paragraph and identity marks; fixed 【】 blocks verbatim."""
    paras = re.split(r"\n\s*\n", section.strip())
    out: List[str] = []
    for p in paras:
        if p.startswith("<<资产风格句") or p.startswith("<<风格句"):
            out.append(style)
        elif p.startswith("<<主体段"):
            out.append(subject)
        elif "<<身份标记" in p:
            if anchors:
                out.append(re.sub(r"<<身份标记[^>]*>>", "\n".join(anchors), p))
            # no anchors → drop the whole identity block
        else:
            out.append(p)
    return "\n\n".join(out)


def _ref_reason(ch: Dict[str, Any]) -> str:
    if ch["use_ref"]:
        return "出三视图设定图"
    if ch.get("offscreen"):
        return "不出图（只出声不出镜，分镜里写成画外声或设备里的声音）"
    if ch.get("pov"):
        return "不出图（第一人称视角，只露手和袖口，分镜正文里用文字描述）"
    return "不出图（群像 / 路人，分镜正文里用文字描述）"


def render_character_md(cast: _Cast, ch: Dict[str, Any], template_dir: str) -> str:
    alias = ch["alias"]
    look = "；".join(x for x in (_clean(ch.get("appearance", "")), _clean(ch.get("outfit_lock", ""))) if x)
    anchor = _clean(ch.get("visual_anchor", ""))
    lines = [
        f"# {alias}",
        "",
        "## 设定",
        "",
        f"- 分级：{ch.get('role', '')}",
        f"- 外观白描：{look}",
        f"- 身份标记：{anchor}",
        f"- 音色：{ch['voice']}",
        f"- 参考图：{_ref_reason(ch)}",
        "- 造型清单：默认",
        "",
    ]
    if not ch["use_ref"]:
        return "\n".join(lines)
    subject = f"{alias}，{look}。" + (f"标志：{anchor}。" if anchor else "") + _MEDIUM_RESTATE[cast.medium]
    kind = "cast-animal" if ch.get("animal") else "cast-character"
    section = _template_section(template_dir, f"{kind}.{cast.medium}.md", "默认")
    lines += ["## 默认", ""]
    if section:
        lines.append(_fill_fixed_blocks(section, cast.style, subject, [anchor] if anchor else []))
    else:
        lines += [cast.style, "", subject, "", _clean(ch.get("reference_image_prompt", ""))]
    lines.append("")
    return "\n".join(lines)


def render_scene_md(cast: _Cast, sc: Dict[str, Any], template_dir: str, vertical: bool = False) -> str:
    alias = sc["alias"]
    desc = _sentence(sc.get("layout", ""))
    light = _sentence(sc.get("lighting", ""))
    base, main_key = sc["base_key"], sc["main_key"]
    dusk = re.search(r"傍晚|黄昏", f"{sc.get('ambience', '')} {sc.get('lighting', '')}")
    tod_word = "夜晚" if sc["tod"] == "夜" else ("傍晚" if dusk else "白天")
    lines = [
        f"# {alias}",
        "",
        "## 设定",
        "",
        f"- 描述：{desc}",
        f"- 光线：{light}",
        f"- 环境：{_clean(sc.get('ambience', ''))}",
        f"- 持续底噪：{_clean(sc.get('sound_bed', ''))}",
        f"- 参考图：{'出场景图' if sc['use_ref'] else '不出图（分镜正文里用文字描述）'}",
        f"- 版本清单：{base}（16:9 母版，{tod_word}）" + (f"；{main_key}（{cast.ratio}）" if cast.main_view else ""),
        "",
    ]
    if not sc["use_ref"]:
        return "\n".join(lines)
    subject = f"{alias}，{tod_word}。{desc}{light}"
    day = _template_section(template_dir, f"cast-scene.{cast.medium}.md", "日")
    lines += [f"## {base}", ""]
    lines.append(_fill_fixed_blocks(day, cast.style, subject, []) if day else f"{cast.style}\n\n{subject}")
    lines.append("")
    if cast.main_view:
        main = _template_section(template_dir, f"cast-scene.{cast.medium}.md", "日·主机位")
        lines += [f"## {main_key}", ""]
        if main:
            main = main.replace("{{<<场景名>>}}", "{{" + alias + "}}").replace("9:16 竖版", f"{cast.ratio} ")
            lines.append(_fill_fixed_blocks(main, cast.style, subject, []))
        else:
            lines.append(
                f"{cast.style}\n\n{{{{{alias}}}}}是同一空间的母版画面：材质、光源方向、色调、年代与陈设保持一致，"
                f"不新增母版里不存在的大件陈设。\n\n{subject}\n\n单张 {cast.ratio} 完整场景画面，空置的空间本身。"
            )
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- story (jimeng unified script format)


def _scene_header_bits(sc: Dict[str, Any]) -> Tuple[str, str]:
    probe = f"{sc.get('ambience', '')} {sc.get('lighting', '')} {sc.get('layout', '')}"
    # dusk (傍晚/黄昏) still reads as day light unless night is named too
    day = "夜" if re.search(r"夜|晚上|凌晨", probe) else "日"
    inout = "外" if re.search(r"室外|户外|街|门口|路边|广场|村口|天台|操场|雪地|田", probe) and "室内" not in probe else "内"
    return day, inout


def render_story_md(script: Dict[str, Any], cast: "_Cast", episode: str) -> str:
    """Episode script in the jimeng-drama unified format (## 场N 日/夜 内/外 地点 / 出场 / △ / 人名：台词)."""
    meta = script.get("meta") or {}
    shots = [s for s in (script.get("shots") or []) if isinstance(s, dict)]
    out = [f"# {episode} {meta.get('title', '')}".rstrip(), ""]
    groups: List[List[Dict[str, Any]]] = []
    for shot in shots:
        if groups and groups[-1][-1].get("scene_id") == shot.get("scene_id"):
            groups[-1].append(shot)
        else:
            groups.append([shot])
    for n, group in enumerate(groups, 1):
        sc = cast.scenes.get(group[0].get("scene_id"), {"alias": str(group[0].get("scene_id") or "场景")})
        day, inout = _scene_header_bits(sc)
        present: List[str] = []
        for s in group:
            ids = list(s.get("characters") or [])
            if str(s.get("dialogue") or "").strip() and s.get("speaker"):
                ids.append(s["speaker"])
            for c in ids:
                nm = cast.chars.get(c, {}).get("alias", c)
                if nm and nm not in present:
                    present.append(nm)
        out += [f"## 场{n} {day} {inout} {sc['alias']}", f"出场：{'、'.join(present)}"]
        for s in group:
            action = _clean(s.get("visual_action", ""))
            if action:
                out.append(f"△ {action}")
            line = str(s.get("dialogue") or "").strip()
            if line:
                spk = s.get("speaker") or ""
                ch = cast.chars.get(spk)
                nm = ch["alias"] if ch else (spk or "旁白")
                tone = re.sub(r"[，,/／；;]", "、", str(s.get("dialogue_tone") or "")).strip("、")
                if ch and (ch["pov"] or ch["offscreen"] or spk not in (s.get("characters") or [])):
                    tone = "vo"
                out.append(f"{nm}（{tone}）：{line}" if tone else f"{nm}：{line}")
        out.append("")
    return "\n".join(out)


# --------------------------------------------------------------------------- project writer


def _q(s: str) -> str:
    return "'" + str(s).replace("'", "'\\''") + "'"


def render_shots_md(script: Dict[str, Any], cast: _Cast, segments: List[Dict[str, Any]], episode: str) -> Tuple[str, Dict[str, List[Tuple[str, str]]]]:
    title = (script.get("meta") or {}).get("title", "")
    compiled = {seg["key"]: compile_segment_prompt(cast, seg) for seg in segments}

    out = [
        f"<!-- 由 pov-drama-forge 生成（{title}）。每个 ## S01 小节原样提交给视频模型；本注释、分段表和清单不提交。 -->",
        f"# {episode} 分镜",
        "",
        "| 段 | 时长 | 功能·档位 | 主运镜 | 参考（别名=路径） | 台词 |",
        "|---|---|---|---|---|---|",
    ]
    for seg in segments:
        _, refs = compiled[seg["key"]]
        moves = [str(s.get("camera_movement") or "") for s in seg["shots"]]
        main_move = max(moves, key=moves.count) if moves else ""
        func = "·".join(x for x in (seg["function"], seg["tier"]) if x)
        ref_cell = "<br>".join(f"{a}={p}" for a, p in refs) or "—"
        lines_cell = "<br>".join(
            f"{cast.chars.get(s.get('speaker'), {}).get('alias', s.get('speaker', ''))}：“{s.get('dialogue')}”"
            for s in seg["shots"]
            if str(s.get("dialogue") or "").strip()
        ) or "—"
        out.append(f"| {seg['key']} | {seg['duration']}s | {func} | {main_move} | {ref_cell} | {lines_cell} |")

    out += ["", "持续状态清单（各段逐字取用）："]
    for p in cast.props:
        out.append(f"- 道具：{p['name']}：{_clean(p.get('appearance', ''))}")
    for sc in cast.scenes.values():
        amb = _clean(sc.get("ambience", ""))
        out.append(f"- 环境：{sc['alias']}：{_clean(sc.get('lighting', ''))}" + (f"；{amb}" if amb else ""))
    for seg in segments:
        present = []
        for s in seg["shots"]:
            for c in s.get("characters") or []:
                nm = cast.chars.get(c, {}).get("alias", c)
                if nm not in present:
                    present.append(nm)
        out.append(f"- 在场：{seg['key']}：{'、'.join(present) or '无人'}")

    warn = [(seg["key"], w) for seg in segments for w in seg["warnings"]]
    if warn:
        out += ["", "导出提醒（不提交）："]
        out += [f"- {k}：{w}" for k, w in warn]

    for seg in segments:
        body, _ = compiled[seg["key"]]
        out += ["", f"## {seg['key']}", "", body]
    out.append("")
    return "\n".join(out), {k: v[1] for k, v in compiled.items()}


def render_project_readme(script: Dict[str, Any], cast: _Cast, segments: List[Dict[str, Any]], model: str) -> str:
    meta = script.get("meta") or {}
    strategy = script.get("strategy") or {}
    mode = get_mode(str(meta.get("mode", "A")))
    total = sum(s["duration"] for s in segments)
    lo, hi = mode.duration_range
    if str(meta.get("form") or "") in FORMS:
        lo, hi = FORMS[str(meta["form"])].duration_range
    return "\n".join(
        [
            f"# {meta.get('title', '')}",
            "",
            f"- 比例：{meta.get('aspect_ratio', '9:16')}",
            f"- 风格句：{cast.style}",
            f"- 媒介：{cast.medium}",
            f"- 集数：1",
            f"- 单集时长：{lo}-{hi} 秒",
            f"- 本集实际：{total} 秒，{len(segments)} 段",
            f"- 视频模型：{model}（每段时长 4–30 秒，整数）",
            f"- 题材模式：{mode.code} · {mode.name}",
            f"- 一句话：{strategy.get('logline', '')}",
            "- 进度：剧本 ✅ 分镜 ✅ 角色图 ⬜ 场景图 ⬜ 片段 ⬜ 合成 ⬜",
            "",
            "## 假设",
            "",
            "- 剧本由 pov-drama-forge 生成；风格句、比例在第一次花积分前请确认。",
            f"- 台词节奏按参考爆款：prompt 要求约日常 {PACE_ASK:g} 倍语速（实测出片 5.2–5.6 字/秒），段长按 {PACE_TRUST:g} 倍（约 {CHAR_RATE[0] * PACE_TRUST:.1f} 字/秒）留余量；count_chars.py 按日常语速计时，它报的“偏紧/对白偏多”是预期的。",
            "",
            "## 用户约束清单",
            "",
            f"- 选题：{meta.get('topic', '')}",
            "",
        ]
    )


def render_next_steps(script: Dict[str, Any], cast: _Cast, segments: List[Dict[str, Any]], refs: Dict[str, List[Tuple[str, str]]], model: str, episode: str) -> str:
    meta = script.get("meta") or {}
    ratio = meta.get("aspect_ratio", "9:16")
    title = meta.get("title", "短剧")
    out = [
        "# 下一步：出图 → 出片",
        "",
        "最省事：在这个文件夹里对 Claude 说「用即梦短剧把这个项目出图出片」，即梦短剧技能会接着做（先报价，你同意才花积分）。",
        "",
        "想自己跑也行。下面的命令**只列出来，没有执行**；`node create` 只建节点不扣费，`node run` 才扣积分，跑之前先 `credit estimate`。",
        "",
        "在本文件夹里运行：",
        "",
        "```bash",
        f"jimeng-novel init --title {_q(title)}",
        "```",
        "",
        "## 1. 角色图、场景图",
        "",
        "图片模型先 `jimeng-novel model list` 挑一个，全项目用同一个，下面写作 <图片模型>。",
        "",
        "```bash",
    ]
    for ch in cast.chars.values():
        if ch["use_ref"]:
            out.append(
                f"jimeng-novel node create --key {_q('cast/' + ch['alias'] + '.默认')} --type image --model <图片模型> "
                f"--prompt-file {_q('cast/' + ch['alias'] + '.md#默认')} --param ratio=16:9"
            )
    for sc in cast.scenes.values():
        if sc["use_ref"]:
            out.append(
                f"jimeng-novel node create --key {_q('cast/' + sc['alias'] + '.' + sc['base_key'])} --type image --model <图片模型> "
                f"--prompt-file {_q('cast/' + sc['alias'] + '.md#' + sc['base_key'])} --param ratio=16:9"
            )
    img_keys = [f"cast/{c['alias']}.默认" for c in cast.chars.values() if c["use_ref"]]
    base_scene_keys = [f"cast/{sc['alias']}.{sc['base_key']}" for sc in cast.scenes.values() if sc["use_ref"]]
    main_scene_keys = [f"cast/{sc['alias']}.{sc['main_key']}" for sc in cast.scenes.values() if sc["use_ref"] and cast.main_view]
    first_batch = img_keys + base_scene_keys
    out += [
        "```",
        "",
        "先报价，同意后出图（`--out cast/` 会落成 `cast/<名字>.<版本>.png`，视频段要挂的就是这些文件）：",
        "",
        "```bash",
        "jimeng-novel credit estimate " + " ".join(f"--key {_q(k)}" for k in first_batch),
    ]
    out += [f"jimeng-novel node run --key {_q(k)} --wait 300 --out cast/" for k in first_batch]
    if main_scene_keys:
        out += [
            "```",
            "",
            f"{cast.ratio} 主机位场景图挂的是上一步出好的 16:9 母版（`node:` 引用要求那张图已经生成），所以放在母版出图之后：",
            "",
            "```bash",
        ]
        for sc in cast.scenes.values():
            if sc["use_ref"]:
                out.append(
                    f"jimeng-novel node create --key {_q('cast/' + sc['alias'] + '.' + sc['main_key'])} --type image --model <图片模型> "
                    f"--prompt-file {_q('cast/' + sc['alias'] + '.md#' + sc['main_key'])} "
                    f"--ref {_q(sc['alias'] + '=node:cast/' + sc['alias'] + '.' + sc['base_key'])} --param ratio={ratio}"
                )
        out.append("jimeng-novel credit estimate " + " ".join(f"--key {_q(k)}" for k in main_scene_keys))
        out += [f"jimeng-novel node run --key {_q(k)} --wait 300 --out cast/" for k in main_scene_keys]
    out += ["```", "", f"## 2. 视频片段（{model}）", "", "图都出好、`cast/` 里有对应 png 之后再建视频节点：", "", "```bash"]
    for seg in segments:
        ref_args = " ".join(f"--ref {_q(a + '=file:' + p)}" for a, p in refs.get(seg["key"], []))
        out.append(
            f"jimeng-novel node create --key {_q(episode + '/' + seg['key'])} --type video --model {model} "
            f"--prompt-file {_q('shots/' + episode + '.md#' + seg['key'])} {ref_args} "
            f"--param duration={seg['duration']} --param ratio={ratio} --param resolution=720p".replace("  ", " ")
        )
    out += [
        "```",
        "",
        "先试拍 S01（开场钩子）：报价 → 同意 → 出片 → 看片，满意再出其余段。",
        "",
        "```bash",
        f"jimeng-novel credit estimate --key {_q(episode + '/S01')}",
        f"jimeng-novel node run --key {_q(episode + '/S01')} --wait 600 --out {_q('out/' + episode + '/')}",
        "```",
        "",
    ]
    return "\n".join(out)


def export_jimeng_project(
    script: Dict[str, Any],
    out_dir: str,
    episode: str = "E01",
    model: str = DEFAULT_VIDEO_MODEL,
    max_seg_sec: int = SEG_MAX_SEC,
    template_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Write the 即梦 project folder and return {files, segments, warnings}."""
    from drama_forge.exporter import render_review_copy  # local import avoids a cycle

    template_dir = template_dir or os.environ.get(TEMPLATE_ENV, "")
    cast = _Cast(script)
    segments = plan_segments(script, max_sec=max_seg_sec)
    vertical = (script.get("meta") or {}).get("aspect_ratio", "9:16") == "9:16"

    for sub in ("story", "cast", "shots"):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)

    files: Dict[str, str] = {}

    def write(rel: str, text: str) -> None:
        path = os.path.join(out_dir, rel)
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(text)
        files[rel] = path

    shots_md, refs = render_shots_md(script, cast, segments, episode)
    write("README.md", render_project_readme(script, cast, segments, model))
    write(f"story/{episode}.md", render_story_md(script, cast, episode))
    write("review.md", render_review_copy(script))
    for ch in cast.chars.values():
        if ch["use_ref"]:  # voice-only and text-only characters get no reference sheet
            write(f"cast/{ch['alias']}.md", render_character_md(cast, ch, template_dir))
    for sc in cast.scenes.values():
        write(f"cast/{sc['alias']}.md", render_scene_md(cast, sc, template_dir, vertical))
    write(f"shots/{episode}.md", shots_md)
    write("NEXT.md", render_next_steps(script, cast, segments, refs, model, episode))
    # a re-export after renaming a character or scene must not leave the old sheet prompts behind
    cast_dir = os.path.join(out_dir, "cast")
    for fn in os.listdir(cast_dir):
        if fn.endswith(".md") and f"cast/{fn}" not in files:
            os.remove(os.path.join(cast_dir, fn))

    return {
        "out_dir": os.path.abspath(out_dir),
        "files": files,
        "templates": template_dir if template_dir and os.path.isdir(template_dir) else "built-in",
        "segments": [
            {
                "key": s["key"],
                "duration": s["duration"],
                "shot_ids": [x.get("shot_id") for x in s["shots"]],
                "shot_seconds": s["shot_seconds"],
                "refs": [a for a, _ in refs.get(s["key"], [])],
                "warnings": s["warnings"],
                "source": s["source"],
            }
            for s in segments
        ],
        "total_seconds": sum(s["duration"] for s in segments),
    }
