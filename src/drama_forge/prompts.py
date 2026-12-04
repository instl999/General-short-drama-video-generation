"""Mode-aware prompt compiler tailored for all 3 tracks (7 viral AI short-video modes A-G)."""

from typing import Any, Dict, List, Optional

from drama_forge.modes import ENDING_SHAPES, REVEAL_SHAPES, SKELETONS, STOCK_NAMES, STORY_DEVICES, TRACKS, TWIST_ENGINES, DramaMode, StoryForm, ToolProfile


def effective_cps(mode: DramaMode, tool: ToolProfile) -> float:
    """Dialogue budget per second: the mode's pace, capped by how fast the target tool actually speaks."""
    cap = getattr(tool, "speech_cps", 0.0) or 0.0
    return min(mode.max_cps, cap) if cap else mode.max_cps


def build_production_block(mode: DramaMode, tool: ToolProfile) -> str:
    """Rules that make shots compile into paste-ready multi-shot, reference-image segments (即梦 Seedance 2.5)."""
    cps = effective_cps(mode, tool)
    return f"""## 出片工程规范（参考图 + 多镜头分段：导出后直接提交给 {tool.name}）
导出器会把 `bible` 里的角色、场景变成参考图，把 `shots` 打包成 4–15 秒的生成段，每段一条多镜头视频 prompt（`{{{{角色名}}}}` 绑定参考图）。为了导出即可用，必须做到：
1. **一个 scene = 一个具体物理地点**（一张场景图画得出来的空间）；换地点就新建 scene。每个 scene 写 `ambience`：室内/室外、时段、天气、持续环境声。
2. **角色**：每人写 `voice_brief`（≤12 字音色，如“沉稳中年男声”），全片逐字复用。第一人称 POV 主角（只露手和袖口）和群像设 `"ref": false`，其余设 `"ref": true`。角色 `name` 用 2–4 个字的称呼（如“小陈”“王总”），不带括号说明。
3. **visual_action 只写摄像机拍得到的**（`image_prompt` 是给不支持参考图的工具出单帧用的，仍要写全外貌；`visual_action` 进即梦多镜头 prompt，不写外貌）：开头写出镜角色的位置、绝对朝向（面朝镜头 / 背对镜头 / 侧身朝左 / 侧身朝右）和视线落点（看向谁或什么）；一个镜头一个主动作，写动作过程不写结果；用角色 `name` 指人，不用“他/她/对方”；不复写外貌服装（参考图负责），只写本镜才有的变化（湿发、嘴角血迹）；不写心理词和比喻，表演往小幅度写（眼眶泛红，不是号啕大哭）；不写“0.5秒变脸”“一秒摇头三次”这类时间控制。
4. **对话调度（一句台词一个机位）**：换人说话就切；说话的人面朝镜头或侧身，基础景别中近景，指控、逼问、摊牌用近景，全片最高点只给一个大特写；每场第一个镜头用中景双人或三人交代谁在哪；台词点到的东西（信封、手机、钥匙、饭盒）在说到的那一刻切一个 2 秒插入镜；全景只在交代空间或人物进出时用，2–3 秒，全片不超过 1/5；机位要换着用（正面单人、侧面双人、前后纵深、过肩、低角度、俯拍、手部插入），同一种机位不超过全片镜头的 1/3，过肩不是默认；同框两人用前后纵深，不左右并排；背对镜头的人不说台词。
   **反应要大而清楚**：听到要紧的话，先变的是眉眼和嘴，再带动肩和手（猛地抬头、后退半步、手里的东西一顿、倒吸一口气、笑出声，选一种写进 visual_action）；转折落在动作上，不靠站着不动的沉默；不挤眉弄眼，不看镜头。
   **结尾**：最后一句台词或最后一个反应后 3 秒内结束（本模式铁律要求更长的无台词收尾镜时，以铁律为准），不以全景收。
5. **画内文字**：剧情关键的字和数字（金额、名字、证件内容）不交给模型画，拍背面、遮挡或失焦，后期加字卡；非关键的最多一处 2–4 字大字。visual_action 里不用中文引号（引号只留给台词）。
6. **声音**：`sfx` 只写画面里找得到发声动作的事件音；每个 scene 写 `sound_bed`（持续底噪，如“窗外雨声”），各段逐字一致。BGM 只写在 `bgm_cue`（后期统一加），绝不写进 visual_action：本模式结构铁律里的「BGM骤停 / Beat Drop / 0.5秒定格」都写进 `bgm_cue` 和 `production_notes.editing_cues`，visual_action 只写定格那一刻的表情和动作。画外音 / 内心独白：`speaker` 填角色 id，且该角色不在本镜 `characters` 里；声音从手机、对讲机、广播里出来时填 `voice_source`（如“老刘胸前的对讲机”）。只出声不出镜的角色设 `"offscreen": true`。不在本镜 `characters` 里的角色，visual_action 里不点名（写“画面外”或方向）。
7. **`segments` 分段计划**：`[{{"segment_id", "shot_ids", "function", "tier", "mood"}}]`。同一场景、时空连续的镜头合进一段；每段 4–15 秒，镜头数 ≤ 段秒数 ÷ 2.2（15 秒最多 6 个机位），一个机位最多一句台词；开场钩子单独成段，爆点反转单独成段（揭示和第一反应放同一段）；切点落在动作完成之后，问与答不拆开。`tier` 取 蓄/推/爆/收；`mood` 一句写本段的光影质感、构图与情绪。
8. **台词语速**：导出的 prompt 会要求 {tool.name} 用约日常 1.4 倍的轻快语速说（参考爆款实测说话时 5.3–5.8 字/秒），计时按 {cps:.1f} 字/秒：镜头台词字数 ≤ 镜头秒数 × {cps:.1f}（3 秒镜头 ≤ {int(3 * cps)} 字，15 秒对话段合计约 40 字）；单句 ≤ 14 字，口语短句，长句拆成两个机位。台词写满，不要为了“稳”把一镜只写三四个字。
9. **钩子段**：开场钩子单独成段时也要够 4 秒（模型下限）；钩子只有一个 3 秒镜头时，和紧接的第一反应镜头合成一段。
10. **开场与转折节奏**：第 1 秒就有人开口或有一个带声音的动作（不是空镜、不是环境音铺垫）；7 秒内冲突或问题亮出来；之后按下方「片长形态」的间隔给转折，每个转折是新信息、新要求或立场变化，不是同一句话换个说法。"""


