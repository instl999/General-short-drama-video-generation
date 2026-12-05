"""Listener gates: a finished script is heard by fresh readers who get nothing but its dialogue.

Lint checks what a program can see. What it cannot see is whether the story survives being *heard*: who is who,
where each part happens, whether two lines contradict each other, whether the first two lines make anyone stay,
whether a gag's last line is its hardest hit. Those are judged by a fresh agent (no script, no notes, no
conversation) reading the blind text below, with a fixed prompt, answering in a fixed JSON shape. The verdict is
then computed here, mechanically, from that JSON — the writer never grades their own work.

- `cold`: the whole dialogue. Who is in it, where each part happens, what happened in order, what does not add up;
  plus the gag-closer questions (one thread, last line hardest, last line answers the opening, no open question,
  a list of three rises) or the story questions (pushback at least twice, no opening spent explaining a rule).
  The clock times, dates and amounts said aloud are put in a table and the reader is asked what time it is now, when
  the event is, day or night, and what each amount is; and whether anyone says what they could not know.
- `opening`: the first two lines among five reference openings (selection.py); a fresh reader ranks which they would
  keep watching, and the bottom two fail. (`hook`, the older single-reader opening question, is kept for old records.)
- `room`: the counterweight to `cold`, read by three fresh directors; a failure counts when two find it, a hole only
  when two point at the same turn. The cheapest way to be followable by ear is to say the picture aloud, so a
  fresh director reads picture and dialogue together and marks lines no one in that room would say (narrating what
  everyone sees, talking to oneself or an object to deliver facts, voice-over that only carries facts), written
  lines (similes, aphorisms), debate stretches where nothing in the situation changes, when the stakes become clear,
  whether each try costs more than the last, and holes a viewer would say aloud.
- `lines`: every line changed or added since the lines were chosen (the selection winner's, else the first hearing),
  each heard alone with the line before it: would this person say this to this listener now, or is it for the
  audience? A repair changes the situation or cuts the beat; it never adds words that explain.

`record_gate` stores the result in `meta.gates.<name>` with a hash of the text the reader saw, so any later edit to
the dialogue makes the record stale and `check_project` refuses until a new fresh reader has heard it.
"""

import datetime
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple

GATES = ("cold", "opening", "room", "lines")
ALL_GATES = GATES + ("hook",)  # hook: the older single-reader opening question, kept for old records
ROOM_READERS = 3  # the room gate is three fresh directors; a failure counts when two of them find it
GAG_MAX_SEC = 35.0
GAG_MAX_SPEAKERS = 3
OPENING_SEC = 6.0
AUDIENCE_LINES_MAX = 2  # lines said only for the audience: more than this fails
WRITTEN_LINES_MAX = 1
DEBATE_MAX_LINES = 8  # calibrated on holdout 2: the debate that sank J12 ran 12 lines, J10 10; well-ranked scripts 4–6
STAKES_BY = 0.2  # by a fifth of the running time a reader knows what the lead loses
HOOK_FOLLOW_SEC = 15.0  # the hook reader then hears the lines up to here: is the question still alive?  # "the first five seconds": a line that starts by 0:06 (or one of the first two lines)


# --------------------------------------------------------------------------- blind text


def _norm(t: str) -> str:
    """The punctuation normalization every blind-panel item got (ellipses and dashes read as commas, no quotes)."""
    t = re.sub(r"……|——|—|…", "，", t)
    t = re.sub(r"([。！？])，+", r"\1", t)
    t = re.sub(r"，([。！？])", r"\1", t)
    t = re.sub(r"，+", "，", t)
    t = re.sub(r"：，", "：", t)
    t = re.sub(r"^，+", "", t, flags=re.M)
    t = re.sub(r"，$", "。", t, flags=re.M)
    return t.replace("“", "").replace("”", "")


_KIN = ("妈妈|爸爸|妈|爸|老公|老婆|媳妇|哥|姐|弟|妹|爷爷|奶奶|姥姥|姥爷|外婆|外公|儿子|闺女|女儿|宝贝|宝宝|宝|师傅|大爷|大妈|"
        "阿姨|叔叔|叔|婶|大哥|大姐|老板|经理|医生|大夫|老师|班长|领导|兄弟|亲爱的|小伙子|姑娘|主任|队长|组长|教练|警官|同学")
_VOC_RE = re.compile(r"[…—，、\s]*([\u4e00-\u9fffA-Za-z]{1,5})[，,！!？?]")
_KIN_RE = re.compile(rf"(?![我你他她咱俺这那])(?:[小老阿大]?[\u4e00-\u9fff]{{0,2}}?)(?:{_KIN})")


def cast_names(script: Dict[str, Any]) -> List[str]:
    return [re.sub(r"[（(][^）)]*[）)]", "", str(c.get("name") or "")).strip()
            for c in ((script.get("bible") or {}).get("characters") or []) if isinstance(c, dict) and c.get("name")]


def vocative(line: str, names: List[str]) -> str:
    """The name or kin word a line opens by calling someone (「妈，」「葛经理！」「喂，」), or ''."""
    if re.match(r"[…—，、\s]*喂", line):
        return "喂"
    m = _VOC_RE.match(line)
    if not m:
        return ""
    w = m.group(1)
    return w if (w in names or _KIN_RE.fullmatch(w)) else ""


