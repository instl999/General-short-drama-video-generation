---
name: drama
description: Turn a rough topic, a mood, a news line, or pasted copy/script into a finished AI short-drama script that is ready to feed into 即梦 Seedance 2.5 (also exports Kling/Veo/Sora prompts). Use when the user types /drama <topic>, or gives a rough idea, premise, one-liner or a block of copy and wants a short drama / 短剧 / 爽剧 / 反转剧 / 治愈短片 / 科普短剧 script written. Picks one of the 7 tuned modes (A–G) and a length form (gag / skit / story) from pov-drama-forge, writes the script with two built-in red-team rewrite rounds, checks it, and exports a 即梦 project folder whose shots/E01.md sections are paste-ready multi-shot video prompts.
---

# /drama：一句话选题（或一段文案）→ 可直接出片的 AI 短剧剧本

输入（`$ARGUMENTS`）可以是两三个词、一种情绪、一条新闻、一句中英混杂的吐槽，也可以是一整段文案或粗剧本。输出是 `output/<YYYY-MM-DD>-<短名>/`：剧本 JSON、审稿本、导出文件，以及 `jimeng/` 即梦项目（分镜里每个 `## S01` 小节就是提交给 Seedance 2.5 的视频 prompt）。

所有命令在仓库根目录运行，零依赖（Python 3.9+ 标准库），不用 pip 安装。每条 Bash 命令以 `export PYTHONPATH=src &&` 开头，然后 `python3 -m drama_forge …`。下面 `<选题>` 一律是用户原话，一个字不改（它决定暂存目录）。

不花积分：这个技能只写文字，不运行 `jimeng-novel` 的任何命令。

## 0. 环境自检 + 开暂存目录

```bash
export PYTHONPATH=src && python3 -m drama_forge doctor
export PYTHONPATH=src && python3 -m drama_forge work start --topic '<选题>'
```

- `doctor` 有 `FAIL` 就停下，把那几行原样告诉用户。
- `work start` 返回暂存目录 `work_dir`（`output/.work-<key>/`），后面所有文件都写在里面；自己的临时脚本放 `work_dir/tmp/`（收尾时自动删掉）。
- 返回 `"rephrase": true`：上一次在这个选题上中途停了（报错、拒写、内容安全拦截都算）。这一次先换一种说法重写选题——保留故事核心，写得更具体、更日常，不渲染痛苦（不写自伤、自杀、虐待、死亡过程的细节；“独居老人”可以写成“一个人住的老人怎么过完一个周三”，主角仍是老人自己）——再从第 1 步来过，并记下你换的说法：
  `export PYTHONPATH=src && python3 -m drama_forge work note --topic '<选题>' --note '改写为：<新说法>'`
- 返回 `"status": "give_up"`（退出码 3）：两次都失败了，暂存目录已删。停下，告诉用户：失败在哪一步、`reason` 里的原话、你换过的说法。不交半份剧本，不说“基本完成”。
- 任何一步失败（命令报错、改了 3 轮还过不了检查），或者写作中途被打断（拒写、内容安全拦截）而你还能继续操作：命令报错先读报错、修一次再跑；还不行、或是被打断，就
  `export PYTHONPATH=src && python3 -m drama_forge work abort --topic '<选题>' --reason '<失败在哪、原话报错>'`
  abort 会删掉这次的半成品，但**记住次数**。然后**马上**再跑一次 `work start`：它返回 `"rephrase": true`，照上面换说法、记 note、从第 1 步重来（同一次对话里重试一次，不要等用户再发一遍）。第二次又失败：再 abort，再 `work start`，这次返回 `give_up`，照上面告诉用户。
- 进程整个死掉、来不及 abort 也没关系：下一次 `/drama` 同一个选题时 `work start` 会自己数到这是第几次。

- 选题里有引号、撇号、换行（用户贴的整段文案常有）时，**在 `work start` 之前**用 Write 工具把原文一字不改存进 `output/.topics/<短名>.txt`，之后 `recommend`、`work`、`blueprint` 都用 `--topic-file output/.topics/<短名>.txt` 代替 `--topic '…'`，命令就不会被引号弄断。

