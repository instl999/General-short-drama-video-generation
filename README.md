# POV-Drama-Forge (`v0.9.0`)

**通用 Agent 原生 AI 短视频剧本引擎（三大核心赛道 × 7 大精调爆款模式 A–G）** · **默认内置多轮正反角色扮演对抗构思（无需用户手动触发）**、**6 大千万爆款编剧工艺门禁**、**6 大 AI 视频工具适配导出**与**零依赖原生 MCP Server**。

- **零外部运行时依赖**：纯 Python 3.9+ 标准库即可运行。
- **先选赛道、再选模式、绝不串味**：把所有短视频拆为 **3 大底层赛道（爽感反转 / 治愈情感 / 知识科普）× 7 种精调模式（A–G）**，每种模式各自独立封装结构铁律与代码门禁。
- **默认内置 ≥ 2 轮正反角色扮演对抗打磨（无需用户触发）**：
  - **独立 API 生成模式**（`generate`）：底层自动串联「正方初稿 → 反方三角色（刷走党+毒舌编剧+AI制片人）第 1 轮挑刺 → 正方重构 → 反方第 2 轮复审排雷 → 正方终稿 → 自动对口型重排与质检」（默认 `debate_rounds=2`）。
  - **零 API Key Agent 模式**（`blueprint` / MCP / `SKILL.md`）：System Prompt、JSON Schema 与代码门禁 **`MISSING_REDTEAM_PASS`** 联合硬性锁定——任何 Agent 写剧本时必须内部自动跑完 ≥ 2 轮正反构思并写入 `production_notes.redteam_revisions`。
- **6 大千万播放级编剧工艺内置**：① 听觉留白/ASMR 呼吸比例质检（`AUDIO_BREATHING_DEFICIT`）、② 70% 松弛大白话 + 30% 核弹金句防朗诵腔（`RECITATION_TONE_OVERUSE`）、③ 反派/配角真实合理动机约束、④ 每剧自带 3 版前 3 秒 A/B 测流开头（`strategy.hook_variants`）、⑤ 低门槛评论区互动诱饵（`strategy.comment_bait`）、⑥ 跨集账号级标志性仪式感（`bible.signature_motif` 自动继承进 Series Bible）。

---

## 〇、一句话选题 → 直接出片

**从一个干净的 clone 跑一个选题**（需要 Python 3.9+ 和 Claude Code；不用装任何包、不用即梦账号、不花即梦积分）：

```bash
git clone <这个仓库> pov-drama-forge && cd pov-drama-forge
PYTHONPATH=src python3 -m drama_forge doctor     # 自检：最后一行是 ready 就能用；FAIL 行写清楚缺什么
claude                                           # 在仓库目录里打开 Claude Code，然后输入下面这一行
```

```
/drama 外卖小哥被保安拦在高档小区门口，结果业主是他妈
```

**回来的是什么**：一个目录 `output/<日期>-<短名>/`，里面是写好、查过、能直接交给即梦 Seedance 2.5 的剧本。
- `jimeng/shots/E01.md` 里每个 `## S01` 小节就是一条提交给即梦的视频 prompt。
- `script.md` 和 `review.md` 是给人看的剧本。
- `check` 给一行结论：`PASS`，或者 `PASS with flaws`（列出没修好的毛病）。

一个选题大约要开二十来个子代理，十到二十分钟。

**中间发生了什么**：
1. Claude 先选模式和片长（gag 15–35s / skit 50–75s / story 75–200s）。
2. 三个全新的编剧各按一份随机抽签的蓝图写一版。
3. 三个全新的读者把三版混进参考爆款里盲排。平均名次最好、而且没有两位读者听不懂的那版胜出；胜出的那版没排过参考的中位，就带着读者的理由再写一轮。
4. 胜出的那版交给没看过剧本的新读者，过四道冷读门（cold / opening / room / lines，见下）。没过就改处境、删一拍或者不改，最多听四轮。
5. 最后导出，用 `check` 复核，`work finish` 记下文件指纹。

过程中只写隐藏的 `output/.work-*/`，中途失败不会留下半成品。输入也可以是一整段文案、粗剧本或一段第一人称经历（按改编处理）。