def blind_rows(script: Dict[str, Any]) -> List[Tuple[float, str, str]]:
    """(start second, speaker as heard, line) per spoken turn.

    Consecutive lines of one speaker are merged only when they are one breath: adjacent shots, same scene, and the
    second line does not open a phone call or call someone by name (「妈，」「喂」: a new addressee is a new turn).
    Across a silent shot or a scene change they are two turns (a line in the car and a call after getting out must
    not read as one sentence).
    """
    names = cast_names(script)
    chars = {c.get("id"): c for c in ((script.get("bible") or {}).get("characters") or []) if isinstance(c, dict)}
    rows: List[List[Any]] = []
    prev_spoken, prev_scene = False, None
    for s in script.get("shots") or []:
        if not isinstance(s, dict):
            continue
        line = str(s.get("dialogue") or "").strip()
        scene = s.get("scene_id")
        joined = prev_spoken and scene == prev_scene and not vocative(line, names)
        prev_spoken, prev_scene = bool(line), scene
        if not line:
            continue
        c = chars.get(s.get("speaker"), {})
        who = re.sub(r"[（(][^）)]*[）)]", "", str(c.get("name") or s.get("speaker") or "?")).strip()
        if s.get("speaker") not in (s.get("characters") or []):
            who += "（画外）"
        t = float(s.get("start_sec", 0) or 0)
        if rows and rows[-1][1] == who and joined:
            rows[-1][2] += line if rows[-1][2][-1:] in "，。！？…—" else "，" + line
        else:
            rows.append([t, who, line])
    return [(t, who, _norm(line)) for t, who, line in rows]


def total_seconds(script: Dict[str, Any]) -> float:
    return max((float(s.get("end_sec", 0) or 0) for s in script.get("shots") or [] if isinstance(s, dict)), default=0.0)


def blind_text(script: Dict[str, Any], first: Optional[int] = None) -> str:
    """The text a fresh reader gets: a length line, then `[m:ss] 说话人：台词`; `first` keeps only the first N turns."""
    rows = blind_rows(script)
    if first is not None:
        rows = rows[:first]
    out = [] if first is not None else [f"时长：{total_seconds(script):.1f} 秒"]
    for t, who, line in rows:
        out.append(f"[{int(t // 60)}:{int(t % 60):02d}] {who}：{line}")
    return "\n".join(out) + "\n"


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def staged_text(script: Dict[str, Any]) -> str:
    """Picture and dialogue together, shot by shot: what the room gate's director reads."""
    bible = script.get("bible") or {}
    chars = {c.get("id"): c for c in (bible.get("characters") or []) if isinstance(c, dict)}
    scenes = {sc.get("id"): sc for sc in (bible.get("scenes") or []) if isinstance(sc, dict)}

    def name(cid: Any) -> str:
        return re.sub(r"[（(][^）)]*[）)]", "", str((chars.get(cid) or {}).get("name") or cid or "?")).strip()

    out = [f"时长：{total_seconds(script):.1f} 秒"]
    last_scene: Any = object()
    for s in script.get("shots") or []:
        if not isinstance(s, dict):
            continue
        sc = s.get("scene_id")
        if sc != last_scene:
            out.append(f"== 场景：{(scenes.get(sc) or {}).get('name') or sc or '?'} ==")
            last_scene = sc
        who_in = "、".join(name(c) for c in (s.get("characters") or [])) or "无人"
        act = _norm(str(s.get("visual_action") or "").strip()) or "（没写）"
        out.append(f"[{_clock(float(s.get('start_sec', 0) or 0))}] 画面（{who_in}）：{act}")
        line = str(s.get("dialogue") or "").strip()
        if line:
            who = name(s.get("speaker")) + ("" if s.get("speaker") in (s.get("characters") or []) else "（画外）")
            out.append(f"        {who}：{_norm(line)}")
    return "\n".join(out) + "\n"


_CN = "零一二两三四五六七八九十"
_CLOCK_RE = re.compile(rf"(?<![快慢大小多少早晚好有这那差再就])(\d{{1,2}}|[{_CN}]{{1,3}})点(半|[一二三]刻|[{_CN}\d]{{1,3}}分?|多|整|钟|前|之前|以前|后|左右)?(?![也都儿点])"
                       rf"|\d{{1,2}}[:：]\d\d")
_DATE_RE = re.compile(rf"(?:周|礼拜|星期)[一二三四五六日天]|(?<![第])[\d{_CN}]{{1,3}}号|[\d{_CN}]{{1,3}}月[\d{_CN}]{{1,3}}[号日]")
_CN_NUM = "[零一二两三四五六七八九十百千万亿]+"
# an amount: a number with a money unit (「三百块」「2000元」「两万」), or a bare Chinese round number the way money is
# said (「三千」「一万二」「三百二」) unless a counter word follows it (「八千步」「一百年」)
_AMOUNT_RE = re.compile(r"(?<![零一二两三四五六七八九十百千万亿第])[一二两三四五六七八九十]+[百千万][零一二两三四五六七八九十百千万]*"
                        r"(?![零一二两三四五六七八九十百千万亿]|块|元|毛|年|岁|天|个|遍|次|人|名|位|米|里|公里|步|级|层|楼|号|分|秒|小时|斤|字|条|张|页|件|本|台|辆|只|颗|粒|回|下|度|多年)"
                        rf"|(?:\d[\d.,]*|{_CN_NUM})(?:块钱|块|元|毛|万(?![零一二两三四五六七八九十百千里年]))")
DAYPART_RE = re.compile(r"早上|早晨|清早|一早|上午|中午|下午|傍晚|晚上|夜里|半夜|凌晨|深夜|今晚|明早|昨晚|白天|天亮|天黑|夜班|午饭|晚饭|早饭|今早")


def _unknown(value: Any) -> bool:
    """The reader could not tell: an empty answer, one that starts with 「听不出」, or one where every clause says it.
    「上午，九点半之前；哪天听不出」 knows the time (only the day is unclear); 「听不出」 does not."""
    text = str(value or "").strip()
    if not text:
        return True
    if text.startswith("听不出"):
        return True
    clauses = [c.strip() for c in re.split(r"[，,；;。（）()、/]", text) if c.strip()]
    return all("听不出" in c for c in clauses)


def clock_mentions(line: str) -> List[str]:
    out = []
    for m in _CLOCK_RE.finditer(line):
        if m.group(1) == "一" and not m.group(2):
            continue  # 「一点」 alone is usually "a little"
        out.append(m.group(0))
    return out