## 1. 读懂输入，定角度、模式和片长

**先写一句角度**（最后回复里也要原样给用户）：「你给的是 ___；我抓的是 ___（谁、想要什么、卡在哪）」。选题里点到的那个人 / 物 / 情绪必须站在故事正中，不能换成一个更好写的邻居题材：“独居老人”就得是老人自己的戏，不是孙子的戏；“豆浆”就得是那杯豆浆的戏；“验房师”就得用验房这门手艺推动剧情。

按输入类型处理：
- **两三个词 / 一种情绪 / 没有冲突的日常**：从选题里找人和他想要的东西，冲突从这个东西身上长出来，不要外加一个骗局或陌生人闯入来凑冲突。情绪类多半是 story。
- **新闻句**：抓事件里最小的一个人的一个瞬间，不复述新闻，不写真实单位和真名。
- **冷门职业**：先列 3 个只有这行人才知道的具体细节（工具、行话、规矩），剧情至少靠其中两个推动。
- **中英混杂、口语、错字**：照用户的意思理解，不纠正；台词可以保留这种说法（中英夹杂的职场腔就照写，英文单词按 1.5 个字计时）。
- **整段文案 / 粗剧本 / 小说片段**：这是改编，不是另写。保留原来的人物、事件和关键台词的意思，压到片长形态里，删掉旁白式交代；原文有的反转就用原文的。

**写不好就别硬写**：如果守住选题核心就找不到“开场一个冲突 + 至少一次转折”的拍法（或者选题要写真实名人、已有 IP、违规内容），不要交一个弱剧本，也不要偷偷换题。`work abort` 写明原因，然后回复用户：为什么这个说法拍不好（一两句），再给 2–3 个能拍好的角度（每个一句话，标明会是哪种模式和片长），请用户挑一个。

```bash
export PYTHONPATH=src && python3 -m drama_forge recommend --topic '<选题>' --json   # 或 --topic-file output/.topics/<短名>.txt
```

看 `decided_by`：`shape`（按选题的形状定的：点名要悬疑类型片 → A·skit；整段第一人称经历 → D·story；一个时刻、一个地方、一件旧物、没有现成冲突 → D·story）和 `keywords` 直接照用它的 `recommended_mode` 和 `recommended_form`（`recommended_form` 为空时按下面「片长形态」自己定）；`fallback` 时它只是兜底默认（总是 A、不给片长形态），按下表自己判断，不要问用户。`tone_note` 不为空时照它写（例如悬疑不是喜剧：不写包袱），blueprint 会把它放进提示。场景词（小区、婚礼、合租、火锅）不决定模式，“孩子”也不等于 B：B 只给萌宠、3D、动画。

`situation_note` 不为空时，选题是一个看法、一个问题或一种现象（“为什么年轻人不爱接电话”“该不该存钱”），不是一件事。动笔前先把它变成一个处境，写进 `strategy.situation`：`want` 谁此刻想要一样具体的东西，`obstacle` 什么挡着他，`loss` 做不成会丢什么（lint 报 `OPINION_NO_SITUATION`）。看法藏在人物做的事和付的代价里：不写两个人轮流摆观点（第二轮盲测垫底的就是这样一场辩论），不让人物说比喻句、道理句。科普模式 G 也一样：先有一件正在发生的事，知识从这件事里漏出来。

