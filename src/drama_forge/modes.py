"""Core viral AI short-video tracks (3) x modes (A-G) and target AI video tool profiles."""

import random
import re
import zlib
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class BeatTemplate:
    name: str
    ratio_range: Tuple[float, float]
    goal: str


@dataclass(frozen=True)
class DramaTrack:
    id: str
    name: str
    en_name: str
    tagline: str
    modes: Tuple[str, ...]
    core_engine: str

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["modes"] = list(self.modes)
        return data


@dataclass(frozen=True)
class DramaMode:
    code: str
    track: str  # "payoff" | "emotion" | "knowledge"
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
    structural_locks: List[str] = field(default_factory=list)
    redteam_attack_angles: List[str] = field(default_factory=list)
    example_premises: List[str] = field(default_factory=list)
    default_form: str = ""  # "gag" | "skit" | "story"; "" = the mode's own length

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
    speech_cps: float = 0.0  # dialogue budget for the tool's native voice, Chinese chars/sec (0 = no cap)

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass(frozen=True)
class StoryForm:
    """A length class measured from the reference shorts (overrides the mode's length and scene count when chosen)."""
    id: str
    name: str
    duration_range: Tuple[int, int]
    default_duration: int
    max_scenes: int
    turn_every_sec: Tuple[int, int]
    rules: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        data = asdict(self)
        data["duration_range"] = list(self.duration_range)
        data["turn_every_sec"] = list(self.turn_every_sec)
        return data


# Lengths measured from the reference shorts: they split into short twist gags (13-35 s) and story pieces (75-200 s);
# the 55-75 s skit is the dialogue-dense middle seen in the 146-film rhythm study.
FORMS: Dict[str, StoryForm] = {
    "gag": StoryForm(
        id="gag",
        name="段子（一个包袱）",
        duration_range=(15, 35),
        default_duration=24,
        max_scenes=1,
        turn_every_sec=(5, 8),
        rules=[
            "一个地点、一个包袱：第1秒就有人开口，3秒内亮出冲突，最后20%砸反转；反转后 3–5 秒内结束：一个反应镜；或者“再加一码”——一句新台词加一个反应，然后就停。",
            "反转不要总交给一个旁观的第三人来揭：也可以是主角自己说漏、对手自己掉进自己挖的坑、或者前面一句随口的话突然有了另一层意思。",
            "全片 6–12 个机位，每句台词一个机位；台词每分钟约 170–330 字（参考段子实测，中位约 210）。参考段子从 14 秒到 30 秒都有：包袱抖完就停，不要凑到 25–30 秒。每个机位至少 2.2 秒，所以 15–20 秒的段子就是 6–8 个机位。",
        ],
    ),
    "skit": StoryForm(
        id="skit",
        name="情景短剧（连环反转）",
        duration_range=(50, 75),
        default_duration=62,
        max_scenes=2,
        turn_every_sec=(6, 10),
        rules=[
            "第1秒就有人开口，7秒内亮出冲突；之后每 6–10 秒一个转折（新信息、新要求、立场翻转、第三人闯入），全片 5–8 个转折，最后一个最大。",
            "全片 18–26 个机位，每句台词一个机位；台词每分钟 200 字以上（参考情景短剧约 240–340），对话一来一回，不写独白段。",
            "最多两个地点；第二个地点只为最后的揭示或反转服务。",
            "前五分之一让观众知道做不成会丢什么；之后每一次尝试都比上一次付出更多，不是同一招换个说法。",
        ],
    ),
    "story": StoryForm(
        id="story",
        name="故事短片（有前因后果）",
        duration_range=(75, 200),
        default_duration=110,
        max_scenes=6,
        turn_every_sec=(10, 20),
        rules=[
            "第1秒就有声音（台词或主角一句旁白），7秒内让观众知道这个人要什么、缺什么。",
            "可以用主角第一人称旁白串场（speaker 填主角 id，主角不在本镜 characters 里），旁白每句 5–8 字，口语，不抒情。",
            "前五分之一让观众知道做不成会丢什么（有人当面说出来，不靠画面猜）；之后每一次尝试都比上一次付出更多。",
            "三段走向：要什么 → 越来越拿不到（至少两次加码）→ 一次选择或揭示把前面全部翻过来；结尾停在动作上，不总结。",
            "台词每分钟约 130–190 字（参考故事片实测），留给反应的无台词镜头每个 2–3 秒。",
        ],
    ),
}


# Twist / turn engines. Each script sketches three skeletons on three different engines and keeps the one that fits
# its topic best: without this, every payoff script drifted to the same "hidden identity revealed" shape.
TWIST_ENGINES: Dict[str, str] = {
    "身份关系揭晓": "被看轻、被指责的一方原来是某人的谁（老板、亲爹、对象）。最省事也最被用滥：只在选题本身就关于身份、关系时用。",
    "误会反向解开": "观众和角色一起合理地误会，层层加码后从另一个方向解开，前面每个细节都对得上。",
    "计划反噬": "主角的小算计一步步把自己套住，越补救越糟。",
    "较真到底": "一方按字面规则或承诺较真，把荒唐推到极致，规则本身成了笑点或刀子。",
    "位置互换": "两人的处境在中段对调，后半段轮到前面占上风的一方尝到同样的处境。",
    "一句话改写": "不加新人物新证据：最后一句台词让前面所有画面的意义整个变掉。",
    "好心办坏事": "没有坏人，每个人的好意叠加，滚成一场灾难或一个惊喜。",
    "双向秘密": "双方各藏一个秘密，互相试探，最后同时露馅。",
    "时间对照": "同一个动作或同一句话在两个时间点出现，意义相反。",
    "物件旅行": "一个具体物件在几个人手里转，最后回到起点，带着新意义。",
    "两难选择": "主角面对两难，选了观众没想到、但回头看最对的那个，代价当场可见。",
    "情绪一层层推": "不翻盘：把一个小情绪一层层推高到决堤，转折靠动作和物件（情感、故事向）。",
}

# Names the generator reaches for by default; a blind panel spotted every machine script by them.
STOCK_NAMES: List[str] = [
    "老周", "小周", "周大爷", "周晓", "林夏", "林晓", "小林", "林小满", "陈屿", "苏棠",
    "刘姐", "刘姨", "刘总", "刘经理", "王经理", "小陈", "陈姐", "张姐", "李姐", "小满",
]