def numbers_table(rows: List[Tuple[float, str, str]]) -> List[Dict[str, Any]]:
    """Every clock time, date and amount said aloud, with the line it is in: the cold reader is asked about them."""
    out = []
    for t, who, line in rows:
        found = clock_mentions(line) + _DATE_RE.findall(line) + _AMOUNT_RE.findall(line)
        if found:
            out.append({"at": _clock(t), "who": who, "line": line, "numbers": found,
                        "clock": bool(clock_mentions(line))})
    return out


def baseline_lines(script: Dict[str, Any]) -> Optional[List[str]]:
    """The lines as first chosen: the selection winner's, else the lines at the first gate record."""
    meta = script.get("meta") or {}
    sel = meta.get("selection") if isinstance(meta.get("selection"), dict) else {}
    if isinstance(sel.get("lines"), list):
        return [str(x) for x in sel["lines"]]
    first = (meta.get("gates") or {}).get("first_lines")
    return [str(x) for x in first] if isinstance(first, list) else None


def changed_rows(script: Dict[str, Any]) -> List[int]:
    """Turns with a sentence that was not in the baseline lines (a cut is not a change; an added word is)."""
    base = baseline_lines(script)
    if base is None:
        return []
    plain_base = [_plain(b) for b in base]
    out = []
    for i, (_, _, line) in enumerate(blind_rows(script)):
        pieces = [_plain(x) for x in re.split(r"[。！？!?]", line)]
        if any(p and not any(p in b for b in plain_base) for p in pieces):
            out.append(i)
    return out


def lines_text(script: Dict[str, Any]) -> str:
    rows = blind_rows(script)
    out = []
    for n, i in enumerate(changed_rows(script), 1):
        prev = f"{rows[i - 1][1]}：{rows[i - 1][2]}" if i > 0 else "（这是第一句）"
        out.append(f"【{n}】上一句 —— {prev}\n     这一句 —— {rows[i][1]}：{rows[i][2]}\n")
    return "".join(out)


def gate_text(script: Dict[str, Any], gate: str) -> str:
    if gate == "opening":
        rows = blind_rows(script)[:2]
        return "".join(f"[{_clock(t)}] {who}：{line}\n" for t, who, line in rows)
    if gate == "lines":
        return lines_text(script)
    if gate == "hook":
        rows = blind_rows(script)
        n = max(3, sum(1 for r in rows if r[0] <= HOOK_FOLLOW_SEC))
        return blind_text(script, first=n)
    if gate == "cold":
        return blind_text(script)
    if gate == "room":
        return staged_text(script)
    raise ValueError(f"unknown gate {gate!r}; use one of {', '.join(ALL_GATES)}")


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def form_of(script: Dict[str, Any]) -> str:
    form = str((script.get("meta") or {}).get("form") or "").strip().lower()
    if form:
        return form
    return "gag" if 0 < total_seconds(script) <= GAG_MAX_SEC else "story"


# --------------------------------------------------------------------------- prompts

_COLD_PROMPT = """你是第一次听到这条竖屏短剧的观众。你看不到画面，只听得到台词。下面是全部台词，按时间排列；「（画外）」表示说话的人不在画面里。

<台词>
{text}</台词>

只根据听到的内容回答。不要替编剧补理由：凡是你得靠猜才能接上的地方，都老实写出来。也不要为了挑错而挑错：听得明白的地方就说明白。

只返回下面这个 JSON，不要别的文字：
{{
  "people": [{{"name": "台词里怎么称呼这个人", "who": "这个人是谁，和其他人什么关系"}}],
  "places": [{{"from": "m:ss", "where": "从这里开始的这一段发生在哪里；听不出来就写「听不出」"}}],
  "events": ["按发生顺序，一件事一句"],
  "contradictions": [{{"lines": ["原话一", "原话二"], "problem": "这两句为什么对不上"}}],
  "unclear": [{{"what": "你只能猜的地方：谁说的、指的是什么、在哪、谁赢了、为什么", "severity": "guess"}}],
  "threads": 1,
  "hits": [{{"line": "原话", "strength": 3}}],
  "last_line": {{"line": "最后一句原话", "callback": "最后一句把开头哪一句里的东西（一个词、一个数字、一件事）翻了回来：引用开头那句原话；没有就写空字符串", "open_question": false}},
  "list_of_three": {{"items": [{{"line": "原话", "strength": 3}}]}},
  "pushbacks": ["把主角往回推的力量（一个人、一条规定、一个处境），每出现一次写一条"],
  "opening_explains_rule": false,
  "cannot_know": [{{"line": "原话", "who": "说这句的人", "why": "他怎么可能知道"}}]{numbers_fields}
}}

字段说明：
- contradictions：按字面不能同时成立的两句（同一件事两种说法、谁赢谁输/谁做的前后打架、时间地点前后打架、一个词前后两种意思）。哪怕你能替编剧想出一个圆过去的解释，也照样写进来，把那个解释写在 problem 里：观众只听一遍，来不及替编剧圆。例外：一个角色说了假话、戏里另一个角色当场点破的（拆穿就是这场戏的情节），不算对不上，不写。两句都说得通、只是没交代清楚的，写进 unclear。没有就写 []。
- unclear：severity 只有两种。"breaks"：你试过所有说得通的理解，每一种都会和别的台词打架，或者怎么理解故事/笑点都接不上。"guess"：你能找到至少一种说得通的理解，只是要自己补一步。画面一眼就能交代的东西（一个物件是哪个、人在哪个房间、谁手里拿着什么、某个动作）一律是 "guess"。没有就写 []。
- threads：有几条互不相干的事在同时讲。
- hits：让你笑出来、或心里被撞一下的台词，strength 1（轻）到 5（最重）。没有就写 []。
- last_line.callback：只看开头那两三句（前五秒左右），不看倒数第二句。
- last_line.open_question：最后一句是不是停在一个没有人回答的问题上。
- list_of_three：同一个人一口气（或连着几句）说出的三个同类的东西：三件事、三个例子、三次认错、三次加码。不是整场戏里先后发生的三件事。有的话按出现顺序引用这三个，各打 1–5 分（多狠、多好笑）；没有就写 {{"items": []}}。
- pushbacks：主角想要什么，什么东西挡着；挡一次写一条，同一个阻力换了新的方式又挡一次也算一条。
- opening_explains_rule：开头十五秒是不是在讲规则、背景或设定，而不是已经出事了。
- cannot_know：一句话说出了某个人心里的打算、秘密、私下的原因，可说这句话的人按听到的剧情没办法知道（当事人自己说出来不算；明显是猜、是试探、是气话的不算）。没有就写 []。{numbers_notes}
"""