| 模式 | 什么时候用 | 画幅 |
|---|---|---|
| A 极速强反转轻喜剧 | 单场景误会、身份或立场反转、职场/家庭/相亲冲突 | 9:16 |
| C 强人设连载情景喜剧 | 反差人设主角（姥姥闯秀场），连载 IP | 16:9 |
| F 第一人称抉择 POV 爽剧 | 一路被看不起、一路选对、跨年代逆袭 | 9:16 |
| B 3D 治愈萌宠漫剧 | 小动物、3D/动画、善意、委屈后被温柔接住（只有“孩子”不算） | 9:16 |
| D 荒诞脑洞 + 情感一刀 | 一种情绪、一段关系、孤独遗憾、写实的家庭亲情和回忆文案；要么一个荒诞设定包着真情，要么全片写实、靠人物的反常举动开场（写实题材走这条，不硬塞科幻） | 1:1 |
| G 视觉化硬核科普 | “为什么……”、冷知识、原理 | 9:16 |
| E 导师金句情景短剧 | 人情世故、商业认知、饭局规矩 | 16:9 |

片长形态（`--form`，从参考爆款实测：短的是 13–35 秒的反转段子，长的是 75–200 秒的故事片，中间 55–75 秒是对白最密的情景短剧）：
- `gag` 段子 15–35s：笑点或爽点是**一次**反转。大多数“一个误会 / 一个身份 / 一句话翻盘”的选题是 gag，不要为了长而拉成 skit。
- `skit` 情景短剧 50–75s：只有当你能在骨架里列出 **5 个以上各不相同的转折**（新信息、新要求、立场翻转）时才用；列不出就是 gag。
- `story` 故事短片 75–200s：一种情绪、一段经历、一个人的处境或变化。

用户说了“段子 / 短一点 / 30 秒”用 gag；说了“剧情 / 故事 / 一分钟以上”用 skit 或 story；用户提到时长、画幅、真人/3D/动漫、目标工具时照用户的来（`--duration` `--aspect` `--tool`，`--extra` 写风格等额外要求）。

## 2. 出蓝图

```bash
export PYTHONPATH=src && python3 -m drama_forge blueprint --topic '<选题>' --mode <A-G> --form <gag|skit|story> --tool seedance --out <work_dir>/blueprint.json
```

每次出蓝图都会随机抽一次（`skeleton.strategy.draw`）：情景短剧和故事片抽一个**骨架**（物件回扣 / 交易谈判 / 连环出事 / 对峙让步 / 追与找 / 身份错位 / 一个决定 / 倒计时）、3 个故事装置、3 个情绪落点、2 种结尾；段子抽 3 种结尾。只从抽到的里选（lint 报 `OFF_DRAW`），不要为了换到顺手的那个重新出蓝图：第二轮盲测九个故事有七个是“一件带数字的旧物、中间丢了、结尾回来”，五个用了同一个装置和落点，抽签就是为了不让每条都长一个样。`draw` 原样留在 script.json 里。

读 `system_prompt`、`task_prompt`、`skeleton`、`constraints`（`recommendation_context` 只是菜单，可以跳过）：那里是这个模式的结构铁律、片长形态、转折引擎和「出片工程规范」。模式铁律和片长形态冲突时以片长形态为准。同类示范：`examples/layoff_twist_demo.json`（模式 A · gag）、`examples/life_sim_1977_2023_demo.json`（模式 F）。`blueprint.json` 留在最终目录里，记录用的是哪版提示。

## 3. 写剧本（内置两轮正反对抗，不要等用户要求）

按 `system_prompt` 当编剧，用 `skeleton` 的结构写 `<work_dir>/script.json`：

