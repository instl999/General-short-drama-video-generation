"""Command-line interface for DramaForge (human-friendly & --json Agent-friendly)."""

import argparse
from pathlib import Path
import json
import os
import sys
from typing import Any, List, Optional

from drama_forge import __version__
from drama_forge.critic import critique_script
from drama_forge.editor import extract_series_bible, patch_shot, retime_shots
from drama_forge.exporter import (
    export_all,
    render_csv,
    render_edit_cues,
    render_manifest,
    render_markdown,
    render_prompts,
    render_review_copy,
    render_srt,
)
from drama_forge.generator import generate_script_with_llm
from drama_forge.linter import lint_script
from drama_forge.mcp_server import run_stdio_server
from drama_forge.modes import MODES, TARGET_TOOLS, TRACKS, recommend_mode
from drama_forge.schema import create_blueprint


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _load_json(path: str) -> Any:
    if path == "-":
        return json.load(sys.stdin)
    with open(path, "r", encoding="utf-8") as fp:
        return json.load(fp)


def cmd_modes(args: argparse.Namespace) -> int:
    if args.json:
        _print_json(
            {
                "tracks": {k: v.to_dict() for k, v in TRACKS.items()},
                "modes": {k: v.to_dict() for k, v in MODES.items()},
                "target_tools": {k: v.to_dict() for k, v in TARGET_TOOLS.items()},
            }
        )
        return 0

    print("=== POV-Drama-Forge 三大核心赛道 × 7 大精调爆款模式（A–G） ===")
    for idx, (tid, tr) in enumerate(TRACKS.items(), 1):
        print(f"\n【赛道 {idx}】{tr.name} ({tid}) — {tr.tagline}")
        for code in tr.modes:
            m = MODES[code]
            stars = "★" * m.ai_friendliness + "☆" * (5 - m.ai_friendliness)
            print(
                f"  [{code}] {m.name} ({m.en_name}) | {m.duration_range[0]}-{m.duration_range[1]}s | "
                f"{m.recommended_aspect} | 场景≤{m.max_scenes} | 语速≤{m.max_cps}字/s | AI友好度 {stars}"
            )
            print(f"      公式: {m.tagline}")
            print(f"      适用: {m.best_for}")
    print("\n=== 支持的目标 AI 视频工具 ===")
    for tid, t in TARGET_TOOLS.items():
        print(f"  - {tid:<9} ({t.name}): 单次生成≤{t.max_clip_seconds}s | 原生对口型={'是' if t.native_audio_lipsync else '否'}")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    """Interactive two-step selector (Track -> Mode -> Topic -> Tool) to generate a tailored blueprint."""
    track_list = list(TRACKS.values())
    print("=== 第 1 步：选择你要制作的视频大赛道 ===")
    for idx, tr in enumerate(track_list, 1):
        mode_labels = " / ".join(f"{c}:{MODES[c].name}" for c in tr.modes)
        print(f"  {idx}. {tr.name} — {tr.tagline}")
        print(f"     包含模式：{mode_labels}")

    t_choice = input("\n请输入赛道编号 (1/2/3，默认 1): ").strip() or "1"
    try:
        chosen_track = track_list[int(t_choice) - 1]
    except (ValueError, IndexError):
        chosen_track = track_list[0]

    print(f"\n=== 第 2 步：选择【{chosen_track.name}】下的具体模式 ===")
    for code in chosen_track.modes:
        m = MODES[code]
        print(f"  [{code}] {m.name} | 默认 {m.default_duration}s | {m.recommended_aspect}")
        if m.example_premises:
            print(f"      例：{m.example_premises[0]}")

    default_mode = chosen_track.modes[0]
    m_choice = (input(f"\n请输入模式字母 ({'/'.join(chosen_track.modes)}，默认 {default_mode}): ").strip() or default_mode).upper()
    if m_choice not in MODES:
        m_choice = default_mode

    topic = (args.topic or "").strip() or input("\n=== 第 3 步：输入你的视频主题/一句话想法 ===\n> ").strip()
    if not topic:
        topic = MODES[m_choice].example_premises[0] if MODES[m_choice].example_premises else "第一人称时代抉择"

    tool = args.tool or (input("\n=== 第 4 步：目标 AI 工具 (seedance/kling/oiioii/libtv/veo/sora，默认 seedance) ===\n> ").strip() or "seedance")
    bp = create_blueprint(topic=topic, mode=m_choice, target_tool=tool)

    if args.out:
        out_dir = os.path.dirname(os.path.abspath(args.out))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(bp, fp, ensure_ascii=False, indent=2)
        print(f"\n已生成【{chosen_track.name} · 模式 {m_choice}】蓝图至：{args.out}")
        return 0

    print("\n=== 已编译专属 System Prompt + Task Prompt ===")
    print(bp["system_prompt"])
    print("\n---\n")
    print(bp["task_prompt"])
    return 0