_NUMBERS_FIELDS = """,
  "clock": {"now": "现在大概几点、哪天", "event": "大家等着、赶着的那件事在几点、哪天；没有这样的事就写空字符串", "day_or_night": "白天", "conflict": ""},
  "amounts": [{"amount": "原话里的数", "what": "这是谁的、什么钱或什么数"}]"""

_NUMBERS_NOTES = """
- 台词里说到的时间、日子和钱数（下面这张表是从台词里原样摘出来的，只是帮你对照，不是额外的信息）：
{table}  clock.now / clock.event：只凭台词，现在是几点、那件事是几点；听不出就写「听不出」。clock.day_or_night：现在是白天还是晚上，只能写「白天」「晚上」「听不出」。clock.conflict：这些时间前后对不上的地方（同一件事两个时间、算不拢的时长）；没有就写空字符串。
  amounts：表里每一个钱数各写一条；what 听不出就写「听不出」。没有钱数就写 []。"""

_HOOK_PROMPT = """你在刷短视频。这一条刚开始，你还看不到画面。下面分两段给你台词，请按顺序读、按顺序答。

【第一段：最开头的两句】
{text}
大多数开头会被划走。只有这两句已经让你遇到一个具体的人、一件具体的怪事或麻烦，你想知道下一句，才算留下。打招呼、推销、介绍规则或背景、交代人物关系、泛泛地抱怨，都会被划走。

先只凭第一段，回答 stay、expect、question、stakes。

【第二段：接下来的台词（到第十五秒左右）】
{more}
再读第二段，回答 question_still_open 和 new_question。

只返回下面这个 JSON，不要别的文字：
{{
  "stay": false,
  "expect": "（只凭第一段）你觉得接下来会发生什么",
  "question": "（只凭第一段）这两句让你脑子里冒出来的那个问题；没有就写空字符串",
  "why": "一句话：为什么留下，或为什么划走",
  "stakes": "（只凭第一段）这两句里，谁马上可能失去什么、或者得到什么（钱、面子、安全、一个人、一个机会）；看不出来就写空字符串",
  "question_still_open": false,
  "new_question": "读完第二段，现在让你想往下看的那个问题（比开头那个更大或更急才算）；没有就写空字符串"
}}
"""

_ROOM_PROMPT = """你是一个挑剔的短剧导演，第一次读这条竖屏短剧的分镜。每一镜先写画面里有谁、在做什么，下面缩进的是这一镜的台词；「（画外）」表示说话的人不在这个画面里（门外、电话那头、旁白）。

<分镜>
{text}</分镜>

只根据这份分镜回答，不要替编剧补理由；也不要为了挑错而挑错，没有就写空。

只返回下面这个 JSON，不要别的文字：
{{
  "audience_lines": [{{"line": "原话", "why": "seen", "note": "一句话说明"}}],
  "written_lines": [{{"line": "原话", "note": "为什么这句是写出来的，不是人说出来的"}}],
  "debate": {{"from": "这一段的第一句原话", "to": "最后一句原话", "lines": 0}},
  "stakes": {{"line": "原话", "what": "主角想要什么、办不成会失去什么"}},
  "tries": [{{"line": "原话", "cost": 3}}],
  "holes": [{{"lines": ["原话"], "problem": "观众会怎么说", "aloud": false}}]
}}

字段说明：
- audience_lines：屋里没有人会这样说、只是说给观众听的台词。why 只有三种：
  "seen"：说的是在场的人此刻都看得见的东西（比如「缸子倒了！本子湿了！」「箱底开了，全是碗」）。对看不见的人说（门外、电话那头、背对着、闭着眼）不算；一两个字的惊呼（「哎！」「烫！」）不算；在看得见的东西上加了判断、决定或要求（「别动，那是她垫的」）不算。
  "nobody"：没有人在听，却在交代信息：自言自语、对物件、对动物、对不在场的人说话（比如「第三十一天，又卡在这一句」「就靠你了，老南瓜」）。
  "facts"：画外音或旁白只在搬运事实（时间、人物关系、背景），不是一个人此刻在对谁说话。
  没有就写 []。
- written_lines：嘴里放进了书面语：比喻和类比（「X 是 Y」式）、金句、道理、总结陈词，这个人这个时候不会这么说。日常俗语、口头禅、玩笑、吵架时的气话不算。没有就写 []。
- debate：最长的一段「各说各的理」：连续几句台词里，每个人都只在陈述观点、讲道理、反驳对方，屋里的处境一点没变（没人做什么、没有东西得到或失去、没人离开或进来）。写这段的第一句、最后一句和一共几句；没有这样的段落就写 {{"from": "", "to": "", "lines": 0}}。
- stakes：从哪一句开始，你知道主角想要什么、办不成会失去什么（钱、工作、一个人、面子、安全、一个机会、一件只有今天能办成的事）。引用最早让你知道的那句；整片都看不出就写 {{"line": "", "what": ""}}。
- tries：主角每一次想办法、或者被逼着再试一次，按顺序各写一条；cost 1–5 是这一次他要付出的代价或冒的险（1 几乎不费事，5 押上了要紧的东西）。
- holes：观众看到这里会在评论区说出来的漏洞：「这不可能」「他怎么会认不出」「那为什么不直接……」。aloud=true：普通观众一看就会说出来；aloud=false：要较真才挑得出。没有就写 []。
"""