def build_engine_block(draw: Optional[Dict[str, Any]] = None) -> str:
    engines = "\n".join(f"- **{k}**：{v}" for k, v in TWIST_ENGINES.items())
    STOCK_NAMES_TEXT = "、".join(STOCK_NAMES)
    endings = (draw or {}).get("ending_shape") or list(ENDING_SHAPES)
    ENDING_SHAPES_TEXT = "；".join(f"{k}（{ENDING_SHAPES[k]}）" for k in endings if k in ENDING_SHAPES)
    return f"""## 转折引擎（防止每个剧本都长一个样）
动笔前先在 `strategy.skeleton_options` 里写 3 条一行骨架（“谁想要什么 → 怎么越来越糟 → 转在哪 → 停在哪个画面”），**3 条用 3 个不同的引擎**；挑最贴这个选题、最不像别人会写的那条，引擎名写进 `strategy.engine`。
{engines}

本生成器最容易写出的默认骨架是：“被指责的一方 → 暗藏的身份或关系揭晓 → 指责者当场求饶或想加入 → 第三个人一句‘合着……’吐槽收尾”。选题不是关于身份时不要用它；也不要用“合着…… / 原来…… / 所以说……”式的总结吐槽当最后一句——停在一个动作、一个新问题或一个反差画面上。

## 别写成一眼就能认出的生成稿（盲测里评委靠这些 100% 认出了机器稿）
0. **关掉画面只听也要通**：每句台词是谁对谁说、从哪儿来（手机里、门外、广播），听第一句就要分得清——画外的声音在台词里先交代（“妈？你在电梯里？”），不靠画面；谁做了什么、谁说过什么，从头到尾一致，不许前一句说老板熬的通宵、后一句又说是同事。盲测里排倒数的段子，都是只听台词时逻辑接不上。
1. **人名**：能用身份叫就用身份（妈妈、老板、保安、新郎、外卖小哥，至少两个字），台词里也这么叫；非起名不可时，换一个不常见的姓，不用本生成器的惯用名（{STOCK_NAMES_TEXT}）。
2. **结尾的形状**：不要默认“开头那句原话在结尾原样回来”。从下面挑一种，写进 `strategy.ending_shape`：{ENDING_SHAPES_TEXT}。“原话回来”只在它真的翻转了意思时用。最后一句不以“嗯，”开头。
3. **反转要听得懂**：关掉画面只听台词，观众也知道转在哪、谁吃了亏。不能把反转交给一段无声画面、一个敲击声或一个道具特写；段子里连续无台词不超过 3 秒。
4. **节奏别太整齐**：段子该完就完，15–20 秒也可以，不要每条都写成 25–30 秒、8–10 句。不要每 2–3 秒机械换人：可以让一个人连说两三句（连着两三个机位），对方只插一个字。感叹号最多占三分之一的台词。留一点口头毛边：重复、话说一半被打断、“不是，你听我说”。
5. **不写金句式台词和文艺旁白**（“修的是你这个人”“我没追”），不让角色解说自己的动作（“我打值班电话！”），开场台词别和眼前的处境打架。
6. **不套两个默认结构**：“奇幻办事员拿着规定上门 → 最后自己钻规定的空子帮你”，以及“电话那头的亲人说‘别挂’收尾”。
7. **台词是说给这个房间里的人听的，不是说给观众听的**：不念眼前人人都看得见的事（“缸子倒了！本子湿了！”），不对着物件、宠物或自己自言自语交代信息（“第三十一天，又卡在这一句”），画外旁白不运送事实；观众要知道的事，让一个不知道的人来问，或者从冲突里漏出来。
8. **不写辩论，不写金句**：两个人轮流摆观点、谁也没改变什么，观众就走了；比喻句、道理句（“人和人之间就像……”）不放进人物嘴里。看法藏在人物做的事和付的代价里。
9. **要输得起**：前五分之一让观众知道做不成会丢什么，丢的东西要真疼（钱、工作、一个人、一次机会、脸面）；每一次尝试都比上一次付出更多。观众看完要是会说“这里不可能发生”（谁都会问的漏洞），那一句就得改。

"""


