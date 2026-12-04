---
name: drama
description: Turn a rough topic into a finished AI short-drama script that is ready to feed into 即梦 Seedance 2.5 (also exports Kling/Veo/Sora prompts). Use when the user types /drama <topic>, or gives a rough idea, premise or one-liner and wants a short drama / 短剧 / 爽剧 / 反转剧 / 治愈短片 / 科普短剧 script written. Picks one of the 7 tuned modes (A–G) from pov-drama-forge, writes the script with two built-in red-team rewrite rounds, lints it, and exports a 即梦 project folder whose shots/E01.md sections are paste-ready multi-shot video prompts.
---

# /drama：一句话选题 → 可直接出片的 AI 短剧剧本

输入是一个粗糙的选题（`$ARGUMENTS`），输出是 `output/<日期>-<短名>/`：剧本 JSON、审稿本、7 件套，以及 `jimeng/` 即梦项目（分镜里每个 `## S01` 小节就是提交给 Seedance 2.5 的视频 prompt）。

所有命令在仓库根目录运行，零依赖、不用 pip 安装。每条 Bash 命令都以 `export PYTHONPATH=src &&` 开头（shell 状态不跨命令保留），然后 `python3 -m drama_forge …`。

不花积分：这个技能只写文字。不运行 `jimeng-novel node run` / `credit` 之类会扣费的命令。

## 1. 读选题，定模式

用户只给了选题就别追问，自己定，最后在回复里用一行说明选了什么、为什么。只有选题同时明显适合两个**赛道**（例如“流浪猫”既能做 B 治愈萌宠也能做 D 荒诞情感）、且两种拍法差别很大时，才用提问工具问一次，给 2 个选项，推荐项放第一个。

```bash
export PYTHONPATH=src && python3 -m drama_forge recommend --topic '<选题>' --json
```

命中关键词就用推荐的模式；没命中就按下表自己判断：

| 模式 | 什么时候用 | 时长 / 画幅 |
|---|---|---|
| A 极速强反转轻喜剧 | 单场景误会、身份反转、职场/家庭/相亲冲突，一个包袱 | 20–35s · 9:16 |
| F 第一人称抉择 POV 爽剧 | 一路被看不起、一路选对、跨年代逆袭 | 60–165s · 9:16 |
| C 强人设连载情景喜剧 | 反差人设主角（姥姥闯秀场），连载 IP | 75–150s · 16:9 |
| B 3D 治愈萌宠漫剧 | 小动物、孩子、善意、委屈后被温柔接住 | 35–55s · 9:16 |
| D 荒诞脑洞 + 情感一刀 | 科幻/奇幻设定包着亲情、遗憾、孤独 | 75–165s · 1:1 |
| G 视觉化硬核科普 | “为什么……”、冷知识、原理 | 45–95s · 9:16 |
| E 导师金句情景短剧 | 人情世故、商业认知、饭局规矩 | 30–50s · 16:9 |

用户提到时长、画幅、真人/3D/动漫、目标工具时照用户的来（`--duration` `--aspect` `--tool`，`--extra` 写风格等额外要求）。

## 2. 出蓝图

```bash
mkdir -p output/<日期>-<短名>
export PYTHONPATH=src && python3 -m drama_forge blueprint --topic '<选题>' --mode <A-G> --tool seedance --out output/<日期>-<短名>/blueprint.json --json
```

完整读 `system_prompt`、`task_prompt`、`skeleton`、`constraints`：那里是这个模式从参考爆款里提炼出的结构铁律，以及「出片工程规范」（参考图 + 多镜头分段）。写之前再看一眼同类示范：
- `examples/layoff_twist_demo.json`（模式 A，带 `segments` 分段计划的完整样例）
- `examples/life_sim_1977_2023_demo.json`（模式 F，第一人称 POV）

## 3. 写剧本（内置两轮正反对抗，不要等用户要求）

按 `system_prompt` 当编剧，用 `skeleton` 的结构写 `output/<…>/script.json`：

1. **初稿**：先定钩子、反转/情绪/顿悟点、节拍，再写镜头。
2. **第 1 轮反方**（刷走党观众 + 毒舌总编剧）：用模式的 `redteam_attack_angles` 狠批前 3 秒、爽点兑现、节奏流水账、说教味；当场改。
3. **第 2 轮反方**（毒舌总编剧 + AI 制片人）：查台词拗口和语速、跨镜换脸换衣、画内文字、伏笔回收、`segments` 分段是否合规；再改。
4. 两轮真实的 attack / fix 写进 `production_notes.redteam_revisions`。