_LINES_PROMPT = """下面是一条竖屏短剧里的几句台词，每句前面附着它的上一句，好让你知道是在什么时候、对谁说的。你没看过这部戏，也不需要看。

{text}
逐句只回答一个问题：这个人此刻会对屋里这个人这样说吗？还是这句话其实是写给观众听的——替观众交代背景、解释为什么、补一个理由、说明一样东西是什么？

- "room"：这个人这时候对这个人就会这么说（吵架、求人、骗人、开玩笑、发脾气都算）。
- "audience"：在场的人自己都知道、不用说，或者这么说只是为了让看戏的人明白。

只返回下面这个 JSON，不要别的文字：
{{"lines": [{{"n": 1, "for": "room", "why": "一句话"}}]}}
每个编号写一条。
"""


def gate_prompt(script: Dict[str, Any], gate: str) -> str:
    """The exact prompt to hand a fresh agent (nothing else: no script, no notes, no topic)."""
    text = blind_text(script, first=2) if gate == "hook" else gate_text(script, gate)
    if gate == "hook":
        rows = blind_rows(script)
        more = [r for r in rows[2:] if r[0] <= HOOK_FOLLOW_SEC] or rows[2:3]
        more_text = "".join(f"[{int(t // 60)}:{int(t % 60):02d}] {who}：{line}\n" for t, who, line in more) or "（没有了）\n"
        return _HOOK_PROMPT.format(text=text, more=more_text)
    if gate == "room":
        return _ROOM_PROMPT.format(text=staged_text(script))
    if gate == "opening":
        from drama_forge.selection import opening_panel

        return opening_panel(script)[0]
    if gate == "lines":
        body = lines_text(script)
        if not body:
            return "（没有改过或新加的台词，这道门不用读者。）\n"
        return _LINES_PROMPT.format(text=body)
    table = numbers_table(blind_rows(script))
    if not table:
        return _COLD_PROMPT.format(text=text, numbers_fields="", numbers_notes="")
    rows = "".join(f"  [{r['at']}] {r['who']}：{r['line']}  →  {'、'.join(r['numbers'])}\n" for r in table)
    return _COLD_PROMPT.format(text=text, numbers_fields=_NUMBERS_FIELDS, numbers_notes=_NUMBERS_NOTES.format(table=rows))


# --------------------------------------------------------------------------- verdict


def _plain(s: Any) -> str:
    return re.sub(r"[\s，。！？、：；,.!?:;“”\"'（）()…—-]", "", str(s or ""))


def _row_of(quote: str, rows: List[Tuple[float, str, str]]) -> int:
    """Index of the turn a quoted line comes from (-1 if none): containment either way, or a 4-character overlap."""
    q = _plain(quote)
    if not q:
        return -1
    for i, (_, _, line) in enumerate(rows):
        p = _plain(line)
        if q in p or (p and p in q):
            return i
    for i, (_, _, line) in enumerate(rows):
        p = _plain(line)
        if any(q[k : k + 4] in p for k in range(max(0, len(q) - 3))):
            return i
    return -1


def _as_list(x: Any) -> List[Any]:
    return x if isinstance(x, list) else []


