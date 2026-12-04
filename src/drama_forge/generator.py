"""Optional standalone LLM generator using any OpenAI-compatible API (zero external deps)."""

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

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
    max_repair_rounds: int = 2,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Generate a full AI short-drama script via OpenAI-compatible API with auto-lint repair loop.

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
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": bp["system_prompt"]},
        {
            "role": "user",
            "content": bp["task_prompt"] + f"\n\n请严格参考以下 JSON 结构骨架输出完整 JSON：\n```json\n{schema_str}\n```",
        },
    ]

    raw = _chat_completion(messages, resolved_key, resolved_base, resolved_model)
    script = _extract_json_object(raw)
    report = lint_script(script)

    for _ in range(max_repair_rounds):
        if report["passed"] and report["score"] >= 90:
            break
        issues_json = json.dumps(report["issues"], ensure_ascii=False, indent=2)
        messages.append({"role": "assistant", "content": json.dumps(script, ensure_ascii=False)})
        messages.append(
            {
                "role": "user",
                "content": (
                    f"质检引擎评分 {report['score']}/100（error={report['error_count']}, "
                    f"warning={report['warning_count']}）。请逐条修复以下所有问题并重新输出完整的合法 JSON：\n"
                    f"```json\n{issues_json}\n```"
                ),
            }
        )
        raw = _chat_completion(messages, resolved_key, resolved_base, resolved_model, temperature=0.4)
        script = _extract_json_object(raw)
        report = lint_script(script)

    return script, report