最容易漏的几条（出片工程规范里有全文）：
- 一个 scene = 一个物理地点；每个 scene 写 `ambience`。
- 每个角色写 `voice_brief`（≤12 字）和 `ref`（第一人称主角、群像、只出声的角色为 false；只出声的再加 `"offscreen": true`）。角色 `name` 用 2–4 字的称呼。
- 每个 scene 写 `ambience`（室内外、时段、天气）和 `sound_bed`（持续底噪）。
- 声音从手机、对讲机、广播里出来：镜头写 `voice_source`（如“老刘胸前的对讲机”），说话人不放进本镜 `characters`。
- `visual_action` 写位置、绝对朝向、视线落点和一个主动作；不复写外貌；不写 BGM；不用中文引号；不写“0.5秒变脸”；不用他/她/对方；不点名本镜 `characters` 以外的人。模式铁律里的 BGM骤停 / Beat Drop / 定格写进 `bgm_cue` 和 `editing_cues`。
- 台词按 ≤3 字/秒写（蓝图和 lint 用的也是这个数），单句 ≤12 字；超了导出时整段会被拉长、节奏变慢。
- `segments` 覆盖每个镜头一次：4–15 秒、≤4 镜、8 秒内 ≤2 句、15 秒内 ≤4 句；钩子、反转各自成段，揭示和第一反应同段。钩子只有一个 3 秒镜头时不够 4 秒下限，和紧接的反应镜头合成一段。
- 不写真实名人、公众人物、已有 IP 角色；不写涉及未成年人的性化内容、露骨色情、虐杀过程、伪造官方证件、涉政敏感内容。

## 4. 质检到过

```bash
export PYTHONPATH=src && python3 -m drama_forge retime output/<…>/script.json --auto-fit --in-place
export PYTHONPATH=src && python3 -m drama_forge lint output/<…>/script.json
```

改到 `PASS`、0 error、分数 ≥ 95，且没有 `SEGMENT_*` 和即梦相关的警告（`QUOTE_IN_ACTION`、`TIMECODE_IN_ACTION`、`PRONOUN_IN_ACTION`、`OFFSCREEN_NAME_IN_ACTION`、`SPEECH_RATE_FOR_TOOL` 等）。用 `python3 -m drama_forge patch … --shot N --set '{…}' --in-place` 做局部修改，或直接编辑 JSON。

## 5. 导出 + 用即梦自己的计时器复核

```bash
export PYTHONPATH=src && python3 -m drama_forge export output/<…>/script.json --out output/<…>
python3 ~/.claude/skills/jimeng-drama/scripts/count_chars.py output/<…>/jimeng/shots/E01.md --max-duration 15
```

计时器报 `ERROR`（台词装不下）就回 script.json 缩短台词或拆段，再导出；`WARN` 读一遍，合理的可以留着。没装 jimeng-drama 技能就跳过复核，在回复里说一句。

导出的 `jimeng/shots/E01.md` 顶部有「导出提醒」：段被台词拉长了多少秒都在那里，看一眼确认节奏没被拖垮。

## 6. 回复用户

简短，按这个顺序：
1. 一行：剧名 · 模式 · 总时长 · 段数（说明为什么选这个模式，若是你自己定的）。
2. 一句话 logline，加上钩子和反转/情绪点各一句。
3. 剧本正文：直接贴 `review.md` 的镜头部分（台词 + 画面），不贴 prompt。
4. 质检分数，即梦计时器结果。
5. 文件：`output/<…>/jimeng/shots/E01.md`（直接提交的分镜 prompt）、`jimeng/story/E01.md`（即梦格式剧本）、`jimeng/cast/`（角色/场景图 prompt）、`jimeng/NEXT.md`（出图出片命令）、`review.md`。
6. 下一步：在 `output/<…>/jimeng/` 里说「用即梦短剧出图出片」，即梦短剧技能会先报价再生成；或者 `pov-drama-forge` 导出的 `prompts.txt` 拿去别的工具。

用户要改某一处（换结局、改台词、加一场）：改 script.json → lint → 重新 export，不从头重写。
