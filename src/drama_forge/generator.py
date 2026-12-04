"""Standalone LLM generator with built-in multi-round Adversarial Red-Team Role-Play debate (zero external deps)."""

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from drama_forge.critic import critique_script
from drama_forge.editor import retime_shots
from drama_forge.linter import lint_script
from drama_forge.schema import create_blueprint


def _extract_json_object(raw: str) -> Dict[str, Any]:
    """Robustly extract a JSON object from raw LLM output (handles markdown fences)."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def _chat_completion(
    messages: List[Dict[str, str]],
    api_key: str,
    base_url: str,
    model: str,
    temperature: float = 0.7,
    timeout: int = 120,
) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LLM API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"LLM API connection failed: {exc.reason}") from exc

    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected LLM API response shape: {body}") from exc


def generate_script_with_llm(
    topic: str,
    mode: Optional[str] = None,
    duration_sec: Optional[int] = None,
    aspect_ratio: Optional[str] = None,
    target_tool: str = "seedance",
    extra_requirements: str = "",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    debate_rounds: int = 2,
    max_repair_rounds: int = 2,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Generate a full AI short-video script with BUILT-IN multi-round Red-Team Role-Play debate + auto-lint loop.

    By default (`debate_rounds=2`), EVERY generation automatically runs:
      1. Protagonist Writer drafts v1;
      2. Adversarial Red-Team Critic (3 personas: 刷走党观众 + 毒舌总编剧 + AI制片人) attacks v1 ruthlessly;
      3. Protagonist Writer rewrites v2 fixing every attack & logs `production_notes.redteam_revisions`;
      4. Repeat for `debate_rounds` rounds + auto-fit CPS timeline via `retime_shots`;
      5. Final deterministic `lint_script` repair loop until `passed == True` and `score >= 95`.

    Returns `(script_dict, lint_report)`.
    """
    resolved_key = api_key or os.environ.get("DRAMA_FORGE_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not resolved_key:
        raise ValueError(
            "Missing API key. Set `OPENAI_API_KEY` or `DRAMA_FORGE_API_KEY` (or use "
            "`create_blueprint` + your own Agent for zero-API-key generation)."
        )

    resolved_base = (
        base_url
        or os.environ.get("DRAMA_FORGE_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "https://api.openai.com/v1"
    )
    resolved_model = (
        model
        or os.environ.get("DRAMA_FORGE_MODEL")
        or "gpt-4o-mini"
    )

    bp = create_blueprint(
        topic=topic,
        mode=mode,
        duration_sec=duration_sec,
        aspect_ratio=aspect_ratio,
        target_tool=target_tool,
        extra_requirements=extra_requirements,
    )

    schema_str = json.dumps(bp["skeleton"], ensure_ascii=False, indent=2)
    writer_messages: List[Dict[str, str]] = [
        {"role": "system", "content": bp["system_prompt"]},
        {
            "role": "user",
            "content": bp["task_prompt"] + f"\n\n请严格参考以下 JSON 结构骨架输出完整 JSON：\n```json\n{schema_str}\n```",
        },
    ]

    # Step 1: Protagonist initial draft
    raw = _chat_completion(writer_messages, resolved_key, resolved_base, resolved_model, temperature=0.75)
    script = _extract_json_object(raw)
    script = retime_shots(script, auto_fit_dialogue=True)

    # Step 2: Built-in multi-round Adversarial Red-Team Role-Play debate (automatic, no user trigger needed!)
    debate_log: List[Dict[str, Any]] = []
    for round_idx in range(1, max(0, int(debate_rounds)) + 1):
        crit_pkg = critique_script(script)
        critic_system = (
            "你是抖音爆款短视频【反方三大毒舌评审团】（刷走党观众 + 毒舌总编剧 + AI生片制片人）。"
            "你的唯一任务是对剧本无情挑刺，严禁任何客套夸奖！必须按镜号指出最致命的节奏平淡、爽感/共鸣/顿悟不足、"
            "说教感、台词拗口或AI穿帮隐患，并给出具体的手术级改进方向。"
        )
        critic_user = (
            f"这是第 {round_idx}/{debate_rounds} 轮正反角色扮演对抗复审。\n\n"
            f"{crit_pkg['redteam_prompt']}\n\n"
            "请以纯 JSON 输出反方挑刺结果，格式严格为：\n"
            '{"critic_role": "刷走党观众 + 毒舌总编剧 + AI生片制片人", '
            '"lethal_attacks": ["具体到镜号的致命硬伤1", "硬伤2", "硬伤3"], '
            '"rewrite_directives": ["对应硬伤的具体改法1", "改法2", "改法3"]}'
        )
        critic_raw = _chat_completion(
            [
                {"role": "system", "content": critic_system},
                {"role": "user", "content": critic_user},
            ],
            resolved_key,
            resolved_base,
            resolved_model,
            temperature=0.6,
        )
        try:
            critic_obj = _extract_json_object(critic_raw)
        except Exception:
            critic_obj = {
                "critic_role": "刷走党观众 + 毒舌总编剧 + AI生片制片人",
                "lethal_attacks": [critic_raw.strip()[:300]],
                "rewrite_directives": ["根据上述毒舌挑刺逐镜强化钩子、兑现反应与口语节奏。"],
            }

        attacks_summary = "；".join(str(x) for x in (critic_obj.get("lethal_attacks") or []) if str(x).strip())
        directives_summary = "；".join(str(x) for x in (critic_obj.get("rewrite_directives") or []) if str(x).strip())

        # Protagonist Writer responds & rewrites the full JSON script
        writer_messages.append({"role": "assistant", "content": json.dumps(script, ensure_ascii=False)})
        writer_messages.append(
            {
                "role": "user",
                "content": (
                    f"【第 {round_idx} 轮反方三大毒舌评审挑刺报告】\n"
                    f"- 致命痛点：{attacks_summary}\n"
                    f"- 必须落地的改法：{directives_summary}\n\n"
                    "现在请切换回【正方总编剧】，把反方打出的每一处痛点全部改到位，并将本轮修改记录写入 "
                    "`production_notes.redteam_revisions`，重新输出完整的合法 JSON 剧本（仅输出 JSON）："
                ),
            }
        )
        rewritten_raw = _chat_completion(
            writer_messages, resolved_key, resolved_base, resolved_model, temperature=0.55
        )
        script = _extract_json_object(rewritten_raw)
        script = retime_shots(script, auto_fit_dialogue=True)

        debate_log.append(
            {
                "round": round_idx,
                "critic_role": str(critic_obj.get("critic_role") or "刷走党观众 + 毒舌总编剧 + AI生片制片人"),
                "attack": attacks_summary or "复审钩子、兑现密度、节奏起伏与AI穿帮风险",
                "fix_applied": directives_summary or "已按反方意见逐镜重写画面动作与口语台词并重排时间轴",
            }
        )

    # Ensure recorded debate rounds are persisted cleanly into production_notes.redteam_revisions
    if debate_log:
        prod_notes = script.setdefault("production_notes", {})
        existing = prod_notes.get("redteam_revisions")
        if not isinstance(existing, list) or len(existing) < len(debate_log):
            prod_notes["redteam_revisions"] = debate_log

    # Step 3: Final deterministic lint + auto-repair gate
    report = lint_script(script)
    for _ in range(max_repair_rounds):
        if report["passed"] and report["score"] >= 95:
            break
        issues_json = json.dumps(report["issues"], ensure_ascii=False, indent=2)
        writer_messages.append({"role": "assistant", "content": json.dumps(script, ensure_ascii=False)})
        writer_messages.append(
            {
                "role": "user",
                "content": (
                    f"质检引擎评分 {report['score']}/100（error={report['error_count']}, "
                    f"warning={report['warning_count']}）。请逐条修复以下所有问题并重新输出完整的合法 JSON：\n"
                    f"```json\n{issues_json}\n```"
                ),
            }
        )
        raw = _chat_completion(writer_messages, resolved_key, resolved_base, resolved_model, temperature=0.4)
        script = _extract_json_object(raw)
        script = retime_shots(script, auto_fit_dialogue=True)
        if debate_log:
            prod_notes = script.setdefault("production_notes", {})
            if not isinstance(prod_notes.get("redteam_revisions"), list) or len(prod_notes["redteam_revisions"]) < len(debate_log):
                prod_notes["redteam_revisions"] = debate_log
        report = lint_script(script)

    return script, report