def judge(script: Dict[str, Any], gate: str, result: Any) -> Dict[str, Any]:
    """Mechanical verdict from a fresh reader's JSON: {'passed', 'failures': [{'code', 'detail'}], 'form'}."""
    if gate == "room":
        if isinstance(result, list):
            return judge_room(script, result)
        fails1, holes1 = _room_one(script, result)  # one reader alone (inspection only: `gate record` takes three)
        fails1 += [{"code": "ROOM_HOLE", "detail": d} for _, d in holes1]
        return {"passed": not fails1, "failures": fails1, "form": form_of(script)}
    if not isinstance(result, dict):
        raise ValueError("the reader's answer must be a JSON object")
    fails: List[Dict[str, str]] = []

    def fail(code: str, detail: str) -> None:
        fails.append({"code": code, "detail": detail})

    form = form_of(script)
    if gate == "hook":
        for key in ("stay", "expect", "question"):
            if key not in result:
                raise ValueError(f"hook answer is missing {key!r}")
        if result.get("stay") is not True:
            fail("HOOK_SCROLLED_AWAY", str(result.get("why") or "the reader would scroll away"))
        elif "stakes" in result and not str(result.get("stakes") or "").strip():
            fail("HOOK_NO_STAKES", "the reader is curious but sees no one about to lose or gain anything")
        elif not str(result.get("question") or "").strip():
            fail("HOOK_NO_QUESTION", "the reader stays but has no question in mind: nothing pulls them to line three")
        elif result.get("question_still_open") is False and not str(result.get("new_question") or "").strip():
            fail("HOOK_ANSWERED_TOO_SOON", f"the opening's question ({result.get('question')}) is settled within "
                 f"{HOOK_FOLLOW_SEC:g} s and nothing bigger takes its place")
        return {"passed": not fails, "failures": fails, "form": form}


    if gate == "opening":
        from drama_forge.selection import judge_opening

        found = judge_opening(script, result)
        return {"passed": not found, "failures": found, "form": form}
    if gate == "lines":
        rows = blind_rows(script)
        todo = changed_rows(script)
        by_n = {}
        for x in _as_list(result.get("lines")):
            if isinstance(x, dict):
                try:
                    by_n[int(x.get("n"))] = x
                except (TypeError, ValueError):
                    continue
        missing = [n for n in range(1, len(todo) + 1) if n not in by_n]
        if missing:
            raise ValueError(f"lines answer has no verdict for line(s) {missing}")
        for n, i in enumerate(todo, 1):
            if str(by_n[n].get("for") or "").strip().lower() != "room":
                fail("LINE_FOR_AUDIENCE", f"「{rows[i][2]}」（{rows[i][1]}）: {by_n[n].get('why', '')} — a repair may change "
                     "the situation or cut the beat, never add words that explain")
        return {"passed": not fails, "failures": fails, "form": form}
    if gate != "cold":
        raise ValueError(f"unknown gate {gate!r}")
    for key in ("people", "places", "events", "contradictions", "unclear"):
        if key not in result:
            raise ValueError(f"cold-listener answer is missing {key!r}")
    rows = blind_rows(script)
    for c in _as_list(result.get("contradictions")):
        if isinstance(c, dict):
            fail("LISTENER_CONTRADICTION", f"{' / '.join(map(str, _as_list(c.get('lines'))))}：{c.get('problem', '')}")
        elif str(c).strip():
            fail("LISTENER_CONTRADICTION", str(c))
    for u in _as_list(result.get("unclear")):
        if isinstance(u, dict) and (u.get("severity") == "breaks" or u.get("blocks_story") is True):
            fail("LISTENER_LOST", str(u.get("what") or ""))
    for c in _as_list(result.get("cannot_know")):
        if isinstance(c, dict) and str(c.get("line") or "").strip():
            fail("LISTENER_CANNOT_KNOW", f"「{c.get('line')}」（{c.get('who', '')}）：{c.get('why', '')}")
    table = numbers_table(rows)
    if table:
        if "clock" not in result or "amounts" not in result:
            raise ValueError("cold-listener answer is missing 'clock' / 'amounts' (the dialogue says times or amounts)")
        clock = result.get("clock") if isinstance(result.get("clock"), dict) else {}
        unknown = _unknown
        if str(clock.get("conflict") or "").strip():
            fail("LISTENER_CLOCK", f"times do not add up by ear: {clock.get('conflict')}")
        if any(r["clock"] for r in table):
            if unknown(clock.get("day_or_night")):
                fail("LISTENER_CLOCK", "a clock time is said, but the listener cannot tell whether it is day or night now")
            elif str(clock.get("event") or "").strip() and unknown(clock.get("now")):
                fail("LISTENER_CLOCK", f"the listener knows when the event is ({clock.get('event')}) but not what time it is now")
        for a in _as_list(result.get("amounts")):
            if isinstance(a, dict) and str(a.get("what") or "").strip() and _unknown(a.get("what")):
                fail("LISTENER_AMOUNT", f"「{a.get('amount', '')}」: the listener cannot tell what this amount is")
    if form == "gag":
        talkers = list(dict.fromkeys(who.replace("（画外）", "") for _, who, _ in rows))
        if len(talkers) > GAG_MAX_SPEAKERS:
            fail("GAG_TOO_MANY_SPEAKERS", f"{len(talkers)} voices in a gag ({'、'.join(talkers)}); at most {GAG_MAX_SPEAKERS}")
        threads = result.get("threads")
        if isinstance(threads, int) and threads > 1:
            fail("GAG_TWO_THREADS", f"the listener hears {threads} separate threads")
        last = result.get("last_line") if isinstance(result.get("last_line"), dict) else {}
        if last.get("open_question") is True:
            fail("GAG_ENDS_ON_OPEN_QUESTION", str(last.get("line") or ""))
        callback = str(last.get("callback") or last.get("answers") or "").strip()
        k = _row_of(callback, rows) if callback else -1
        if k < 0 or k >= len(rows) - 1:
            fail("GAG_CLOSER_ANSWERS_NOTHING", "the last line turns back nothing from the opening")
        elif not (k < 2 or rows[k][0] <= OPENING_SEC):
            fail("GAG_CLOSER_NOT_FROM_OPENING",
                 f"the last line answers 「{rows[k][2]}」 at {int(rows[k][0] // 60)}:{int(rows[k][0] % 60):02d}, not the first seconds")
        hits = [h for h in _as_list(result.get("hits")) if isinstance(h, dict)]
        if hits and rows:
            strengths = []
            for h in hits:
                try:
                    strengths.append((_row_of(str(h.get("line") or ""), rows), float(h.get("strength") or 0)))
                except (TypeError, ValueError):
                    continue
            top = max((s for _, s in strengths), default=0.0)
            last_hit = max((s for i, s in strengths if i == len(rows) - 1), default=0.0)
            if last_hit < top:
                fail("GAG_LAST_NOT_HARDEST", f"the last line rates {last_hit:g}, an earlier line {top:g}")
        elif rows:
            fail("GAG_NO_HIT", "the listener names no line that lands")
        three = result.get("list_of_three") if isinstance(result.get("list_of_three"), dict) else {}
        items, seen = [], set()
        for i in _as_list(three.get("items")):
            key = _norm(str(i.get("line") or "")) if isinstance(i, dict) else ""
            if key and key not in seen:  # the same line quoted twice is not a list of three
                seen.add(key)
                items.append(i)
        if len(items) >= 3:
            try:
                marks = [float(i.get("strength") or 0) for i in items[:3]]
            except (TypeError, ValueError):
                marks = []
            if marks and marks[2] <= max(marks[:2]):
                fail("GAG_THREE_DOES_NOT_RISE", "a list of three whose third item does not land harder than the first two "
                     f"({' / '.join(str(i.get('line', '')) for i in items[:3])}: {', '.join(f'{m:g}' for m in marks)})")
        elif three.get("present") is True and three.get("rises") is False:
            fail("GAG_THREE_DOES_NOT_RISE", "a list of three whose third item is not the hardest")
    else:
        pushes = [p for p in _as_list(result.get("pushbacks")) if str(p).strip()]
        if len(pushes) < 2:
            fail("STORY_TOO_LITTLE_PUSHBACK", f"the listener hears {len(pushes)} pushback(s); a story needs at least two")
        if result.get("opening_explains_rule") is True:
            fail("STORY_OPENS_ON_RULES", "the opening explains a rule or a setup instead of something happening")
    return {"passed": not fails, "failures": fails, "form": form}