**已知的短板**：来自四位外部评委对 14 个没见过的选题的盲评（交付版 `v1.0`）。最弱的一类是选题很薄、写成 gag 的段子。它们完整、听得懂，但只排在参考爆款里偏弱的那一档。评委点出的毛病是：
- 升级套路化，结尾认输、没有最后一翻。例如「楼下广场舞的音响正对着我家窗户」，结尾「第十遍我认了」被评为认输式收尾。
- 包袱为编剧服务。例如「请假」，员工当面告诉经理自己周一去面试，被评为太方便编剧。
- 第一句一口气念完设定。例如「landlord 说 no pets…」，房东同一口气喊「别动！我鞋里有东西」又念「No pets，押金三千不退」，被评为在念设定。

有具体处境的故事（story）排在最前面。

**哪个版本评过**：评委评的是标签 `v1.0`（d53df31）——14 个没见过的选题和 12 条参考爆款混排盲评，我们的平均名次 9.4、参考 18.3，14 条里 11 条没有评委排进后三分之一，没有一条让两位以上评委听不懂。分支最新版是 `v1.0` 加上冷读门判定的修正和一个路由关键词（细思极恐），用 holdout 4 的原始回答重放过（选中的候选和交付文件都不变），但没有重新评审，重跑时 P03、P04、P12 这类选题可能写出不同的台词。

其中 `jimeng/` 是一个即梦项目：

| 文件 | 用途 |
|---|---|
| `jimeng/shots/E01.md` | 分段表 + 每段一个 `## S01` 小节，**小节正文就是提交给即梦 Seedance 2.5 的视频 prompt**（多镜头、`{{角色}}` 绑定参考图、台词带口型句式、不含 BGM 和字幕） |
| `jimeng/cast/*.md` | 角色三视图、场景图（按场景日/夜出图）的 prompt，模板内置在仓库里；设 `DRAMA_FORGE_JIMENG_TEMPLATES` 可换成别的模板目录 |
| `jimeng/NEXT.md` | `jimeng-novel` 出图、出片命令（只列出，不执行） |
| `jimeng/README.md` | 项目卡：比例、风格句、单集时长、模型 |

**三个候选，盲选一个**：一个选题由三个全新的编剧（各自的蓝图抽签）各写一版。`select prompt` 把三版的台词混进参考爆款的台词里（`src/drama_forge/refpool/`，和外部评审用的那批分开），每个读者各一份随机顺序、只有编号；三个新读者按 hook / escalation / payoff / aloud / keep_watching 五项打分并排出总名次，`select record` 按平均名次选出最好的一版（两位读者听不懂的不选），写进它的 `meta.selection`。最好的一版没排过参考爆款的中位，就带着读者的理由再写一轮三版，和上一轮的赢家一起排；之后交付最好的那版，连同名次和读者说的毛病。

```bash
PYTHONPATH=src python3 -m drama_forge select prompt c1.json c2.json c3.json --out work/select --round 1   # 三份读者提示 + 钥匙
PYTHONPATH=src python3 -m drama_forge select record work/select/select_r1_key.json --answer a1.json --answer a2.json --answer a3.json
```

**冷读门（cold / opening / room / lines）**：成片前，剧本要交给没看过剧本的新 agent。`gate prompt` 生成它读的文本和问卷，答完用 `gate record` 记进剧本 `meta.gates`，判定是机械的、不能人工改判。**cold** 只听台词：前后打架、听丢主线、台词里的钟点对不上或听不出白天晚上、听不出一笔钱是什么、有人说出了他不可能知道的事、段子收尾规矩、故事阻力不到两次，都算不过。**opening** 把开头两句混进五条参考爆款的开头里排序，排最后两名不过。**room** 由三个读者各看画面加台词：说给观众听的台词、写出来的比喻道理、长段观点对观点、会丢什么出现得太晚、代价不升级，两个读者都找到才算；漏洞要两个读者各自指着同一句才算。**lines**：选中以后改过或新加的每一句，单独给一个读者看，只问「这个人此刻会对这个人这么说，还是写给观众的？」——修漏洞只能改处境、删一拍或不改，不能加解释的台词。台词一改，记录的哈希就对不上，`check` 会要求重听。每一轮（过与不过）都追加进剧本旁边的 `gate_log.jsonl`，`check` 拿它核对 `meta.gates`；第一次听加三次重听之后还有没过的门，`check` 报 `PASS with flaws` 并列出每条毛病（不交白卷）。`work finish` 给成品目录记下文件指纹，之后再改，`check` 就报错：