# Whole-story shapes for skit/story lengths (the gag skeletons live in TWIST_ENGINES); recorded in
# strategy.story_device. Round 1 showed the generator writing every sad topic as the first one.
STORY_DEVICES: Dict[str, str] = {
    "奇幻来客定规则": "一本正经的超现实来客（外星人、回收员、系统）带着荒诞规则上门，规则最后被弯一下。只在选题本身就是脑洞、科幻、奇幻时用",
    "写实执拗": "全片写实：一个人物认死理的反常举动推着走（外婆把每个快递纸箱都压平攒在床底、退休的公交司机每天准点去终点站站一会儿）",
    "物件串场": "一件具体的物在几个场景、几个人之间传，每换一次手揭一层意思",
    "两条时间线": "过去和现在交替，同一个动作、同一句话在两头意思相反",
    "瞒不住的秘密": "观众先知道一个人在瞒什么，看他一路藏、一路露馅",
    "限时小目标": "主角要在今天之内办成一件小事，一关比一关难，最后办成的方式出人意料",
    "误入别人的场合": "主角误闯一个不属于他的场合（别人的婚礼、葬礼、面试、家宴），在里面被迫演下去",
    "群像接力": "几个人轮流出场，对同一件事各说一句，最后拼出全貌",
    "交换位置过一天": "两个人被迫换位置过一段时间，各自尝到对方的难处",
}
# Topics that legitimately call for the fantastical-visitor-with-a-rule device.
FANTASTICAL_TOPIC_PATTERN = r"外星|科幻|奇幻|脑洞|系统|穿越|平行|未来|机器人|AI|ai|魔法|神仙|鬼|超能|回收|典当|规定|规则|部门|局"

# Reference gags run 14–30 s; round 2 put every generated gag at 23–27 s. A stable per-topic default
# spreads them out; the writer may still go longer or shorter when the joke needs it.
GAG_TARGETS: Tuple[int, ...] = (16, 19, 22, 26)


def gag_target_for(topic: str) -> int:
    """Default gag length for a topic: one of GAG_TARGETS, the same every time for the same topic."""
    return GAG_TARGETS[zlib.crc32((topic or "").strip().encode("utf-8")) % len(GAG_TARGETS)]


# What the emotional turn of a skit/story is; recorded in strategy.reveal_shape. Round 2 showed six of seven
# stories landing on "someone quietly knew / quietly cared all along" whatever the topic.
REVEAL_SHAPES: Dict[str, str] = {
    "早就知道": "另一个人其实一直都知道、一直在默默做。本生成器写情感题材的默认落点，只在选题本身就是“瞒着”“不敢说”时用",
    "看错了自己": "主角对自己或局面的判断被推翻，是主角自己发现的，不是别人揭给他的",
    "得到了别的": "想办成的事没办成，换来一样没想到的东西",
    "当场决定": "不揭开什么真相，而是主角当场做了一个决定（说出口、走出去、留下来、放手）",
    "被接住": "没有秘密也没有真相，只是终于有人接住了这句话或这个动作",
    "笑着收": "情绪到顶时，一句玩笑或一个荒唐细节把它接住，眼泪留给观众",
    "反过来": "一直被照顾、被教的那个人，最后一下反过来照顾或教了对方",
}
# Dialogue that signals the hidden-care reveal, and topics that legitimately call for it.
HIDDEN_CARE_LINE_PATTERN = r"早就知道|早知道了|一直都知道|一直知道|早看出来|看穿了|都看穿|那天起|回回都|一直记着|一直留着|偷偷[地]?(?:帮|替|给|攒|存)"
HIDDEN_TOPIC_PATTERN = r"瞒|不敢|没敢|秘密|偷偷|不知道|假装|装作|骗"

# How a script may end; recorded in strategy.ending_shape so the ending is a choice, not the default echo.
ENDING_SHAPES: Dict[str, str] = {
    "再加一码": "转完还有更糟或更妙的一下，观众刚笑完又被推一把",
    "无声反应": "停在一个人的动作或表情上，没有台词",
    "全新一句": "最后一句是全新的话，不回扣开头",
    "原话翻转": "开头的原话回来但意思翻了，全片只用这一次",
    "硬切": "在一个问题或一个动作中途硬切黑",
}


# Whole-story skeletons for skit/story, recorded in strategy.skeleton. Holdout 2: seven of nine stories were
# "an object with a number on it, lost mid-way and called back at the end". Each blueprint draws one at random
# (with a few devices, reveals and endings), so a run from a clean clone does not slide back to that default.
SKELETONS: Dict[str, str] = {
    "物件回扣": "一件具体的物开头出现、中段被拿走或弄坏、结尾回来换了意思；情绪落在物件上",
    "交易谈判": "两个人在谈一笔交换（钱、人情、一个位置、一个秘密），每一轮都有人加价或让步，最后成交的东西出人意料",
    "连环出事": "一件小事惹出下一件，越补越大，每一次补救都比上一次更贵",
    "对峙让步": "两个人为一件具体的事谁也不让，一方最后让了一步，让的方式说明了一切",
    "追与找": "主角在找一个人或一样东西，每一站都差一点，每一站都多付出一点",
    "身份错位": "有人被当成了别人（或把别人当成了别人），为了不穿帮一路将错就错，越陷越深",
    "一个决定": "全片围绕一个要不要的决定，每一场都给这个决定加一个分量，最后当场定下",
    "倒计时": "有个钟在走（车要开、门要关、人要走），每耽误一次代价都更大",
}

# A view, a question or a social phenomenon is not a story: two people trade opinions and nothing happens (J12).
OPINION_TOPIC_PATTERN = (r"为什么|为啥|凭什么|会不会|该不该|是不是|要不要|值不值|怎么看|如何看待|科普|讲讲|聊聊|说说|"
                         r"观点|看法|现象|越来越|现在的人|现在的年轻人|年轻人都|大家都|[吗呢][？?]?$|[？?]$")
SITUATION_NOTE = ("这个选题是一个看法、一个问题或一种现象，不是一件事：动笔前先把它变成一个处境，写进 strategy.situation——"
                  "谁此刻想要一样具体的东西（want），什么挡着他（obstacle），做不成会丢什么（loss）。看法藏在人物做的事和付的代价里；"
                  "不写两个人各执一词的辩论，不让人物说比喻句、道理句。"
                  "模式铁律里要求的收尾金句、视觉比喻和这条冲突时，以这条为准（知识点可以写成字卡放进 editing_cues，不放进台词）。")