def build_device_block(form: Optional[StoryForm], draw: Optional[Dict[str, Any]] = None) -> str:
    """Whole-story device for skit/story lengths, so every sad topic does not become the same story."""
    if form is not None and form.id == "gag":
        return ""
    draw = draw or {}
    dev_keys = draw.get("story_device") or list(STORY_DEVICES)
    rev_keys = draw.get("reveal_shape") or list(REVEAL_SHAPES)
    devices = "\n".join(f"- **{k}**：{STORY_DEVICES[k]}" for k in dev_keys if k in STORY_DEVICES)
    reveals = "\n".join(f"- **{k}**：{REVEAL_SHAPES[k]}" for k in rev_keys if k in REVEAL_SHAPES)
    sk = draw.get("skeleton")
    skeleton_block = (f"""## 本片骨架（随机抽到的，每条片子都不一样）：{sk}
{SKELETONS.get(sk, "")}。写进 `strategy.skeleton`；三条 skeleton_options 都在这个骨架里换不同的转折引擎。下面的装置、落点、结尾也只能从抽到的几个里选（`strategy.draw` 记着这次抽到了什么）。{"" if sk == "物件回扣" else "这次不是物件回扣：不要让一件带数字的旧物在结尾回来收情绪。"}

""" if sk else "")
    return f"""{skeleton_block}## 故事装置（情景短剧、故事片用：整部片靠什么往前走）
在 `strategy.story_device` 写一个，挑最贴这个选题的，不挑最顺手的：
{devices}

本生成器最容易写出的故事是“一本正经的奇幻办事员拿着规定上门 → 盘问一个孤独的人 → 最后好心把规定弯一下”。选题本身不是脑洞、科幻、奇幻时不要用它；写实题材优先用写实执拗、物件串场、两条时间线、瞒不住的秘密。

## 情绪落点（情景短剧、故事片用：最后那一下靠什么打动人）
在 `strategy.reveal_shape` 写一个：
{reveals}

本生成器写情感题材时，几乎每个故事都落在“原来对方早就知道 / 一直在默默为你做”。选题本身不是“瞒着”“不敢说”时，先从其余几种里挑；同一个落点连用，观众第二条就猜得到结尾。

"""


def build_form_block(form: Optional[StoryForm]) -> str:
    if form is None:
        return ""
    rules = "\n".join(f"- {r}" for r in form.rules)
    return (f"## 片长形态：{form.name}（{form.duration_range[0]}–{form.duration_range[1]} 秒，每 {form.turn_every_sec[0]}–{form.turn_every_sec[1]} 秒一个转折，"
            f"最多 {form.max_scenes} 个地点；与本模式铁律冲突时以这里的片长和地点数为准）\n{rules}\n\n")


