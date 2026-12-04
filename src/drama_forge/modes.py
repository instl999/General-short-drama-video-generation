"""Core viral AI short-drama archetypes and target AI video tool profiles."""

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class BeatTemplate:
    name: str
    ratio_range: Tuple[float, float]
    goal: str


@dataclass(frozen=True)
class DramaMode:
    code: str
    name: str
    en_name: str
    tagline: str
    duration_range: Tuple[int, int]
    default_duration: int
    recommended_aspect: str
    max_scenes: int
    recommended_characters: Tuple[int, int]
    shot_duration_range: Tuple[float, float]
    max_cps: float
    visual_style_default: str
    hook_archetype: str
    climax_requirement: str
    ai_friendliness: int  # 1-5
    keywords: List[str] = field(default_factory=list)
    beats: List[BeatTemplate] = field(default_factory=list)
    best_for: str = ""

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["duration_range"] = list(self.duration_range)
        data["recommended_characters"] = list(self.recommended_characters)
        data["shot_duration_range"] = list(self.shot_duration_range)
        data["beats"] = [
            {
                "name": b.name,
                "ratio_range": list(b.ratio_range),
                "goal": b.goal,
            }
            for b in self.beats
        ]
        return data


@dataclass(frozen=True)
class ToolProfile:
    id: str
    name: str
    max_clip_seconds: int
    native_audio_lipsync: bool
    preferred_prompt_lang: str
    prompt_tips: List[str]

    def to_dict(self) -> Dict:
        return asdict(self)


