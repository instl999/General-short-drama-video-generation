"""Fresh-environment tooling for the /drama skill: environment check, output-folder check, and the
staging/attempt bookkeeping that keeps half-finished runs out of output/.

- `doctor`: everything the pipeline needs, plus a self-test export of the bundled example.
- `check_project`: a finished folder is complete and its 即梦 segments fit their lines at the drama's pace
  (our own timer; the jimeng-drama skill's count_chars.py is not needed).
- `work_start` / `work_finish` / `work_abort`: a run writes into output/.work-<topic key>/ and only a passing
  check renames it to output/<date>-<name>/. A run that dies (tool error, model refusal, safeguard stop) leaves
  just the hidden staging folder; starting the same topic again sees it, counts the attempt and asks for a
  rephrased retry; a third start gives up, deletes the staging folder and logs why.
"""

import datetime
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional

MAX_ATTEMPTS = 2
_EXAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "examples", "layoff_twist_demo.json")


# --------------------------------------------------------------------------- doctor


def doctor(output_root: str = "output") -> Dict[str, Any]:
    """Check this machine can run the whole pipeline. Required checks decide `ok`; optional ones only inform."""
    checks: List[Dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, required: bool = True) -> None:
        checks.append({"check": name, "ok": bool(ok), "required": required, "detail": detail})

    add("python>=3.9", sys.version_info >= (3, 9), platform.python_version())
    try:
        import drama_forge

        add("package", True, f"drama_forge {drama_forge.__version__} from {os.path.dirname(drama_forge.__file__)}")
    except Exception as exc:  # pragma: no cover - only on a broken checkout
        add("package", False, f"import failed: {exc}")
        return {"ok": False, "checks": checks}

    try:
        os.makedirs(output_root, exist_ok=True)
        probe = tempfile.NamedTemporaryFile(dir=output_root, prefix=".probe-", delete=True)
        probe.close()
        add("output folder writable", True, os.path.abspath(output_root))
    except OSError as exc:
        add("output folder writable", False, f"{os.path.abspath(output_root)}: {exc}")

    # Self-test: blueprint → lint → 即梦 export → folder check on the bundled example.
    try:
        from drama_forge.exporter import export_all
        from drama_forge.linter import lint_script
        from drama_forge.schema import create_blueprint

        bp = create_blueprint(topic="自检：外卖小哥被保安拦在门外", mode="A", form="gag")
        add("blueprint", bool(bp.get("system_prompt")) and bool(bp.get("skeleton")), f"{len(bp['system_prompt'])} chars of system prompt")
        example = os.path.normpath(_EXAMPLE)
        if os.path.isfile(example):
            with open(example, encoding="utf-8") as fp:
                demo = json.load(fp)
            rep = lint_script(demo)
            add("lint (example)", rep["passed"], f"score {rep['score']}")
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "script.json"), "w", encoding="utf-8") as fp:
                    json.dump(demo, fp, ensure_ascii=False)
                export_all(demo, tmp)
                res = check_project(tmp, require_gates=False)
                add("export + check (example)", res["ok"], "; ".join(res["problems"]) or f"{res['segments']} segments fit")
        else:
            add("lint (example)", False, f"bundled example missing: {example}")
    except Exception as exc:
        add("self-test", False, f"{type(exc).__name__}: {exc}")

    from drama_forge.selection import GAG_REF_MAX_SEC, OPENING_REFS, REFS_PER_PANEL, load_pool, pool_dir

    pool = load_pool()
    short = sum(1 for r in pool if r["seconds"] <= GAG_REF_MAX_SEC)
    need = max(REFS_PER_PANEL, OPENING_REFS)
    # a panel takes its references from the same kind of length and fills up from the other kind
    add("reference pool (selection + opening test)", len(pool) >= need and min(short, len(pool) - short) >= 3,
        f"{len(pool)} transcripts in {pool_dir()}: {short} short (gag), {len(pool) - short} long; a panel needs {need}, "
        "at least 3 of each kind")

    from drama_forge.jimeng import TEMPLATE_ENV

    tdir = os.environ.get(TEMPLATE_ENV, "")
    add(
        "reference-sheet templates",
        True,
        f"external folder {tdir}" if tdir and os.path.isdir(tdir) else "built-in (same on every machine)",
        required=False,
    )
    add(
        "即梦 credentials / jimeng-novel",
        True,
        "not needed: this pipeline only writes text. Generating images and video later needs the jimeng-novel CLI "
        "(see the exported jimeng/NEXT.md); nothing here calls it.",
        required=False,
    )
    ok = all(c["ok"] for c in checks if c["required"])
    return {"ok": ok, "checks": checks}