1. **三条骨架**：在 `strategy.skeleton_options` 写 3 条一行骨架（谁想要什么 → 怎么越来越糟 → 转在哪 → 停在哪个画面），用 3 个**不同**的转折引擎；挑最贴这个选题的一条，引擎名写进 `strategy.engine`。“被指责的人原来是某某的谁 → 指责者求饶 → 第三人‘合着……’吐槽”是这个生成器最容易写出的套路，选题不是关于身份时不要用。
   情景短剧和故事片先把抽到的骨架写进 `strategy.skeleton`（三条 skeleton_options 都在这个骨架里换引擎），再从抽到的 3 个里定**故事装置**（整部片靠什么往前走），写进 `strategy.story_device`。“一本正经的奇幻办事员拿着规定上门、最后把规定弯一下”是这个生成器写悲伤题材的默认套路，选题本身不是脑洞、科幻时不要用（lint 报 `RULE_CLERK_DEVICE`）。
   情景短剧和故事片同时从抽到的 3 个里定**情绪落点**（最后那一下靠什么打动人），写进 `strategy.reveal_shape`。第二轮盲测七个故事有六个落在“原来对方早就知道、一直在默默为你做”，评委一眼看出是同一个套路；选题本身不是“瞒着、不敢说”时不要用“早就知道”（lint 报 `HIDDEN_CARE_REVEAL`），让主角自己完成最后那一下。
   再从抽到的结尾里选一种，写进 `strategy.ending_shape`。盲测里评委靠这几样 100% 认出了机器稿，动笔时就避开：惯用人名（老周、小周、林夏、刘姐……，能用身份叫就用身份）；结尾原样搬回开头那句、或以“嗯，”开头；句句感叹号；反转交给一段无声画面（关掉画面只听台词也要听得懂）；每条段子都凑到 25–30 秒；金句式台词和文艺旁白；“奇幻办事员拿着规定上门”和“电话那头说别挂”这两个现成结构。
   **段子（gag）多一步：三个前提让冷读者挑。** 三条骨架各写成两行：开头那句台词 + 最后那句台词。用 Agent 工具开一个全新的子代理，提示里只放这三组（标成甲乙丙，不给选题、不给你的偏好），问它：只听这两句，哪一组最想看完、哪一组的最后一句最狠、哪一组开头就猜得到结尾。用它说“最想看完”的那组；那组如果同时被它说成“开头就猜得到结尾”，改用另外两组里它最想看完的。选中的两句可以为了字数（单句 ≤ 14 字）、口语再修，意思不变。把三组和它的回答写进 `production_notes.premise_pick`。
   段子的硬规矩（冷听门会查，lint 查得到的会先报）：一条线；30 秒内最多三个人开口（`GAG_TOO_MANY_SPEAKERS`）；最后一句是全片最重的一下，并且把开头五秒里的一个词、一个数字或一件事翻回来（盲测前四名都是这样：开头“扣四百”→结尾“算您四百”）；不停在没人回答的问题上（`GAG_ENDS_ON_QUESTION`）；后一下不能比前一下弱；三连的第三个必须最狠，三个一样重就删成两个。
   故事片和情景短剧：至少两次有一股力量（一个人、一条规定、一个处境）把主角往回推，主角每次换一种办法；开头十五秒不讲规则、不交代设定，先出事，规则在冲突里顺带说出来。
   **要输得起**：全片前五分之一，观众就要从台词里知道做不成会丢什么，丢的东西要真疼（钱、工作、一个人、一次机会、脸面），不是“有点遗憾”；之后每一次尝试都比上一次付出更多（花的钱更多、说出口的更难、赌上的更大），不是同一招换个说法。
   **台词说给房间里的人听**：不念眼前人人都看得见的事（“缸子倒了！本子湿了！”），不对物件、宠物、自己自言自语交代信息（“第三十一天，又卡在这一句”），画外旁白不运送事实。观众要知道的事，让一个不知道的人来问，或者从冲突里漏出来。
   **观众会说出口的漏洞先堵上**：写完问一句“这里有什么在现实里不会发生”（司机认不出女儿的声音、公司让老板亲手递奖金、两个人在医院走廊大声吵四分钟没人管）。谁都会问的，要么改掉，要么在台词里给一个理由。
2. **初稿**：钩子、转折清单、反转/情绪/顿悟点，再写镜头。
3. **第 1 轮反方**（刷走党观众 + 毒舌总编剧）：用模式的 `redteam_attack_angles` 狠批前 3 秒、爽点兑现、节奏流水账、说教味、是不是又写成了默认套路；当场改。
4. **第 2 轮反方**（毒舌总编剧 + AI 制片人）：把每句台词按 1.4 倍语速念出声，像不像真人说话、人物有没有各自的说话方式；查跨镜换脸换衣、画内文字、伏笔回收、机位是不是每场一个拍法、`segments` 分段；再改。
5. 两轮真实的 attack / fix 写进 `production_notes.redteam_revisions`。