MODES: Dict[str, DramaMode] = {
    "A": DramaMode(
        code="A",
        name="极速强反转轻喜剧",
        en_name="Rapid-Twist Micro-Comedy",
        tagline="单场景锁定 + 0秒冲突钩子 + 每2-3秒正反打加码 + 尾段惊天反转卡点定格",
        duration_range=(20, 35),
        default_duration=26,
        recommended_aspect="9:16",
        max_scenes=1,
        recommended_characters=(2, 3),
        shot_duration_range=(2.0, 5.0),
        max_cps=5.2,
        visual_style_default="写实电影质感现代都市短剧，35mm/50mm镜头，真实肤质与自然布光，浅景深",
        hook_archetype="0秒反常识画面与台词对撞，或直接抛出现场关系危机/利益冲突",
        climax_requirement="最后15%-25%完成预期违背（视觉揭示/身份反转/态度光速滑跪），并配BGM骤停+重低音Beat Drop定格",
        ai_friendliness=5,
        keywords=[
            "反转", "搞笑", "职场", "老板", "裁员", "夫妻", "情侣", "相亲", "催婚",
            "亲戚", "炫富", "哭穷", "闺蜜", "兄弟", "婚礼", "火锅", "烧烤", "买单",
            "吐槽", "沙雕", "打脸", "喜剧", "误会",
        ],
        beats=[
            BeatTemplate("0秒冲突钩子", (0.0, 0.14), "第1秒直接抛出反常识画面或爆发性冲突台词，禁止寒暄空镜"),
            BeatTemplate("误会/矛盾加码", (0.14, 0.58), "每2-4秒过肩正反打(OTS)切镜，台词层层拱火、抬高赌注"),
            BeatTemplate("终极反转揭示", (0.58, 0.80), "通过道具特写、全景拉远或一句话彻底推翻前文认知，BGM瞬间骤停"),
            BeatTemplate("喜剧核爆与卡点定格", (0.80, 1.0), "角色极致微表情或立场0.5秒反转，重低音Beat Drop炸响并定格0.5秒"),
        ],
        best_for="起号首选：单场景一致性最高、AI废片率最低，最易打出高完播率与二刷率",
    ),
    "B": DramaMode(
        code="B",
        name="3D治愈萌宠漫剧",
        en_name="3D Cozy Healing Pet Drama",
        tagline="皮克斯3D质感 + 强视觉配饰锚点 + 极简台词 + 四拍共情催泪弧",
        duration_range=(35, 55),
        default_duration=42,
        recommended_aspect="9:16",
        max_scenes=4,
        recommended_characters=(2, 3),
        shot_duration_range=(2.5, 5.0),
        max_cps=4.5,
        visual_style_default="3D皮克斯/迪士尼电影级动画渲染，温暖柔光与逆光轮廓光，细腻毛发与织物材质，9:16竖屏",
        hook_archetype="萌宠主角佩戴标志配饰温暖出发，第2-3秒展示清晰心愿或温暖道具",
        climax_requirement="经历委屈/受欺低谷后迎来侠义解围，最终通过一件温暖视觉道具（画作/糖果/纸条）收尾升华",
        ai_friendliness=4,
        keywords=[
            "萌宠", "治愈", "小猪", "小猫", "小狗", "宠物", "温暖", "委屈", "善良",
            "霸凌", "帮助", "孩子", "动漫", "动画", "3D", "卡通", "暖心", "日常",
        ],
        beats=[
            BeatTemplate("温暖出发与配饰锚定", (0.0, 0.22), "建立萌宠主角可爱形象与核心视觉配饰（围巾/书包/工牌），奠定暖色调"),
            BeatTemplate("委屈/冲突低谷", (0.22, 0.55), "遭遇冷落、误解或欺负，色温转冷或用逆光放大孤独委屈感"),
            BeatTemplate("暖心解围转折", (0.55, 0.78), "关键暖心角色出场化解危机，一个标志性善意动作（摸头/递水）反转情绪"),
            BeatTemplate("视觉道具催泪升华", (0.78, 1.0), "切回温暖光影，用画作、礼物或笑容特写完成治愈闭环"),
        ],
        best_for="泛人群治愈赛道：对口型要求极低，靠眼神、肢体和光影情绪取胜，适合稳定日更IP",
    ),
    "C": DramaMode(
        code="C",
        name="强人设连载情景喜剧",
        en_name="Character-Driven Episodic Sitcom",
        tagline="极致反差主角人设 + 每5-10秒密集笑点 + 综艺花字吐槽 + 变装/实力反杀爽点",
        duration_range=(75, 150),
        default_duration=105,
        recommended_aspect="16:9",
        max_scenes=4,
        recommended_characters=(2, 4),
        shot_duration_range=(2.0, 5.0),
        max_cps=5.2,
        visual_style_default="写实都市轻喜剧电影质感，明亮自然日光或时尚街拍光影，高饱和色彩，人物表情张力强",
        hook_archetype="鲜明反差人设一出场即制造文化/代际碰撞，配合*综艺花字内心OS瞬间立住角色",
        climax_requirement="中后段遭遇势利眼轻视或困境，最终由主角/队友以实力、金句或高能变装慢镜完成打脸反杀",
        ai_friendliness=3,
        keywords=[
            "连续剧", "连载", "系列", "姥姥", "奶奶", "爷爷", "出国", "留学", "变装",
            "时尚", "奢侈品", "势利眼", "爽剧", "反杀", "闺蜜团", "合租", "人设", "情景喜剧",
        ],
        beats=[
            BeatTemplate("人设反差开场", (0.0, 0.15), "标志性主角台词+反差行为直接抛出本集主题，配*花字槽点"),
            BeatTemplate("高频段子铺垫", (0.15, 0.52), "每5-10秒安排1个谐音梗/跨文化误会/互怼包袱，保持高笑点密度"),
            BeatTemplate("轻视冲突升级", (0.52, 0.74), "遭遇势利眼或高难度尴尬局面，将观众憋屈感拉满"),
            BeatTemplate("高能反杀爽点", (0.74, 1.0), "实力碾压或高燃变装慢镜头走秀配燃系BGM，切路人/反派震惊特写收尾"),
        ],
        best_for="IP系列剧打造：适合固定主角 LoRA / 角色参考图持续连载，粉丝粘性极高",
    ),
    "D": DramaMode(
        code="D",
        name="荒诞脑洞+情感一刀短片",
        en_name="Absurd Sci-Fi / Concept Emotional Film",
        tagline="0秒荒诞反差开场 + 超现实外衣包裹现实痛点 + 核心情感道具贯穿 + 双重反转余韵",
        duration_range=(75, 165),
        default_duration=110,
        recommended_aspect="1:1",
        max_scenes=4,
        recommended_characters=(2, 3),
        shot_duration_range=(2.5, 5.0),
        max_cps=4.6,
        visual_style_default="电影胶片质感，低饱和沧桑色调配合局部冷暖反差光，35mm人文写实摄影构图，细腻材质与颗粒感",
        hook_archetype="第1秒用极致荒诞的台词或视觉并置抓人（如写实乡土环境突然闯入科幻/奇幻元素）",
        climax_requirement="先在幽默荒诞对话中藏入现实刀子，结尾通过“梦醒/现实落差 + 核心情感道具特写”完成双重反转与文案升华",
        ai_friendliness=4,
        keywords=[
            "外星人", "科幻", "脑洞", "催泪", "感人", "老人", "留守", "孤独", "亲情",
            "父母", "母亲", "父亲", "遗憾", "童年", "高考", "人生", "梦想", "时间",
            "穿越", "平行宇宙", "AI", "葬礼", "电影", "哲学", "现实", "扎心",
        ],
        beats=[
            BeatTemplate("荒诞奇观钩子", (0.0, 0.14), "用极度反常的荒诞对话+视觉冲击留住观众，前3秒抛出核心脑洞设定"),
            BeatTemplate("黑色幽默推进", (0.14, 0.45), "用一本正经的科幻/荒诞规则拆解主角的现实生活处境，笑中带酸"),
            BeatTemplate("道具锚定与藏刀", (0.45, 0.74), "引入一件象征情感寄托的核心道具，通过一句轻描淡写的台词精准扎心"),
            BeatTemplate("双重反转与余韵文案", (0.74, 1.0), "先打破幻想拉回冰冷现实，最后一镜给核心道具异动/发光特写+黑底金句卡"),
        ],
        best_for="口碑爆款与参赛赛道：转发率与评论区走心互动最高，极易出圈涨粉",
    ),
    "E": DramaMode(
        code="E",
        name="大佬/导师金句情景短剧",
        en_name="Mentor Wisdom Vignette",
        tagline="0秒直抛硬核反常识金句 + 权威导师带倾听者 + 3-4个生活递进场景 + 每2-3秒一条干货卡点",
        duration_range=(30, 50),
        default_duration=40,
        recommended_aspect="16:9",
        max_scenes=4,
        recommended_characters=(2, 2),
        shot_duration_range=(2.0, 4.5),
        max_cps=5.5,
        visual_style_default="高端写实电影质感，暖金夕阳或豪华室内吊灯光影，西装礼服与质感座驾，景深克制沉稳",
        hook_archetype="零废话开局，第1秒直接抛出具体带数字的反常识处世法则",
        climax_requirement="最后一条金句拔高至人性/底层认知，伴随沉稳眼神特写与节奏感BGM干净收尾",
        ai_friendliness=5,
        keywords=[
            "认知", "思维", "富人", "赚钱", "商业", "人情世故", "潜规则", "智慧",
            "成长", "格局", "规矩", "教养", "饭局", "创业", "旺自己", "清醒", "金句", "干货",
        ],
        beats=[
            BeatTemplate("0秒数字金句暴击", (0.0, 0.22), "第1秒直接连续抛出2-3条带具体数字的反常识铁律，瞬间勾住好奇心"),
            BeatTemplate("场景一→二递进输出", (0.22, 0.55), "从餐桌切换到林荫道/街区边走边讲，每2-3秒切镜给倾听者点头思考反应"),
            BeatTemplate("高阶处世法则加码", (0.55, 0.82), "切入座驾旁/车内等高阶场景，升级到饭局/人际边界的硬核干货"),
            BeatTemplate("底层人性金句定音", (0.82, 1.0), "抛出最具传播力的终极金句（适合观众收藏转发），稳重眼神定格"),
        ],
        best_for="高收藏高变现知识IP：节奏极快、逻辑清晰，适合 OiiOii / 即梦批量稳定日更",
    ),
    "F": DramaMode(
        code="F",
        name="沉浸式第一人称抉择POV爽剧",
        en_name="Immersive Choice POV Cinema",
        tagline="0秒开门见山入局 + 纯电影感第一人称POV + 主观发现生活线索 + 果断出手兑现爽感 + 道理全藏画面",
        duration_range=(60, 165),
        default_duration=135,
        recommended_aspect="9:16",
        max_scenes=4,
        recommended_characters=(2, 2),
        shot_duration_range=(2.5, 5.0),
        max_cps=5.2,
        visual_style_default="纯粹院线电影级第一人称主观视角(POV)，35mm/24mm广角自然呼吸感镜头，严禁生硬堆砌游戏UI弹窗，高度考据年代与生活细节，色调随阶层跃迁自然演进",
        hook_archetype="0秒直接身处真实历史或现实抉择现场（严禁冗余穿越/重生铺垫），由旁观者偏见嘲讽直接拉满强代入感",
        climax_requirement="结尾用跨时空视觉闭环（如三件老物件同框 + 俯瞰当年荒地化作万丈霓虹）与一句极克制不端着的留白台词收尾，绝不生硬说教",
        ai_friendliness=5,
        keywords=[
            "模拟", "游戏", "人生模拟", "选择", "抉择", "第一人称", "POV", "代入感",
            "时代", "风口", "逆袭", "通关", "年代", "1977", "起家", "高认知",
        ],
        beats=[
            BeatTemplate("0秒直接入局", (0.0, 0.14), "开门见山直接置身第一现场直面偏见嘲讽，用主观镜头扫过关键细节线索后干脆出手"),
            BeatTemplate("连环抉择与爽感升级", (0.14, 0.72), "每段纯用电影镜头循环：偏见施压→主观发现旁人忽略的真实生活线索→果断出手落子→阶层肉眼跃迁（像玩高智商模拟人生般沉浸爽感，但绝不贴廉价游戏UI、绝不说教）"),
            BeatTemplate("终极关卡与BGM骤停", (0.72, 0.86), "最高压质疑下做出终极正确抉择，BGM戛然而止蓄力并亮出压倒性成果"),
            BeatTemplate("电影感闭环与无声余韵", (0.86, 1.0), "史诗Beat Drop呈现前后呼应的视觉闭环，仅留一句极克制的留白台词，让观众自己悟出力量"),
        ],
        best_for="超级连载IP首选：纯第一人称POV零主角换脸穿帮，靠主观线索洞察与果断行动给予观众“我很清醒、每次都选对了”的沉浸式成就感",
    ),
}