# --------------------------------------------------------------------------- project check

_SECTION_RE = re.compile(r"^## (S\d{2})\s*$", re.M)
_TABLE_ROW_RE = re.compile(r"^\| (S\d{2}) \| (\d+)s \|[^|]*\|[^|]*\| ([^|]*) \|", re.M)
_QUOTE_RE = re.compile(r"“([^”]*)”")
_ALIAS_RE = re.compile(r"\{\{([^}]+)\}\}")
_EDIT_LEAK_RE = re.compile(r"BGM(?!，)|背景音乐|配乐|Beat ?Drop|定格", re.I)
_TAIL = "不要生成 BGM"


FINISH_STAMP = ".finished.json"
MAX_GATE_ROUNDS = 4  # the first hearing and three re-hearings; after that the script is delivered with its flaws


def _folder_hashes(folder: str) -> Dict[str, str]:
    import hashlib

    out: Dict[str, str] = {}
    for base, _, files in os.walk(folder):
        for f in files:
            path = os.path.join(base, f)
            rel = os.path.relpath(path, folder)
            if rel == FINISH_STAMP:
                continue
            with open(path, "rb") as fp:
                out[rel] = hashlib.sha256(fp.read()).hexdigest()[:16]
    return out


def _stamp_finished(folder: str) -> None:
    with open(os.path.join(folder, FINISH_STAMP), "w", encoding="utf-8") as fp:
        json.dump({"finished_at": datetime.datetime.now().isoformat(timespec="seconds"), "files": _folder_hashes(folder)},
                  fp, ensure_ascii=False, indent=1)


def _changed_since_finish(folder: str) -> List[str]:
    """Files added, removed or changed since `work finish` stamped the folder ([] when there is no stamp)."""
    path = os.path.join(folder, FINISH_STAMP)
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as fp:
            then = json.load(fp).get("files") or {}
    except ValueError:
        return [FINISH_STAMP]
    now = _folder_hashes(folder)
    return sorted(k for k in set(then) | set(now) if then.get(k) != now.get(k))