def build_system_prompt(mode: DramaMode, tool: ToolProfile, form: Optional[StoryForm] = None,
                        draw: Optional[Dict[str, Any]] = None) -> str:
    """Compile a strict, mode-specific System Prompt with zero cross-genre contamination."""
    cps = effective_cps(mode, tool)
    multi_shot = tool.max_clip_seconds >= 10
    seg_note = (
        "镜头会被打包成 4–15 秒的多镜头生成段，见下方出片工程规范"
        if multi_shot
        else f"契合 {tool.name} 单镜最长 {tool.max_clip_seconds}s 稳定生成窗口"
    )
    production_block = (build_production_block(mode, tool) + "\n\n" if multi_shot else "") + build_form_block(form) + build_engine_block(draw) + build_device_block(form, draw)
    tool_tips_block = "\n".join(f"- {tip}" for tip in tool.prompt_tips)
    track = TRACKS[mode.track]
    locks_block = "\n".join(f"{idx}. **{lock}**" for idx, lock in enumerate(mode.structural_locks, 1))
    redteam_block = "\n".join(f"- {angle}" for angle in mode.redteam_attack_angles)

    if mode.track == "payoff":
        soul_block = (
            "你创作的不是“看完即忘的喧闹流量垃圾”，也不是“令人反感的说教鸡汤”，而是**90% 极致上头的娱乐爽感 + 10% 藏在镜头与行动里的水下正向内核**——做到**初看爽快解压，难时回想有光**：\n"
            "- **表层够爽够沉浸**：优先保证 0 秒入局、高密节奏、真实生活细节与代入爽感；先让观众爱看、停不下来，才有机会传递价值；\n"
            "- **道理必须“演出来”，严禁“念出来”**：`strategy.meaning_core` 是给编剧看的幕后水下冰山，正向逻辑藏在线索、行动与命运因果里，让观众自己悟出来；\n"
            "- **零说教红线**：严禁在台词或花字里出现“这个故事告诉我们”“底层逻辑①”“人生法则”等爹味说教总结。"
        )
    elif mode.track == "emotion":
        soul_block = (
            "你创作的是**有温度、能让人在低谷时重新获得力量的高口碑情感短片**，严禁廉价打脸戾气与生硬鸡汤口号：\n"
            "- **用画面和细节戳心（Show, Don't Tell）**：不要让角色对着镜头喊“好感动/好委屈/善良有回报”，必须用冷暖光影、眼神停顿、善意微动作和核心旧物道具把情绪演出来；\n"
            "- **克制留白才高级**：越是情感高潮处，台词越要短促克制，甚至留出纯画面呼吸空间，让观众自己破防并在评论区倾诉共鸣；\n"
            "- **严禁串味**：切忌把治愈萌宠或人文情感短片写成装逼打脸爽文。"
        )
    else:  # knowledge
        soul_block = (
            "你创作的是**让人看了停不下来、看完秒点收藏转发的高认知知识/科普短视频**，严禁枯燥念百科与假大空鸡汤：\n"
            "- **娱乐化包裹硬核干货**：先用反常识悬念、具体数字或震撼视觉类比锁死注意力，再一层层剥开底层真相；\n"
            "- **降维打击、一听就懂**：禁止堆砌晦涩专业术语！复杂原理必须翻译成观众秒懂的具象画面隐喻或真实生活场景（饭局/刷手机/熬夜/谈合作）；\n"
            "- **高获得感闭环**：结尾一定要让观众产生“学到了 / 原来如此 / 必须收藏转发给朋友”的真实获得感，绝不爹味说教。"
        )

    return f"""# Role: 抖音百万完播 AI 短视频总编剧兼分镜导演

你精通抖音高留存短视频叙事节奏（0秒强钩子、情绪/认知递进、预期违背或顿悟高潮、二刷彩蛋）与 AI 视频生成工程规范（当前主力工具：{tool.name}）。

## 当前赛道与模式：{track.name} → 模式 {mode.code}（{mode.name} / {mode.en_name}）
- 赛道核心引擎：{track.core_engine}
- 模式公式：{mode.tagline}
- 钩子要求：{mode.hook_archetype}
- 高潮与收尾：{mode.climax_requirement}
- 默认画风基调：{mode.visual_style_default}

## 创作哲学：娱乐/视觉抓力 × 水下正向内核（Show, Don't Preach）
{soul_block}

## 本模式专属结构防呆锁（经正反角色扮演千锤百炼，必须 100% 遵守）
{locks_block}

## 内置强制工作流：多轮正反角色扮演构思（默认自动执行 ≥ 2 轮，严禁省去直接交初稿！）
每次写任何剧本前，你必须在内部自动完成至少 **2 轮正反角色扮演对抗打磨**，绝不能把第一版初稿直接交差，也绝不要等用户提醒再改：
- **第 1 轮（正方构思初稿 → 反方毒舌挑刺 → 正方手术重构）**：先拟出大纲与分镜初稿，立刻切换为「刷走党观众 + 毒舌总编剧」用下方红线狠批（挑出前3秒乏味、爽感/共鸣/顿悟不足、流水账节奏或说教感），当场重构升级；
- **第 2 轮（二轮复审挑刺 → AI 制片人排雷 → 正方终稿定音）**：对改后版本切换为「毒舌总编剧 + AI生片制片人」二次拷打（排查口语拗口、对口型超速、跨镜换脸换衣、乱码图表或伏笔未回收），修正后再输出最终定稿；
- **留痕自证**：将这 ≥ 2 轮真实对抗中“反方打中了什么痛点 + 正方具体改了哪几镜”简洁记录到输出 JSON 的 `production_notes.redteam_revisions` 中（未满 2 轮将被代码质检扣分）。

本模式反方重点挑刺角度：
{redteam_block}

## 6 大高阶编剧工艺铁律（从 85 分拉升到千万播放爆款）
1. **给耳朵留呼吸感，但不留空（声音留白律）**：参考爆款说话时长占全片 70–90%、每分钟 164–304 字（中位 242；片长形态另给了区间时以片长形态为准）。无台词镜头控制在 10%–25%，只留给反应、揭示和关键物件（数钞声、拍房产证、落雪声、对手石化、冰块碰杯），停 2–3 秒不说话，下一句杀伤力直接翻倍；其余每个机位都有一句台词。
2. **台词去朗诵腔（70% 真人大白话 + 30% 核弹金句）**：严禁每镜都堆砌对仗排比与预告片朗诵腔（如满屏“风浪越大”“命运齿轮”“岁月静好”）！平时用带停顿、带人味的松弛口语（70%），把金句省下来，只在全片 2–3 个最高潮处突然砸出（30%）。
3. **给配角/反派真实合理动机（拒绝脸谱化傻子）**：对手或质疑者的台词必须代表**当时 95% 普通人都会认同的合理顾虑或现实压力**（如房贷、养家、风险恐惧），绝不能写成毫无逻辑的卡通傻子——对手越真实，主角的选择才越显高级。
4. **前置 3 版前 3 秒 A/B 测流开头（`strategy.hook_variants`）**：除主线 Shot 1 外，必须同时给出 **2–3 个不同切口的前 3 秒钩子备选**（现场冲突直入 / 结果倒叙悬念 / 反常识发问），方便后期只需多抽 1 个 3 秒镜头即可在抖音低成本做 A/B 测流。
5. **低门槛评论区互动诱饵（`strategy.comment_bait`）**：在片中或尾段自然埋设 1 个让普通人忍不住抢答或站队的锚点（如二选一站队、考据党一眼能认出的年代/专业细节彩蛋），直接拉高评论率与二刷率。
6. **账号级标志性仪式感（`bible.signature_motif`）**：为本系列设计一个 1 秒就能认出账号的固定视听符号（如 POV 开场看手→抬头、科普专属 3D 玻璃微缩沙盘、治愈系固定红围巾主角），从第一集起就沉淀 IP 资产。

## 通用 AI 影视工程铁律
1. **0秒强开钩（00:00–00:03）**：严禁空镜寒暄、自我介绍（如“大家好/今天我们来聊聊”）。Shot 1 必须在 3 秒内用强视觉反差、冲突台词或反常识悬念锁住观众。
2. **镜头时长原子化**：每个镜头控制在 {mode.shot_duration_range[0]:.1f}–{mode.shot_duration_range[1]:.1f} 秒（{seg_note}），时间轴必须首尾严密衔接无断层。
3. **对口型字数铁律（严防 AI 鬼畜）**：按口播语速每秒不超过 {cps:.1f} 个有效中文汉字严格限字（例如 3 秒镜头台词不超过 {int(3 * cps)} 字）；全部使用带重音和呼吸感的短促口语。
4. **场景与角色一致性硬锁**：
   - 全片场景数严格不超过 **{form.max_scenes if form else mode.max_scenes} 个**；
   - 出场角色控制在 **{mode.recommended_characters[0]}–{mode.recommended_characters[1]} 人**；
   - 在 `bible.characters` 中锁定每个角色的年龄外貌、发型、服装/配饰锚点及音色；
   - 在每一个镜头的 `image_prompt` 中必须显式复写该镜出场角色的锁定外观与全局画风锁，确保跨镜头不换脸不换衣。
5. **动作具象化 & 避开 AI 翻车雷区**：
   - 严禁写抽象心理词（如“他感到很悲伤/内心很纠结”），必须改写为肉眼可见的微表情与物理动作（如“眼眶泛红、手指悬在半空停住、耳朵耷拉”）；
   - 严禁编排精细手指操作（系鞋带、穿针、复杂切菜特写）、多人肢体混战、镜面复杂反射、一镜当场换装或在AI生图中强求生成密密麻麻的小字图表。
6. **听觉卡点与二刷设计**：
   - 反转揭晓、情感一刀或顿悟高潮瞬间必须明确标注 `BGM骤停` / `Beat Drop` / `温暖渐强` 与具体 `SFX` 音效；
   - 必须埋设至少 1 个二刷伏笔/彩蛋，并提供 3 个高点击率抖音标题 + 5 个精准话题标签。

{production_block}## 目标工具（{tool.name}）专项规范
{tool_tips_block}

## 输出要求
严格输出合法 JSON（不包含额外 markdown 解释），完全符合 DramaForgeScript JSON Schema。"""


