"""Select, don't veto: three candidate scripts are ranked blind among reference transcripts, and the best goes on.

A topic gets three independent candidates (separate fresh writers, separate blueprint draws). Each candidate's spoken
lines (the same blind text the gates use) are shuffled among a handful of reference transcripts from the pool in
`refpool/` and handed to two or three fresh readers, who rank every item on the same five questions an outside
panel uses (hook, escalation, payoff, aloud, keep_watching) plus "could you follow it". The candidate with the best
mean rank goes on. If it does not beat the median reference, one more round of candidates is written with the
readers' reasons in hand, and the best of everything seen is delivered with its rank and its named flaws.

The pool (`refpool/ref_<id>.txt`, `时长：X 秒` then `[m:ss] 说话人：台词`) is kept apart from any transcripts used to
judge this engine from outside, so the engine never tunes itself on its examiners.

The same pool feeds the opening test (`opening_prompt` / `judge_opening`): a script's first two lines among five
reference openings; a fresh reader ranks which they would keep watching, and the bottom two fail.
"""

import datetime
import json
import os
import random
import re
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

from drama_forge.gates import _plain, blind_rows, blind_text, form_of, text_hash, total_seconds

POOL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "refpool")
REFS_PER_PANEL = 5
READERS = 3
OPENING_REFS = 5
OPENING_BOTTOM = 2  # ranked in the last two of six: fails
SELECTION_LOG = "selection_log.jsonl"
GAG_REF_MAX_SEC = 40.0

_ROW_RE = re.compile(r"^\[(\d+):(\d\d)\]\s*([^：]+)：(.*)$")


# --------------------------------------------------------------------------- pool


def pool_dir() -> str:
    return os.environ.get("DRAMA_FORGE_REFPOOL") or POOL_DIR


def load_pool(folder: Optional[str] = None) -> List[Dict[str, Any]]:
    """Every reference transcript in the pool: {'id', 'seconds', 'text', 'rows': [(sec, who, line)]}."""
    folder = folder or pool_dir()
    out: List[Dict[str, Any]] = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".txt"):
            continue
        with open(os.path.join(folder, name), encoding="utf-8") as fp:
            text = fp.read()
        m = re.search(r"时长：([\d.]+)", text)
        rows = []
        for line in text.splitlines():
            r = _ROW_RE.match(line.strip())
            if r:
                rows.append((int(r.group(1)) * 60 + int(r.group(2)), r.group(3).strip(), r.group(4).strip()))
        if not rows:
            continue
        out.append({"id": re.sub(r"^ref_|\.txt$", "", name), "seconds": float(m.group(1)) if m else float(rows[-1][0]),
                    "text": text if text.endswith("\n") else text + "\n", "rows": rows})
    return out


def pick_refs(pool: List[Dict[str, Any]], form: str, k: int, rng: random.Random) -> List[Dict[str, Any]]:
    """k references of the same kind of length (a gag among gags, a story among stories), at random."""
    if len(pool) < k:
        raise ValueError(f"the reference pool has {len(pool)} transcripts; {k} are needed ({pool_dir()})")
    short = [r for r in pool if r["seconds"] <= GAG_REF_MAX_SEC]
    long_ = [r for r in pool if r["seconds"] > GAG_REF_MAX_SEC]
    same = short if form == "gag" else long_
    other = long_ if form == "gag" else short
    picked = rng.sample(same, min(k, len(same)))
    if len(picked) < k:
        picked += rng.sample(other, k - len(picked))
    return picked


# --------------------------------------------------------------------------- the comparison prompt

_SELECT_PROMPT = """You are a short-drama script editor judging Chinese vertical short dramas (抖音-style, 14 seconds to ~3 minutes).

Below are {n} items, each the spoken lines of one short, with timestamps and total length; visual action is not included for any of them, so judge every item on the same footing — what you can hear. Read only what is below; do not open any file and do not search the web.

{items}
For each item, score 1–10 on:
1. hook — do the first ~3 seconds make you stay?
2. escalation — does each beat raise the stakes/comedy/emotion, or does it stall?
3. payoff — does the turn/ending land, and is it earned?
4. aloud — would these lines sound natural spoken by real Chinese people (not written, not stiff, not explaining)?
5. keep_watching — overall, would a viewer watch to the end and want the next one?

Also record for each item whether, by ear alone, you could follow who is speaking and who did what: "confusing": false if you could; true if at any point you could not tell who is speaking, who did what, or the lines contradict each other — and then say exactly where in "confusing_where".

Judge each item against what its length allows (a 15-second gag is not worse for being short). Then give one overall ranking of all {n}, best first, and for each item a one-sentence reason in Chinese or English. Be a tough, specific critic — vague praise is useless.

Return only this JSON, nothing else:
{{"items": {{"{first}": {{"hook":n,"escalation":n,"payoff":n,"aloud":n,"keep_watching":n,"confusing":false,"confusing_where":"","reason":"..."}}, ...}}, "ranking": ["{first}", ...]}}
The ranking must list all {n} IDs exactly once.
"""


