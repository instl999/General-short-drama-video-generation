"""Adversarial Red-Team Role-Play critic engine (正反角色扮演对抗打磨系统).

Combines deterministic linter diagnostics with a Track & Mode-specific 3-persona
Red-Team Role-Play review protocol:
  1. 刷走党观众 (0.5s Scroll-Away Viewer)
  2. 毒舌总编剧 (Ruthless Story & Pacing Editor)
  3. AI 生片制片人 (AI Video Glitch & Cost Producer)
"""

from typing import Any, Dict, List

from drama_forge.linter import lint_script
from drama_forge.modes import TRACKS, get_mode


def critique_script(script: Dict[str, Any]) -> Dict[str, Any]:
    """Run deterministic lint + compile an adversarial 3-persona Red-Team Role-Play prompt."""
    report = lint_script(script)
    meta = script.get("meta") if isinstance(script.get("meta"), dict) else {}
    mode_code = str(meta.get("mode") or "A").upper()
    try:
        mode = get_mode(mode_code)
    except ValueError:
        mode = get_mode("A")
    track = TRACKS[mode.track]

    shots = script.get("shots") if isinstance(script.get("shots"), list) else []
    dialogue_preview: List[str] = []
    for s in shots:
        if not isinstance(s, dict):
            continue
        sid = s.get("shot_id", "")
        action = str(s.get("visual_action") or "").strip()
        dlg = str(s.get("dialogue") or "").strip()
        line = f"镜{sid} ({s.get('start_sec', 0)}-{s.get('end_sec', 0)}s): {action}"
        if dlg:
            line += f" | 台词：「{dlg}」"
        dialogue_preview.append(line)

    lint_findings = [
        f"- [{iss['severity'].upper()}] ({iss['location']}) {iss['code']}: {iss['message']}"
        for iss in report.get("issues", [])
    ]
    lint_block = "\n".join(lint_findings) if lint_findings else "- 代码硬门禁 0 报错 0 警告（请重点从人性情绪、爽感/共鸣/顿悟强度上继续往死里挑刺！）"

    universal_craft_attacks = [
        "【密度与留白审查】参考爆款每分钟说 164–304 字（中位 242），说话时长占 70–90%：本片是不是一镜只有三四个字、大段空镜，节奏发空？反过来，无台词镜头是不是只留给反应和揭示这一两拍？第 1 秒有没有人开口，7 秒内冲突亮没亮出来，之后多久才有下一个转折？",
        "【念出声审查】把每句台词按 1.4 倍语速念出来：像不像真人吵架/聊天时会说的话？有没有书面语、成语堆砌、预告片排比金句朗诵腔？谁说的话换给另一个角色说也成立（人物没有口头禅、没有各自的说话方式）？",
        "【套路审查】这个骨架是不是又是“被指责的人原来是某某的谁 → 指责者求饶/想加入 → 第三人‘合着……’吐槽”？三条候选骨架（strategy.skeleton_options）是不是真的三种引擎，选中的那条是不是最贴这个选题、而不是最好写的？选题里的那个东西（人、物、情绪）是不是还在故事正中，没有被换成一个更好写的邻居题材？",
        "【机器味审查】把画面关掉只听台词：反转听得懂吗？角色名是不是老周、小周、林夏、刘姐这类惯用名（能用身份叫就用身份）？最后一句是不是又把开头的原话搬回来、或以“嗯，”开头？是不是句句感叹号、每 2–3 秒机械换人、每条都凑到 25–30 秒？有没有金句式台词、文艺旁白、角色解说自己动作的台词？",
        "【机位单调审查】是不是每场都是同一个过肩/背影前景拍法？有没有中景双人交代位置、说到东西时切插入、指控时推近景、最高点一个特写、反应镜的大动作？结尾是不是最后一句后 3 秒内就收？",
        "【反派/配角真实动机审查】配角或质疑者是不是脸谱化工具人傻子？他说的话在当时听起来有没有95%普通人会认同的合理恐惧或现实顾虑？",
        "【互动与测流引擎审查】除了主线开头，有没有配齐3版前3秒A/B测流开头与让评论区忍不住抢答/站队的低门槛互动诱饵？",
    ]
    attack_block = "\n".join(
        f"{idx}. {a}" for idx, a in enumerate(list(mode.redteam_attack_angles) + universal_craft_attacks, 1)
    )
    locks_block = "\n".join(f"- {lk}" for lk in mode.structural_locks)
    shots_block = "\n".join(dialogue_preview[:40])

    redteam_prompt = f"""# 正反角色扮演对抗打磨协议（{track.name} · 模式 {mode.code} {mode.name}）

请你先严格切换为**【反方三大毒舌评审团】**，对下方剧本进行毫不留情的挑刺；然后再切换回**【正方总编剧】**，把反方打出的每一处致命硬伤逐镜修补到位。

## 一、本剧本基本信息
- 片名：{meta.get('title', '未命名')}
- 赛道与模式：{track.name} → 模式 {mode.code}（{mode.name}）
- 时长 / 镜数：{report['metrics'].get('total_duration_sec', 0)}s / {len(shots)} 镜
- 台词密度：{report['metrics'].get('chars_per_min', 0)} 字/分钟（参考爆款 p25/中位/p75 = 164/242/304），估计说话占比 {report['metrics'].get('speaking_share_est', 0)}
- 当前代码质检分：{report['score']}/100（Grade {report['grade']}）

## 二、代码硬门禁已发现问题
{lint_block}

## 三、反方三大毒舌评审必须从以下角度“往死里挑刺”
{attack_block}

## 四、本模式不可妥协的结构铁律
{locks_block}

## 五、待审剧本分镜摘要
{shots_block}

## 六、输出要求（两步走）
1. **【反方毒舌报告】**：分别以「刷走党观众」「毒舌总编剧」「AI生片制片人」三个口吻，各给出 2–3 条精确到镜号（如 Shot 5 / Shot 12）的致命痛点批评（严禁客套夸奖！）。
2. **【正方手术修改方案】**：针对每一条批评，直接给出改后的具象画面动作与口语台词，并通过 `patch_shot` / `retime_shots` 落地后重跑 `lint_script` 直至 ≥ 95 分（Grade S）。"""

    return {
        "track": track.id,
        "track_name": track.name,
        "mode": mode.code,
        "mode_name": mode.name,
        "lint_score": report["score"],
        "lint_grade": report["grade"],
        "lint_passed": report["passed"],
        "lint_issues": report["issues"],
        "redteam_personas": [
            {"role": "刷走党观众", "focus": "0-3秒停滑钩子、情绪/爽感/好奇心即时兑现、拒绝无聊与说教"},
            {"role": "毒舌总编剧", "focus": "叙事逻辑、反差与伏笔回收、波浪节奏、口语台词顺口度"},
            {"role": "AI生片制片人", "focus": "跨镜头不换脸不换衣、无畸变手部/乱码文字雷区、对口型语速安全"},
        ],
        "mode_attack_angles": list(mode.redteam_attack_angles),
        "structural_locks": list(mode.structural_locks),
        "redteam_prompt": redteam_prompt,
    }
