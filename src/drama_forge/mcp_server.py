"""Zero-dependency native MCP (Model Context Protocol) server over stdio.

Compatible with Antigravity, Claude Code, Claude Desktop, Cursor, Windsurf, Cline,
Codex, and any MCP-compliant agent host.
"""

import json
import sys
from typing import Any, Dict, List, Optional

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
from drama_forge.modes import MODES, TARGET_TOOLS, TRACKS, recommend_mode
from drama_forge.schema import create_blueprint

PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "list_modes",
        "description": (
            "List all 3 core video tracks (payoff, emotion, knowledge), 7 viral AI short-video modes (A-G), "
            "and 6 supported AI video tools (seedance, kling, oiioii, libtv, veo, sora) with structural locks and CPS limits."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "recommend_mode",
        "description": "Recommend the best track & viral mode (A-G) for a rough topic and return the full 3-track user selector menu.",
        "inputSchema": {
            "type": "object",
            "required": ["topic"],
            "properties": {
                "topic": {"type": "string", "description": "Rough story idea or topic (e.g. '为什么熬夜放不下手机科普' or '1977时代抉择POV')."},
            },
        },
    },
    {
        "name": "create_blueprint",
        "description": (
            "Generate a zero-API-key Agent-native AI short-video screenplay blueprint, including mode-specific "
            "structural locks, Red-Team self-check angles, beat schedule, lip-sync CPS budget, JSON schema, and skeleton. "
            "Use this first, fill the JSON script yourself, then run `critique_script` + `lint_script` and `export_script`."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["topic"],
            "properties": {
                "topic": {"type": "string", "description": "Rough topic or premise for the AI short video."},
                "mode": {
                    "type": "string",
                    "enum": ["A", "B", "C", "D", "E", "F", "G"],
                    "description": "Optional mode (Payoff: F=POV Cinema, A=Rapid Twist, C=Sitcom; Emotion: B=3D Healing Pet, D=Absurd Emotional; Knowledge: G=Visual Pop-Science, E=Mentor Wisdom). Auto-recommended if omitted.",
                },
                "duration_sec": {"type": "integer", "description": "Optional target total duration in seconds."},
                "form": {"type": "string", "enum": ["gag", "skit", "story", "mode"], "description": "Optional length form: gag 15-35s, skit 50-75s, story 75-200s."},
                "aspect_ratio": {"type": "string", "enum": ["9:16", "16:9", "1:1"], "description": "Optional video aspect ratio."},
                "target_tool": {
                    "type": "string",
                    "enum": ["seedance", "kling", "oiioii", "libtv", "veo", "sora"],
                    "default": "seedance",
                    "description": "Target AI video generation platform.",
                },
                "extra_requirements": {"type": "string", "description": "Optional creative constraints or character notes."},
                "series_bible": {
                    "type": "object",
                    "description": "Optional Series Bible JSON (from `extract_series_bible`) to preserve character & style locks across episodes.",
                },
            },
        },
    },
    {
        "name": "lint_script",
        "description": (
            "Programmatically audit an AI short-video script JSON for viral retention, mode-specific structural locks, "
            "and AI-video production readiness (0-second hook, 2-5s shot pacing, lip-sync CPS <= limit, character/scene lock consistency, "
            "AI glitch landmines, BGM climax drop). Returns a 0-100 score and exact per-shot fix suggestions."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {
                    "type": "object",
                    "description": "The DramaForgeScript JSON object to validate.",
                }
            },
        },
    },
    {
        "name": "critique_script",
        "description": (
            "Run Adversarial 3-Persona Red-Team Role-Play critique (Scroll-Away Viewer + Ruthless Story Editor + AI Video Producer) "
            "combined with deterministic lint diagnostics tailored to the script's exact Track & Mode (A-G)."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {
                    "type": "object",
                    "description": "The DramaForgeScript JSON object to Red-Team critique.",
                }
            },
        },
    },
    {
        "name": "export_script",
        "description": (
            "Compile a validated DramaForgeScript JSON into production deliverables: full Markdown screenplay, "
            "prompt-free Screenwriter Review Copy (`review.md`), tool-tailored batch Prompts, automation `manifest.json`, "
            "CSV storyboard, CapCut/JianYing SRT subtitles, and editing cue sheet. Optionally writes all 7 files to `out_dir`."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {"type": "object", "description": "Validated DramaForgeScript JSON object."},
                "format": {
                    "type": "string",
                    "enum": ["markdown", "review", "prompts", "manifest", "csv", "srt", "cues", "all"],
                    "default": "markdown",
                    "description": "Output format to return inline (or 'all' to return all deliverables).",
                },
                "out_dir": {
                    "type": "string",
                    "description": "Optional directory path to write all 7 deliverable files on disk.",
                },
            },
        },
    },
    {
        "name": "export_jimeng",
        "description": (
            "Compile a DramaForgeScript into a 即梦 (jimeng-novel CLI / Seedance 2.5) project folder: shots packed into "
            "4–15 s multi-shot segments, each a paste-ready video prompt with {{别名}} reference bindings, plus cast/scene "
            "setting files and a NEXT.md with the (unexecuted) jimeng-novel commands."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["script", "out_dir"],
            "properties": {
                "script": {"type": "object", "description": "Validated DramaForgeScript JSON object."},
                "out_dir": {"type": "string", "description": "Project folder to write."},
                "max_seg_sec": {"type": "integer", "default": 15},
            },
        },
    },
    {
        "name": "retime_shots",
        "description": "Recompute contiguous shot start_sec/end_sec timestamps across a script (optionally auto-extending shots that exceed safe lip-sync CPS).",
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {"type": "object"},
                "auto_fit_dialogue": {"type": "boolean", "default": True},
                "target_cps": {"type": "number"},
            },
        },
    },
    {
        "name": "patch_shot",
        "description": "Surgically update fields of a single shot by `shot_id`, automatically retime subsequent shots, and return the updated script + fresh lint report.",
        "inputSchema": {
            "type": "object",
            "required": ["script", "shot_id", "updates"],
            "properties": {
                "script": {"type": "object"},
                "shot_id": {"type": "integer", "minimum": 1},
                "updates": {"type": "object", "description": "Fields to update on the target shot (e.g. dialogue, visual_action, image_prompt)."},
                "auto_retime": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "extract_series_bible",
        "description": "Extract a reusable Series Bible JSON from a validated episode to lock characters, visual style, and tone for Episode 2..N.",
        "inputSchema": {
            "type": "object",
            "required": ["script"],
            "properties": {
                "script": {"type": "object"},
                "series_name": {"type": "string"},
                "signature_ending": {"type": "string"},
            },
        },
    },
    {
        "name": "generate_script",
        "description": (
            "Optional end-to-end generator using an OpenAI-compatible API (requires OPENAI_API_KEY or DRAMA_FORGE_API_KEY). "
            "Automatically generates, lints, repairs, and returns the script + lint report."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["topic"],
            "properties": {
                "topic": {"type": "string"},
                "mode": {"type": "string", "enum": ["A", "B", "C", "D", "E", "F"]},
                "duration_sec": {"type": "integer"},
                "aspect_ratio": {"type": "string", "enum": ["9:16", "16:9", "1:1"]},
                "target_tool": {"type": "string", "enum": ["seedance", "kling", "oiioii", "libtv", "veo", "sora"], "default": "seedance"},
                "extra_requirements": {"type": "string"},
            },
        },
    },
]

PROMPTS: List[Dict[str, Any]] = [
    {
        "name": "write_ai_drama",
        "description": "Guided workflow prompt to write, lint, and export a high-retention AI short-drama script from a rough topic.",
        "arguments": [
            {"name": "topic", "description": "Rough topic or premise", "required": True},
            {"name": "mode", "description": "Optional mode A/B/C/D/E", "required": False},
            {"name": "target_tool", "description": "seedance|kling|oiioii|libtv|veo|sora", "required": False},
        ],
    }
]


def _call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "list_modes":
        return {
            "tracks": {k: v.to_dict() for k, v in TRACKS.items()},
            "modes": {k: v.to_dict() for k, v in MODES.items()},
            "target_tools": {k: v.to_dict() for k, v in TARGET_TOOLS.items()},
        }
    if name == "recommend_mode":
        return recommend_mode(args["topic"])
    if name == "create_blueprint":
        return create_blueprint(
            topic=args["topic"],
            mode=args.get("mode"),
            duration_sec=args.get("duration_sec"),
            aspect_ratio=args.get("aspect_ratio"),
            target_tool=args.get("target_tool", "seedance"),
            extra_requirements=args.get("extra_requirements", ""),
            series_bible=args.get("series_bible"),
            form=args.get("form"),
        )
    if name == "lint_script":
        return lint_script(args["script"])
    if name == "critique_script":
        return critique_script(args["script"])
    if name == "retime_shots":
        updated = retime_shots(
            args["script"],
            auto_fit_dialogue=args.get("auto_fit_dialogue", True),
            target_cps=args.get("target_cps"),
        )
        return {"script": updated, "lint_report": lint_script(updated)}
    if name == "patch_shot":
        updated, report = patch_shot(
            args["script"],
            shot_id=args["shot_id"],
            updates=args["updates"],
            auto_retime=args.get("auto_retime", True),
        )
        return {"script": updated, "lint_report": report}
    if name == "extract_series_bible":
        return extract_series_bible(
            args["script"],
            series_name=args.get("series_name"),
            signature_ending=args.get("signature_ending", ""),
        )
    if name == "export_script":
        script = args["script"]
        fmt = args.get("format", "markdown")
        out_dir = args.get("out_dir")
        result: Dict[str, Any] = {}
        if out_dir:
            result["written_files"] = export_all(script, out_dir)
        if fmt == "markdown":
            result["markdown"] = render_markdown(script)
        elif fmt == "review":
            result["review"] = render_review_copy(script)
        elif fmt == "prompts":
            result["prompts"] = render_prompts(script)
        elif fmt == "manifest":
            result["manifest"] = render_manifest(script)
        elif fmt == "csv":
            result["csv"] = render_csv(script)
        elif fmt == "srt":
            result["srt"] = render_srt(script)
        elif fmt == "cues":
            result["cues"] = render_edit_cues(script)
        elif fmt == "all":
            result["markdown"] = render_markdown(script)
            result["review"] = render_review_copy(script)
            result["prompts"] = render_prompts(script)
            result["manifest"] = render_manifest(script)
            result["csv"] = render_csv(script)
            result["srt"] = render_srt(script)
            result["cues"] = render_edit_cues(script)
        else:
            raise ValueError(f"Unknown export format: {fmt}")
        return result
    if name == "export_jimeng":
        from drama_forge.jimeng import export_jimeng_project

        return export_jimeng_project(args["script"], args["out_dir"], max_seg_sec=int(args.get("max_seg_sec", 15)))
    if name == "generate_script":
        script, report = generate_script_with_llm(
            topic=args["topic"],
            mode=args.get("mode"),
            duration_sec=args.get("duration_sec"),
            aspect_ratio=args.get("aspect_ratio"),
            target_tool=args.get("target_tool", "seedance"),
            extra_requirements=args.get("extra_requirements", ""),
            debate_rounds=args.get("debate_rounds", 2),
        )
        return {"script": script, "lint_report": report}
    raise ValueError(f"Unknown tool: {name}")


def handle_request(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process one JSON-RPC 2.0 MCP request and return a response dict (or None for notifications)."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    # Notifications have no id and require no response
    if msg_id is None:
        return None

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or PROTOCOL_VERSION
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": client_proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": "drama-forge",
                        "version": __version__,
                    },
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}

        if method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            try:
                payload = _call_tool(tool_name, tool_args)
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(payload, ensure_ascii=False, indent=2),
                            }
                        ],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error in `{tool_name}`: {exc}"}],
                        "isError": True,
                    },
                }

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": PROMPTS}}

        if method == "prompts/get":
            prompt_name = params.get("name")
            p_args = params.get("arguments") or {}
            if prompt_name != "write_ai_drama":
                raise ValueError(f"Unknown prompt: {prompt_name}")
            topic = p_args.get("topic", "职场反转")
            mode = p_args.get("mode")
            target_tool = p_args.get("target_tool", "seedance")
            bp = create_blueprint(topic=topic, mode=mode, target_tool=target_tool)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "description": f"AI short-drama screenplay authoring workflow for '{topic}'",
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": (
                                    f"{bp['system_prompt']}\n\n---\n\n{bp['task_prompt']}\n\n"
                                    "【内置强制规则】在交付前必须自动完成至少 2 轮正反角色扮演对抗打磨（刷走党观众+毒舌总编剧+AI制片人挑刺 → 正方手术改稿）"
                                    "并写入 `production_notes.redteam_revisions`，绝不等待用户触发；"
                                    "随后调用 `lint_script` 质检直至 0 报错且得分≥95，最后调用 `export_script` 导出极简审稿本与全套生产文件。"
                                ),
                            },
                        }
                    ],
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def run_stdio_server(stdin=None, stdout=None) -> int:
    """Run the newline-delimited JSON-RPC 2.0 MCP server loop on stdio."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout

    for line in in_stream:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err, ensure_ascii=False) + "\n")
            out_stream.flush()
            continue

        resp = handle_request(msg)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()

    return 0


def main() -> int:
    return run_stdio_server()


if __name__ == "__main__":
    sys.exit(main())