def is_opinion_topic(topic: str) -> bool:
    return bool(re.search(OPINION_TOPIC_PATTERN, (topic or "").strip()))


def draw_story_choices(topic: str, form_id: str, rng: Optional[random.Random] = None) -> Dict[str, Any]:
    """The narrowed menu one blueprint may pick from: a random skeleton, three devices, three reveals, a few endings.

    Each run starts from a clean clone, so variety has to come from the draw itself, not from memory of past runs.
    """
    rng = rng or random.SystemRandom()
    if form_id == "gag":
        return {"ending_shape": rng.sample(sorted(ENDING_SHAPES), 3)}
    t = topic or ""
    devices = [d for d in sorted(STORY_DEVICES) if d != "奇幻来客定规则" or re.search(FANTASTICAL_TOPIC_PATTERN, t)]
    reveals = [r for r in sorted(REVEAL_SHAPES) if r != "早就知道" or re.search(HIDDEN_TOPIC_PATTERN, t)]
    return {
        "skeleton": rng.choice(sorted(SKELETONS)),
        "story_device": rng.sample(devices, 3),
        "reveal_shape": rng.sample(reveals, 3),
        "ending_shape": rng.sample(sorted(ENDING_SHAPES), 2),
    }


def mode_for_draw(mode: "DramaMode", draw: Optional[Dict[str, Any]]) -> "DramaMode":
    """Mode D carries the old-object-callback mould in its tagline, beats and locks: keep it only for 物件回扣."""
    sk = str((draw or {}).get("skeleton") or "")
    if mode.code != "D" or not sk or sk == "物件回扣":
        return mode
    lock = f"本片骨架「{sk}」：{SKELETONS.get(sk, '')}。不靠一件旧物在结尾回来收情绪；`bible.key_props` 只放画面需要的道具。"
    beats = []
    for b in mode.beats:
        if b.name == "道具锚定与藏刀":
            b = BeatTemplate("代价锚定与藏刀", b.ratio_range, "让观众看清主角此刻要什么、做不成会丢什么，用一句轻描淡写的台词精准扎心")
        elif b.name == "双重反转与余韵":
            b = BeatTemplate(b.name, b.ratio_range, "先打破幻想或揭开真相拉回现实，最后一镜停在人物的动作上，无台词（黑底字卡可选，只写进剪辑提示）")
        beats.append(b)
    return replace(
        mode,
        tagline=mode.tagline.replace("核心情感道具贯穿", "一条看得见的代价贯穿"),
        climax_requirement=mode.climax_requirement.replace("+ 核心情感道具特写", "+ 停在人物的一个动作上"),
        beats=beats,
        structural_locks=[lock if "核心情感道具前后强回扣" in x else x for x in mode.structural_locks],
        redteam_attack_angles=[x.replace("核心旧物道具在结尾有没有完成神级回收？", "每一次尝试是不是比上一次代价更大？")
                               for x in mode.redteam_attack_angles],
    )


TRACKS: Dict[str, DramaTrack] = {
    "payoff": DramaTrack(
        id="payoff",
        name="爽感反转赛道",
        en_name="High-Payoff & Twist Track",
        tagline="压委屈弹簧 → 冷静出手/神反转 → 即时打脸反应镜（高完播、高互动、极强爽感）",
        modes=("F", "A", "C"),
        core_engine="反派物理施压 + 主角反转/果断出手 + 当场结果兑现与对方石化/滑跪反应 + 波浪节奏",
    ),
    "emotion": DramaTrack(
        id="emotion",
        name="治愈情感赛道",
        en_name="Healing & Emotional Cinema Track",
        tagline="可爱/荒诞强开钩 → 冷暖情绪落差 → 善意动作或旧物回收温柔一刀（高转发、强共情、零戾气）",
        modes=("B", "D"),
        core_engine="视觉锚点建立 + 委屈/荒诞轻喜铺垫 + 克制留白 + 核心情感信物闭环（严禁打脸爽剧腔）",
    ),
    "knowledge": DramaTrack(
        id="knowledge",
        name="知识科普赛道",
        en_name="Visual Science & Wisdom Track",
        tagline="0秒反常识/数字钩子 → 视觉化具象类比或情景拆解 → 顿悟高潮 + 收藏级尾句（高收藏、高涨粉）",
        modes=("G", "E"),
        core_engine="反常识悬念开局 + 降维视觉类比/双人情景互动 + 顿悟Aha瞬间 + 一句话收藏金句（严禁枯燥念百科）",
    ),
}