最容易漏的几条（出片工程规范里有全文）：
- **一句台词一个机位**，换人说话就切；台词字数 ≈ 镜头秒数 × 4.4（只数汉字和数字，标点不算；英文单词约 1.5 字），单句 ≤ 14 字，口语短句。参考爆款每分钟说 164–304 字（段子中位约 210；情景短剧 lint 下限 200，参考爆款 240–340；故事片 130–190）。
- **第 1 秒就有人开口**，7 秒内冲突亮出来。无台词镜头只留给反应、揭示和关键物件，占 10–25%（低于 8% lint 报 `AUDIO_BREATHING_DEFICIT`）。反应镜的动作用这些词之一写，lint 才认得出是反应：愣住、僵住、瞪大、倒吸一口气、后退半步、猛地抬头、手一顿、捂住嘴、笑出声、嘴张开、跌坐、脸色一变。
- **机位换着用**：每场先一个中景交代谁在哪；对话中近景，指控近景，最高点一个大特写（普通特写不限）；说到的东西切插入镜；反应用大而清楚的动作；过肩只是其中一种，同一种机位不超过 1/3。段子和情景短剧最后一句后 3 秒内结束；故事片可以停在一个物件或动作上 3–5 秒。不以全景收。
- 一个 scene = 一个物理地点；每个 scene 写 `ambience`（室内外、时段、天气）和 `sound_bed`（持续底噪）。同一地点、不同时段（深夜 / 清晨）分成两个 scene，两个 scene 的 `layout` 一字不差地写成同一段，两张场景图才像同一个房间。
  - scene 的 `name` 不带括号（「深夜出租屋」，不写「出租屋（深夜）」：括号在导出时会被去掉，两个 scene 就撞名）。时段只分日 / 夜：「傍晚、黄昏」算日，写了「夜、晚上、凌晨」才算夜。同一时段里灯光变了（停电、关灯），仍是同一个 scene，把变化写进镜头的 visual_action。
  - `ambience` 每段都会原样进 prompt：只写全场不变的（室内外、时段、天气）；停电、开灯这类中途变化写进镜头的 visual_action 和段的 mood。
  - `layout` 会原样进**空场景**参考图：只写空房间的结构和陈设，不写人（「坐满同事」「几位乘客」会被 lint 报 `SCENE_LAYOUT_HAS_PEOPLE`）。人写进镜头。
  - `key_props` 的外观只会进那些在 visual_action / 台词里写出它名字（或名字后两个字，如「玻璃糖罐」→「糖罐」）的段；前面挨着另一个颜色/材质词的不算（「黑色手机」不是「粉壳旧手机」）。镜头里另有叫法的，写进 `aliases`（`["红本子"]`）。一次都没写到会报 `PROP_NEVER_NAMED`。
  - 道具 `appearance` 只写不变的样子；“空着、塞满、露出一角、里面装着”这类会变的状态每段都会原样进 prompt，反转前就露馅（lint 报 `PROP_STATE_IN_APPEARANCE`）。状态写进当镜的 visual_action；或者写 `appearance_by_shot: [{"from_shot": 6, "appearance": "袋口摊开的…"}]`，从第 6 镜所在的段起换成新样子。