def check_project(folder: str, episode: str = "E01", require_gates: bool = True) -> Dict[str, Any]:
    """Is this output folder complete, has a fresh reader heard it (gates), and does every 即梦 segment hold its
    lines at the drama's pace? `require_gates=False` is only for the doctor's self-test of the bundled example."""
    from drama_forge.jimeng import CLOSE_SEC_PACED, paced_seconds
    from drama_forge.linter import lint_script

    problems: List[str] = []
    notes: List[str] = []
    need_files = ["script.json", "review.md", f"jimeng/shots/{episode}.md", f"jimeng/story/{episode}.md", "jimeng/NEXT.md"]
    for rel in need_files:
        if not os.path.isfile(os.path.join(folder, rel)):
            problems.append(f"missing {rel}")
    if not os.path.isdir(os.path.join(folder, "jimeng", "cast")):
        problems.append("missing jimeng/cast/")
    out: Dict[str, Any] = {"folder": os.path.abspath(folder), "ok": False, "problems": problems, "notes": notes, "segments": 0}
    if problems:
        return out

    with open(os.path.join(folder, "script.json"), encoding="utf-8") as fp:
        script = json.load(fp)
    rep = lint_script(script)
    out["lint_score"] = rep["score"]
    out["chars_per_min"] = rep["metrics"].get("chars_per_min")
    if not rep["passed"]:
        problems.append(f"lint does not pass (score {rep['score']}, {rep['error_count']} errors)")
    from drama_forge.gates import gate_status

    gs = gate_status(script)
    out["gates"] = gs["gates"]
    if require_gates:
        from drama_forge.gates import gate_log_report

        log = gate_log_report(folder, script)
        out["gate_rounds"], out["gate_failed"] = log["rounds"], log["failed"]
        flaws: List[str] = []
        recs = ((script.get("meta") or {}).get("gates") or {})
        for g, st in gs["gates"].items():
            if st == "failed" and log["rounds"] >= MAX_GATE_ROUNDS:
                # out of rounds: no topic ends with nothing; the best version goes out with its flaws named
                flaws.extend(f"{g}: {f.get('code')} — {f.get('detail')}" for f in (recs.get(g) or {}).get("failures") or [])
            elif st != "passed":
                problems.extend(p for p in gs["problems"] if p.startswith(f"gate {g}:"))
        out["flaws"] = flaws
        problems.extend(log["problems"])
        sel = (script.get("meta") or {}).get("selection")
        if not isinstance(sel, dict):
            problems.append("no selection record: three candidates must be ranked blind (`select prompt` / `select record`)")
        else:
            out["selection"] = {"round": sel.get("round"), "winner_mean_rank": sel.get("winner_mean_rank"),
                                "median_reference_rank": sel.get("median_reference_rank"),
                                "above_median": sel.get("above_median"), "items": sel.get("items"),
                                "candidates": [(c.get("label"), c.get("mean_rank")) for c in sel.get("candidates") or []]}
            if not sel.get("above_median"):
                flaws.append(f"selection: best candidate ranked {sel.get('winner_mean_rank')} of {sel.get('items')}, "
                             f"not above the median reference ({sel.get('median_reference_rank')})")
    changed = _changed_since_finish(folder)
    if changed:
        problems.append("edited after `work finish`: " + ", ".join(changed[:8])
                        + " (a finished folder is not edited; start the topic again instead)")

    with open(os.path.join(folder, "jimeng", "shots", f"{episode}.md"), encoding="utf-8") as fp:
        shots_md = fp.read()
    table = {m.group(1): (int(m.group(2)), m.group(3)) for m in _TABLE_ROW_RE.finditer(shots_md)}
    heads = list(_SECTION_RE.finditer(shots_md))
    total = 0
    for i, m in enumerate(heads):
        key = m.group(1)
        body = shots_md[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(shots_md)]
        secs, refs_cell = table.get(key, (0, ""))
        total += secs
        if not secs:
            problems.append(f"{key}: no duration in the segment table")
            continue
        if not 4 <= secs <= 15:
            problems.append(f"{key}: {secs}s is outside 4–15 s")
        lines = _QUOTE_RE.findall(body)
        need = sum(paced_seconds(x) for x in lines) + (CLOSE_SEC_PACED if lines else 0)
        if need > secs + 0.05:
            problems.append(f"{key}: lines need {need:.1f}s at the drama's pace, segment is {secs}s")
        bound = {a.split("=")[0].strip() for a in refs_cell.split("<br>") if "=" in a}
        unbound = sorted(set(_ALIAS_RE.findall(body)) - bound)
        if unbound:
            problems.append(f"{key}: no reference picture attached for " + ", ".join(unbound))
        if _TAIL not in body:
            problems.append(f"{key}: missing the no-BGM / no-subtitle tail")
        leak = _EDIT_LEAK_RE.search(body.replace("不要生成 BGM", ""))
        if leak:
            problems.append(f"{key}: edit wording in the video prompt ({leak.group(0)})")
    out["segments"] = len(heads)
    out["export_seconds"] = total
    if not heads:
        problems.append("no ## Sxx sections in the shots file")
    meta = script.get("meta") or {}
    if meta.get("form"):
        from drama_forge.modes import FORMS

        lo, hi = FORMS[meta["form"]].duration_range if meta["form"] in FORMS else (0, 9999)
        if not lo <= total <= hi + 8:
            notes.append(f"即梦 total {total}s vs {meta['form']} form {lo}–{hi}s")
    out["ok"] = not problems
    return out