MODES: Dict[str, DramaMode] = {
    "A": DramaMode(
        code="A",
        track="payoff",
        name="极速强反转轻喜剧",
        en_name="Rapid-Twist Micro-Comedy",
        tagline="单场景锁定 + 0秒冲突钩子 + 一句一机位、每5-8秒加码 + 尾段惊天反转（卡点、定格留给剪辑）",
        duration_range=(20, 35),
        default_duration=26,
        recommended_aspect="9:16",
        max_scenes=1,
        recommended_characters=(2, 3),
        shot_duration_range=(2.2, 5.0),
        max_cps=5.2,
        visual_style_default="写实电影质感现代都市短剧，35mm/50mm镜头，真实肤质与自然布光，浅景深",
        hook_archetype="0秒反常识画面与台词对撞，或直接抛出现场关系危机/利益冲突",
        climax_requirement="最后15%-25%完成预期违背（视觉揭示/身份反转/态度光速滑跪），并配BGM骤停；Beat Drop、定格是剪辑效果，只写进 bgm_cue / editing_cues，不写进画面",
        ai_friendliness=5,
        keywords=[
            "反转", "搞笑", "职场", "老板", "裁员", "夫妻", "情侣", "相亲", "催婚",
            "亲戚", "炫富", "哭穷", "闺蜜", "兄弟", "婚礼", "火锅", "烧烤", "买单",
            "吐槽", "沙雕", "打脸", "喜剧", "误会", "外卖", "快递", "骑手", "保安", "门卫",
            "物业", "小区", "业主", "房东", "租客", "邻居", "前任", "婆婆", "同事", "面试",
        ],
        beats=[
            BeatTemplate("0秒冲突钩子", (0.0, 0.14), "第1秒直接抛出反常识画面或爆发性冲突台词，禁止寒暄空镜"),
            BeatTemplate("误会/矛盾加码", (0.14, 0.58), "一句台词一个机位、换人说话就切，每5-8秒加一次码（新信息/新要求/第三人插话），台词层层拱火、抬高赌注"),
            BeatTemplate("终极反转揭示", (0.58, 0.80), "一句台词彻底推翻前文认知（关掉画面只听也懂），道具特写只用来佐证，BGM瞬间骤停"),
            BeatTemplate("喜剧核爆与卡点定格", (0.80, 1.0), "角色当场立场反转的大反应，最后一句台词后3秒内收；Beat Drop 与定格写进 bgm_cue"),
        ],
        best_for="起号首选：单场景一致性最高、AI废片率最低，最易打出高完播率与二刷率",
        structural_locks=[
            "单场景死锁（严禁多余转场）：所有动作和对话全部发生在同一空间（skit 形态最多再加一个只为揭示服务的地点），靠换机位推进节奏（双人中景交代位置、单人中近景、指控时近景、插入道具、反应大特写，过肩只是其中一种），将AI换脸换衣穿帮率压到最低。",
            "物理压弹簧（先拱火再掀桌）：中段必须有1个把尴尬/挑衅推到顶点的具体物理动作（如把辞退信/账单啪拍桌上、冷笑抢话），再一秒掀桌反转。",
            "反转必须配「滑跪/石化反应镜」：反转真相亮出那一句后紧接对方的大反应特写（瞳孔地震、手里东西掉了、态度当场一百八十度掉头）；BGM 骤停和定格写进 bgm_cue / editing_cues。",
            "二刷伏笔闭环：第1-2镜的道具或语气里藏1个不起眼的细节，结尾反转时观众回看才拍腿笑出声。",
        ],
        redteam_attack_angles=[
            "刷走党：前3秒是不是还在寒暄铺垫？有没有一眼看懂的冲突或反常识台词？",
            "毒舌编剧：结尾反转是真·预期违背，还是观众第5秒就猜到了？反转后有没有给对方“光速滑跪/石化”的喜剧反应镜？",
            "AI制片人：20-35秒里有没有乱切场景导致换脸？有没有超过5字/秒的拗口长句导致对口型鬼畜？",
        ],
        example_premises=[
            "打工人以为被老板叫进办公室裁员，结果反手递辞职信后老板慌了",
            "相亲对象全程炫富嫌弃我寒酸，买单时才发现整栋楼是我的",
            "夫妻俩互相试探谁藏了私房钱，最后把对方老底全抖出来",
        ],
        default_form="gag",
    ),
    "B": DramaMode(
        code="B",
        track="emotion",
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
        structural_locks=[
            "严禁戾气打脸爽剧腔：治愈萌宠的核心爽点是「被温柔接住的释然与暖流」，严禁写成恶狠狠报复羞辱反派的暴戾爽文！",
            "强视觉配饰防飘移 + 极简台词：主角必须佩戴高辨识度固定配饰（如红围巾/小黄书包/创可贴），每镜复写毛色与配饰；全片至少留 2–3 镜纯眼神/肢体无台词表演，避免3D动物密嘴鬼畜。",
            "冷暖光影情绪弧：出发暖光 → 委屈受挫切冷蓝/阴雨/逆光缩肩低头（具象微表情：耳朵耷拉、眼眶蓄泪）→ 解围瞬间暖金阳光穿透云层。",
            "具象善意动作 + 暖心信物闭环：解围必须落在1个无需多言的具体动作（撑伞/摸头/递热包子/擦掉眼泪），结尾必须给一件温暖视觉信物特写（歪扭画作/糖纸/小纸条）完成催泪余韵。",
        ],
        redteam_attack_angles=[
            "刷走党：第1-3秒主角够不够萌、配饰有没有记忆点？是不是像儿童科普片一样念冗长旁白？",
            "毒舌编剧：委屈低谷是不是光靠嘴说“我好难过”而不是靠动作和光影演出来？结尾是真正戳心的暖心信物闭环，还是硬喊“善良总有回报”的廉价鸡汤？",
            "AI制片人：3D萌宠跨镜头毛色、配饰有没有写死？台词是不是太多导致动物张嘴穿帮？",
        ],
        example_premises=[
            "戴红围巾的小猪打工攒钱给妈妈买生日蛋糕，雨天被嘲笑后被面包店大熊暖心解围",
            "耳朵缺一块的流浪小橘猫每天帮独居老爷爷叼报纸，终于在雪夜有了自己的小窝",
            "背着小黄书包的小狗第一天上学被排挤，用自己画的歪扭小画融化全场",
        ],
    ),
    "C": DramaMode(
        code="C",
        track="payoff",
        name="强人设连载情景喜剧",
        en_name="Character-Driven Episodic Sitcom",
        tagline="极致反差主角人设 + 每5-10秒密集笑点 + 综艺花字吐槽 + 变装/实力反杀爽点",
        duration_range=(75, 150),
        default_duration=105,
        recommended_aspect="16:9",
        max_scenes=4,
        recommended_characters=(2, 4),
        shot_duration_range=(2.2, 5.0),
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
        structural_locks=[
            "3秒反差人设立柱：开场第一句台词和动作必须立刻亮出主角极致反差标签（如东北大花袄姥姥闯巴黎秀场），并配1句毒舌综艺花字内心OS。",
            "高频喜剧包袱密度：75-150秒长情景剧严禁出现超过10秒的无笑点平淡过场！中段每2-3镜必须安排1个错位误会、谐音梗或毒舌吐槽花字。",
            "势利眼压弹簧 + 切镜高燃反杀：反派轻视必须带物理傲慢动作（上下打量、嗤笑拦门）；主角实力/变装反杀严禁一镜拍换装过程（必穿帮），必须用“转身/遮挡切镜”直接亮出惊艳首帧慢镜，紧跟势利眼呆若木鸡震惊反应特写！",
            "波浪节奏与连载钩子：喜剧互怼段用2.0-3.0s快切，高能变装/反杀瞬间用4.0-4.5s慢镜燃曲拉满气场，尾镜留一句能延续到下一集的招牌人设金句。",
        ],
        redteam_attack_angles=[
            "刷走党：前5秒主角人设够不够鲜明好笑？中段有没有连续15秒以上既不好笑又不推进冲突的灌水对话？",
            "毒舌编剧：反杀是不是只靠主角嘴炮大道理，缺少视觉震撼的“变装/硬实力碾压 + 势利眼石化”名场面？",
            "AI制片人：角色超过4人或场景超过4个会导致严重穿帮；变装是不是错误地写成了“当场脱换衣服”？",
        ],
        example_premises=[
            "穿碎花褂的东北姥姥陪孙女逛巴黎高奢店被柜姐翻白眼，反手秀出非遗刺绣惊艳总监",
            "看似社恐的合租程序员室友被前任当众羞辱，一通电话叫来顶级大佬直接反杀",
            "退休广场舞大妈团误闯潮流街舞大赛，用魔性改编直接燃爆全场",
        ],
        default_form="skit",
    ),
    "D": DramaMode(
        code="D",
        track="emotion",
        name="荒诞脑洞+情感一刀短片",
        en_name="Absurd Sci-Fi / Concept Emotional Film",
        tagline="0秒反常开场（荒诞设定或写实人物的反常举动）+ 一本正经里藏现实痛点 + 核心情感道具贯穿 + 双重反转余韵",
        duration_range=(75, 165),
        default_duration=110,
        recommended_aspect="1:1",
        max_scenes=4,
        recommended_characters=(2, 3),
        shot_duration_range=(2.2, 5.0),
        max_cps=4.6,
        visual_style_default="电影胶片质感，低饱和沧桑色调配合局部冷暖反差光，35mm人文写实摄影构图，细腻材质与颗粒感",
        hook_archetype="第1秒用反常的台词或画面抓人：写实日常里闯进一个荒诞设定（来收记忆税的外星人），或写实场景里一个人物做出具体的反常举动（外婆把每个快递纸箱都压平攒在床底）",
        climax_requirement="先在一本正经的幽默对话中藏入现实刀子，结尾通过“现实落差（梦醒或真相揭开）+ 核心情感道具特写”完成双重反转，停在动作上，不用台词总结",
        ai_friendliness=4,
        keywords=[
            "外星人", "科幻", "脑洞", "催泪", "感人", "老人", "留守", "孤独", "亲情",
            "父母", "母亲", "父亲", "爸爸", "妈妈", "我爸", "我妈", "爷爷", "奶奶", "外婆", "姥姥", "独居", "家长会", "回家", "累", "心累", "难过", "委屈", "焦虑", "想哭", "说不上来", "emo", "孤单", "没敢", "不敢告诉", "瞒着", "遗憾", "童年", "人生", "梦想", "时间",
            "平行宇宙", "葬礼", "电影", "哲学", "现实", "扎心",
        ],
        beats=[
            BeatTemplate("反常钩子", (0.0, 0.14), "前3秒抛出反常的台词或画面：荒诞设定，或写实人物一个具体的反常举动"),
            BeatTemplate("黑色幽默推进", (0.14, 0.45), "用一本正经的规则，或人物的执拗、误会、较真，拆解主角的现实处境，笑中带酸"),
            BeatTemplate("道具锚定与藏刀", (0.45, 0.74), "引入一件象征情感寄托的核心道具，通过一句轻描淡写的台词精准扎心"),
            BeatTemplate("双重反转与余韵", (0.74, 1.0), "先打破幻想或揭开真相拉回现实，最后一镜给核心道具的无台词特写，停在动作上（黑底字卡可选，只写进剪辑提示）"),
        ],
        best_for="口碑爆款与参赛赛道：转发率与评论区走心互动最高，极易出圈涨粉",
        structural_locks=[
            "严禁廉价打脸和直白煽情喊口号：不要让角色抱头痛哭喊“亲情无价”！情感一刀必须藏在「一本正经的荒诞对话」与「轻描淡写的克制台词」里，越克制越扎心。",
            "0秒反常开场，两条路二选一：①第一镜把写实的烟火日常和一个荒诞设定并置同框（土灶台边坐着来收记忆税的外星人）；②全片写实，第一镜就是人物一个具体的反常举动或反常台词（外婆把快递纸箱攒满了床底、退休的公交司机每天准点去终点站站一会儿）。选题本身是写实的家庭、老人、亲情、回忆，或用户贴来的写实文案时走②：不要为了满足本条硬塞外星人、回收员、梦境，荒诞感从人物的执拗、误会、较真里来。",
            "核心情感道具前后强回扣：在 `bible.key_props` 锁定1件承载情感的普通旧物（如旧收音机/豁口搪瓷碗/泛黄车票），中段埋下情感牵挂，尾段30%必须再次特写出现并发生微妙异动/亮光完成双重反转。",
            "结尾留白：有幻想段时，幻想段与现实段用明确的光影色温区分；最后一镜是无台词镜头，放慢到 4–5 秒留出沉默，说话镜头照常按台词定长。不用金句或字卡替观众总结（字卡可选，只写进 editing_cues）。",
        ],
        redteam_attack_angles=[
            "刷走党：前3秒是不是在慢吞吞铺垫苦情戏？荒诞脑洞够不够奇特反常识、让人忍不住想知道下一秒发生什么？",
            "毒舌编剧：中段脑洞和尾段情感是不是两张皮？核心旧物道具在结尾有没有完成神级回收？台词有没有落入尴尬的鸡汤说教？",
            "AI制片人：有奇观元素时是不是太杂乱导致画面失真？幻想与现实的色调区分清不清晰？写实题材有没有被硬塞了一个科幻设定？",
        ],
        example_premises=[
            "外星人降落乡下小院高价收购人类记忆，独居老太什么都肯卖，唯独攥着一张褪色车票不松手",
            "城市上线“遗憾典当行”，打工人典当掉所有童年梦想换来体面，最后想赎回时却发现早已被人悄悄买走",
            "AI克隆人替忙碌的儿子回家过年，除夕夜老父亲端出一盘夹生饺子，轻声问它“你冷不冷”",
            "（写实）退休的公交司机每天准点去终点站站一会儿，新来的年轻司机以为他要投诉，跟了他一个礼拜才知道他在等谁",
        ],
        default_form="story",
    ),
    "E": DramaMode(
        code="E",
        track="knowledge",
        name="大佬/导师金句情景短剧",
        en_name="Mentor Wisdom Vignette",
        tagline="0秒直抛硬核反常识金句 + 权威导师带倾听者 + 3-4个生活递进场景 + 每2-3秒一条干货卡点",
        duration_range=(30, 50),
        default_duration=40,
        recommended_aspect="16:9",
        max_scenes=4,
        recommended_characters=(2, 2),
        shot_duration_range=(2.2, 4.5),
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
        structural_locks=[
            "0秒具象数字/场景钩子（拒绝假大空鸡汤）：第1-2镜严禁讲“你要提升格局/学会做人”这种正确废话！必须直接甩带具体数字或具体生活场景的反常识细节（如“饭局敬酒别超3杯”“谈合作谁先报底价谁输”）。",
            "双人情景互动打破口播呆板：严禁导师全程一人对着镜头干念PPT！必须设为“沉稳导师 + 倾听者”边走边聊或茶桌对坐，每2-3镜必须切入倾听者若有所思、微愣点头或停筷反应的镜头，营造“偷听大佬私下指点”的高级窃听感。",
            "场景质感递进：按「日常场景（茶室/餐桌）→ 移动过渡（林荫道/走廊）→ 高阶空间（座驾旁/窗景办公室）」递进，每2.5-4.0秒一条短促干货卡点，绝不拖泥带水。",
            "高收藏级尾句定音：最后一句拔高到通透的人性/边界洞察，用极短、极好记的对称短句收尾，方便观众截图收藏与评论区复述。",
        ],
        redteam_attack_angles=[
            "刷走党：第1秒是真·反常识具体干货，还是满大街都听腻的正确废话？有没有让我立刻想点收藏的句子？",
            "毒舌编剧：是不是变成了“微商老师对着镜头硬背讲义”？有没有倾听者互动与真实生活细节支撑，避免油腻爹味说教？",
            "AI制片人：干货字数塞太满导致每秒超5.5字嘴型崩坏了吗？两个人物的西装/发色跨场景有没有锁死？",
        ],
        example_premises=[
            "高阶饭局上真正懂规矩的人绝不做的3件小事（茶室→走廊→车门递进）",
            "白手起家的大佬在林荫道上告诉年轻人：为什么越爱解释的人越容易被拿捏",
            "谈生意前10分钟看透一个人的3个微细节，听完直接省十年弯路",
        ],
    ),
    "F": DramaMode(
        code="F",
        track="payoff",
        name="沉浸式第一人称抉择POV爽剧",
        en_name="Immersive Choice POV Cinema",
        tagline="0秒开门见山入局 + 纯电影感第一人称POV + 主观发现生活线索 + 即时收割打脸 + 道理全藏画面",
        duration_range=(60, 165),
        default_duration=135,
        recommended_aspect="9:16",
        max_scenes=8,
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
            BeatTemplate("连环抉择与爽感升级", (0.14, 0.72), "每段纯用电影镜头循环：物理压弹簧→主观发现生活线索→果断出手→即时收割+嘲讽者石化打脸反应"),
            BeatTemplate("终极关卡与BGM骤停", (0.72, 0.86), "最高压质疑下做出终极正确抉择，BGM戛然而止蓄力并亮出压倒性成果与对方敬畏反应"),
            BeatTemplate("电影感闭环与无声余韵", (0.86, 1.0), "史诗Beat Drop呈现前后呼应的视觉闭环，仅留一句极克制的留白台词，让观众自己悟出力量"),
        ],
        best_for="超级连载IP首选：纯第一人称POV零主角换脸穿帮，靠主观线索洞察与即时打脸收割给予观众“我很清醒、每次都选对了”的极致代入成就感",
        structural_locks=[
            "纯粹电影感POV（三禁铁律）：禁止穿越/重生开场铺垫（0秒直接活在当下现场）；禁止廉价 `[A]/[B]` 游戏选项弹窗或评级HUD贴纸；不露主角正脸，全靠双手、袖口和道具跃迁消除AI换脸穿帮。",
            "禁止“只播种不收割”（即时兑现 + 嘲讽者打脸反应镜）：每次主角顶着质疑出手后，绝不能直接切走！必须在关键节点紧接「结果具象兑现 + 当年质疑者石化/物品脱手/拍大腿/弯腰敬畏的 Reaction Shot」。",
            "压缩弹簧定律（物理级施压动作）：反派嘲讽不能只客气念台词，必须带1个扎心物理微动作（如顺手拧暗煤油灯、当众把辞职表甩回桌面、傲慢敲平板），先压紧委屈再高弹打脸。",
            "波浪节奏 + 可触摸道具阶层梯：长POV剧严禁每镜千篇一律4.0秒流水账！采用「重场立威 → 快切连击（2.5-3.0s打脸反应）→ 核爆名场面 → 终局静音0.5s+史诗留白」，并用肉眼可见的随身道具阶层梯让观众摸到人生跃迁。",
        ],
        redteam_attack_angles=[
            "刷走党：前3秒是不是还在解释穿越/背景？有没有让人代入“我自己就站在这里被轻视”的真实压迫感？",
            "毒舌编剧：是不是陷入“买完就切下一段”的只播种不收割流水账？每次选对后有没有当场爽到（成果兑现+对方打脸反应）？结尾有没有忍不住说教？",
            "AI制片人：主角有没有不小心露正脸导致跨场景换脸？有没有写廉价游戏UI小字导致AI画面乱码？",
        ],
        example_premises=[
            "1977到2023普通人凭冷静观察抓准8次时代风口，一路走到陆家嘴云端",
            "第一人称体验职场菜鸟3年关键抉择：每次同事偷懒嘲笑时多做一步，逆袭成合伙人",
            "第一人称沉浸体验创业5年避坑实录：从地下室到敲钟的6次生死路口",
        ],
        default_form="story",
    ),
    "G": DramaMode(
        code="G",
        track="knowledge",
        name="视觉化硬核科普短视频",
        en_name="Visual Pop-Science & Explainer Cinema",
        tagline="0秒反常识悬念开钩 + 3D/电影级具象类比奇观 + 三层剥洋葱顿悟(Aha!) + 零乱码收藏金句",
        duration_range=(45, 95),
        default_duration=65,
        recommended_aspect="9:16",
        max_scenes=4,
        recommended_characters=(1, 2),
        shot_duration_range=(2.5, 5.0),
        max_cps=5.2,
        visual_style_default="顶级纪录片与3D微观/微缩视觉奇观融合风格（如Kurzgesagt写实版/BBC微观摄影），高对比电影布光、极致材质细节，9:16竖屏，画面严禁出现乱码小字公式",
        hook_archetype="0秒抛出颠覆常识的反直觉现象、痛点疑问或震撼数字（严禁“今天我们来科普…”课堂腔）",
        climax_requirement="中后段完成1次“原来和我们每天的生活息息相关！”的顿悟反转（Aha Moment），尾镜用一句极易收藏转发的记忆金句干净收尾",
        ai_friendliness=5,
        keywords=[
            "科普", "原理", "为什么", "冷知识", "科学", "揭秘", "机制", "大脑", "多巴胺",
            "物理", "化学", "生物", "人体", "宇宙", "黑洞", "历史真相", "心理学", "经济学",
            "效应", "实验", "真相", "涨知识", "百科", "人工智能",
        ],
        beats=[
            BeatTemplate("0秒反常识悬念钩子", (0.0, 0.16), "第1秒用颠覆直觉的视觉奇观+反常识发问或震撼数字锁住好奇心，严禁课堂开场白"),
            BeatTemplate("生活误区破壁", (0.16, 0.38), "先点破99%人的常见错误直觉，制造认知缺口，拉高“那到底为什么？”的求知欲"),
            BeatTemplate("具象视觉类比拆解", (0.38, 0.76), "把看不见的抽象原理翻译成3D微观/微缩/电影级实体隐喻（如免疫细胞特种兵、大脑老虎机），一镜一奇观讲透本质"),
            BeatTemplate("顿悟反转与收藏定音", (0.76, 1.0), "将硬核原理拉回观众日常切身体验制造“卧槽原来如此”的Aha高潮，BGM骤停接震撼收束金句"),
        ],
        best_for="高完播高收藏长青赛道：不依赖固定真人脸（AI废片率极低），用视觉奇观+降维类比做出“看一遍就懂、忍不住转发收藏”的爆款科普",
        structural_locks=[
            "0秒反常识悬念开钩（严禁课堂腔）：绝对禁止“今天我们来科普/了解一下…”！Shot 1 必须直抛反常识疑问、惊人数字或日常切身现象（如“为什么飞机舷窗底下永远有个小针孔？”“其实你每天都在被大脑的假奖赏骗走3小时”）。",
            "一镜一具象视觉类比（严禁抽象干念百科）：绝不能让画面沦为“主持人干巴巴站着说话”或无意义空镜！每个核心原理必须翻译为肉眼可见的电影级/3D微缩实体隐喻（例：复利=滚落雪山碾碎摩天楼的巨型雪球；多巴胺=不断加注的霓虹老虎机）。",
            "三层剥洋葱顿悟（Aha Moment）：遵循「颠覆误区 → 拆解底层机制 → 反转回扣观众现实生活」，必须在70%–85%处给出一个让观众拍案“原来如此！”的认知翻转。",
            "AI零乱码护栏 + 收藏级尾句：严禁在 `image_prompt` 里要求AI生成公式、密密麻麻的数据图表或中文标注（全部标明由剪映后期加极简大字贴片）；最后一镜必须用1句极凝练、适合截图收藏/转发的记忆锚点句收尾。",
        ],
        redteam_attack_angles=[
            "刷走党：第1-3秒有没有打破我的常识让我停下来？是不是一股浓浓的念维基百科/老师讲课味？",
            "毒舌编剧：原理讲透了吗，还是堆了一堆听不懂的专业术语？中后段有没有“原来和我每天做的事有关！”的顿悟爽感？",
            "AI制片人：画面是不是把抽象概念直接塞进Prompt（导致AI乱画）而没转成具象隐喻？有没有强求AI画公式图表文字导致乱码废片？",
        ],
        example_premises=[
            "为什么你明知熬夜伤身却死活放不下手机？用3D微观拆解大脑里的“报复性多巴胺陷阱”",
            "为什么飞机窗户底下永远留着一个小针孔？30000英尺高空如果堵住它会发生什么",
            "为什么越害怕犯错的人反而越容易出丑？用电影级类比讲透心理学“白熊效应”与破局法",
        ],
    ),
}