def _letters(n: int) -> List[str]:
    return [f"X{i + 1:02d}" for i in range(n)]


def select_prompts(candidates: Sequence[Tuple[str, Dict[str, Any]]], readers: int = READERS,
                   refs: int = REFS_PER_PANEL, seed: Optional[int] = None,
                   pool: Optional[List[Dict[str, Any]]] = None) -> Tuple[List[str], Dict[str, Any]]:
    """Prompts for `readers` fresh readers and the key to score their answers.

    `candidates` are (label, script) pairs; a label is usually the candidate file's path. Each reader gets the same
    candidates and references in an independent shuffle under neutral IDs, so position does not decide the winner.
    """
    if len(candidates) < 2:
        raise ValueError("selection needs at least two candidates")
    pool = load_pool() if pool is None else pool
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    forms = [form_of(s) for _, s in candidates]
    form = "gag" if forms.count("gag") * 2 > len(forms) else "story"
    chosen = pick_refs(pool, form, refs, rng)
    items = [{"kind": "candidate", "label": label, "text": blind_text(s), "hash": text_hash(blind_text(s))}
             for label, s in candidates]
    items += [{"kind": "reference", "label": r["id"], "text": r["text"]} for r in chosen]
    prompts, panels = [], []
    for _ in range(readers):
        order = list(range(len(items)))
        rng.shuffle(order)
        ids = _letters(len(items))
        body = "".join(f"===== {ids[j]} =====\n{items[i]['text']}\n" for j, i in enumerate(order))
        prompts.append(_SELECT_PROMPT.format(n=len(items), items=body, first=ids[0]))
        panels.append({ids[j]: i for j, i in enumerate(order)})
    key = {"form": form, "items": [{k: v for k, v in it.items() if k != "text"} for it in items], "panels": panels,
           "created_at": datetime.datetime.now().isoformat(timespec="seconds")}
    return prompts, key


def judge_selection(key: Dict[str, Any], answers: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Mean rank per item over the readers; the best candidate, the median reference, and whether it beat it."""
    items = key["items"]
    panels = key["panels"]
    if len(answers) != len(panels):
        raise ValueError(f"{len(panels)} readers were prompted; {len(answers)} answers given")
    ranks: Dict[int, List[int]] = {i: [] for i in range(len(items))}
    notes: Dict[int, List[Dict[str, Any]]] = {i: [] for i in range(len(items))}
    for panel, ans in zip(panels, answers):
        ranking = ans.get("ranking") if isinstance(ans, dict) else None
        if not isinstance(ranking, list) or sorted(map(str, ranking)) != sorted(panel):
            raise ValueError("a reader's ranking must list every ID exactly once: " + ", ".join(sorted(panel)))
        per = ans.get("items") if isinstance(ans.get("items"), dict) else {}
        for pos, rid in enumerate(ranking, 1):
            idx = panel[str(rid)]
            ranks[idx].append(pos)
            note = per.get(str(rid)) if isinstance(per.get(str(rid)), dict) else {}
            notes[idx].append({"rank": pos, "reason": str(note.get("reason") or ""),
                               "confusing": note.get("confusing") is True,
                               "confusing_where": str(note.get("confusing_where") or ""),
                               "scores": {q: note.get(q) for q in ("hook", "escalation", "payoff", "aloud", "keep_watching")}})
    n = len(items)
    rows = []
    for i, it in enumerate(items):
        mean = sum(ranks[i]) / len(ranks[i])
        rows.append({"kind": it["kind"], "label": it["label"], "ranks": ranks[i], "mean_rank": round(mean, 2),
                     "bottom_third_votes": sum(1 for r in ranks[i] if r > n - n // 3),
                     "confusing_votes": sum(1 for x in notes[i] if x["confusing"]),
                     "notes": notes[i], **({"hash": it["hash"]} if "hash" in it else {})})
    cands = [r for r in rows if r["kind"] == "candidate"]
    refs = [r for r in rows if r["kind"] == "reference"]
    # a script two readers cannot follow is not picked over one they can, whatever its rank
    cands.sort(key=lambda r: (r["confusing_votes"] >= 2, r["mean_rank"]))
    median_ref = statistics.median(r["mean_rank"] for r in refs) if refs else float(n)
    best = cands[0]
    return {"winner": best["label"], "winner_mean_rank": best["mean_rank"], "median_reference_rank": median_ref,
            "above_median": best["mean_rank"] < median_ref and best["confusing_votes"] < 2,
            "candidates": cands, "references": refs, "items": n, "readers": len(panels)}


def candidate_lines(script: Dict[str, Any]) -> List[str]:
    """The spoken turns as heard: what the line check later compares edits against."""
    return [line for _, _, line in blind_rows(script)]


def selection_record(result: Dict[str, Any], winner_script: Dict[str, Any], round_no: int) -> Dict[str, Any]:
    """What goes into the winner's meta.selection (and the work folder's selection log)."""
    def slim(r: Dict[str, Any]) -> Dict[str, Any]:
        return {"label": r["label"], "mean_rank": r["mean_rank"], "ranks": r["ranks"],
                "confusing_votes": r["confusing_votes"],
                "reasons": [x["reason"] for x in r["notes"]],
                "confusing_where": [x["confusing_where"] for x in r["notes"] if x["confusing"]]}

    return {"round": round_no, "winner": result["winner"], "winner_mean_rank": result["winner_mean_rank"],
            "median_reference_rank": result["median_reference_rank"], "above_median": result["above_median"],
            "items": result["items"], "readers": result["readers"],
            "candidates": [slim(r) for r in result["candidates"]],
            "references": [{"id": r["label"], "mean_rank": r["mean_rank"]} for r in result["references"]],
            "lines": candidate_lines(winner_script), "hash": text_hash(blind_text(winner_script)),
            "recorded_at": datetime.datetime.now().isoformat(timespec="seconds")}


def append_selection_log(folder: str, record: Dict[str, Any]) -> str:
    path = os.path.join(folder, SELECTION_LOG)
    row = {k: v for k, v in record.items() if k != "lines"}
    with open(path, "a", encoding="utf-8") as fp:
        fp.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def read_selection_log(folder: str) -> List[Dict[str, Any]]:
    path = os.path.join(folder, SELECTION_LOG)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8") as fp:
        for line in fp:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


# --------------------------------------------------------------------------- the opening test

_OPENING_PROMPT = """你在刷短视频。下面是 {n} 条竖屏短剧最开头的两句台词（看不到画面，只听得到声音），编号是随机的。