# --------------------------------------------------------------------------- staging / attempts


def topic_key(topic: str) -> str:
    norm = re.sub(r"\s+", " ", str(topic or "")).strip().lower()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:10]


def _work_dir(topic: str, root: str) -> str:
    return os.path.abspath(os.path.join(root, f".work-{topic_key(topic)}"))


def _log_failure(root: str, topic: str, reason: str) -> str:
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, ".failures.log")
    with open(path, "a", encoding="utf-8") as fp:
        fp.write(json.dumps({"time": datetime.datetime.now().isoformat(timespec="seconds"), "topic": topic, "reason": reason},
                            ensure_ascii=False) + "\n")
    return path


def _attempts_path(topic: str, root: str) -> str:
    """Attempt count lives outside the staging folder, so an abort (which deletes the folder) keeps it."""
    return os.path.join(root, ".attempts", f"{topic_key(topic)}.json")


def _load_attempts(topic: str, root: str) -> Dict[str, Any]:
    path = _attempts_path(topic, root)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    legacy = os.path.join(_work_dir(topic, root), "attempt.json")  # folders staged by an older version
    if os.path.isfile(legacy):
        with open(legacy, encoding="utf-8") as fp:
            return json.load(fp)
    return {"topic": topic, "attempts": 0, "history": []}


def _save_attempts(topic: str, root: str, state: Dict[str, Any]) -> None:
    path = _attempts_path(topic, root)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        json.dump(state, fp, ensure_ascii=False, indent=1)


def _clear_attempts(topic: str, root: str) -> None:
    try:
        os.remove(_attempts_path(topic, root))
    except OSError:
        pass
    try:
        os.rmdir(os.path.join(root, ".attempts"))  # only when empty
    except OSError:
        pass


def work_start(topic: str, root: str = "output") -> Dict[str, Any]:
    """Open (or re-open) the staging folder for a topic and count the attempt.

    Attempt 1 starts; attempt 2 (after a run that stopped or was aborted) asks for a rephrased topic;
    a third start gives up: the staging folder is removed, the failure logged, and the count reset.
    """
    wd = _work_dir(topic, root)
    state = _load_attempts(topic, root)
    attempt = int(state.get("attempts", 0)) + 1
    if attempt > MAX_ATTEMPTS:
        shutil.rmtree(wd, ignore_errors=True)
        tried = " | ".join(h["note"] for h in state.get("history", []) if h.get("note"))
        reason = f"gave up after {MAX_ATTEMPTS} attempts: " + (tried or "each attempt stopped before finishing (no note recorded)")
        log = _log_failure(root, topic, reason)
        _clear_attempts(topic, root)
        return {"status": "give_up", "topic": topic, "attempts": attempt - 1, "reason": reason, "log": log,
                "work_dir": None, "rephrase": False}
    if attempt > 1:
        if os.path.isdir(wd):  # a run that died without `work abort`: keep its gate rounds in the failure log
            from drama_forge.gates import read_gate_log

            rounds = read_gate_log(wd)
            if rounds:
                _log_failure(root, topic, "stopped without abort | gate rounds: " + "; ".join(
                    f"{r.get('gate')} r{r.get('round', '?')} {'PASS' if r.get('passed') else 'FAIL ' + ','.join(r.get('failures') or [])}"
                    for r in rounds))
        shutil.rmtree(wd, ignore_errors=True)  # a retry starts clean: nothing half-written carries over
    os.makedirs(os.path.join(wd, "tmp"), exist_ok=True)
    state["attempts"] = attempt
    state.setdefault("history", []).append({"attempt": attempt, "started": datetime.datetime.now().isoformat(timespec="seconds")})
    _save_attempts(topic, root, state)
    return {
        "status": "retry" if attempt > 1 else "start",
        "topic": topic,
        "attempt": attempt,
        "work_dir": wd,
        "tmp_dir": os.path.join(wd, "tmp"),
        "rephrase": attempt > 1,
        "message": ("上一次在这个选题上没有写成（原因见 last_reason：冷读门三轮没过、报错、拒写或内容安全拦截）。"
                    "这一次换一种说法重写选题、重新出蓝图（会重新抽签）再来，保留故事核心；再失败就停下报告。") if attempt > 1 else "",
        "last_reason": (state["history"][-2].get("note", "") if len(state["history"]) > 1 else "") if attempt > 1 else "",
    }