TARGET_TOOLS: Dict[str, ToolProfile] = {
    "seedance": ToolProfile(
        id="seedance",
        name="即梦 Seedance 2.5",
        max_clip_seconds=30,
        native_audio_lipsync=True,
        preferred_prompt_lang="zh",
        prompt_tips=[
            "一次生成一段 4–30 秒（建议 ≤15 秒）的多镜头视频，段内可切镜、换景别，原生台词与口型同步。",
            "角色和场景用参考图锁定（prompt 里写 {{别名}}），正文不再复写外貌服装；一段只挂一张场景图。",
            "prompt 里写明“语速偏快，约日常说话的1.4倍”，实测出片约 5.2–5.6 字/秒；计时按 4.4 字/秒留余量。BGM 和字幕在成片阶段加，不进视频 prompt。",
        ],
        speech_cps=4.4,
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
            "强于超现实奇观、3D微观科普隐喻与电影感空镜，人物密集对口型建议搭配独立TTS+口型工具或改用画外音+特写反应。",
        ],
    ),
}


def get_track(track_id: str) -> DramaTrack:
    key = (track_id or "").strip().lower()
    if key not in TRACKS:
        valid = ", ".join(TRACKS.keys())
        raise ValueError(f"Unsupported track '{track_id}'. Valid tracks: {valid}")
    return TRACKS[key]


