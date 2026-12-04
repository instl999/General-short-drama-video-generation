---
name: pov-drama-forge
description: Author, lint, patch, and export high-immersion First-Person POV AI short-drama scripts directly usable for Seedance 2.5, Kling, OiiOii, LibTV, Veo, and Sora. Use whenever the user gives a rough topic or idea and wants a fast-paced, high-payoff, zero-preachy POV short-drama screenplay, screenwriter review copy, batch image/video prompts, or CapCut/JianYing SRT subtitles.
---

# POV-Drama-Forge — 第一人称高代入感 AI 短剧编剧与工程化分镜技能

当用户提供一个**大致话题或灵感**，希望产出可直接用于 **即梦 Seedance 2.5 / 可灵 / OiiOii / LibTV / Veo / Sora** 的高留存 AI 短剧剧本时，严格按以下 4 步工作流执行（无需额外 LLM API Key，零成本闭环）：

## 标准 4 步执行工作流

### 第 1 步：生成模式规格与编剧蓝图（Blueprint）
- 若已接入 `drama-forge` MCP Server：调用 `create_blueprint(topic=..., mode=..., target_tool=...)`。
- 若通过终端 CLI 使用：运行
  ```bash
  drama-forge blueprint --topic "<用户话题>" --tool seedance --json
  ```
- 如果用户未指定风格，自动采用系统推荐模式：
  - **模式 A（20–35s 极速强反转轻喜剧）**：单场景、2–3人、0秒钩子、最后5秒惊天反转 + Beat Drop，起号首选。
  - **模式 B（35–55s 3D治愈萌宠漫剧）**：皮克斯风、强配饰锚点、四拍共情催泪弧。
  - **模式 C（75–150s 强人设连载情景喜剧）**：极致反差主角、密集笑点+`*综艺花字`、打脸/变装爽点。
  - **模式 D（75–165s 荒诞脑洞+情感一刀短片）**：0秒荒诞开场、核心道具锚点、梦醒/现实双重反转。
  - **模式 E（30–50s 大佬金句情景短剧）**：0秒带数字反常识金句、3–4场景连贯递进。
  - **模式 F（60–165s 沉浸式第一人称抉择 POV 爽剧）**：0秒开门见山入局、纯电影感第一人称POV零换脸、靠主观观察生活线索与果断出手营造如玩高智商模拟人生般的代入成就感（绝不贴廉价游戏UI、绝不说教）。

### 第 2 步：按 JSON Schema 创作完整剧本
严格遵循蓝图中的 `system_prompt`、`task_prompt` 和 `constraints` 填写完整 JSON：
- **0秒黄金钩子**：Shot 1 时长 ≤ 3.0s，禁止寒暄空镜，直接冲突/反差开局。
- **单镜原子化**：每镜 2–5 秒，时间轴严密衔接无间隙。
- **对口型字数红线**：严格控制每镜有效中文汉字数 ≤ `镜头秒数 × max_cps`（模式A默认 ≤ 5.2 字/秒），防止 AI 对口型鬼畜。
- **资产一致性硬锁**：每镜 `image_prompt` 复用 `bible.global_style_lock` 与角色锁定外貌穿搭；避开精细手指、多人打斗、镜面反射和抽象心理词。
- **娱乐糖衣 × 正向内核（绝不产出空洞垃圾）**：必须完整填写 `strategy.meaning_core`（`surface_pleasure` 表层爽点、`underlying_truth` 底层正向道理、`afterglow_for_hard_times` 困境余温），严禁生硬说教腔，让观众初看爽快解压、难时回想能获得正向力量。
- **听觉卡点**：反转揭晓前加 `BGM戛然而止`，收尾高潮加 `重低音 Beat Drop / 定格`。

### 第 3 步：自动化质检并迭代修复（Lint Loop）
- MCP 调用 `lint_script(script=...)`，或 CLI 运行：
  ```bash
  drama-forge lint script.json --json
  ```
- 若 `passed == false` 或 `score < 85`，根据 `issues` 中精确到镜号的错误（如超字数、缺角色锁、时间轴断层、AI穿帮风险）定向修改并复检，直至 **0 errors 且得分 ≥ 85**。

### 第 4 步：一键编译 5 套工业交付物（Export）
- MCP 调用 `export_script(script=..., format="all", out_dir="./output")`，或 CLI 运行：
  ```bash
  drama-forge export script.json --out ./output
  ```
- 自动输出：
  1. `script.md` — 完整可读工业级分镜剧本
  2. `prompts.txt` — 可直接复制给即梦/可灵/Midjourney 的首帧生图 & 图生视频批量提示词
  3. `storyboard.csv` — 可导入飞书/Notion/Excel 的分镜表
  4. `subtitles.srt` — 可直接拖入剪映/PR的时间轴字幕
  5. `edit_cues.md` — 音效、BGM卡点、花字贴片与防穿帮后期清单