```bash
PYTHONPATH=src python3 -m drama_forge gate prompt cold script.json > cold.txt   # 交给新 agent，答案存成 answer.json
PYTHONPATH=src python3 -m drama_forge gate record cold script.json --answer answer.json
PYTHONPATH=src python3 -m drama_forge gate record room script.json --answer r1.json --answer r2.json --answer r3.json
PYTHONPATH=src python3 -m drama_forge gate status script.json --json
```

长选题可以写进文件：`recommend / blueprint / work start` 都接受 `--topic-file 选题.txt`。`recommend --json` 里的 `decided_by` 说明模式是按选题形状（`shape`）、关键词（`keywords`）还是兜底（`fallback`）定的，`tone_note` 是要带进剧本的调性提醒（比如悬疑题材不写包袱）；`situation_note` 不为空说明选题是一个看法或现象，要先写成 `strategy.situation`（谁要什么、什么挡着、做不成丢什么）。每次 `blueprint` 都会随机抽一个骨架和几个故事装置、情绪落点、结尾（`strategy.draw`，`--seed` 可复现），剧本只能从抽到的里选（lint `OFF_DRAW`）。

接着在 `jimeng/` 里对 Claude 说「用即梦短剧出图出片」，即梦短剧技能会先报价再生成。

**为什么要改导出**：旧版按「一个镜头 = 一条 5 秒图生视频」导出，每镜重复写一遍人物外貌、还把 BGM 写进视频 prompt。即梦 Seedance 2.5 一次生成 4–30 秒、段内可切镜，用参考图锁人锁景，所以导出器把镜头打包成 4–15 秒的生成段（剧本里的 `segments` 计划，缺省时自动分段），一句台词一个机位；prompt 要求约 1.4 倍日常语速（参考爆款实测说话时 5.3–5.8 字/秒），计时按 4.4 字/秒留余量，`python3 -m drama_forge check <目录>` 复核每段装得下。

**不用 Claude Code**：任何写好的剧本 JSON 都能单独导出：

```bash
PYTHONPATH=src python3 -m drama_forge jimeng examples/layoff_twist_demo.json --out ./output/demo-jimeng
```

---

## 一、三大核心赛道 × 7 大精调模式（A–G）

制作前用户可自由选择想拍的赛道与模式（CLI 支持交互式向导 `pov-drama-forge create`）：

| 赛道（Track） | 底层叙事引擎 | 精调模式（Mode） | 推荐时长 / 画幅 | 专属防呆铁律（零串味） |
| :--- | :--- | :--- | :--- | :--- |
| **1. 爽感反转赛道** (`payoff`) | 物理压弹簧 → 果断出手/神反转 → 即时打脸反应镜 | **`F` 沉浸式第一人称抉择 POV 爽剧**（主力） | 60–165s / `9:16` | 0秒入局、零穿越零游戏UI、即时收割+打脸反应镜、3重5快波浪节奏、可触摸道具梯 |
| | | **`A` 极速强反转轻喜剧** | 15–35s（gag）或 50–75s（skit）/ `9:16` | 单场景死锁、一句一机位加码、反转后大反应镜、BGM骤停写进剪辑 |
| | | **`C` 强人设连载情景喜剧** | 75–150s / `16:9` | 3秒立反差人设、每10s高密笑点/花字、切镜变装反杀+势利眼石化 |
| **2. 治愈情感赛道** (`emotion`) | 强开钩/可爱锚点 → 委屈或荒诞铺垫 → 善意动作或旧物温柔一刀 | **`B` 3D 治愈萌宠漫剧** | 35–55s / `9:16` | 严禁戾气打脸腔、固定可爱配饰锚点、冷暖色温情绪弧、具体善意动作+暖心信物闭环 |
| | | **`D` 荒诞脑洞 + 情感一刀短片** | 75–165s / `1:1` | 0秒写实×科幻荒诞并置、黑色幽默藏刀、核心旧物尾段回收完成双重反转 |
| **3. 知识科普赛道** (`knowledge`) | 0秒反常识/数字钩子 → 视觉类比/情景拆解 → 顿悟高潮 + 收藏金句 | **`G` 视觉化硬核科普短视频** | 45–95s / `9:16` | 禁“今天来科普”课堂腔、一镜一3D具象视觉类比、剥洋葱Aha顿悟、严禁AI生乱码图表 |
| | | **`E` 大佬/导师金句情景短剧** | 30–50s / `16:9` | 0秒带数字反常识铁律、双人边走边聊+倾听者微反应、高收藏短句收尾 |