def get_mode(code: str) -> DramaMode:
    key = (code or "A").strip().upper()
    if key not in MODES:
        valid = ", ".join(sorted(MODES.keys()))
        raise ValueError(f"Unsupported mode '{code}'. Valid modes: {valid}")
    return MODES[key]


def get_form(form_id: str) -> StoryForm:
    key = (form_id or "").strip().lower()
    if key not in FORMS:
        raise ValueError(f"Unsupported form '{form_id}'. Valid forms: {', '.join(FORMS)}")
    return FORMS[key]


def get_tool(tool_id: str) -> ToolProfile:
    key = (tool_id or "seedance").strip().lower()
    if key not in TARGET_TOOLS:
        valid = ", ".join(sorted(TARGET_TOOLS.keys()))
        raise ValueError(f"Unsupported target tool '{tool_id}'. Valid tools: {valid}")
    return TARGET_TOOLS[key]


# Where a story happens is not what it is about: these words never decide the mode on their own.
SCENE_WORDS = frozenset({"小区", "婚礼", "火锅", "烧烤", "合租", "葬礼", "回家", "外卖", "快递", "日常"})
# B is a pet / 3D cartoon drama: without one of these, a 孩子 or a 委屈 is not a B topic.
_B_CORE_RE = re.compile(r"萌宠|宠物|小猪|小猫|小狗|小兔|动物|猫咪|狗狗|动漫|动画|3D|三维|卡通|漫剧", re.IGNORECASE)
_GENRE_RE = re.compile(r"悬疑|惊悚|恐怖|推理|犯罪|烧脑|诡异|灵异|密室|细思极恐|细思恐极|毛骨悚然")
# a time of night, a season of life or a dated memory: a mood or a memory, told as a story
_MOOD_RE = re.compile(r"凌晨|深夜|半夜|夜里|黄昏|傍晚|雨夜|下雨天|冬夜|那年|小时候|(?:19|20)\d\d年")
_NOUN_PHRASE_RE = re.compile(r"[\u4e00-\u9fff]{2,8}的[\u4e00-\u9fff]{1,6}")
_CONFLICT_RE = re.compile(r"吵|骂|抢|偷|骗|被|不|没|非要|居然|竟然|结果|反转|翻车|尴尬|社死")