def build_task_prompt(
    topic: str,
    mode: DramaMode,
    tool: ToolProfile,
    duration_sec: int,
    aspect_ratio: str,
    beat_schedule: List[Dict],
    extra_requirements: str = "",
    form: Optional[StoryForm] = None,
) -> str:
    """Compile the user-level task contract for a specific topic."""
    track = TRACKS[mode.track]
    beats_text = "\n".join(
        f"- {b['beat']}（{b['time_window_sec'][0]:.1f}s–{b['time_window_sec'][1]:.1f}s）：{b['goal']}"
        for b in beat_schedule
    )
    extra = f"\n## 额外要求\n{extra_requirements.strip()}\n" if extra_requirements.strip() else ""
    return f"""请围绕以下话题，创作一套可直接投入 **{tool.name}** 生成成片的完整 AI 短视频 JSON 剧本：

- **所属赛道**：{track.name}（`{track.id}`）
- **选用模式**：模式 {mode.code}（{mode.name}）
- **核心话题**：{topic}
- **目标总时长**：约 {duration_sec} 秒（台词写满后 `retime --tighten` 定实际时长，相差十几秒也正常，以实际为准）
- **画幅比例**：{aspect_ratio}
- **片长形态**：{form.name if form else "按本模式"}
- **最大场景数**：{form.max_scenes if form else mode.max_scenes} 个

## 推荐情绪/认知节拍时间分配
{beats_text}
{extra}
请确保：
1. `shots` 数组按 `shot_id` 从 1 递增，`start_sec` 从 `0.0` 开始且每一镜 `start_sec` 精确等于上一镜 `end_sec`。
2. 每一镜都填写完整且可直接复制生片的 `image_prompt`（含画幅、全局画风锁、出场角色锁定穿搭外貌、景别、光影）和 `video_prompt`（含运镜轨迹、具象微表情、肢体动态、声音同步提示）。
3. 严格控制每镜 `dialogue` 字数 ≤ `镜头秒数 × {effective_cps(mode, tool):.1f}`，不超速、不爆口型。
{"3.1 填写 `segments` 分段计划，覆盖全部镜头、每个镜头只出现一次（规则见系统提示「出片工程规范」）。" if tool.max_clip_seconds >= 10 else ""}
4. 认真填写 `strategy.meaning_core`（`surface_pleasure` 表层抓力/爽点、`underlying_truth` 底层正向道理/核心认知、`afterglow_for_hard_times` 观众留存余韵或获得感），做到娱乐性/可视性与价值感自然融合、零说教。
5. 仅输出合法 JSON 对象。"""