---

## 二、快速安装与上手

```bash
git clone https://github.com/instl999/General-short-drama-video-generation.git pov-drama-forge
cd pov-drama-forge
PYTHONPATH=src python3 -m drama_forge doctor     # 不用安装：所有命令都可以写成 PYTHONPATH=src python3 -m drama_forge …
pip install -e .                                 # 可选：装上后才有 pov-drama-forge 这个命令名（需要较新的 pip）
```

下面的 `pov-drama-forge …` 都等价于 `PYTHONPATH=src python3 -m drama_forge …`。

### 1. 交互式选题向导（选赛道 → 选模式 → 写主题 → 生成蓝图）
```bash
pov-drama-forge create
```

### 2. 查看全部 3 赛道 × 7 模式 & AI 工具规格
```bash
pov-drama-forge modes
```

### 3. 全链路 Agent 工业流水线（零外部 API Key）
```bash
# Step 1: 选定模式（A-G）生成蓝图（含专属结构锁、节拍表、CPS语速预算、JSON Schema）
pov-drama-forge blueprint --topic "为什么飞机窗户底下有个小针孔" --mode G --tool seedance --out blueprint.json

# Step 2: 写完 script.json 后，一键跑「代码硬门禁」+「正反角色扮演三方毒舌挑刺」
pov-drama-forge lint script.json
pov-drama-forge critique script.json

# Step 3: 根据反方批评局部手术级精修 & 自动重排时间轴防鬼畜
pov-drama-forge patch script.json --shot 5 --set '{"dialogue": "更顺口的新台词"}' --in-place
pov-drama-forge retime script.json --auto-fit --in-place

# Step 4: 一键导出全部生产文件（7 个文本文件 + jimeng/ 即梦项目，含极简一页纸编剧审稿本 review.md）
pov-drama-forge export script.json --out ./output
```

---

## 三、导出的生产文件（7 个文件 + `jimeng/` 文件夹；命令行打印的总数把 `jimeng/` 里的文件也算进去）

运行 `export --out ./output` 后自动产出：
1. **`review.md`**：**极简一页纸编剧审稿本**（彻底剥离 AI Prompt 与技术标注，编剧 1 分钟通读批注）。
2. **`script.md`**：完整导演制作包（策略卡 + 角色/场景圣经 + 逐秒分镜表 + 全量提示词）。
3. **`prompts.txt`**：按目标 AI 工具（即梦 Seedance / 可灵 Kling / OiiOii / LibTV / Veo / Sora）定制的可复制批量生图/生视频 Prompt。
4. **`manifest.json`**：机器可读全结构清单，可直接对接下游自动化生片管线。
5. **`storyboard.csv`**：可直接导入飞书多维表格 / Notion / Excel 的制片表。
6. **`subtitles.srt`**：标准时间轴字幕，直接拖入剪映 / PR。
7. **`edit_cues.md`**：后期 BGM 骤停、Beat Drop、音效与防穿帮剪辑卡点表。
8. **`jimeng/`**：即梦项目文件夹（见上文「〇」），`--no-jimeng` 可跳过。

---

## 四、MCP Server（支持 Antigravity / Claude / Cursor / Codex）

启动原生零依赖 stdio MCP Server（暴露 **11 个工具**，含 `list_modes`、`recommend_mode`、`create_blueprint`、`lint_script`、`critique_script`、`retime_shots`、`patch_shot`、`extract_series_bible`、`export_script`、`export_jimeng`、`generate_script`）：

```bash
pov-drama-forge mcp
```

参考配置见 [examples/mcp_configs/](examples/mcp_configs/)。

---

## 五、内附满分示范脚本
- **模式 F（第一人称 POV 爽剧 · 34 镜 · 129.5s · 100/100 S 级）**：[examples/life_sim_1977_2023_demo.json](examples/life_sim_1977_2023_demo.json)
- **模式 A（极速单场景反转轻喜剧 · 8 镜 · 26s · 100/100 S 级）**：[examples/layoff_twist_demo.json](examples/layoff_twist_demo.json)