_SOCIAL_RE = re.compile(r"现在的人|现在人|年轻人|中年人|老年人|打工人|上班族|大家|人们|很多人|有些人|父母|家长|孩子们|[0-9零〇一二三四五六七八九]0后|女生|男生|夫妻|婚姻|结婚|生孩子|躺平|内卷|体面|社交|朋友")
_SCIENCE_RE = re.compile(r"原理|科普|身体|大脑|细胞|多巴胺|激素|基因|进化|物理|化学|宇宙|地球|病毒|细菌|血糖|睡眠|熬夜|营养|器官|神经|分子|为什么会[^不]")


def _route_by_shape(topic: str, scores: Dict[str, Tuple[int, List[str]]]) -> Tuple[str, str, str, str]:
    """(mode, form, reason, tone_note) when the topic's shape decides before any keyword count; ("", …) otherwise."""
    t = (topic or "").strip()
    if is_opinion_topic(t) and _SOCIAL_RE.search(t) and not _SCIENCE_RE.search(t):
        # "why do people now …" is about how people live, not how the body or the world works: a situation, not a lecture
        return ("D", "story", "选题是一个关于人怎么过日子的看法或现象（不是身体、自然的原理）：写成一个人此刻的写实处境，不写科普。",
                "写实处境剧：不写科普金句、不做视觉比喻拆解、不收在道理上；看法藏在人物付的代价里。")
    if any(scores[c][0] for c in ("G", "E", "F")):  # an explicit 科普 / 认知 / 人生模拟 ask wins
        return "", "", "", ""
    if _GENRE_RE.search(t):
        return ("A", "skit", f"点名要{_GENRE_RE.search(t).group(0)}：用 A 的强反转引擎写成 skit。",
                "这是类型片，不是喜剧：不写包袱，不要笑点，紧张感和最后的反转是全部的回报。")
    chars = re.sub(r"\s", "", t)
    clauses = [x for x in re.split(r"[，。！？,.!?；;…]", chars) if x]
    if len(chars) >= 40 and "我" in chars and len(clauses) >= 4:
        return "D", "story", "贴进来的是一段第一人称的经历：照着它写成写实 story，不改成段子。", ""
    loud = scores["A"][0] + scores["C"][0]
    if not loud and not _CONFLICT_RE.search(t) and (_MOOD_RE.search(t) or _NOUN_PHRASE_RE.fullmatch(chars)):
        return "D", "story", "选题是一个时刻、一个地方或一件旧物，没有现成的冲突：写成写实 story，冲突从人物身上找。", ""
    return "", "", "", ""