{items}
只凭这两句，你会留下来看哪几条、划走哪几条？把 {n} 条从「最想接着看」到「最先划走」排一个序，每条写一句为什么。不要打开任何文件，不要上网，只看上面的文字。

只返回下面这个 JSON，不要别的文字：
{{"ranking": ["{first}", ...], "why": {{"{first}": "一句话", ...}}}}
ranking 必须把 {n} 个编号各列一次。
"""


def _opening_rows(rows: Sequence[Tuple[float, str, str]]) -> str:
    return "".join(f"[{int(t // 60)}:{int(t % 60):02d}] {who}：{line}\n" for t, who, line in rows[:2])


def opening_panel(script: Dict[str, Any], pool: Optional[List[Dict[str, Any]]] = None) -> Tuple[str, Dict[str, str]]:
    """The opening prompt and its key ({id: 'ours' | ref id}). Deterministic for a given opening, so `judge` can
    rebuild the key from the script alone."""
    pool = load_pool() if pool is None else pool
    ours = _opening_rows(blind_rows(script))
    rng = random.Random(text_hash(ours))
    refs = pick_refs(pool, form_of(script), OPENING_REFS, rng)
    entries = [("ours", ours)] + [(r["id"], _opening_rows(r["rows"])) for r in refs]
    rng.shuffle(entries)
    ids = [f"O{i + 1}" for i in range(len(entries))]
    body = "".join(f"【{ids[i]}】\n{text}\n" for i, (_, text) in enumerate(entries))
    return (_OPENING_PROMPT.format(n=len(entries), items=body, first=ids[0]),
            {ids[i]: who for i, (who, _) in enumerate(entries)})


def judge_opening(script: Dict[str, Any], result: Dict[str, Any],
                  pool: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, str]]:
    _, key = opening_panel(script, pool)
    ranking = result.get("ranking") if isinstance(result, dict) else None
    if not isinstance(ranking, list) or sorted(map(str, ranking)) != sorted(key):
        raise ValueError("the opening answer's ranking must list every ID exactly once: " + ", ".join(sorted(key)))
    ours = next(k for k, v in key.items() if v == "ours")
    pos = [str(x) for x in ranking].index(ours) + 1
    if pos > len(key) - OPENING_BOTTOM:
        why = (result.get("why") or {}).get(ours, "") if isinstance(result.get("why"), dict) else ""
        return [{"code": "OPENING_BOTTOM", "detail": f"the first two lines rank {pos} of {len(key)} among reference "
                 f"openings ({why})".rstrip(" ()")}]
    return []


def opening_rank(script: Dict[str, Any], result: Dict[str, Any]) -> Optional[int]:
    try:
        _, key = opening_panel(script)
        ours = next(k for k, v in key.items() if v == "ours")
        return [str(x) for x in result.get("ranking") or []].index(ours) + 1
    except (ValueError, StopIteration):
        return None


def same_line(a: str, b: str) -> bool:
    pa, pb = _plain(a), _plain(b)
    return bool(pa) and (pa == pb or pa in pb)