TARGET_TOOLS: Dict[str, ToolProfile] = {
    "seedance": ToolProfile(
        id="seedance",
        name="即梦 Seedance 2.5",
        max_clip_seconds=5,
        native_audio_lipsync=True,
        preferred_prompt_lang="zh",
        prompt_tips=[
            "支持原生中文对口型与音画同步，单镜严格控制在 2–5 秒、语速 ≤5字/秒。",
            "角色外观词必须在每镜首帧 Prompt 中完整复用，优先单场景固定光影。",
            "在 Video Prompt 中直接写明说话语气、微表情变化和环境声提示。",
        ],
    ),
    "kling": ToolProfile(
        id="kling",
        name="可灵 Kling AI",
        max_clip_seconds=5,
        native_audio_lipsync=True,
        preferred_prompt_lang="zh",
        prompt_tips=[
            "推荐先出高一致首帧图，再走图生视频（5s模式）+ 对口型配音。",
            "运镜指令保持单一明确（如“缓慢推镜”或“固定机位”），避免同镜叠加复杂多维运镜。",
            "物理动作强调起止姿态，规避高速转身和精细手指特写。",
        ],
    ),
    "oiioii": ToolProfile(
        id="oiioii",
        name="OiiOii AI",
        max_clip_seconds=5,
        native_audio_lipsync=True,
        preferred_prompt_lang="zh",
        prompt_tips=[
            "擅长角色资产锁定下的连贯对话与边走边聊镜头。",
            "适合将角色圣经与分镜表直接分段导入，保持每句台词简洁干脆。",
        ],
    ),
    "libtv": ToolProfile(
        id="libtv",
        name="LibTV",
        max_clip_seconds=5,
        native_audio_lipsync=True,
        preferred_prompt_lang="zh",
        prompt_tips=[
            "适合强人设连载情景喜剧，建议固定主角参考图并在后期叠加综艺花字槽点。",
            "高能变装/反杀段可用 3–4 个连续 2.5s 慢镜头拼接配合鼓点 BGM。",
        ],
    ),
    "veo": ToolProfile(
        id="veo",
        name="Google Veo",
        max_clip_seconds=8,
        native_audio_lipsync=True,
        preferred_prompt_lang="en+zh",
        prompt_tips=[
            "擅长电影级光影、环境音效与自然运镜，建议在 Prompt 中补充英文摄影机参数（35mm lens, shallow depth of field）。",
            "单镜仍建议保持 3–5 秒快切以适配抖音高留存节奏。",
        ],
    ),
    "sora": ToolProfile(
        id="sora",
        name="OpenAI Sora",
        max_clip_seconds=5,
        native_audio_lipsync=False,
        preferred_prompt_lang="en+zh",
        prompt_tips=[
            "强于超现实奇观与电影感空镜，人物密集对口型建议搭配独立TTS+口型工具或改用画外音+特写反应。",
        ],
    ),
}