def _room_one(script: Dict[str, Any], result: Dict[str, Any]) -> Tuple[List[Dict[str, str]], List[Tuple[set, str]]]:
    """One director's answer: its failures (holes aside) and its aloud holes as (turns quoted, detail)."""
    if not isinstance(result, dict):
        raise ValueError("each room answer must be a JSON object")
    fails: List[Dict[str, str]] = []
    holes: List[Tuple[set, str]] = []

    def fail(code: str, detail: str) -> None:
        fails.append({"code": code, "detail": detail})

    form = form_of(script)
    for key in ("audience_lines", "written_lines", "debate", "stakes", "tries", "holes"):
        if key not in result:
            raise ValueError(f"room answer is missing {key!r}")
    rows = blind_rows(script)
    said = [a for a in _as_list(result.get("audience_lines")) if isinstance(a, dict) and str(a.get("line") or "").strip()]
    if len(said) > AUDIENCE_LINES_MAX:
        fail("ROOM_LINES_FOR_AUDIENCE", f"{len(said)} lines no one in the room would say ("
             + "; ".join(f"{a.get('why', '')}: {a.get('line', '')}" for a in said[:6]) + ")")
    written = [w for w in _as_list(result.get("written_lines")) if isinstance(w, dict) and str(w.get("line") or "").strip()]
    if len(written) > WRITTEN_LINES_MAX:
        fail("ROOM_WRITTEN_LINES", f"{len(written)} written lines in a mouth (" + "; ".join(str(w.get("line", "")) for w in written[:5]) + ")")
    debate = result.get("debate") if isinstance(result.get("debate"), dict) else {}
    try:
        run = int(debate.get("lines") or 0)
    except (TypeError, ValueError):
        run = 0
    if run > DEBATE_MAX_LINES:
        fail("ROOM_DEBATE", f"{run} lines of view against view with nothing in the room changing "
             f"(「{debate.get('from', '')}」…「{debate.get('to', '')}」)")
    for h in _as_list(result.get("holes")):
        if isinstance(h, dict) and h.get("aloud") is True:
            where = {_row_of(str(q), rows) for q in _as_list(h.get("lines"))} - {-1}
            holes.append((where, f"{' / '.join(map(str, _as_list(h.get('lines'))))}：{h.get('problem', '')}"))
    if form != "gag":
        stakes = result.get("stakes") if isinstance(result.get("stakes"), dict) else {}
        k = _row_of(str(stakes.get("line") or ""), rows) if str(stakes.get("what") or "").strip() else -1
        limit = max(STAKES_BY * total_seconds(script), OPENING_SEC)
        if k < 0:
            fail("ROOM_NO_STAKES", "the reader cannot say what the lead loses if they fail")
        elif rows[k][0] > limit:
            fail("ROOM_STAKES_LATE", f"what the lead loses is clear only at {_clock(rows[k][0])} "
                 f"(「{rows[k][2]}」); by {_clock(limit)} a viewer should know")
        costs = []
        for t in _as_list(result.get("tries")):
            try:
                costs.append(float(t.get("cost")))
            except (AttributeError, TypeError, ValueError):
                continue
        half = len(costs) // 2
        # a reader's per-try costs wobble even in well-ranked stories; what sank the weak ones was the biggest
        # risk spent early and nothing larger after it
        if len(costs) >= 3 and max(costs[half:]) < max(costs[:half]):
            fail("ROOM_TRIES_FLAT", "the tries do not cost more as it goes ("
                 + ", ".join(f"{c:g}" for c in costs) + "): the biggest risk comes in the first half and nothing after it matches it")
    return fails, holes


_FUNCTION_CHARS = set("的了是不么什为怎没有就也在这那他她我你们它会要能说还都和吗呢吧啊个一")


def _same_doubt(a: str, b: str) -> bool:
    """Two readers' holes are the same doubt when their problem wording shares content: three or more two-character
    pieces with no function word in them (「房租」「交代」…), or a third of the shorter one's pieces."""
    def grams(x: str) -> set:
        x = re.sub(r"[^\u4e00-\u9fff]", "", x.split("：", 1)[-1])
        return {x[i:i + 2] for i in range(len(x) - 1) if not (set(x[i:i + 2]) & _FUNCTION_CHARS)}

    ga, gb = grams(a), grams(b)
    shared = len(ga & gb)
    return shared >= 3 or (shared >= 2 and shared * 3 >= min(len(ga), len(gb)))