- 会说话的动物（八哥、猫）在角色里写 `"kind": "animal"`：它的参考图用动物三视图，说话时写“嘴一张一合”，不写嘴唇。名字里带“猫”的人写 `"kind": "human"`。
- 每个角色写 `voice_brief`（≤12 字）和 `ref`（第一人称主角、群像、只出声的角色为 false；只出声的再加 `"offscreen": true`，它不需要外貌和服装锁；`ref: false` 的角色不画参考图，不用写 `reference_image_prompt`）。角色 `name` 用 2–4 字的称呼（妈妈，不是妈：一个字的名字 lint 认不出，报 `CHAR_NAME_TOO_SHORT`）。`image_prompt` / `video_prompt` 只进 `prompts.txt` 给别的工具用，即梦 prompt 只用 `visual_action`；用 `patch` 改 `visual_action` 时，这两个字段里原样引用的旧动作会一起换掉。`dialogue_tone` 里也不用他/她。`voice_brief` 只写音色（“沙哑中年男声”），不写性格：它会出现在每段这个人的第一句台词前。`dialogue_tone` 不要重复 `voice_brief` 里已有的词，写成形容词短语（“不耐烦”“压低声音”），导出时会套进“用___的语气”，所以不写“平平淡淡地宣布”这种动词短语。
- 声音从手机、对讲机、广播里出来：镜头写 `voice_source`（如“老刘胸前的对讲机”），说话人不放进本镜 `characters`。
- `visual_action` 写位置、绝对朝向、视线落点（看向本镜里的人用名字；看向不在本镜的人写“画面左侧 / 门口方向”）和一个主动作；不复写外貌；不用中文引号；不写“0.5秒变脸”；不用他/她/对方；不点名本镜 `characters` 以外的人。BGM骤停 / Beat Drop / 定格只写进 `bgm_cue` 和 `editing_cues`，也不要写进 `mood` 和 `camera_movement`。
- `segments` 覆盖每个镜头一次：4–15 秒，镜头数 ≤ 段秒数 ÷ 2.2（15 秒最多 6 个），一个机位最多一句；钩子、反转各自成段，揭示和第一反应同段；段子的反转、反应和收尾可以并在同一个“爆”段（收尾不够 4 秒就不单独成段）。`tier` 按段的作用写：蓄（铺垫、交代处境）/ 推（加码、冲突升级，钩子段也算推）/ 爆（反转或情绪爆点，导出时要求反应演大）/ 收（反转后的收尾）；反转那段写 爆。
- 不写真实名人、公众人物、已有 IP 角色；不写涉及未成年人的性化内容、露骨色情、虐杀过程、伪造官方证件、涉政敏感内容。

- 段的 `mood` 会原样进视频 prompt（人名会换成参考图绑定）：只写光影、氛围和表演强度，不写“声音全停”“静音”这类会让模型把台词也去掉的话。
- 写完通读一遍，只看台词和动作，查前后矛盾：人此刻在哪、谁已经知道什么、东西在谁手里。lint 查不出剧情不连贯。
- 再只读台词、不看动作读一遍（盲测评委就是这样看的）：每句是谁对谁说、声音从哪儿来，第一次出现就要从台词里听得出；每一句都接得上前一句；谁做了什么从头到尾一致。两轮盲测排在倒数的段子，全是这一遍没过：画外声音不知道是谁，前后说法打架。

## 4. 质检到过

```bash
export PYTHONPATH=src && python3 -m drama_forge retime <work_dir>/script.json --auto-fit --tighten --in-place
export PYTHONPATH=src && python3 -m drama_forge lint <work_dir>/script.json
```