def work_note(topic: str, note: str, root: str = "output") -> None:
    """Record what an attempt tried (e.g. the rephrased topic) so a give-up report can say it."""
    state = _load_attempts(topic, root)
    if not state.get("history"):
        return
    state["history"][-1]["note"] = note
    _save_attempts(topic, root, state)


def work_finish(topic: str, name: str, root: str = "output", date: Optional[str] = None) -> Dict[str, Any]:
    """Check the staging folder and, only if it passes, rename it to output/<date>-<name>/."""
    wd = _work_dir(topic, root)
    if not os.path.isdir(wd):
        return {"ok": False, "problems": [f"no staging folder for this topic ({wd}); run `work start` first"]}
    res = check_project(wd)
    if not res["ok"]:
        return {"ok": False, "work_dir": wd, "problems": res["problems"]}
    slug = re.sub(r"[^0-9A-Za-z一-鿿_-]+", "-", str(name or "")).strip("-")[:40] or topic_key(topic)
    day = date or datetime.date.today().isoformat()
    final = os.path.join(root, f"{day}-{slug}")
    n = 2
    while os.path.exists(final):
        final = os.path.join(root, f"{day}-{slug}-{n}")
        n += 1
    shutil.rmtree(os.path.join(wd, "tmp"), ignore_errors=True)
    try:
        os.remove(os.path.join(wd, "attempt.json"))  # legacy location
    except OSError:
        pass
    os.rename(wd, final)
    _stamp_finished(final)
    _clear_attempts(topic, root)
    return {"ok": True, "folder": final, "lint_score": res.get("lint_score"), "chars_per_min": res.get("chars_per_min"),
            "export_seconds": res.get("export_seconds"), "segments": res.get("segments"), "notes": res.get("notes", []),
            "gate_rounds": res.get("gate_rounds"), "gate_failed": res.get("gate_failed"),
            "flaws": res.get("flaws", []), "selection": res.get("selection")}


def work_abort(topic: str, reason: str, root: str = "output") -> Dict[str, Any]:
    """This attempt stopped: delete the staging folder and log why, but keep the attempt count, so the
    next `work start` on the topic is the rephrased retry (or, after that, the clean give-up)."""
    wd = _work_dir(topic, root)
    # keep the dead attempt's gate rounds: the staging folder goes, its record does not
    from drama_forge.gates import read_gate_log

    rounds = read_gate_log(wd) if os.path.isdir(wd) else []
    if rounds:
        reason = f"{reason} | gate rounds: " + "; ".join(
            f"{r.get('gate')} r{r.get('round', '?')} {'PASS' if r.get('passed') else 'FAIL ' + ','.join(r.get('failures') or [])}" for r in rounds)
    shutil.rmtree(wd, ignore_errors=True)
    state = _load_attempts(topic, root)
    if state.get("history"):
        state["history"][-1].setdefault("note", reason)
        _save_attempts(topic, root, state)
    log = _log_failure(root, topic, reason)
    attempts = int(state.get("attempts", 0))
    return {"ok": True, "removed": wd, "log": log, "attempts": attempts,
            "next": "retry once with a rephrased topic: run `work start` again" if attempts < MAX_ATTEMPTS
            else "no retries left: the next `work start` gives up cleanly"}