def judge_room(script: Dict[str, Any], answers: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Three directors read the room; a failure counts only when two of them find it. A hole counts only when two
    directors independently point at the same turn (one reader's hole is that reader's taste, not the audience's)."""
    if len(answers) != ROOM_READERS:
        raise ValueError(f"the room gate needs {ROOM_READERS} fresh readers' answers; got {len(answers)}")
    per = [_room_one(script, a) for a in answers]
    fails: List[Dict[str, str]] = []
    codes = list(dict.fromkeys(f["code"] for fs, _ in per for f in fs))
    for code in codes:
        who = [next(f for f in fs if f["code"] == code) for fs, _ in per if any(f["code"] == code for f in fs)]
        if len(who) >= 2:
            fails.append({"code": code, "detail": f"{len(who)} of {len(per)} readers: " + who[0]["detail"]})
    used = set()  # (reader, hole) pairs already counted as part of a hole
    for r, (_, holes) in enumerate(per):
        for h, (rows_a, detail) in enumerate(holes):
            if (r, h) in used:
                continue
            match = [(r2, h2) for r2, (_, hs) in enumerate(per) if r2 != r
                     for h2, (rows_b, d) in enumerate(hs)
                     if (r2, h2) not in used and ((rows_a and rows_a & rows_b) or _same_doubt(detail, d))]
            readers = {r2 for r2, _ in match}
            if readers:
                used.add((r, h))
                used.update(match)
                fails.append({"code": "ROOM_HOLE", "detail": f"{1 + len(readers)} of {len(per)} readers: {detail}"})
    return {"passed": not fails, "failures": fails, "form": form_of(script),
            "readers": [{"failures": [f["code"] for f in fs], "holes": [d for _, d in hs]} for fs, hs in per]}


# --------------------------------------------------------------------------- record / status


def record_gate(script: Dict[str, Any], gate: str, result: Any, reader: str = "") -> Dict[str, Any]:
    """Judge the reader's answer (for room: the list of three) and store it in script['meta']['gates'][gate]
    (the script is changed in place)."""
    if gate == "room" and not (isinstance(result, list) and len(result) == ROOM_READERS):
        raise ValueError(f"the room gate is recorded from {ROOM_READERS} fresh readers' answers, one --answer each")
    verdict = judge(script, gate, result)
    meta = script.setdefault("meta", {})
    gates = meta.setdefault("gates", {})
    if baseline_lines(script) is None:  # no selection record: the lines as first heard are what repairs are held to
        gates["first_lines"] = [line for _, _, line in blind_rows(script)]
    entry = {
        "hash": text_hash(gate_text(script, gate)),
        "passed": verdict["passed"],
        "failures": verdict["failures"],
        "form": verdict["form"],
        "reader": reader or "fresh agent",
        "recorded_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "answer": result,
    }
    if gate == "opening":
        from drama_forge.selection import opening_rank

        entry["rank"] = opening_rank(script, result)
    if gate == "room":
        entry["readers"] = verdict.get("readers")
    history = gates.setdefault("history", [])
    if gate in gates and isinstance(gates[gate], dict):
        old = gates[gate]
        history.append({"gate": gate, "hash": old.get("hash"), "passed": old.get("passed"),
                        "failures": [f.get("code") for f in old.get("failures") or []]})
    gates[gate] = entry
    return entry


def gate_status(script: Dict[str, Any]) -> Dict[str, Any]:
    """{'ok', 'problems', 'gates': {name: 'passed' | 'failed' | 'stale' | 'missing'}}."""
    gates = ((script.get("meta") or {}).get("gates") or {})
    problems: List[str] = []
    state: Dict[str, str] = {}
    for g in GATES:
        e = gates.get(g)
        if g == "lines" and not gate_text(script, "lines"):
            state[g] = "passed"  # no line changed since the lines were chosen: nothing to hear
            continue
        if not isinstance(e, dict):
            state[g] = "missing"
            problems.append(f"gate {g}: not heard yet (run `gate prompt {g}` with a fresh agent, then `gate record {g}`)")
        elif e.get("hash") != text_hash(gate_text(script, g)):
            state[g] = "stale"
            problems.append(f"gate {g}: the dialogue changed after it was heard; a new fresh reader must hear it")
        elif not e.get("passed"):
            state[g] = "failed"
            codes = ", ".join(f.get("code", "") for f in e.get("failures") or [])
            problems.append(f"gate {g}: failed ({codes}); rewrite, then a new fresh reader")
        else:
            state[g] = "passed"
    return {"ok": not problems, "problems": problems, "gates": state}


GATE_LOG = "gate_log.jsonl"


def append_gate_log(folder: str, gate: str, entry: Dict[str, Any]) -> str:
    """Append one recorded verdict to <folder>/gate_log.jsonl. The log lives beside script.json, not inside it, so a
    script rebuilt from scratch cannot drop the failed rounds before it."""
    import os

    path = os.path.join(folder, GATE_LOG)
    earlier = [r for r in read_gate_log(folder) if r.get("gate") == gate] if os.path.isfile(path) else []
    row = {"gate": gate, "round": len(earlier) + 1, "hash": entry.get("hash"), "passed": entry.get("passed"), "form": entry.get("form"),
           "failures": [f.get("code") for f in entry.get("failures") or []], "reader": entry.get("reader"),
           "recorded_at": entry.get("recorded_at")}
    with open(path, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def read_gate_log(folder: str) -> List[Dict[str, Any]]:
    import os

    path = os.path.join(folder, GATE_LOG)
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    return rows


def gate_log_report(folder: str, script: Dict[str, Any]) -> Dict[str, Any]:
    """Rounds and failed verdicts from the log, plus problems when the script's records are not the log's last word
    (a record that never went through `gate record`, or a script rebuilt after its verdicts)."""
    log = read_gate_log(folder)
    gates = ((script.get("meta") or {}).get("gates") or {})
    problems: List[str] = []
    if not log:
        problems.append(f"no {GATE_LOG} beside script.json: gate verdicts must be recorded with `gate record`")
    for g in GATES:
        mine = [r for r in log if r.get("gate") == g]
        e = gates.get(g) if isinstance(gates.get(g), dict) else None
        if log and e and (not mine or mine[-1].get("hash") != e.get("hash") or mine[-1].get("passed") != e.get("passed")):
            problems.append(f"gate {g}: the record in script.json is not the last verdict in {GATE_LOG}")
    rounds = max((sum(1 for r in log if r.get("gate") == g) for g in GATES), default=0)
    failed = [{"gate": r.get("gate"), "failures": r.get("failures")} for r in log if not r.get("passed")]
    return {"rounds": rounds, "failed": failed, "problems": problems}


def load_answer(text: str) -> Dict[str, Any]:
    """Parse a reader's reply: the JSON object itself, or the first {...} block inside surrounding text/code fences."""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object in the reader's answer")
    return json.loads(m.group(0))