`--tighten` 把每个说话镜头设成它的台词按 4.4 字/秒刚好念完的长度（0.1 秒精度，至少 2.2 秒或模式的最短镜头时长，取大的；无台词镜头不足 2.2 秒的补到 2.2 秒，更长的保持你写的长度，所以模式 D 4–5 秒的收尾镜不会被压短；故事片每句多留 0.5 秒气口），并把 `meta.target_duration_sec` 改成实际时长，镜头长短跟着台词走。改到 `PASS`、0 error、分数 ≥ 95，且没有 `SEGMENT_*`、`LOW_DIALOGUE_DENSITY`、`SAME_SETUP_OVERUSE`、`SILENT_OPENING`、`MISSING_SKELETON_OPTIONS`、`CLICHE_ENDING`、`STOCK_NAME`、`SHOUTY_LINES`、`MISSING_ENDING_SHAPE`、`SOFT_EN_ENDING`、`SILENT_STRETCH`、`MISSING_STORY_DEVICE`、`RULE_CLERK_DEVICE`、`MISSING_REVEAL_SHAPE`、`HIDDEN_CARE_REVEAL`、`CHAR_NAME_TOO_SHORT`、`MISSING_CLIMAX_AUDIO_CUE`、`PROP_STATE_IN_APPEARANCE`、`PROP_NEVER_NAMED`、`GAG_TOO_MANY_SPEAKERS`、`GAG_ENDS_ON_QUESTION`、`OFF_DRAW`、`OPINION_NO_SITUATION` 和即梦相关的警告（`QUOTE_IN_ACTION`、`TIMECODE_IN_ACTION`、`PRONOUN_IN_ACTION`、`OFFSCREEN_NAME_IN_ACTION`、`SPEECH_RATE_FOR_TOOL` 等）。lint 的指标行里有台词密度和即梦导出后的真实总时长。局部修改用 `python3 -m drama_forge patch … --shot N --set '{…}' --in-place`，或直接编辑 JSON；改了台词就再跑一次上面的 retime。`editing_cues` 里按镜号写剪辑点（“Shot 8 BGM 骤停”），不写时间码，时长一改就过期。

## 4.5 冷读门：让没见过剧本的人来听、来看

lint 过了以后、导出之前，三道门都要过，`check` 和 `work finish` 没有记录就不放行：`cold` 只听全片台词，`hook` 只听开头，`room` 看画面加台词（谁的话是说给观众听的、哪里在辩论、什么时候知道会丢什么、每一次尝试代价有没有变大、哪里观众会说“不可能”）。

```bash
for g in cold hook room; do export PYTHONPATH=src && python3 -m drama_forge gate prompt $g <work_dir>/script.json > <work_dir>/tmp/${g}_prompt.txt; done
```

每道门开一个**全新的**子代理（Agent 工具，general-purpose；三个可以同时开），提示只写：读 `<prompt 文件的绝对路径>`、照里面做、只用那个文件里的文字、别的文件和目录一律不打开，把 JSON 回答写进 `<work_dir>/tmp/<门>_answer.json`。不要把选题、剧本、你的笔记、你希望它怎么答告诉它。然后每道门：

```bash
export PYTHONPATH=src && python3 -m drama_forge gate record <门> <work_dir>/script.json --answer <work_dir>/tmp/<门>_answer.json --reader "fresh subagent"
```

`gate record` 同时把每一轮（过的和没过的）追加进 `<work_dir>/gate_log.jsonl`。不要删它，也不要用自己写的脚本重新生成 script.json 把 `meta.gates` 冲掉：`check` 会拿 script.json 里的记录和这份日志的最后一轮对，对不上就 FAIL，轮数照日志算。改剧本就直接改 script.json（或用 `patch`）。

- 结论是程序按回答算出来的，你不能改判：`ROOM_LINES_FOR_AUDIENCE`（三句以上台词是说给观众听的）、`ROOM_WRITTEN_LINES`（两句以上写出来的比喻、道理）、`ROOM_DEBATE`（连着九句以上观点对观点、什么都没变）、`ROOM_HOLE`（观众会说出口的漏洞，一个就不过）、`ROOM_NO_STAKES` / `ROOM_STAKES_LATE`（情景短剧和故事片：读不出、或过了前五分之一才知道会丢什么）、`ROOM_TRIES_FLAT`（最大的代价在前一半就花掉了，后面没有更大的）、`LISTENER_CONTRADICTION`（两句台词打架）、`LISTENER_LOST`（只听台词怎么理解都接不上）、`GAG_*`（段子收尾：两条线、最后一句不是最重、没翻回开头、停在问题上、三连不升级）、`STORY_*`（推力不到两次、开头在讲规则）、`HOOK_*`（开头两句留不住人、看不出谁要失去什么、开头的问题三秒就答完了）。
- 门只看它读到的东西：cold、hook 只看台词，所以只改画面（visual_action、出场人物）不会让它们作废；room 也看画面，画面一改 room 就要重新看。`gate status` 一次列出三道门。
- `FAIL` 就按回答里指出的地方改台词（不是改到骗过它，是改到真的说得通），再 retime、lint，然后**再开一个新的子代理**重听：改过台词以后旧记录会自动作废（哈希对不上），不许拿同一个子代理再问、不许把上一轮的回答给新的看。
- 重试（`work start` 返回 `rephrase: true`）：`--topic` 还是用户原话（它是暂存目录的钥匙），`recommend` 和 `blueprint` 用换过的说法；重新出蓝图会重新抽签，这是预期的，上一次的故事整个丢掉。
- 轮数按整体算，不按单道门：改一次台词三道门都要重听，三轮（三次改稿后的重听）还过不了，按第 0 步的失败处理：`work abort` 写明卡在哪道门、哪条，再换说法重来。