def cmd_critique(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    res = critique_script(script)
    if args.json:
        _print_json(res)
        return 0
    if args.prompt_only:
        print(res["redteam_prompt"])
        return 0
    print(
        f"=== 正反角色扮演对抗评审 | {res['track_name']} · 模式 {res['mode']}（{res['mode_name']}） ==="
    )
    print(f"代码质检评分: {res['lint_score']}/100 (Grade {res['lint_grade']}) | 问题数: {len(res['lint_issues'])}")
    print("\n[反方三大毒舌评审挑刺焦点]")
    for idx, angle in enumerate(res["mode_attack_angles"], 1):
        print(f"  {idx}. {angle}")
    print("\n--- 可直接发给 AI 执行正反角色扮演二轮打磨的完整提示词 ---")
    print(res["redteam_prompt"])
    return 0


def cmd_recommend(args: argparse.Namespace) -> int:
    res = recommend_mode(args.topic)
    if args.json:
        _print_json(res)
        return 0
    print(f"推荐模式: 模式 {res['recommended_mode']}（{res['mode_name']}）")
    print(f"建议规格: {res['default_duration']}s | {res['recommended_aspect']}")
    print(f"推荐理由: {res['reason']}")
    if res.get("recommended_form"):
        print(f"片长形态: {res['recommended_form']}")
    if res.get("tone_note"):
        print(f"调性提醒: {res['tone_note']}")
    return 0


def cmd_blueprint(args: argparse.Namespace) -> int:
    sb = _load_json(args.bible) if getattr(args, "bible", None) else None
    bp = create_blueprint(
        topic=args.topic,
        mode=args.mode,
        duration_sec=args.duration,
        aspect_ratio=args.aspect,
        target_tool=args.tool,
        extra_requirements=args.extra or "",
        series_bible=sb,
        form=getattr(args, "form", None),
        seed=getattr(args, "seed", None),
    )
    if args.out:
        out_dir = os.path.dirname(os.path.abspath(args.out))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(bp, fp, ensure_ascii=False, indent=2)
        if args.json:
            _print_json({"written": args.out, "mode": bp["mode_spec"]["code"], "constraints": bp["constraints"]})
        else:
            print(f"Blueprint written to: {args.out}")
        return 0

    if args.prompt_only:
        print(bp["system_prompt"])
        print("\n---\n")
        print(bp["task_prompt"])
        return 0

    _print_json(bp)
    return 0


def cmd_lint(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    report = lint_script(script)
    if args.json:
        _print_json(report)
    else:
        status = "PASS" if report["passed"] else "FAIL"
        m = report["metrics"]
        print(
            f"[{status}] Score: {report['score']}/100 (Grade {report['grade']}) | "
            f"Errors: {report['error_count']} | Warnings: {report['warning_count']}"
        )
        print(
            f"Metrics: Mode={m.get('mode')} | Shots={m.get('shot_count')} | "
            f"Duration={m.get('total_duration_sec')}s (即梦导出 {m.get('export_seconds')}s) | MaxCPS={m.get('max_cps_observed')}/{m.get('max_cps_limit')} | "
            f"台词 {m.get('chars_per_min')} 字/分钟（参考：段子 170–330 中位约 210 · 情景短剧 240+ · 故事片 130–190）"
        )
        for iss in report["issues"]:
            prefix = iss["severity"].upper()
            print(f"  - [{prefix}] ({iss['location']}) {iss['code']}: {iss['message']}")
            if iss.get("suggestion"):
                print(f"      -> 建议: {iss['suggestion']}")
    return 0 if report["passed"] else 1


def cmd_jimeng(args: argparse.Namespace) -> int:
    from drama_forge.jimeng import export_jimeng_project

    script = _load_json(args.script_file)
    result = export_jimeng_project(
        script,
        args.out,
        episode=args.episode,
        model=args.model,
        max_seg_sec=args.max_seg,
    )
    if args.json:
        _print_json(result)
        return 0
    print(f"即梦项目已写入 {result['out_dir']}（{len(result['segments'])} 段，合计 {result['total_seconds']}s）")
    for seg in result["segments"]:
        refs = "、".join(seg["refs"]) or "无参考图"
        print(f"  {seg['key']}  {seg['duration']:>2}s  镜头 {seg['shot_ids']}  参考：{refs}")
        for w in seg["warnings"]:
            print(f"        ! {w}")
    print(f"  分镜：{os.path.join(result['out_dir'], 'shots', args.episode + '.md')}")
    print(f"  下一步：{os.path.join(result['out_dir'], 'NEXT.md')}")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    if args.out:
        written = export_all(script, args.out, jimeng=not args.no_jimeng)
        if args.json:
            _print_json({"out_dir": os.path.abspath(args.out), "files": written})
        else:
            print(f"Exported {len(written)} files (production files + jimeng/ project) to {os.path.abspath(args.out)}:")
            for k, path in written.items():
                print(f"  - {k}: {path}")
        return 0

    fmt = args.format
    if fmt == "markdown":
        print(render_markdown(script))
    elif fmt == "review":
        print(render_review_copy(script))
    elif fmt == "prompts":
        print(render_prompts(script))
    elif fmt == "manifest":
        print(render_manifest(script))
    elif fmt == "csv":
        print(render_csv(script))
    elif fmt == "srt":
        print(render_srt(script))
    elif fmt == "cues":
        print(render_edit_cues(script))
    else:
        raise ValueError(f"Unsupported format: {fmt}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from drama_forge.workflow import doctor

    res = doctor(args.output_root)
    if args.json:
        _print_json(res)
    else:
        for c in res["checks"]:
            mark = "OK  " if c["ok"] else ("FAIL" if c["required"] else "note")
            print(f"[{mark}] {c['check']}: {c['detail']}")
        print("ready" if res["ok"] else "NOT ready: fix the FAIL lines above")
    return 0 if res["ok"] else 1


def cmd_check(args: argparse.Namespace) -> int:
    from drama_forge.workflow import check_project

    res = check_project(args.folder, episode=args.episode)
    if args.json:
        _print_json(res)
    else:
        flag = ("PASS with flaws" if res.get("flaws") else "PASS") if res["ok"] else "FAIL"
        print(flag + f" | {res['segments']} 段，即梦合计 {res.get('export_seconds', 0)}s | "
              f"lint {res.get('lint_score')} | 台词 {res.get('chars_per_min')} 字/分钟")
        sel = res.get("selection")
        if sel:
            print(f"  selection: round {sel['round']}, ranked {sel['winner_mean_rank']} of {sel['items']} "
                  f"(median reference {sel['median_reference_rank']})")
        for p in res["problems"]:
            print(f"  - {p}")
        for f in res.get("flaws") or []:
            print(f"  flaw: {f}")
        for n in res["notes"]:
            print(f"  note: {n}")
    return 0 if res["ok"] else 1


def cmd_select(args: argparse.Namespace) -> int:
    from drama_forge import gates, selection

    if args.action == "prompt":
        if len(args.files) < 2:
            print("select prompt needs two or more candidate script files", file=sys.stderr)
            return 2
        cands = [(os.path.abspath(f), _load_json(f)) for f in args.files]
        for path, sc in cands:
            if not gates.blind_rows(sc):
                print(f"{path}: no spoken lines (a candidate needs its full dialogue, timed with `retime --tighten`)", file=sys.stderr)
                return 2
        try:
            prompts, key = selection.select_prompts(cands, readers=args.readers, refs=args.refs, seed=args.seed)
        except ValueError as exc:
            print(f"cannot build the selection: {exc}", file=sys.stderr)
            return 2
        out = os.path.abspath(args.out)
        os.makedirs(out, exist_ok=True)
        key["round"] = args.round
        paths = []
        for k, text in enumerate(prompts, 1):
            pth = os.path.join(out, f"select_r{args.round}_reader{k}.txt")
            Path(pth).write_text(text, encoding="utf-8")
            paths.append(pth)
        key_path = os.path.join(out, f"select_r{args.round}_key.json")
        Path(key_path).write_text(json.dumps(key, ensure_ascii=False, indent=2), encoding="utf-8")
        res = {"round": args.round, "prompts": paths, "key": key_path,
               "references": [it["label"] for it in key["items"] if it["kind"] == "reference"]}
        if args.json:
            _print_json(res)
        else:
            print(f"round {args.round}: {len(paths)} reader prompts, {len(key['items'])} items each")
            for pth in paths:
                print(f"  {pth}")
            print(f"key: {key_path}")
        return 0
    # record
    if not args.files or len(args.files) != 1:
        print("select record takes the key file written by `select prompt`", file=sys.stderr)
        return 2
    key_path = os.path.abspath(args.files[0])
    key = _load_json(key_path)
    try:
        answers = [gates.load_answer(Path(a).read_text(encoding="utf-8")) for a in args.answer or []]
        result = selection.judge_selection(key, answers)
    except (ValueError, OSError) as exc:
        print(f"cannot record: {exc}", file=sys.stderr)
        return 2
    round_no = int(key.get("round") or 1)
    winner_path = result["winner"]
    winner = _load_json(winner_path)
    for it in key["items"]:
        if it["label"] == winner_path and it.get("hash") != gates.text_hash(gates.blind_text(winner)):
            print(f"{winner_path}: its lines changed after the readers got them; build the selection again", file=sys.stderr)
            return 2
    out_dir = os.path.dirname(key_path)
    work_dir = os.path.dirname(out_dir) if os.path.basename(out_dir) == "select" else out_dir
    # labels relative to the work folder: `work finish` renames it, and the record must still point at the files
    for r in result["candidates"]:
        r["label"] = os.path.relpath(r["label"], work_dir)
    result["winner"] = os.path.relpath(winner_path, work_dir)
    rec = selection.selection_record(result, winner, round_no)
    winner.setdefault("meta", {})["selection"] = rec
    with open(winner_path, "w", encoding="utf-8") as fp:
        json.dump(winner, fp, ensure_ascii=False, indent=2)
    Path(os.path.join(out_dir, f"select_r{round_no}_result.json")).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    selection.append_selection_log(work_dir, rec)
    summary = {"round": round_no, "winner": result["winner"], "winner_mean_rank": result["winner_mean_rank"],
               "median_reference_rank": result["median_reference_rank"], "above_median": result["above_median"],
               "candidates": [{"label": c["label"], "mean_rank": c["mean_rank"], "ranks": c["ranks"],
                               "confusing_votes": c["confusing_votes"], "reasons": [n["reason"] for n in c["notes"]]}
                              for c in result["candidates"]]}
    if args.json:
        _print_json(summary)
    else:
        print(f"round {round_no}: winner {result['winner']} (mean rank {result['winner_mean_rank']} of {result['items']}; "
              f"median reference {result['median_reference_rank']}) — " + ("above the median" if result["above_median"] else "NOT above the median"))
        for c in summary["candidates"]:
            print(f"  {c['mean_rank']:>5}  {c['label']}  ranks {c['ranks']}" + (f"  confusing x{c['confusing_votes']}" if c["confusing_votes"] else ""))
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    from drama_forge import gates

    script = _load_json(args.script_file)
    if args.action == "prompt":
        if args.gate not in gates.ALL_GATES:
            print(f"gate must be one of: {', '.join(gates.GATES)}", file=sys.stderr)
            return 2
        sys.stdout.write(gates.gate_prompt(script, args.gate))
        return 0
    if args.action == "status":
        res = gates.gate_status(script)
        if args.json:
            _print_json(res)
        else:
            for g, st in res["gates"].items():
                print(f"{g}: {st}")
            for p in res["problems"]:
                print(f"  - {p}")
        return 0 if res["ok"] else 1
    # record
    if args.gate not in gates.ALL_GATES:
        print(f"gate must be one of: {', '.join(gates.GATES)}", file=sys.stderr)
        return 2
    answers = args.answer or []
    if not answers and not (args.gate == "lines" and not gates.gate_text(script, "lines")):
        print("record needs --answer <file with the fresh reader's JSON reply, or - for stdin>"
              + (f" (room: --answer three times, one per reader)" if args.gate == "room" else ""), file=sys.stderr)
        return 2
    try:
        parsed = [gates.load_answer(sys.stdin.read() if a == "-" else Path(a).read_text(encoding="utf-8")) for a in answers]
        result: Any = parsed if args.gate == "room" else (parsed[0] if parsed else {"lines": []})
        if args.gate != "room" and len(parsed) > 1:
            raise ValueError(f"gate {args.gate} takes one reader's answer")
        entry = gates.record_gate(script, args.gate, result, reader=args.reader or "")
    except ValueError as exc:
        print(f"cannot record: {exc}", file=sys.stderr)
        return 2
    with open(args.script_file, "w", encoding="utf-8") as fp:
        json.dump(script, fp, ensure_ascii=False, indent=2)
    gates.append_gate_log(os.path.dirname(os.path.abspath(args.script_file)), args.gate, entry)
    out = {"gate": args.gate, "passed": entry["passed"], "failures": entry["failures"], "form": entry["form"]}
    if args.json:
        _print_json(out)
    else:
        print(("PASS" if entry["passed"] else "FAIL") + f" | gate {args.gate} ({entry['form']})")
        for f in entry["failures"]:
            print(f"  - {f['code']}: {f['detail']}")
    return 0 if entry["passed"] else 1


def cmd_work(args: argparse.Namespace) -> int:
    from drama_forge import workflow

    if args.action == "start":
        res = workflow.work_start(args.topic, root=args.output_root)
        _print_json(res)
        return 3 if res["status"] == "give_up" else 0
    if args.action == "note":
        workflow.work_note(args.topic, args.note or "", root=args.output_root)
        _print_json({"ok": True})
        return 0
    if args.action == "finish":
        res = workflow.work_finish(args.topic, args.name or "", root=args.output_root)
        _print_json(res)
        return 0 if res["ok"] else 1
    res = workflow.work_abort(args.topic, args.reason or "", root=args.output_root)
    _print_json(res)
    return 0


def cmd_retime(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    updated = retime_shots(script, auto_fit_dialogue=args.auto_fit, target_cps=args.target_cps, tighten=getattr(args, "tighten", False))
    report = lint_script(updated)
    target_path = args.out or (args.script_file if args.in_place and args.script_file != "-" else None)
    if target_path:
        with open(target_path, "w", encoding="utf-8") as fp:
            json.dump(updated, fp, ensure_ascii=False, indent=2)
        if args.json:
            _print_json({"written": target_path, "lint_report": report})
        else:
            print(f"Retimed & saved to {target_path} | Duration={report['metrics'].get('total_duration_sec')}s | 重排后 Score={report['score']}/100 | 下一步运行 lint 看具体问题")
        return 0  # saved: lint decides pass/fail, so `retime … && lint …` keeps going
    _print_json(updated if not args.json else {"script": updated, "lint_report": report})
    return 0 if report["passed"] else 1


def cmd_patch(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    updates = json.loads(args.set)
    updated, report = patch_shot(script, shot_id=args.shot, updates=updates, auto_retime=not args.no_retime)
    target_path = args.out or (args.script_file if args.in_place and args.script_file != "-" else None)
    if target_path:
        with open(target_path, "w", encoding="utf-8") as fp:
            json.dump(updated, fp, ensure_ascii=False, indent=2)
        if args.json:
            _print_json({"written": target_path, "shot_id": args.shot, "lint_report": report})
        else:
            print(f"Patched Shot {args.shot} & saved to {target_path} | Score={report['score']}/100 ({report['grade']})")
    else:
        _print_json({"script": updated, "lint_report": report})
    return 0 if report["passed"] else 1


def cmd_cut(args: argparse.Namespace) -> int:
    from drama_forge.editor import cut_shot

    script = _load_json(args.script_file)
    try:
        updated = cut_shot(script, args.shot)
    except ValueError as exc:
        print(f"cannot cut: {exc}", file=sys.stderr)
        return 2
    target = args.script_file if args.in_place else args.out
    if not target:
        _print_json(updated)
        return 0
    with open(target, "w", encoding="utf-8") as fp:
        json.dump(updated, fp, ensure_ascii=False, indent=2)
    print(f"Cut Shot {args.shot}; {len(updated.get('shots') or [])} shots left, segments and editing cues renumbered → {target}")
    return 0


def cmd_bible(args: argparse.Namespace) -> int:
    script = _load_json(args.script_file)
    sb = extract_series_bible(script, series_name=args.series_name, signature_ending=args.signature_ending or "")
    if args.out:
        out_dir = os.path.dirname(os.path.abspath(args.out))
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fp:
            json.dump(sb, fp, ensure_ascii=False, indent=2)
        if args.json:
            _print_json({"written": args.out, "series_name": sb["series_name"]})
        else:
            print(f"Series Bible extracted to: {args.out}")
        return 0
    _print_json(sb)
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    script, report = generate_script_with_llm(
        topic=args.topic,
        mode=args.mode,
        duration_sec=args.duration,
        aspect_ratio=args.aspect,
        target_tool=args.tool,
        extra_requirements=args.extra or "",
        api_key=args.api_key,
        base_url=args.base_url,
        model=args.model,
        debate_rounds=args.debate_rounds,
        max_repair_rounds=args.repair_rounds,
    )
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        script_path = os.path.join(args.out, "script.json")
        with open(script_path, "w", encoding="utf-8") as fp:
            json.dump(script, fp, ensure_ascii=False, indent=2)
        files = export_all(script, args.out)
        files["script_json"] = script_path
        if args.json:
            _print_json({"lint_report": report, "files": files})
        else:
            print(f"Generated & exported to {os.path.abspath(args.out)} | Score: {report['score']}/100 ({report['grade']})")
            for k, p in files.items():
                print(f"  - {k}: {p}")
        return 0 if report["passed"] else 1

    if args.json:
        _print_json({"script": script, "lint_report": report})
    else:
        print(render_markdown(script))
    return 0 if report["passed"] else 1


def cmd_mcp(_args: argparse.Namespace) -> int:
    return run_stdio_server()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="drama-forge",
        description="Universal Agent-native AI short-drama screenplay engine, linter, prompt compiler & MCP server.",
    )
    parser.add_argument("--version", action="version", version=f"drama-forge {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # modes
    p_modes = sub.add_parser("modes", help="List all 3 tracks x 7 viral AI short-video modes (A-G) and supported AI tools.")
    p_modes.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_modes.set_defaults(func=cmd_modes)

    # create (interactive Track -> Mode wizard)
    p_create = sub.add_parser("create", help="Interactive wizard: choose Track (payoff/emotion/knowledge) -> Mode (A-G) -> Topic.")
    p_create.add_argument("--topic", help="Optional pre-filled topic.")
    p_create.add_argument("--tool", choices=sorted(TARGET_TOOLS.keys()), help="Optional pre-filled target AI tool.")
    p_create.add_argument("--out", help="Optional path to save generated blueprint JSON.")
    p_create.set_defaults(func=cmd_create)

    # recommend
    p_rec = sub.add_parser("recommend", help="Recommend the optimal track & mode (A-G) for a rough topic.")
    p_rec.add_argument("--topic", help="Rough topic or premise.")
    p_rec.add_argument("--topic-file", help="Read the topic from this file (pasted copy with quotes, several lines).")
    p_rec.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_rec.set_defaults(func=cmd_recommend)

    # doctor / check / work (fresh-environment tooling)
    p_doc = sub.add_parser("doctor", help="Check this machine can run the whole pipeline (self-test included).")
    p_doc.add_argument("--output-root", default="output")
    p_doc.add_argument("--json", action="store_true")
    p_doc.set_defaults(func=cmd_doctor)

    p_sel = sub.add_parser("select", help="Rank candidate scripts blind among reference transcripts: prompts for fresh readers, then record their rankings and stamp the winner.")
    p_sel.add_argument("action", choices=["prompt", "record"])
    p_sel.add_argument("files", nargs="+", help="prompt: the candidate script files; record: the key file `select prompt` wrote.")
    p_sel.add_argument("--out", default=".", help="prompt: folder for the reader prompts and the key (use <work_dir>/select).")
    p_sel.add_argument("--readers", type=int, default=3)
    p_sel.add_argument("--refs", type=int, default=5, help="reference transcripts mixed in with the candidates.")
    p_sel.add_argument("--round", type=int, default=1)
    p_sel.add_argument("--seed", type=int, default=None)
    p_sel.add_argument("--answer", action="append", help="record: one reader's JSON reply file; once per reader, in reader order.")
    p_sel.add_argument("--json", action="store_true")
    p_sel.set_defaults(func=cmd_select)

    p_chk = sub.add_parser("check", help="Check a finished output folder: files, lint, and every 即梦 segment's timing.")
    p_chk.add_argument("folder")
    p_chk.add_argument("--episode", default="E01")
    p_chk.add_argument("--json", action="store_true")
    p_chk.set_defaults(func=cmd_check)

    p_gate = sub.add_parser("gate", help="Fresh-reader gates: print the prompt for a fresh agent, record its JSON answer, or show status.")
    p_gate.add_argument("action", choices=["prompt", "record", "status"])
    p_gate.add_argument("gate", nargs="?", default="", help="cold (whole dialogue, times and amounts, who could know what), opening (first two lines ranked among reference openings), room (picture + dialogue, three readers: lines for the audience, debate, stakes, holes two readers agree on) or lines (every line changed since selection, alone: for the room or for the audience?); not needed for status.")
    p_gate.add_argument("script_file")
    p_gate.add_argument("--answer", action="append", help="record: file holding the fresh reader's reply (- for stdin); room takes three.")
    p_gate.add_argument("--reader", help="record: who answered (e.g. 'fresh subagent').")
    p_gate.add_argument("--json", action="store_true")
    p_gate.set_defaults(func=cmd_gate)

    p_work = sub.add_parser("work", help="Staging folder per topic: start (counts attempts), note, finish (check + rename), abort.")
    p_work.add_argument("action", choices=["start", "note", "finish", "abort"])
    p_work.add_argument("--topic", help="The user's topic, verbatim (it keys the staging folder).")
    p_work.add_argument("--topic-file", help="Read the topic from this file (pasted copy with quotes, several lines).")
    p_work.add_argument("--name", help="finish: short folder name (pinyin or English, e.g. waimai-baoyu).")
    p_work.add_argument("--reason", help="abort: why the run stopped.")
    p_work.add_argument("--note", help="note: what this attempt tried (e.g. the rephrased topic).")
    p_work.add_argument("--output-root", default="output")
    p_work.set_defaults(func=cmd_work)

    # blueprint
    p_bp = sub.add_parser("blueprint", help="Create a zero-API-key Agent-native screenplay blueprint & JSON schema.")
    p_bp.add_argument("--topic", help="Rough topic or premise.")
    p_bp.add_argument("--topic-file", help="Read the topic from this file (pasted copy with quotes, several lines).")
    p_bp.add_argument("--mode", choices=["A", "B", "C", "D", "E", "F", "G"], help="Video mode A-G (auto-recommended if omitted).")
    p_bp.add_argument("--form", choices=["gag", "skit", "story", "mode"],
                      help="Length form: gag 15-35s one twist, skit 50-75s a turn every 6-10s, story 75-200s; 'mode' = the mode's own length. Default: the mode's default form.")
    p_bp.add_argument("--duration", type=int, help="Target total duration in seconds.")
    p_bp.add_argument("--aspect", choices=["9:16", "16:9", "1:1"], help="Target video aspect ratio.")
    p_bp.add_argument("--tool", default="seedance", choices=sorted(TARGET_TOOLS.keys()), help="Target AI video tool.")
    p_bp.add_argument("--extra", default="", help="Optional additional instructions.")
    p_bp.add_argument("--seed", type=int, help="Repeat a previous draw of skeleton/device/reveal/ending (default: a fresh random draw).")
    p_bp.add_argument("--bible", help="Optional path to a reusable Series Bible JSON extracted from a prior episode.")
    p_bp.add_argument("--out", help="Write full blueprint JSON to a file path.")
    p_bp.add_argument("--prompt-only", action="store_true", help="Print compiled System + Task prompts directly.")
    p_bp.add_argument("--json", action="store_true", help="Output JSON.")
    p_bp.set_defaults(func=cmd_blueprint)

    # lint
    p_lint = sub.add_parser("lint", help="Audit a script JSON for retention pacing, lip-sync CPS, and AI consistency.")
    p_lint.add_argument("script_file", help="Path to script JSON file (or '-' for stdin).")
    p_lint.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_lint.set_defaults(func=cmd_lint)

    # critique (Adversarial Red-Team Role-Play)
    p_crit = sub.add_parser("critique", help="Run adversarial 3-persona Red-Team Role-Play critique + lint on a script JSON.")
    p_crit.add_argument("script_file", help="Path to script JSON file (or '-' for stdin).")
    p_crit.add_argument("--prompt-only", action="store_true", help="Print only the compiled Red-Team Role-Play prompt.")
    p_crit.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_crit.set_defaults(func=cmd_critique)

    # export
    p_exp = sub.add_parser("export", help="Export a validated script JSON to Markdown, Screenwriter Review Copy, Prompts, Manifest, CSV, SRT, and Edit Cues.")
    p_exp.add_argument("script_file", help="Path to script JSON file (or '-' for stdin).")
    p_exp.add_argument("--out", help="Output directory for the production files and the jimeng/ project.")
    p_exp.add_argument(
        "--format",
        default="markdown",
        choices=["markdown", "review", "prompts", "manifest", "csv", "srt", "cues"],
        help="Single format to print to stdout when --out is omitted.",
    )
    p_exp.add_argument("--no-jimeng", action="store_true", help="Skip the 即梦 project folder (out/jimeng/).")
    p_exp.add_argument("--json", action="store_true", help="Output machine-readable JSON when using --out.")
    p_exp.set_defaults(func=cmd_export)

    # jimeng
    p_jm = sub.add_parser(
        "jimeng",
        help="Compile a script into a 即梦 (jimeng-novel / Seedance 2.5) project: multi-shot segment prompts + cast/scene files.",
    )
    p_jm.add_argument("script_file", help="Path to script JSON file (or '-' for stdin).")
    p_jm.add_argument("--out", required=True, help="Project folder to write (README.md, story/, cast/, shots/, NEXT.md).")
    p_jm.add_argument("--episode", default="E01", help="Episode key (default E01).")
    p_jm.add_argument("--model", default="Seedance_2.5", help="Video model key for the commands in NEXT.md.")
    p_jm.add_argument("--max-seg", type=int, default=15, help="Max seconds per generation segment (default 15).")
    p_jm.add_argument("--json", action="store_true")
    p_jm.set_defaults(func=cmd_jimeng)

    # retime
    p_rt = sub.add_parser("retime", help="Recompute contiguous shot timestamps (and optionally auto-extend shots for safe lip-sync CPS).")
    p_rt.add_argument("script_file", help="Path to script JSON file (or '-' for stdin).")
    p_rt.add_argument("--auto-fit", action="store_true", help="Auto-extend shots whose dialogue exceeds safe CPS.")
    p_rt.add_argument("--tighten", action="store_true", help="With --auto-fit: set every talking shot to exactly what its line needs at the drama pace (0.1 s grid, min 2.2 s).")
    p_rt.add_argument("--target-cps", type=float, help="Optional target CPS ceiling.")
    p_rt.add_argument("--out", help="Write updated script JSON to path.")
    p_rt.add_argument("--in-place", action="store_true", help="Overwrite input script_file in place.")
    p_rt.add_argument("--json", action="store_true")
    p_rt.set_defaults(func=cmd_retime)

    # patch
    p_pt = sub.add_parser("patch", help="Surgically update a single shot, auto-retime subsequent shots, and re-lint.")
    p_pt.add_argument("script_file", help="Path to script JSON file.")
    p_pt.add_argument("--shot", type=int, required=True, help="Target shot_id to patch.")
    p_pt.add_argument("--set", required=True, help="JSON object of fields to update (e.g. '{\"dialogue\": \"新台词\"}').")
    p_pt.add_argument("--no-retime", action="store_true", help="Skip automatic timeline retiming.")
    p_pt.add_argument("--out", help="Write updated script JSON to path.")
    p_pt.add_argument("--in-place", action="store_true", help="Overwrite input script_file in place.")
    p_pt.add_argument("--json", action="store_true")
    p_pt.set_defaults(func=cmd_patch)

    p_cut = sub.add_parser("cut", help="Cut one beat: remove a shot, renumber, keep segments and editing cues pointing at the same shots.")
    p_cut.add_argument("script_file")
    p_cut.add_argument("--shot", type=int, required=True, help="shot_id to remove.")
    p_cut.add_argument("--out", help="Write the result here.")
    p_cut.add_argument("--in-place", action="store_true")
    p_cut.set_defaults(func=cmd_cut)

    # bible
    p_bi = sub.add_parser("bible", help="Extract a reusable Series Bible JSON from an episode for multi-episode IP consistency.")
    p_bi.add_argument("script_file", help="Path to script JSON file.")
    p_bi.add_argument("--series-name", help="Optional series title.")
    p_bi.add_argument("--signature-ending", default="", help="Optional series signature ending note.")
    p_bi.add_argument("--out", help="Write Series Bible JSON to file path.")
    p_bi.add_argument("--json", action="store_true")
    p_bi.set_defaults(func=cmd_bible)

    # generate
    p_gen = sub.add_parser("generate", help="Generate + auto-lint + export end-to-end via an OpenAI-compatible API.")
    p_gen.add_argument("--topic", required=True, help="Rough topic or premise.")
    p_gen.add_argument("--mode", choices=["A", "B", "C", "D", "E", "F", "G"])
    p_gen.add_argument("--duration", type=int)
    p_gen.add_argument("--aspect", choices=["9:16", "16:9", "1:1"])
    p_gen.add_argument("--tool", default="seedance", choices=sorted(TARGET_TOOLS.keys()))
    p_gen.add_argument("--extra", default="")
    p_gen.add_argument("--out", help="Directory to export script.json + all 5 production files.")
    p_gen.add_argument("--api-key", help="Override OPENAI_API_KEY / DRAMA_FORGE_API_KEY.")
    p_gen.add_argument("--base-url", help="Override OPENAI_BASE_URL / DRAMA_FORGE_BASE_URL.")
    p_gen.add_argument("--model", help="Override DRAMA_FORGE_MODEL (default: gpt-4o-mini).")
    p_gen.add_argument("--debate-rounds", type=int, default=2, help="Built-in adversarial Red-Team Role-Play debate rounds (default: 2).")
    p_gen.add_argument("--repair-rounds", type=int, default=2, help="Auto-repair rounds if lint score < 95.")
    p_gen.add_argument("--json", action="store_true")
    p_gen.set_defaults(func=cmd_generate)

    # mcp
    p_mcp = sub.add_parser("mcp", help="Start the zero-dependency MCP server on stdio.")
    p_mcp.set_defaults(func=cmd_mcp)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "topic_file", None):
        with open(args.topic_file, encoding="utf-8") as fp:
            args.topic = fp.read().strip()
    if hasattr(args, "topic_file") and not getattr(args, "topic", None):
        parser.error("--topic or --topic-file is required")
    try:
        return args.func(args)
    except Exception as exc:
        if getattr(args, "json", False):
            _print_json({"error": str(exc)})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