def recommend_mode(topic: str) -> Dict:
    """Recommend the best-fitting mode across all 3 tracks (A-G) while surfacing the full selector menu."""
    text = (topic or "").lower()
    scores: Dict[str, Tuple[int, List[str]]] = {}
    for code, mode in MODES.items():
        matched = [kw for kw in mode.keywords if kw.lower() in text and kw not in SCENE_WORDS]
        if code == "B" and not _B_CORE_RE.search(topic or ""):
            matched = []
        scores[code] = (len(matched), matched)
    shape_mode, shape_form, shape_reason, tone_note = _route_by_shape(topic, scores)

    # Balanced tie-breaking: A (quickest twist) > F (flagship POV) > G (pop science) > D > E > B > C
    priority = {"A": 7, "F": 6, "G": 5, "D": 4, "E": 3, "B": 2, "C": 1}
    best_code = max(
        MODES.keys(),
        key=lambda c: (scores[c][0], priority[c]),
    )
    if shape_mode:
        best_code = shape_mode
    best_mode = MODES[best_code]
    best_track = TRACKS[best_mode.track]
    matched_kws = scores[best_code][1]
    # No keyword is not a reason to ask: the caller picks from the menu by what the topic is about.
    needs_user_choice = False

    reason = shape_reason or (
        f"话题命中【{best_track.name}】模式 {best_code}（{best_mode.name}）核心关键词：{', '.join(matched_kws)}。"
        if matched_kws
        else "没有命中关键词，这只是兜底默认：按选题本身判断——一个梗用 A·gag，能一路加码的冲突用 A/C·skit，"
             "一种情绪、一段经历、一个人的处境用 D/B·story，“为什么”用 G。"
    )
    form_id = shape_form or (best_mode.default_form if matched_kws else "")
    form_obj = FORMS.get(form_id)
    return {
        "recommended_track": best_track.id,
        "track_name": best_track.name,
        "recommended_mode": best_code,
        "mode_name": best_mode.name,
        "default_duration": (gag_target_for(topic) if form_id == "gag" else form_obj.default_duration) if form_obj else best_mode.default_duration,
        "recommended_form": form_id,
        "keyword_match": bool(matched_kws),
        "decided_by": "shape" if shape_mode else ("keywords" if matched_kws else "fallback"),
        "tone_note": tone_note,
        "situation_note": SITUATION_NOTE if is_opinion_topic(topic) else "",
        "recommended_aspect": best_mode.recommended_aspect,
        "matched_keywords": matched_kws,
        "needs_user_choice": needs_user_choice,
        "reason": reason,
        "tracks_menu": [
            {
                "track": tid,
                "name": tr.name,
                "tagline": tr.tagline,
                "modes": [
                    {
                        "mode": mc,
                        "name": MODES[mc].name,
                        "duration_sec": MODES[mc].default_duration,
                        "aspect": MODES[mc].recommended_aspect,
                        "best_for": MODES[mc].best_for,
                    }
                    for mc in tr.modes
                ],
            }
            for tid, tr in TRACKS.items()
        ],
        "alternatives": [
            {
                "mode": c,
                "track": MODES[c].track,
                "name": MODES[c].name,
                "matched_keywords": scores[c][1],
            }
            for c in sorted(MODES.keys())
            if c != best_code
        ],
    }