def get_mode(code: str) -> DramaMode:
    key = (code or "A").strip().upper()
    if key not in MODES:
        valid = ", ".join(sorted(MODES.keys()))
        raise ValueError(f"Unsupported mode '{code}'. Valid modes: {valid}")
    return MODES[key]


def get_tool(tool_id: str) -> ToolProfile:
    key = (tool_id or "seedance").strip().lower()
    if key not in TARGET_TOOLS:
        valid = ", ".join(sorted(TARGET_TOOLS.keys()))
        raise ValueError(f"Unsupported target tool '{tool_id}'. Valid tools: {valid}")
    return TARGET_TOOLS[key]


def recommend_mode(topic: str) -> Dict:
    """Heuristically recommend the strongest viral mode for a given topic."""
    text = (topic or "").lower()
    scores: Dict[str, Tuple[int, List[str]]] = {}
    for code, mode in MODES.items():
        matched = [kw for kw in mode.keywords if kw.lower() in text]
        scores[code] = (len(matched), matched)

    # Tie-breaking preference: F (Flagship First-Person POV) > A (Rapid Twist) > D > E > B > C
    priority = {"F": 6, "A": 5, "D": 4, "E": 3, "B": 2, "C": 1}
    best_code = max(
        MODES.keys(),
        key=lambda c: (scores[c][0], priority[c]),
    )
    best_mode = MODES[best_code]
    matched_kws = scores[best_code][1]
    reason = (
        f"话题命中模式 {best_code}（{best_mode.name}）核心关键词：{', '.join(matched_kws)}。"
        if matched_kws
        else f"未指定特定细分风格，默认推荐起号成功率与 AI 一致性最高的模式 {best_code}（{best_mode.name}）。"
    )
    return {
        "recommended_mode": best_code,
        "mode_name": best_mode.name,
        "default_duration": best_mode.default_duration,
        "recommended_aspect": best_mode.recommended_aspect,
        "matched_keywords": matched_kws,
        "reason": reason,
        "alternatives": [
            {
                "mode": c,
                "name": MODES[c].name,
                "matched_keywords": scores[c][1],
            }
            for c in sorted(MODES.keys())
            if c != best_code
        ],
    }