## 5. 导出、检查、收尾

```bash
export PYTHONPATH=src && python3 -m drama_forge export <work_dir>/script.json --out <work_dir>
export PYTHONPATH=src && python3 -m drama_forge check <work_dir>
export PYTHONPATH=src && python3 -m drama_forge work finish --topic '<选题>' --name <短名>
```

- `check` 先看三道冷读门的记录（缺、没过、台词改过以后没重听、或和 `gate_log.jsonl` 对不上都算 FAIL），再做本仓库自己的计时和完整性检查：每个即梦段按 4.4 字/秒（prompt 里要求约 1.4 倍语速，参考爆款和即梦实测出片都在 5.2–5.8 字/秒）装得下台词、参考图都挂上了、没有 BGM/定格字样漏进 prompt。`FAIL` 就回 script.json 改、重新 export。
- 即梦只收整数秒的段，导出时每段向上取整、段内各镜按比例分到整数秒，所以总时长会比剧本长几秒，`shots/E01.md` 里单镜秒数也和剧本对不上，这是正常的；`check` 报的“即梦合计”是实际要生成的长度。`jimeng/shots/E01.md` 顶部有「导出提醒」时，说明某段被台词拉长了，拉长 ≥2 秒的回去删字或拆段；没有这块就是没有拉长。
- 装了即梦短剧技能的话，它的 `count_chars.py` 也能跑，但它按日常语速计时，报的“装不下 / 偏紧 / 对白偏多”对这种节奏是预期的；不需要它。
- `work finish` 只在 `check` 通过时把暂存目录改名成 `output/<YYYY-MM-DD>-<短名>/`（短名用拼音或英文，如 `waimai-baoyu`），并给每个文件记下指纹（`.finished.json`）；没通过就保持隐藏，按第 0 步的失败处理走。`work finish` 之后不再动这个目录里的任何文件：改过以后 `check` 会报 `edited after work finish`。

## 6. 回复用户

简短，按这个顺序：
1. 一行：剧名 · 模式 · 片长形态 · 总时长（即梦合计）· 段数。
2. 角度句（第 1 步那句），加 logline、钩子、转折引擎和反转/情绪点各一句。
3. 剧本正文：直接贴 `review.md` 的镜头部分（台词 + 画面），不贴 prompt。
4. 质检分数、台词密度（字/分钟，对照参考）、`check` 结果。
5. 文件：`jimeng/shots/E01.md`（直接提交的分镜 prompt）、`jimeng/story/E01.md`（即梦格式剧本）、`jimeng/cast/`（角色/场景图 prompt）、`jimeng/NEXT.md`（出图出片命令）、`review.md`。
6. 下一步：在 `output/<…>/jimeng/` 里说「用即梦短剧出图出片」，即梦短剧技能会先报价再生成；或者 `prompts.txt` 拿去别的工具。

用户要改某一处（换结局、改台词、加一场）：不动已经交付的目录。`work start --topic '<原选题>（修改：<要改什么>）'`，把原目录的 `script.json`、`blueprint.json`、`gate_log.jsonl` 拷进新的暂存目录，改 script.json → retime → lint → 三道门重听 → export → check → `work finish --name <短名>-v2`，不从头重写。
