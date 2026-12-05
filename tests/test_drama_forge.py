"""Unit & end-to-end tests for DramaForge modes, blueprint, linter, exporter, CLI, and MCP server."""

import contextlib
import copy
import io
import json
import os
import tempfile
import unittest

from unittest import mock

from drama_forge.cli import main as cli_main
from drama_forge.critic import critique_script
from drama_forge.editor import extract_series_bible, patch_shot, retime_shots
from drama_forge.generator import generate_script_with_llm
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
from drama_forge.jimeng import export_jimeng_project, paced_seconds, plan_segments, speech_seconds, style_sentence
from drama_forge.linter import count_spoken_units, lint_script
from drama_forge.mcp_server import handle_request, run_stdio_server
from drama_forge.modes import MODES, TARGET_TOOLS, TRACKS, get_mode, get_track, recommend_mode
from drama_forge.schema import create_blueprint

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A small reference pool for the selection and opening tests (the real one is src/drama_forge/refpool/).
_POOL = tempfile.mkdtemp(prefix="refpool-")
for _i in range(12):
    _secs = 20 + _i if _i < 6 else 90 + 10 * _i
    with open(os.path.join(_POOL, f"ref_p{_i}.txt"), "w", encoding="utf-8") as _fp:
        _fp.write(f"时长：{_secs}.0 秒\n[0:00] 甲：参考{_i}第一句。\n[0:02] 乙：参考{_i}第二句。\n[0:05] 甲：参考{_i}第三句。\n")
os.environ["DRAMA_FORGE_REFPOOL"] = _POOL
DEMO_SCRIPT_PATH = os.path.join(REPO_ROOT, "examples", "layoff_twist_demo.json")


# A clean answer from each fresh reader for the bundled layoff demo (what a passing reader returns).
PASSING_COLD = {
    "people": [{"name": "王总", "who": "老板"}, {"name": "小蒋", "who": "员工"}],
    "places": [{"from": "0:00", "where": "老板办公室"}],
    "events": ["老板递来人事部的纸袋", "小蒋以为被裁，骂完要走", "纸袋里是奖金和任命书", "小蒋改口"],
    "contradictions": [],
    "unclear": [],
    "threads": 1,
    "hits": [{"line": "这破班谁爱上谁上，拜拜。", "strength": 3}, {"line": "意思是，谁抢我这班，我跟谁急！", "strength": 5}],
    "last_line": {"line": "意思是，谁抢我这班，我跟谁急！", "callback": "懂了，赔钱算清，我今天就走。", "open_question": False},
    "list_of_three": {"items": []},
    "pushbacks": [],
    "opening_explains_rule": False,
    "cannot_know": [],
    "clock": {"now": "上班时间", "event": "", "day_or_night": "白天", "conflict": ""},
    "amounts": [{"amount": "二十万", "what": "小蒋的奖金"}],
}
PASSING_HOOK = {"stay": True, "expect": "小蒋要被裁", "question": "纸袋里是什么？", "why": "人事部的纸袋", "stakes": "小蒋的工作",
                "question_still_open": True, "new_question": ""}
PASSING_ROOM = {"audience_lines": [], "written_lines": [], "debate": {"from": "", "to": "", "lines": 0},
                "stakes": {"line": "小蒋，这是人事部刚给我的。", "what": "小蒋的工作"},
                "tries": [{"line": "懂了，赔钱算清，我今天就走。", "cost": 3}], "holes": []}


def _top_opening(script):
    """An opening reader's answer that keeps this script's first two lines on top."""
    from drama_forge.selection import opening_panel

    _, key = opening_panel(script)
    return {"ranking": sorted(key, key=lambda k: key[k] != "ours"), "why": {}}


def _selected(script):
    """The script as if it had won a blind selection (its lines become the baseline repairs are held to)."""
    from drama_forge.selection import candidate_lines

    out = copy.deepcopy(script)
    out.setdefault("meta", {})["selection"] = {"round": 1, "winner": "c1", "winner_mean_rank": 2.0, "median_reference_rank": 4.0,
                                               "above_median": True, "items": 8, "readers": 3, "candidates": [],
                                               "references": [], "lines": candidate_lines(out)}
    return out


def _heard(script, folder=None):
    """The script as passing fresh readers left it (after a selection); with a folder, also the gate log beside it."""
    from drama_forge.gates import append_gate_log, record_gate

    out = _selected(script) if not (script.get("meta") or {}).get("selection") else copy.deepcopy(script)
    for gate in ("cold", "opening", "room"):
        answer = {"cold": PASSING_COLD, "opening": _top_opening(out), "room": [PASSING_ROOM] * 3}[gate]
        entry = record_gate(out, gate, copy.deepcopy(answer))
        if folder:
            append_gate_log(folder, gate, entry)
    return out


class TestDramaForgeCore(unittest.TestCase):
    def setUp(self) -> None:
        with open(DEMO_SCRIPT_PATH, "r", encoding="utf-8") as fp:
            self.demo_script = json.load(fp)

    def test_modes_and_recommend(self) -> None:
        self.assertEqual(set(TRACKS.keys()), {"payoff", "emotion", "knowledge"})
        self.assertEqual(set(MODES.keys()), {"A", "B", "C", "D", "E", "F", "G"})
        self.assertEqual(get_track("payoff").modes, ("F", "A", "C"))
        self.assertEqual(get_track("emotion").modes, ("B", "D"))
        self.assertEqual(get_track("knowledge").modes, ("G", "E"))
        self.assertIn("seedance", TARGET_TOOLS)
        self.assertEqual(recommend_mode("小猪在学校被欺负的暖心治愈日常")["recommended_mode"], "B")
        self.assertEqual(recommend_mode("外星人来农村接留守老人催泪科幻脑洞")["recommended_mode"], "D")
        self.assertEqual(recommend_mode("富人思维和饭局潜规则认知干货")["recommended_mode"], "E")
        self.assertEqual(recommend_mode("过年亲戚炫富结果反转打脸")["recommended_mode"], "A")
        self.assertEqual(recommend_mode("第一人称人生模拟游戏抉择1977时代风口")["recommended_mode"], "F")
        self.assertEqual(recommend_mode("为什么熬夜放不下手机 多巴胺机制科普揭秘")["recommended_mode"], "G")
        r = recommend_mode("验房师")
        self.assertFalse(r["needs_user_choice"])
        self.assertFalse(r["keyword_match"])
        self.assertEqual(r["recommended_form"], "")
        self.assertEqual(r["decided_by"], "fallback")
        self.assertEqual(get_mode("a").code, "A")
        self.assertEqual(get_mode("g").code, "G")

    def test_v092_recommend_routing_gold_topics(self) -> None:
        """Topics from the holdout and earlier rounds, with the mode/form the writing agents settled on."""
        gold = [
            ("驾照", "A", "gag"),
            ("我妈把我拉黑了", "D", "story"),
            ("合租室友从来不倒垃圾", "A", "gag"),
            ("凌晨三点的便利店", "D", "story"),
            ("想写个悬疑的，别太俗", "A", "skit"),
            ("高铁上小孩一直踢我椅背，他妈说\"他还是个孩子\"", "A", "gag"),
            ("奶奶攒了一抽屉的塑料袋", "D", "story"),
            ("我在殡仪馆上班，同学聚会没人敢坐我旁边", "A", "gag"),
            ("面试官是我小学同桌", "A", "gag"),
            ("退租 押金", "A", "gag"),
            ("我姐比我大八岁，从小什么都让着我。她结婚那天我才知道，她当年放弃了去北京读研的名额，因为家里只供得起一个人读书。婚礼上司仪让我讲两句，我拿着话筒，半天没说出话。", "D", "story"),
            ("讲讲AI会不会取代编剧", "A", "gag"),
            ("1998年，我爸下岗那天", "D", "story"),
            ("our 小区 group chat 炸了 because someone's 猫 went missing，结果找到的不是猫", "A", "gag"),
            ("电梯 停电", "A", "gag"),
            ("说不上来，就是有点累", "D", "story"),
            ("楼下早餐店的豆浆", "D", "story"),
            ("独居老人", "D", "story"),
            ("验房师", "A", "gag"),
            ("老板说this is not a big deal，但deadline是明天9am，我人还在hospital挂水", "A", "gag"),
            ("地铁上一位大爷给年轻人让座，视频上了热搜", "A", "gag"),
            ("年终总结会上被点名表扬，其实活儿是同事干的", "A", "gag"),
            ("爸爸第一次给我发语音", "D", "story"),
            ("前任结婚，请我当伴娘", "A", "gag"),
            ("我爸是个修鞋匠，在菜市场门口摆了二十年摊。初中开家长会，我让他别来，他说好。那天我在走廊看见他站在楼梯口，穿着他唯一一件西装，手里拿着一双擦得发亮的皮鞋。他说路过，顺便来看看。后来我才知道，那双鞋是他给班主任修的，没收钱，就换了一句“你女儿挺好的”。", "D", "story"),
            ("妈妈退休第一天", "D", "story"),
            ("毕业十年同学会", "A", "skit"),
            ("失业三个月了，还没敢告诉家里", "D", "story"),
            ("办了健身房年卡只去过一次", "A", "gag"),
            ("第一次带对象回老家过年", "A", "skit"),
            ("爷爷非要学开网约车", "D", "story"),
        ]
        for topic, mode, form in gold:
            r = recommend_mode(topic)
            self.assertEqual(r["recommended_mode"], mode, topic)
            self.assertIn(r["recommended_form"], ("", form), topic)  # "" = no opinion, the agent picks the form
        # 孩子 alone is not a pet drama; a pet or a cartoon is
        self.assertNotEqual(recommend_mode("高铁上小孩一直踢我椅背，他妈说他还是个孩子")["recommended_mode"], "B")
        self.assertEqual(recommend_mode("小狗等孩子放学的3D治愈动画")["recommended_mode"], "B")
        # where it happens does not decide what it is
        self.assertEqual(recommend_mode("合租室友从来不倒垃圾")["decided_by"], "fallback")
        # a genre ask is a straight A skit, with a note that it is not comedy
        r = recommend_mode("想写个悬疑的，别太俗")
        self.assertEqual((r["recommended_mode"], r["recommended_form"], r["decided_by"]), ("A", "skit", "shape"))
        self.assertIn("不是喜剧", r["tone_note"])
        bp = create_blueprint(topic="想写个悬疑的，别太俗")
        self.assertIn("不是喜剧", bp["task_prompt"])
        self.assertIn("skit", json.dumps(bp, ensure_ascii=False))
        self.assertNotIn("不是喜剧", create_blueprint(topic="想写个悬疑的，别太俗", mode="D")["task_prompt"])
        # an explicit 科普 ask still wins over a mood phrase
        self.assertEqual(recommend_mode("为什么凌晨三点最清醒 科普")["recommended_mode"], "G")

    def test_blueprint_generation(self) -> None:
        bp = create_blueprint(topic="相亲遇到奇葩结果身份反转", target_tool="kling")
        self.assertEqual(bp["mode_spec"]["code"], "A")
        self.assertEqual(bp["tool_profile"]["id"], "kling")
        self.assertIn("system_prompt", bp)
        self.assertIn("task_prompt", bp)
        self.assertIn("json_schema", bp)
        self.assertEqual(bp["constraints"]["max_scenes"], 1)

    def test_demo_script_passes_linter_high_score(self) -> None:
        report = lint_script(self.demo_script)
        self.assertTrue(report["passed"], f"Demo script failed lint: {report['issues']}")
        self.assertEqual(report["error_count"], 0)
        self.assertGreaterEqual(report["score"], 95)
        self.assertEqual(report["grade"], "S")

    def test_linter_catches_lipsync_overflow_and_glitches(self) -> None:
        bad = copy.deepcopy(self.demo_script)
        # Trigger weak hook + lip-sync overflow + AI glitch risk + timeline gap
        bad["shots"][0]["dialogue"] = "大家好欢迎来到我的短剧今天我来给大家讲一个特别长特别复杂而且完全来不及念完的职场裁员大反转故事"
        bad["shots"][1]["start_sec"] = 5.0  # gap from 3.0
        bad["shots"][2]["visual_action"] = "王总心里感到非常伤心，对着镜子系鞋带"
        bad["shots"][2]["scene_id"] = "undeclared_scene"
        bad["shots"][3]["dialogue"] = "这个故事告诉我们做人一定要懂得珍惜"
        del bad["strategy"]["meaning_core"]
        report = lint_script(bad)
        codes = {iss["code"] for iss in report["issues"]}
        self.assertFalse(report["passed"])
        self.assertIn("WEAK_HOOK_DIALOGUE", codes)
        self.assertIn("LIPSYNC_OVERFLOW", codes)
        self.assertIn("TIMELINE_GAP", codes)
        self.assertIn("UNDECLARED_SCENE", codes)
        self.assertIn("AI_GLITCH_RISK", codes)
        self.assertIn("ABSTRACT_ACTION", codes)
        self.assertIn("MISSING_MEANING_CORE", codes)
        self.assertIn("PREACHY_CLICHE", codes)

    def test_spoken_unit_counter(self) -> None:
        self.assertEqual(count_spoken_units("小蒋，这是人事部刚给我的。"), 11)
        self.assertEqual(count_spoken_units("[急切] 懂了！"), 2)
        self.assertEqual(count_spoken_units(""), 0)

    def test_exporters(self) -> None:
        md = render_markdown(self.demo_script)
        self.assertIn("# 《以为被裁把老板骂了个遍，打开袋子人傻了》", md)
        self.assertIn("Shot 1", md)
        review = render_review_copy(self.demo_script)
        self.assertIn("编剧审稿本", review)
        self.assertNotIn("IMAGE_PROMPT", review)
        prompts = render_prompts(self.demo_script)
        self.assertIn("IMAGE_PROMPT:", prompts)
        self.assertIn("SEEDANCE_VIDEO_PROMPT:", prompts)
        manifest = json.loads(render_manifest(self.demo_script))
        self.assertEqual(manifest["schema"], "drama-forge/manifest@1")
        self.assertEqual(len(manifest["shots"]), 8)
        csv_text = render_csv(self.demo_script)
        self.assertIn("shot_id,start_sec,end_sec", csv_text)
        srt = render_srt(self.demo_script)
        self.assertIn("00:00:00,000 --> 00:00:03,500", srt)
        cues = render_edit_cues(self.demo_script)
        self.assertIn("Beat Drop", cues)

        with tempfile.TemporaryDirectory() as tmpdir:
            written = export_all(self.demo_script, tmpdir, jimeng=False)
            self.assertEqual(len(written), 7)
            for path in written.values():
                self.assertTrue(os.path.isfile(path))
                self.assertGreater(os.path.getsize(path), 50)

    def test_v030_retime_patch_and_series_bible(self) -> None:
        # Test patch_shot + auto retime
        patched, report = patch_shot(
            self.demo_script,
            shot_id=1,
            updates={"dialogue": "小蒋，这是人事部刚给我的重要大文件！"},
            auto_retime=True,
        )
        self.assertTrue(report["passed"])
        self.assertEqual(patched["shots"][0]["start_sec"], 0.0)
        self.assertEqual(patched["shots"][1]["start_sec"], patched["shots"][0]["end_sec"])

        # Test retime_shots fixes timeline gaps cleanly
        gapped = copy.deepcopy(self.demo_script)
        gapped["shots"][2]["start_sec"] = 99.0
        fixed = retime_shots(gapped)
        self.assertEqual(fixed["shots"][2]["start_sec"], fixed["shots"][1]["end_sec"])

        # Test Series Bible extraction & blueprint inheritance
        sb = extract_series_bible(self.demo_script, series_name="职场大反转系列")
        bp = create_blueprint(topic="年会抽中特等奖结果反转", series_bible=sb)
        self.assertTrue(bp["series_bible_applied"])
        self.assertEqual(bp["skeleton"]["bible"]["characters"][0]["id"], "char_chen")

        # Test anchor drift & repetitive camera detection
        drift = copy.deepcopy(self.demo_script)
        drift["shots"][3]["image_prompt"] = "9:16竖屏，现代办公室里一个人在说话，高清写实电影光影质感细节丰富"
        for idx in range(4):
            drift["shots"][idx]["shot_size"] = "近景"
            drift["shots"][idx]["camera_movement"] = "固定机位"
        drift_report = lint_script(drift)
        drift_codes = {i["code"] for i in drift_report["issues"]}
        self.assertIn("CONSISTENCY_ANCHOR_DRIFT", drift_codes)
        self.assertIn("REPETITIVE_SHOT_PATTERN", drift_codes)

        # Test v0.4.0 structural satisfaction locks (delayed payoff + monotonous rhythm)
        flat_long = copy.deepcopy(self.demo_script)
        flat_long["meta"]["mode"] = "F"
        base_shot = copy.deepcopy(flat_long["shots"][0])
        base_shot["visual_action"] = "第一人称走在街上看着风景往前迈步"
        base_shot["video_prompt"] = "镜头平稳向前推进展现街道风景画面"
        flat_long["shots"] = []
        for idx in range(16):
            s = copy.deepcopy(base_shot)
            s["shot_id"] = idx + 1
            s["start_sec"] = idx * 4.0
            s["end_sec"] = (idx + 1) * 4.0
            flat_long["shots"].append(s)
        flat_long["meta"]["target_duration_sec"] = 64.0
        flat_report = lint_script(flat_long)
        flat_codes = {i["code"] for i in flat_report["issues"]}
        self.assertIn("LOW_PAYOFF_DENSITY", flat_codes)
        self.assertIn("MONOTONOUS_DURATION_RHYTHM", flat_codes)

    def test_v050_all_tracks_modes_and_redteam_critic(self) -> None:
        # Mode B (Emotion Track) must NOT leak slap-face prompt locks, and must catch harsh tone + missing warmth
        bp_b = create_blueprint(topic="戴红围巾小猪的暖心日常", mode="B")
        self.assertEqual(bp_b["track_spec"]["id"], "emotion")
        self.assertIn("严禁戾气打脸爽剧腔", bp_b["system_prompt"])
        self.assertNotIn("瓜子洒地", bp_b["system_prompt"])

        bad_b = copy.deepcopy(self.demo_script)
        bad_b["meta"]["mode"] = "B"
        for s in bad_b["shots"]:
            s["visual_action"] = "小猪在街上暴打欺负它的人，彻底打脸羞辱对手"
            s["dialogue"] = "哼"
            s["video_prompt"] = "镜头推进拍摄小猪暴打反派的激烈画面"
        rep_b = lint_script(bad_b)
        codes_b = {i["code"] for i in rep_b["issues"]}
        self.assertIn("MISSING_HEALING_ARC", codes_b)
        self.assertIn("TONE_MISMATCH_HARSH", codes_b)

        # Mode G (Knowledge Track — Visual Pop-Science) catches lecture intro + text-in-image + missing Aha payoff
        bp_g = create_blueprint(topic="为什么飞机窗户底下有个小针孔", mode="G")
        self.assertEqual(bp_g["track_spec"]["id"], "knowledge")
        self.assertIn("视觉类比", bp_g["system_prompt"])

        bad_g = copy.deepcopy(self.demo_script)
        bad_g["meta"]["mode"] = "G"
        bad_g["shots"][0]["dialogue"] = "今天我们来科普一下飞机窗户结构"
        bad_g["shots"][1]["image_prompt"] = "9:16竖屏，密密麻麻的文字公式图表清晰显示汉字标注说明，高清写实画面"
        for s in bad_g["shots"][4:]:
            s["dialogue"] = "这就是它的结构。"
            s["beat"] = "继续解释"
            s["visual_action"] = "展示普通玻璃窗户特写镜头"
        rep_g = lint_script(bad_g)
        codes_g = {i["code"] for i in rep_g["issues"]}
        self.assertIn("WEAK_SCIENCE_HOOK", codes_g)
        self.assertIn("TEXT_IN_IMAGE_RISK", codes_g)
        self.assertIn("MISSING_AHA_PAYOFF", codes_g)

        # Mode F catches game UI pollution
        bad_f = copy.deepcopy(self.demo_script)
        bad_f["meta"]["mode"] = "F"
        bad_f["shots"][0]["overlay_caption"] = "【关卡 1/8】选项A：买房 / 选项B：存钱"
        rep_f = lint_script(bad_f)
        self.assertIn("GAME_UI_POLLUTION", {i["code"] for i in rep_f["issues"]})

        # Red-Team Role-Play Critic engine
        crit = critique_script(self.demo_script)
        self.assertEqual(crit["track"], "payoff")
        self.assertEqual(crit["mode"], "A")
        self.assertEqual(len(crit["redteam_personas"]), 3)
        self.assertIn("反方三大毒舌评审", crit["redteam_prompt"])

    def test_v060_builtin_multiround_redteam_pipeline(self) -> None:
        # Linter catches scripts that skip >= 2 built-in Red-Team debate rounds
        no_debate = copy.deepcopy(self.demo_script)
        no_debate["production_notes"]["redteam_revisions"] = []
        rep_no = lint_script(no_debate)
        self.assertIn("MISSING_REDTEAM_PASS", {i["code"] for i in rep_no["issues"]})

        # Standalone generator automatically runs 2 full Red-Team vs Writer debate rounds without manual trigger
        draft_v1 = copy.deepcopy(no_debate)
        critic_r1 = json.dumps(
            {
                "critic_role": "刷走党观众 + 毒舌总编剧",
                "lethal_attacks": ["Shot 5 转场太急缺少悬念静音"],
                "rewrite_directives": ["在 Shot 5 到 6 间增加 0.3s BGM 静音与红本特写"],
            },
            ensure_ascii=False,
        )
        critic_r2 = json.dumps(
            {
                "critic_role": "毒舌总编剧 + AI生片制片人",
                "lethal_attacks": ["Shot 8 避免现场戴工牌绳防止手部畸变"],
                "rewrite_directives": ["Shot 8 首帧直接让工牌已戴好并校准语速"],
            },
            ensure_ascii=False,
        )
        final_script = copy.deepcopy(self.demo_script)

        fake_responses = [
            json.dumps(draft_v1, ensure_ascii=False),      # Turn 1: initial draft
            critic_r1,                                     # Turn 2: Red-Team Round 1
            json.dumps(draft_v1, ensure_ascii=False),      # Turn 3: Writer Rewrite 1
            critic_r2,                                     # Turn 4: Red-Team Round 2
            json.dumps(final_script, ensure_ascii=False),  # Turn 5: Writer Final Rewrite 2
        ]
        with mock.patch("drama_forge.generator._chat_completion", side_effect=fake_responses) as mocked:
            out_script, out_report = generate_script_with_llm(
                topic="打工人以为被裁结果反转",
                mode="A",
                api_key="test-key",
                debate_rounds=2,
            )
            self.assertEqual(mocked.call_count, 5)
            self.assertTrue(out_report["passed"])
            self.assertGreaterEqual(out_report["score"], 95)
            self.assertEqual(len(out_script["production_notes"]["redteam_revisions"]), 2)

    def test_v070_six_craft_upgrades(self) -> None:
        # 1. Audio breathing deficit on long scripts with 0 silent shots + Recitation cliché overuse
        stuffed = copy.deepcopy(self.demo_script)
        stuffed["meta"]["mode"] = "F"
        cliches = [
            "风浪越大，鱼越贵。",
            "打江山靠胆子，守江山靠格局。",
            "命运的齿轮开始转动了。",
            "把剩下的交给时间吧。",
        ]
        base = copy.deepcopy(stuffed["shots"][0])
        stuffed["shots"] = []
        for idx in range(14):
            s = copy.deepcopy(base)
            s["shot_id"] = idx + 1
            s["start_sec"] = idx * 3.0
            s["end_sec"] = (idx + 1) * 3.0
            s["dialogue"] = cliches[idx % len(cliches)]
            stuffed["shots"].append(s)
        stuffed["meta"]["target_duration_sec"] = 42.0
        del stuffed["strategy"]["hook_variants"]
        del stuffed["strategy"]["comment_bait"]

        rep = lint_script(stuffed)
        codes = {i["code"] for i in rep["issues"]}
        self.assertIn("AUDIO_BREATHING_DEFICIT", codes)
        self.assertIn("RECITATION_TONE_OVERUSE", codes)
        self.assertIn("MISSING_HOOK_VARIANTS", codes)
        self.assertIn("MISSING_COMMENT_BAIT", codes)

        # 2. Signature motif preserved in Series Bible & A/B hooks exported in review.md / script.md
        sb = extract_series_bible(self.demo_script, series_name="职场反转IP")
        self.assertIn("opening_ritual", sb["signature_motif"])
        review_md = render_review_copy(self.demo_script)
        self.assertIn("前 3 秒 A/B 测流开头备选", review_md)
        full_md = render_markdown(self.demo_script)
        self.assertIn("账号级标志性仪式感", full_md)
        self.assertIn("低门槛评论区互动设计", full_md)


class TestCLIAndMCP(unittest.TestCase):
    def test_cli_end_to_end(self) -> None:
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            self.assertEqual(cli_main(["modes", "--json"]), 0)
            self.assertEqual(cli_main(["recommend", "--topic", "职场反转", "--json"]), 0)
            self.assertEqual(cli_main(["lint", DEMO_SCRIPT_PATH, "--json"]), 0)
            self.assertEqual(cli_main(["critique", DEMO_SCRIPT_PATH, "--json"]), 0)
            with tempfile.TemporaryDirectory() as tmpdir:
                bp_path = os.path.join(tmpdir, "bp.json")
                out_dir = os.path.join(tmpdir, "out")
                self.assertEqual(cli_main(["blueprint", "--topic", "催婚反转", "--out", bp_path, "--json"]), 0)
                self.assertTrue(os.path.isfile(bp_path))
                self.assertEqual(cli_main(["export", DEMO_SCRIPT_PATH, "--out", out_dir, "--json"]), 0)
                self.assertTrue(os.path.isfile(os.path.join(out_dir, "subtitles.srt")))

    def test_mcp_server_stdio_protocol(self) -> None:
        with open(DEMO_SCRIPT_PATH, "r", encoding="utf-8") as fp:
            demo = json.load(fp)

        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "recommend_mode", "arguments": {"topic": "过年相亲反转"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "create_blueprint", "arguments": {"topic": "过年相亲反转"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "lint_script", "arguments": {"script": demo}}},
            {"jsonrpc": "2.0", "id": 6, "method": "prompts/list", "params": {}},
            {"jsonrpc": "2.0", "id": 7, "method": "prompts/get", "params": {"name": "write_ai_drama", "arguments": {"topic": "职场反转"}}},
        ]
        stdin_buf = io.StringIO("\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n")
        stdout_buf = io.StringIO()

        exit_code = run_stdio_server(stdin=stdin_buf, stdout=stdout_buf)
        self.assertEqual(exit_code, 0)

        responses = [json.loads(line) for line in stdout_buf.getvalue().splitlines() if line.strip()]
        # Notification produces no response -> 7 responses expected
        self.assertEqual(len(responses), 7)
        self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "drama-forge")
        self.assertEqual(len(responses[1]["result"]["tools"]), 11)

        lint_payload = json.loads(responses[4]["result"]["content"][0]["text"])
        self.assertTrue(lint_payload["passed"])
        self.assertGreaterEqual(lint_payload["score"], 95)

        prompt_res = responses[6]["result"]
        self.assertEqual(len(prompt_res["messages"]), 1)

        # Unknown method returns standard JSON-RPC error
        err_resp = handle_request({"jsonrpc": "2.0", "id": 99, "method": "nonexistent/method"})
        self.assertEqual(err_resp["error"]["code"], -32601)


class TestJimengExport(unittest.TestCase):
    """v0.8.0: compile scripts into 即梦 Seedance 2.5 multi-shot segment projects."""

    def setUp(self) -> None:
        with open(DEMO_SCRIPT_PATH, "r", encoding="utf-8") as fp:
            self.demo_script = json.load(fp)

    def test_v080_segment_plan_from_script(self) -> None:
        segs = plan_segments(self.demo_script)
        self.assertEqual([s["key"] for s in segs], ["S01", "S02", "S03", "S04"])
        self.assertTrue(all(s["source"] == "script" for s in segs))
        # reveal (shot 6) and first reaction (shot 7) stay in one segment
        self.assertEqual([x["shot_id"] for x in segs[2]["shots"]], [6, 7])
        for s in segs:
            self.assertEqual(sum(s["shot_seconds"]), s["duration"])
            self.assertTrue(all(isinstance(x, int) and x >= 1 for x in s["shot_seconds"]))
            self.assertGreaterEqual(s["duration"], 4)
            self.assertLessEqual(s["duration"], 15)
            # never shorter than the dialogue needs at the drama's trusted pace (1.27x everyday)
            need = sum(paced_seconds(x.get("dialogue", "")) for x in s["shots"])
            self.assertGreaterEqual(s["duration"], need)
            # one setup per 2.5 s at most
            self.assertLessEqual(len(s["shots"]), max(2, int(s["duration"] // 2.5)))

    def test_v080_auto_pack_when_plan_missing_or_incomplete(self) -> None:
        script = copy.deepcopy(self.demo_script)
        script.pop("segments")
        segs = plan_segments(script)
        self.assertTrue(all(s["source"] == "auto" for s in segs))
        covered = [x["shot_id"] for s in segs for x in s["shots"]]
        self.assertEqual(covered, list(range(1, 9)))
        script["segments"] = [{"segment_id": 1, "shot_ids": [1, 2]}]  # incomplete → auto
        self.assertTrue(all(s["source"] == "auto" for s in plan_segments(script)))

    def test_v080_jimeng_project_prompts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_jimeng_project(self.demo_script, tmpdir, template_dir=os.path.join(tmpdir, "no-templates"))
            for rel in ("README.md", "story/E01.md", "review.md", "shots/E01.md", "NEXT.md", "cast/小蒋.md", "cast/王总.md"):
                self.assertTrue(os.path.isfile(os.path.join(tmpdir, rel)), rel)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                shots_md = fp.read()
            with open(os.path.join(tmpdir, "README.md"), encoding="utf-8") as fp:
                self.assertIn("单集时长：15-35 秒", fp.read())

        sections = shots_md.split("\n## ")[1:]
        self.assertEqual(len(sections), len(res["segments"]))
        for sec, seg in zip(sections, res["segments"]):
            body = sec.split("\n", 1)[1]
            self.assertTrue(body.strip().startswith("基础视觉风格："))
            self.assertTrue(body.rstrip().endswith("不要生成 BGM，不要生成旁白字幕、台词字幕或对白字幕。"))
            self.assertNotIn("BGM骤停", body)
            self.assertNotRegex(body, r"(?i)8k|cinematic realistic|0\.5秒")
            # every {{alias}} is declared as a reference and vice versa
            used = set(__import__("re").findall(r"\{\{([^}]+)\}\}", body))
            self.assertEqual(used, set(seg["refs"]))
            # declared shot seconds add up to the segment length
            secs = [int(x) for x in __import__("re").findall(r"分镜\d+：(\d+)秒", body)]
            self.assertEqual(sum(secs), seg["duration"])
            # quotes are only used for dialogue lines
            self.assertNotIn("“人事部”", body)
        self.assertIn("{{小蒋}}", shots_md)
        self.assertIn("嘴唇随每个字清晰地一开一合", shots_md)

    def test_v080_style_sentence_and_pov_text_only(self) -> None:
        s = style_sentence("写实电影质感，35mm镜头，浅景深，9:16竖屏构图，无多余文字水印，cinematic realistic, 8k")
        self.assertEqual(s, "写实电影质感，35mm镜头，浅景深。")
        with open(os.path.join(REPO_ROOT, "examples", "life_sim_1977_2023_demo.json"), encoding="utf-8") as fp:
            pov = json.load(fp)
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_jimeng_project(pov, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                text = fp.read()
        # first-person protagonist and crowd group get no reference image, POV lines are voice-over
        self.assertNotIn("{{我}}", text)
        self.assertTrue(all("我" not in seg["refs"] for seg in res["segments"]))
        self.assertIn("画外响起我的声音", text)

    def test_v080_story_format_and_next_steps_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(self.demo_script, tmpdir)
            with open(os.path.join(tmpdir, "story", "E01.md"), encoding="utf-8") as fp:
                story = fp.read()
            with open(os.path.join(tmpdir, "NEXT.md"), encoding="utf-8") as fp:
                nxt = fp.read()
        # jimeng unified script format: ## 场N 日/夜 内/外 地点 / 出场 / △ / 人名（语气）：台词
        self.assertRegex(story, r"## 场1 日 内 总经理独立办公室\n出场：")
        self.assertIn("△ ", story)
        self.assertIn("小蒋（", story)
        # images are run (and land in cast/) before anything references them
        run_img = nxt.index("node run --key 'cast/")
        self.assertLess(run_img, nxt.index("=node:cast/"))
        self.assertLess(run_img, nxt.index("--type video"))
        self.assertIn("--out cast/", nxt)

    def test_v080_device_voice_and_stray_names(self) -> None:
        script = copy.deepcopy(self.demo_script)
        script["bible"]["characters"].append(
            {"id": "char_hr", "name": "人事", "role": "对讲机里的声音", "offscreen": True, "voice_brief": "冷淡女声",
             "appearance": "不出镜", "outfit_lock": "不出镜", "visual_anchor": "", "voice_tone": "冷淡",
             "reference_image_prompt": ""}
        )
        shot = script["shots"][2]
        shot.update({"speaker": "char_hr", "voice_source": "王总桌上的手机", "dialogue": "王总，名单已经发您了。",
                     "camera_movement": "缓慢推向王总", "visual_action": "王总低头看向桌上的手机，人事不在画面里。"})
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_jimeng_project(script, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                text = fp.read()
            self.assertFalse(os.path.exists(os.path.join(tmpdir, "cast", "人事.md")))  # voice-only: no sheet
            self.assertNotIn("提到了不在本段画面里的角色：人事", text)
        self.assertIn("{{王总}}桌上的手机里传出人事的声音（冷淡女声", text)
        self.assertIn("缓慢推向{{王总}}", text)
        self.assertNotIn("{{人事}}", text)
        for seg in res["segments"]:
            self.assertNotIn("人事", seg["refs"])

    def test_v091_back_view_and_compound_names(self) -> None:
        script = copy.deepcopy(self.demo_script)
        script["bible"]["characters"][1]["name"] = "会员"
        script["bible"]["key_props"] = [{"name": "会员卡", "appearance": "蓝色塑料会员卡", "story_function": "转卡"}]
        for sh in script["shots"]:
            for k in ("visual_action", "dialogue", "camera_angle", "camera_movement"):
                sh[k] = str(sh.get(k) or "").replace("王总", "会员")
        two = script["shots"][1]
        two.update({"camera_angle": "正面，会员背影在前景虚化", "visual_action": "小蒋面朝镜头，把会员卡放在桌上。"})
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(script, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                text = fp.read()
        self.assertIn("把会员卡放在桌上", text)  # the prop keeps its name
        self.assertNotIn("{{会员}}卡", text)
        self.assertIn("{{小蒋}}用", text.split("把会员卡放在桌上", 1)[1][:200])  # the listener's back: speaker still lip-syncs
        own = copy.deepcopy(script)
        own["shots"][1]["camera_angle"] = "小蒋背影"
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(own, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                own_text = fp.read()
        self.assertIn("画外响起{{小蒋}}的声音", own_text)

    def test_v091_tone_reveal_split_and_dusk(self) -> None:
        script = copy.deepcopy(self.demo_script)
        spoken = next(s for s in script["shots"] if s.get("dialogue"))
        spoken["dialogue_tone"] = "急"
        self.assertIn("TONE_TOO_SHORT", {i["code"] for i in lint_script(script)["issues"]})
        screen = copy.deepcopy(self.demo_script)
        spk_shot = next(s for s in screen["shots"] if s.get("dialogue") and s.get("speaker") == "char_chen")
        spk_shot["visual_action"] = "小蒋面朝镜头，举起手机，屏幕背对镜头。"
        self.assertNotIn("SPEAKER_BACK_TO_CAMERA", {i["code"] for i in lint_script(screen)["issues"]})
        spk_shot["visual_action"] = "小蒋背对镜头，举起手机。"
        self.assertIn("SPEAKER_BACK_TO_CAMERA", {i["code"] for i in lint_script(screen)["issues"]})
        # a 爆 segment ending on its line, with the silent reaction pushed into the next segment
        split = copy.deepcopy(self.demo_script)
        shots = split["shots"]
        k = next(i for i in range(len(shots) - 1) if shots[i].get("dialogue") and not shots[i + 1].get("dialogue"))
        ids = [s["shot_id"] for s in shots]
        split["segments"] = [
            {"segment_id": "S01", "shot_ids": ids[: k + 1], "function": "揭示", "tier": "爆", "mood": "冷光"},
            {"segment_id": "S02", "shot_ids": ids[k + 1:], "function": "收尾", "tier": "收", "mood": "冷光"},
        ]
        self.assertIn("REVEAL_SPLIT_FROM_REACTION", {i["code"] for i in lint_script(split)["issues"]})
        dusk = copy.deepcopy(self.demo_script)
        dusk["bible"]["scenes"][0]["ambience"] = "室内，傍晚，夕阳斜照"
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(dusk, tmpdir)
            cast_dir = os.path.join(tmpdir, "cast")
            scene_md = [f for f in os.listdir(cast_dir) if "办公室" in f][0]
            with open(os.path.join(cast_dir, scene_md), encoding="utf-8") as fp:
                text = fp.read()
        self.assertIn("傍晚", text)
        self.assertIn("总经理独立办公室，傍晚。", text)
        self.assertNotIn("，白天", text)

    def _e01(self, script: dict) -> dict:
        """Export and return {'all': E01 text, 'S01': section text, ..., 'cast:<file>': cast file text}."""
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(script, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                text = fp.read()
            out = {"all": text}
            for sec in text.split("\n## ")[1:]:
                out[sec.split("\n", 1)[0].strip()] = sec
            cast_dir = os.path.join(tmpdir, "cast")
            for f in os.listdir(cast_dir):
                if f.endswith(".md"):
                    with open(os.path.join(cast_dir, f), encoding="utf-8") as fp:
                        out[f"cast:{f}"] = fp.read()
        return out

    @staticmethod
    def _codes(script: dict) -> set:
        return {i["code"] for i in lint_script(script)["issues"]}

    def test_v092_animal_speaker_and_sheet(self) -> None:
        script = copy.deepcopy(self.demo_script)
        bird = script["bible"]["characters"][1]
        bird.update({"name": "八哥", "role": "会学舌的宠物鸟", "appearance": "黑色八哥，黄色喙", "outfit_lock": "",
                     "visual_anchor": "左脚一枚红色脚环"})
        for sh in script["shots"]:
            for k in ("visual_action", "dialogue", "camera_angle"):
                sh[k] = str(sh.get(k) or "").replace("王总", "八哥")
        e = self._e01(script)
        self.assertIn("{{八哥}}", e["S01"])
        self.assertIn("嘴随每个字清晰地一张一合", e["S01"])  # a beak, not lips
        self.assertNotIn("{{八哥}}用沉稳中年男声、低沉严肃的语气，嘴唇", e["S01"])
        self.assertIn("{{八哥}}不出声", e["S01"])  # listening while 小蒋 speaks
        self.assertNotIn("{{八哥}}嘴唇紧闭", e["all"])
        self.assertIn("动物设定图", e["cast:八哥.md"])
        self.assertNotIn("动物设定图", e["cast:小蒋.md"])
        # `kind` overrides the name: a person nicknamed 小猫 is still a person
        person = copy.deepcopy(self.demo_script)
        person["bible"]["characters"][1].update({"name": "小猫姐", "kind": "human"})
        for sh in person["shots"]:
            for k in ("visual_action", "dialogue", "camera_angle"):
                sh[k] = str(sh.get(k) or "").replace("王总", "小猫姐")
        self.assertNotIn("动物设定图", self._e01(person)["cast:小猫姐.md"])

    def test_v092_prop_matching_aliases_and_states(self) -> None:
        from drama_forge.jimeng import _mentions, _prop_look

        self.assertTrue(_mentions("粉壳旧手机", "她低头看手机"))
        self.assertFalse(_mentions("粉壳旧手机", "她拿起黑色手机"))  # another phone
        self.assertFalse(_mentions("粉壳旧手机", "她拿起黑色的手机"))
        self.assertFalse(_mentions("三角塑料袋", "拎着一个大红塑料袋"))
        self.assertTrue(_mentions("三角塑料袋", "把塑料袋折成三角"))
        self.assertTrue(_mentions("玻璃糖罐", "插回满满的糖罐"))
        self.assertTrue(_mentions("旧件纸箱", "搬起纸箱"))
        self.assertFalse(_mentions("人事部牛皮纸大信封", "把棕色牛皮纸袋口摊开"))
        self.assertTrue(_mentions("人事部牛皮纸大信封", "把棕色牛皮纸袋口摊开", look="厚实棕色牛皮纸大袋"))  # its own colour
        self.assertFalse(_mentions("录取通知书", "她举起信封"))
        self.assertTrue(_mentions("录取通知书", "她举起信封", ["信封"]))
        prop = {"name": "信封", "appearance": "白色信封",
                "appearance_by_shot": [{"from_shot": 6, "appearance": "撕开口的白色信封"}]}
        self.assertEqual(_prop_look(prop, 1), "白色信封")
        self.assertEqual(_prop_look(prop, 6), "撕开口的白色信封")
        self.assertEqual(_prop_look(prop, 8), "撕开口的白色信封")

        # the exporter injects the look as of each segment's first shot
        script = copy.deepcopy(self.demo_script)
        bag = script["bible"]["key_props"][0]
        bag["appearance_by_shot"] = [{"from_shot": 6, "appearance": "袋口摊开的棕色牛皮纸大袋，露出成叠红色钞票"}]
        e = self._e01(script)
        self.assertNotIn("露出成叠红色钞票", e["S01"])  # no spoiler before the reveal
        self.assertIn("袋口摊开的棕色牛皮纸大袋，露出成叠红色钞票", e["S03"])
        # an alias names the prop in a segment that never says its full name
        aliased = copy.deepcopy(self.demo_script)
        aliased["bible"]["key_props"] = [{"name": "总监任命书", "appearance": "红色烫金封面的硬壳本", "aliases": ["红本子"]}]
        aliased["shots"][7]["visual_action"] = "小蒋满脸堆笑，双手把红本子紧抱在胸口。"
        e = self._e01(aliased)
        self.assertIn("总监任命书：红色烫金封面的硬壳本", e["S04"])
        self.assertNotIn("PROP_NEVER_NAMED", self._codes(aliased))

        # a state in the base look leaks the reveal into every segment: lint warns
        leaky = copy.deepcopy(self.demo_script)
        leaky["bible"]["key_props"][0]["appearance"] = "厚实棕色牛皮纸大袋，里面装满红色钞票"
        self.assertIn("PROP_STATE_IN_APPEARANCE", self._codes(leaky))
        self.assertNotIn("PROP_STATE_IN_APPEARANCE", self._codes(self.demo_script))

    def test_v092_pov_needs_no_reference_and_inserts_show_no_mouth(self) -> None:
        # a narrating lead with a reference sheet still lip-syncs, even when the role says 第一人称
        narrator = copy.deepcopy(self.demo_script)
        narrator["bible"]["characters"][0]["role"] = "第一人称讲述自己被裁经历的打工人主角"
        e = self._e01(narrator)
        self.assertIn("{{小蒋}}用年轻男声", e["S01"])
        self.assertIn("嘴唇随每个字清晰地一开一合，说：“懂了", e["S01"])
        # a true POV camera (no reference sheet) is text-only: no lip-sync
        pov = copy.deepcopy(narrator)
        pov["bible"]["characters"][0]["ref"] = False
        self.assertNotIn("嘴唇随每个字清晰地一开一合，说：“懂了", self._e01(pov)["S01"])

        # an insert announced in the action shows hands, not mouths
        ins = copy.deepcopy(self.demo_script)
        ins["shots"][0]["visual_action"] = "手部特写：王总的右手把棕色牛皮纸袋沿桌面推向对面。"
        s01 = self._e01(ins)["S01"]
        shot1 = s01.split("分镜1：", 1)[1].split("分镜2：", 1)[0]
        self.assertNotIn("嘴唇", shot1)
        self.assertIn("画外响起{{王总}}的声音", shot1)
        # so does a close-up opening on someone's hand
        hand = copy.deepcopy(self.demo_script)
        hand["shots"][0].update({"shot_size": "特写", "visual_action": "王总的右手把棕色牛皮纸袋沿桌面推向对面。"})
        shot1 = self._e01(hand)["S01"].split("分镜1：", 1)[1].split("分镜2：", 1)[0]
        self.assertNotIn("嘴唇", shot1)
        # but a face close-up is not an insert
        face = copy.deepcopy(self.demo_script)
        face["shots"][0]["shot_size"] = "特写"
        shot1 = self._e01(face)["S01"].split("分镜1：", 1)[1].split("分镜2：", 1)[0]
        self.assertIn("嘴唇随每个字", shot1)

    def test_v092_lint_false_positives_and_gag_closers(self) -> None:
        # a 爆 segment whose silent reaction is the film's last shot may close on its own
        closing = copy.deepcopy(self.demo_script)
        closing["shots"] = closing["shots"][:7]
        closing["segments"] = [
            {"segment_id": "S01", "shot_ids": [1, 2, 3], "function": "开场", "tier": "推", "mood": "冷光"},
            {"segment_id": "S02", "shot_ids": [4, 5, 6], "function": "揭示", "tier": "爆", "mood": "冷光"},
            {"segment_id": "S03", "shot_ids": [7], "function": "收尾", "tier": "收", "mood": "冷光"},
        ]
        self.assertNotIn("REVEAL_SPLIT_FROM_REACTION", self._codes(closing))

        # 背对镜头 in a later ；-part belongs to the character named in that part, not the speaker named earlier
        back = copy.deepcopy(self.demo_script)
        back["shots"][1]["visual_action"] = "小蒋把工牌拍在桌上；王总转身走向窗边，背对镜头。"
        self.assertNotIn("SPEAKER_BACK_TO_CAMERA", self._codes(back))
        back["shots"][1]["visual_action"] = "王总坐着不动；小蒋转身走向门口，背对镜头。"
        self.assertIn("SPEAKER_BACK_TO_CAMERA", self._codes(back))

        # the off-screen name is named in the issue
        stray = copy.deepcopy(self.demo_script)
        stray["shots"][3]["visual_action"] = "小蒋指着王总的方向连珠炮吐槽，眉头紧皱。"
        hits = [i for i in lint_script(stray)["issues"] if i["code"] == "OFFSCREEN_NAME_IN_ACTION"]
        self.assertTrue(hits)
        self.assertIn("王总", json.dumps(hits, ensure_ascii=False).split("OFFSCREEN_NAME_IN_ACTION", 1)[1])

        # gag closers: at most three talkers, no closing on an unanswered question
        self.assertFalse({"GAG_TOO_MANY_SPEAKERS", "GAG_ENDS_ON_QUESTION"} & self._codes(self.demo_script))
        crowd = copy.deepcopy(self.demo_script)
        crowd["shots"][3]["speaker"] = "char_hr"
        crowd["shots"][4]["speaker"] = "char_guard"
        self.assertIn("GAG_TOO_MANY_SPEAKERS", self._codes(crowd))
        ask = copy.deepcopy(self.demo_script)
        ask["shots"][-1]["dialogue"] = "那我明天几点来上班？"
        self.assertIn("GAG_ENDS_ON_QUESTION", self._codes(ask))
        ask["shots"][-1]["dialogue"] = "我明天几点来？七点！"
        self.assertNotIn("GAG_ENDS_ON_QUESTION", self._codes(ask))

    def test_v092_fresh_reader_gates(self) -> None:
        from drama_forge import gates

        demo = self.demo_script
        text = gates.blind_text(demo)
        self.assertTrue(text.startswith("时长："))
        self.assertIn("[0:00] 王总：小蒋，这是人事部刚给我的。", text)
        self.assertNotIn("visual", text)
        cold = gates.gate_prompt(demo, "cold")
        self.assertIn("我跟谁急", cold)
        self.assertNotIn("牛皮纸", cold)  # the reader hears dialogue only, no picture, no notes
        hook = gates.gate_prompt(demo, "hook")
        first, second = hook.split("【第二段", 1)
        self.assertIn("小蒋，这是人事部刚给我的", first)
        self.assertNotIn("别画饼了", first)
        self.assertIn("别画饼了", second)  # 0:10 is inside the follow window
        self.assertNotIn("任命书", hook)  # the reveal is past 0:15

        # the verdict is computed from the reader's answer, not by the writer
        self.assertTrue(gates.judge(demo, "cold", PASSING_COLD)["passed"])
        bad = copy.deepcopy(PASSING_COLD)
        bad["contradictions"] = [{"lines": ["我天天倒啊", "我全倒你桶里了"], "problem": "倒 两种意思"}]
        self.assertIn("LISTENER_CONTRADICTION", [f["code"] for f in gates.judge(demo, "cold", bad)["failures"]])
        lost = copy.deepcopy(PASSING_COLD)
        lost["unclear"] = [{"what": "谁赢了猜拳", "severity": "breaks"}, {"what": "哪个盒子", "severity": "guess"}]
        self.assertEqual([f["code"] for f in gates.judge(demo, "cold", lost)["failures"]], ["LISTENER_LOST"])
        ask = copy.deepcopy(PASSING_COLD)
        ask["last_line"]["open_question"] = True
        ask["last_line"]["callback"] = "意思是，谁抢我这班"  # the closer itself is no callback
        ask["list_of_three"] = {"items": [{"line": "三八线", "strength": 3}, {"line": "抄作业", "strength": 4}, {"line": "橡皮", "strength": 3}]}
        ask["hits"][0]["strength"] = 5
        ask["hits"][1]["strength"] = 3
        codes = [f["code"] for f in gates.judge(demo, "cold", ask)["failures"]]
        for c in ("GAG_ENDS_ON_OPEN_QUESTION", "GAG_CLOSER_ANSWERS_NOTHING", "GAG_THREE_DOES_NOT_RISE", "GAG_LAST_NOT_HARDEST"):
            self.assertIn(c, codes)
        late = copy.deepcopy(PASSING_COLD)
        late["last_line"]["callback"] = "这是你二十万奖金"  # a line at 0:17, not the opening
        self.assertIn("GAG_CLOSER_NOT_FROM_OPENING", [f["code"] for f in gates.judge(demo, "cold", late)["failures"]])
        twice = copy.deepcopy(PASSING_COLD)  # one line quoted twice is not a list of three
        twice["list_of_three"] = {"items": [{"line": "三八线", "strength": 3}, {"line": "抄作业", "strength": 4}, {"line": "抄作业", "strength": 4}]}
        self.assertTrue(gates.judge(demo, "cold", twice)["passed"])
        crowd = copy.deepcopy(demo)  # a fourth voice in a gag fails without asking anyone
        crowd["bible"]["characters"] += [{"id": f"x{i}", "name": f"路人{i}"} for i in range(3)]
        for i, s in enumerate([s for s in crowd["shots"] if str(s.get("dialogue") or "").strip()][:3]):
            s["speaker"] = f"x{i}"
            s["characters"] = [f"x{i}"]
        self.assertIn("GAG_TOO_MANY_SPEAKERS", [f["code"] for f in gates.judge(crowd, "cold", PASSING_COLD)["failures"]])
        story = copy.deepcopy(demo)
        story["meta"] = {"form": "story"}
        thin = copy.deepcopy(PASSING_COLD)
        thin["pushbacks"] = ["老板递纸袋"]
        thin["opening_explains_rule"] = True
        self.assertEqual([f["code"] for f in gates.judge(story, "cold", thin)["failures"]],
                         ["STORY_TOO_LITTLE_PUSHBACK", "STORY_OPENS_ON_RULES"])
        self.assertFalse(gates.judge(demo, "hook", dict(PASSING_HOOK, stay=False))["passed"])
        self.assertEqual([f["code"] for f in gates.judge(demo, "hook", dict(PASSING_HOOK, stakes=""))["failures"]], ["HOOK_NO_STAKES"])
        tease = dict(PASSING_HOOK, question_still_open=False, new_question="")
        self.assertEqual([f["code"] for f in gates.judge(demo, "hook", tease)["failures"]], ["HOOK_ANSWERED_TOO_SOON"])
        self.assertTrue(gates.judge(demo, "hook", dict(tease, new_question="他会不会后悔？"))["passed"])
        with self.assertRaises(ValueError):
            gates.judge(demo, "cold", {"people": []})

        # recorded with a hash: an edit to the dialogue makes it stale; a failed reader blocks too
        st = gates.gate_status(demo)
        self.assertEqual(st["gates"], {"cold": "missing", "opening": "missing", "room": "missing", "lines": "passed"})
        heard = _heard(demo)
        self.assertTrue(gates.gate_status(heard)["ok"])
        edited = copy.deepcopy(heard)
        edited["shots"][-1]["dialogue"] = "意思是，这班我上定了！"
        self.assertEqual(gates.gate_status(edited)["gates"], {"cold": "stale", "opening": "passed", "room": "stale", "lines": "missing"})
        edited["shots"][0]["dialogue"] = "小蒋，人事部让我给你的。"
        self.assertEqual(gates.gate_status(edited)["gates"]["opening"], "stale")
        failed = copy.deepcopy(heard)
        gates.record_gate(failed, "cold", bad)
        self.assertEqual(gates.gate_status(failed)["gates"]["cold"], "failed")
        self.assertEqual(len(failed["meta"]["gates"]["history"]), 1)
        self.assertEqual(gates.load_answer('读完了：```json\n{"stay": true}\n```'), {"stay": True})

        # room gate: picture and dialogue together; lines for the audience, debate, holes, stakes, tries
        staged = gates.gate_prompt(demo, "room")
        self.assertIn("画面（王总、小蒋）", staged)
        self.assertIn("== 场景：", staged)
        self.assertTrue(gates.judge(demo, "room", PASSING_ROOM)["passed"])
        loud = dict(PASSING_ROOM, audience_lines=[{"line": "这是人事部刚给我的", "why": "seen"},
                                                  {"line": "这破班谁爱上谁上", "why": "nobody"},
                                                  {"line": "空调二十八度", "why": "facts"}],
                    written_lines=[{"line": "a"}, {"line": "b"}], debate={"from": "x", "to": "y", "lines": 9},
                    holes=[{"lines": ["二十万奖金"], "problem": "人事部怎么会让老板递", "aloud": True},
                           {"lines": ["工牌"], "problem": "较真才挑得出", "aloud": False}])
        codes = [f["code"] for f in gates.judge(demo, "room", loud)["failures"]]
        self.assertEqual(codes, ["ROOM_LINES_FOR_AUDIENCE", "ROOM_WRITTEN_LINES", "ROOM_DEBATE", "ROOM_HOLE"])
        two = dict(PASSING_ROOM, audience_lines=[{"line": "这是人事部刚给我的", "why": "seen"}, {"line": "拜拜", "why": "seen"}],
                   debate={"from": "x", "to": "y", "lines": 6})
        self.assertTrue(gates.judge(demo, "room", two)["passed"])  # two slips and a short argument are allowed
        with self.assertRaises(ValueError):
            gates.judge(demo, "room", {"holes": []})
        story = copy.deepcopy(demo)
        story["meta"] = {"form": "story"}
        late = dict(PASSING_ROOM, stakes={"line": "这是你二十万奖金", "what": "奖金"})
        self.assertEqual([f["code"] for f in gates.judge(story, "room", late)["failures"]], ["ROOM_STAKES_LATE"])
        none = dict(PASSING_ROOM, stakes={"line": "", "what": ""})
        self.assertEqual([f["code"] for f in gates.judge(story, "room", none)["failures"]], ["ROOM_NO_STAKES"])
        early = dict(PASSING_ROOM, tries=[{"cost": 2}, {"cost": 4}, {"cost": 2}, {"cost": 3}])
        self.assertEqual([f["code"] for f in gates.judge(story, "room", early)["failures"]], ["ROOM_TRIES_FLAT"])
        spent = dict(PASSING_ROOM, tries=[{"cost": 2}, {"cost": 2}, {"cost": 1}, {"cost": 1}, {"cost": 1}])
        self.assertEqual([f["code"] for f in gates.judge(story, "room", spent)["failures"]], ["ROOM_TRIES_FLAT"])
        wobble = dict(PASSING_ROOM, tries=[{"cost": 2}, {"cost": 1}, {"cost": 2}, {"cost": 3}, {"cost": 1}, {"cost": 3}])
        self.assertTrue(gates.judge(story, "room", wobble)["passed"])  # costs wobble; the peak is not spent early
        self.assertTrue(gates.judge(demo, "room", late)["passed"])  # stakes/tries are the story questions

        # one speaker across a silent shot or a phone call is two turns, not one sentence; no stray leading comma
        call = copy.deepcopy(demo)
        sp = [s for s in call["shots"] if str(s.get("dialogue") or "").strip()]
        sp[4]["dialogue"], sp[4]["speaker"], sp[4]["characters"] = "……喂，妈，我到了。", sp[3]["speaker"], [sp[3]["speaker"]]
        rows = gates.blind_rows(call)
        self.assertIn("喂，妈，我到了。", [r[2] for r in rows])
        self.assertFalse(any(r[2].startswith("，") for r in rows))
        merged = copy.deepcopy(demo)
        msp = [s for s in merged["shots"] if str(s.get("dialogue") or "").strip()]
        msp[5]["speaker"], msp[5]["characters"] = msp[4]["speaker"], [msp[4]["speaker"]]
        self.assertEqual(len(gates.blind_rows(merged)), len(gates.blind_rows(demo)) - 1)  # adjacent shots still merge

        # the CLI: prompt, record, status
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "script.json")
            with open(path, "w", encoding="utf-8") as fp:
                json.dump(demo, fp, ensure_ascii=False)
            ans = os.path.join(tmpdir, "a.json")
            with open(ans, "w", encoding="utf-8") as fp:
                json.dump(PASSING_COLD, fp, ensure_ascii=False)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli_main(["gate", "prompt", "cold", path]), 0)
            self.assertIn("我跟谁急", buf.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli_main(["gate", "record", "cold", path, "--answer", ans, "--json"]), 0)
                self.assertEqual(cli_main(["gate", "status", path]), 1)  # hook still missing
            with open(path, encoding="utf-8") as fp:
                self.assertEqual(json.load(fp)["meta"]["gates"]["cold"]["passed"], True)

    def test_v081_forms_pace_and_staging(self) -> None:
        bp = create_blueprint(topic="外卖小哥被保安拦在门外", mode="A", form="skit")
        self.assertEqual(bp["skeleton"]["meta"]["form"], "skit")
        self.assertEqual(bp["constraints"]["target_duration_sec"], 62)
        self.assertEqual(bp["constraints"]["max_scenes"], 2)
        self.assertIn("情景短剧", bp["system_prompt"])
        self.assertIn("一句台词一个机位", bp["system_prompt"])
        self.assertAlmostEqual(bp["constraints"]["max_chinese_chars_per_sec"], 4.4)
        self.assertEqual(create_blueprint(topic="裁员反转", mode="A")["skeleton"]["meta"]["form"], "gag")
        self.assertEqual(create_blueprint(topic="裁员反转", mode="A", form="mode")["skeleton"]["meta"]["form"], "")
        # prompts ask for the brisk pace; 爆 segments ask for big reactions
        with tempfile.TemporaryDirectory() as tmpdir:
            res = export_jimeng_project(self.demo_script, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                text = fp.read()
        self.assertIn("约日常说话的1.4倍", text)
        self.assertIn("反应演得大而清楚", text)
        # staging: every shot an over-the-shoulder setup is flagged; a silent first shot is flagged
        same = copy.deepcopy(self.demo_script)
        for sh in same["shots"]:
            sh["camera_angle"] = "过肩"
        same["shots"][0]["dialogue"] = ""
        same["shots"][0]["sfx"] = ""
        codes = {i["code"] for i in lint_script(same)["issues"]}
        self.assertIn("SAME_SETUP_OVERUSE", codes)
        self.assertIn("SILENT_OPENING", codes)
        m = lint_script(self.demo_script)["metrics"]
        self.assertGreater(m["chars_per_min"], 0)

    def test_v090_formal_round_fixes(self) -> None:
        from drama_forge.jimeng import _mentions, _quoted, _scene_header_bits, _max_lines
        # 6.6 s / 2.2 is 3 setups, not 2 (floating point floor)
        self.assertEqual(_max_lines(6.6), 3)
        sc = copy.deepcopy(self.demo_script)
        t = 0.0
        for sh, d in zip(sc["shots"], [2.3, 2.0, 2.3] + [3.0] * (len(sc["shots"]) - 3)):
            sh["start_sec"], sh["end_sec"] = round(t, 2), round(t + d, 2)
            t += d
        sc["segments"] = [{"id": "S01", "shot_ids": [1, 2, 3]}] + [
            {"id": f"S{i:02d}", "shot_ids": [i + 2]} for i in range(2, len(sc["shots"]) - 1)
        ]
        codes = {i["code"] for i in lint_script(sc)["issues"]}
        self.assertNotIn("SEGMENT_TOO_MANY_SHOTS", codes)
        # --tighten lifts silent setups to 2.2 s as well
        tight = retime_shots(sc, auto_fit_dialogue=True, tighten=True)
        self.assertTrue(all(s["end_sec"] - s["start_sec"] >= 2.19 for s in tight["shots"]))
        # dusk is day light; night needs to be named
        self.assertEqual(_scene_header_bits({"ambience": "冬季傍晚，室内"})[0], "日")
        self.assertEqual(_scene_header_bits({"ambience": "深夜，室内"})[0], "夜")
        # props match by head noun; quotes do not double the full stop
        self.assertTrue(_mentions("玻璃糖罐", "插回满满的糖罐"))
        self.assertEqual(_quoted("说错了。"), "“说错了。”")
        self.assertEqual(_quoted("说错了"), "“说错了”。")
        # people in an empty-plate layout and a prop no shot names are flagged
        bad = copy.deepcopy(self.demo_script)
        bad["bible"]["scenes"][0]["layout"] = "长桌两侧坐满穿冬装的同事"
        bad["bible"]["key_props"] = [{"name": "红色题卡", "appearance": "巴掌大的红卡片"}]
        codes = {i["code"] for i in lint_script(bad)["issues"]}
        self.assertIn("SCENE_LAYOUT_HAS_PEOPLE", codes)
        self.assertIn("PROP_NEVER_NAMED", codes)
        # re-exporting after a rename leaves no stale sheet prompt behind
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(self.demo_script, tmpdir)
            renamed = copy.deepcopy(self.demo_script)
            renamed["bible"]["scenes"][0]["name"] = "完全不同的地方"
            export_jimeng_project(renamed, tmpdir)
            names = os.listdir(os.path.join(tmpdir, "cast"))
            self.assertIn("完全不同的地方.md", names)
            self.assertEqual(len(names), len(set(names)))
            old = self.demo_script["bible"]["scenes"][0]["name"]
            self.assertNotIn(f"{old}.md", names)
        # machine tells a blind panel used are flagged
        tells = copy.deepcopy(self.demo_script)
        tells["bible"]["characters"][0]["name"] = "老周"
        tells["strategy"].pop("ending_shape", None)
        for sh in tells["shots"]:
            if sh.get("dialogue"):
                sh["dialogue"] = sh["dialogue"].rstrip("。！!…") + "！"
        last = [sh for sh in tells["shots"] if sh.get("dialogue")][-1]
        last["dialogue"] = "嗯，确实挺好！"
        tells["shots"][5]["dialogue"] = ""
        tells["shots"][4]["dialogue"] = ""
        codes = {i["code"] for i in lint_script(tells)["issues"]}
        for code in ("STOCK_NAME", "SHOUTY_LINES", "MISSING_ENDING_SHAPE", "SOFT_EN_ENDING", "SILENT_STRETCH"):
            self.assertIn(code, codes)
        self.assertIn("ending_shape", create_blueprint(topic="豆浆", mode="A")["system_prompt"])
        # story-length scripts name a story device; the rule-bending clerk needs a topic that calls for it
        story = copy.deepcopy(self.demo_script)
        story["meta"].update({"form": "story", "topic": "独居老人"})
        story["strategy"]["story_device"] = "奇幻来客定规则"
        codes = {i["code"] for i in lint_script(story)["issues"]}
        self.assertIn("RULE_CLERK_DEVICE", codes)
        story["meta"]["topic"] = "外星人来收记忆税"
        self.assertNotIn("RULE_CLERK_DEVICE", {i["code"] for i in lint_script(story)["issues"]})
        story["strategy"]["story_device"] = ""
        self.assertIn("MISSING_STORY_DEVICE", {i["code"] for i in lint_script(story)["issues"]})
        # the emotional turn is recorded too; "they knew all along" needs a topic about hiding
        story["strategy"]["story_device"] = "写实执拗"
        self.assertIn("MISSING_REVEAL_SHAPE", {i["code"] for i in lint_script(story)["issues"]})
        story["meta"]["topic"] = "妈妈退休第一天"
        story["strategy"]["reveal_shape"] = "早就知道"
        self.assertIn("HIDDEN_CARE_REVEAL", {i["code"] for i in lint_script(story)["issues"]})
        story["meta"]["topic"] = "失业三个月还没敢告诉家里"
        self.assertNotIn("HIDDEN_CARE_REVEAL", {i["code"] for i in lint_script(story)["issues"]})
        story["meta"]["topic"] = "妈妈退休第一天"
        story["strategy"]["reveal_shape"] = "当场决定"
        story["shots"][-1]["dialogue"] = "其实我早就知道了。"
        self.assertIn("HIDDEN_CARE_REVEAL", {i["code"] for i in lint_script(story)["issues"]})
        # one-character names, crowd sheets, pronouns in tone, patch keeps prompts in step
        named = copy.deepcopy(self.demo_script)
        ch0 = named["bible"]["characters"][0]
        ch0["name"] = "妈"
        self.assertIn("CHAR_NAME_TOO_SHORT", {i["code"] for i in lint_script(named)["issues"]})
        crowd = copy.deepcopy(self.demo_script)
        crowd["bible"]["characters"][0]["ref"] = False
        crowd["bible"]["characters"][0]["reference_image_prompt"] = ""
        self.assertNotIn("INCOMPLETE_CHAR_LOCK", {i["code"] for i in lint_script(crowd)["issues"]})
        toned = copy.deepcopy(self.demo_script)
        toned["shots"][0]["dialogue_tone"] = "故意逗她"
        self.assertIn("PRONOUN_IN_ACTION", {i["code"] for i in lint_script(toned)["issues"]})
        old = self.demo_script["shots"][0]["visual_action"]
        src = copy.deepcopy(self.demo_script)
        src["shots"][0]["image_prompt"] = "写实摄影，" + old
        patched, _ = patch_shot(src, 1, {"visual_action": "新的动作"}, auto_retime=False)
        self.assertEqual(patched["shots"][0]["image_prompt"], "写实摄影，新的动作")
        # a prompt that quoted the action without its full stop is synced too
        unstopped = copy.deepcopy(patched)
        unstopped["shots"][0]["visual_action"] = "老板把信封推过去。"
        unstopped["shots"][0]["image_prompt"] = "写实摄影，老板把信封推过去，暖光"
        synced, _ = patch_shot(unstopped, unstopped["shots"][0]["shot_id"], {"visual_action": "老板把信封收回来。"})
        self.assertEqual(synced["shots"][0]["image_prompt"], "写实摄影，老板把信封收回来，暖光")
        sp = create_blueprint(topic="独居老人", mode="D")["system_prompt"]
        self.assertIn("story_device", sp)
        self.assertIn("reveal_shape", sp)
        # gag lengths spread across topics instead of all landing on one default
        from drama_forge.modes import GAG_TARGETS, gag_target_for
        lens = {gag_target_for(t) for t in ("电梯停电", "验房师", "年终功劳", "前任伴娘", "地铁让座", "相亲", "外卖")}
        self.assertGreaterEqual(len(lens), 3)
        self.assertEqual(gag_target_for("验房师"), gag_target_for("验房师"))
        bp = create_blueprint(topic="验房师", mode="A", form="gag")
        self.assertIn(f"约 {gag_target_for('验房师')} 秒", bp["task_prompt"])
        self.assertIn(gag_target_for("验房师"), GAG_TARGETS)
        self.assertNotIn("story_device", create_blueprint(topic="豆浆", mode="A")["system_prompt"])
        # realistic family topics route to D without forcing a sci-fi device
        rec = recommend_mode("我爸第一次给我发语音")
        self.assertEqual(rec["recommended_mode"], "D")
        self.assertIn("写实", " ".join(get_mode("D").structural_locks))

    def test_v080_lint_segment_plan_and_cli(self) -> None:
        report = lint_script(self.demo_script)
        self.assertEqual(report["metrics"]["segment_count"], 4)
        self.assertFalse(any(i["code"].startswith("SEGMENT") for i in report["issues"]))
        bad = copy.deepcopy(self.demo_script)
        bad["segments"] = [{"segment_id": 1, "shot_ids": [1, 2, 3, 4, 5]}, {"segment_id": 2, "shot_ids": [6, 7, 8]}]
        t = 0.0
        for sh in bad["shots"][:5]:  # five talking setups squeezed into 8 s: past one per 2.5 s
            sh["start_sec"], sh["end_sec"] = t, t + 1.6
            sh["dialogue"] = sh.get("dialogue") or "快说。"
            t += 1.6
        codes = {i["code"] for i in lint_script(bad)["issues"]}
        self.assertIn("SEGMENT_TOO_MANY_SHOTS", codes)
        self.assertIn("SEGMENT_TOO_TALKY", codes)

        with tempfile.TemporaryDirectory() as tmpdir:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli_main(["jimeng", DEMO_SCRIPT_PATH, "--out", tmpdir, "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(len(payload["segments"]), 4)
            self.assertTrue(os.path.isfile(os.path.join(tmpdir, "shots", "E01.md")))



class TestFreshEnvironmentWorkflow(unittest.TestCase):
    """doctor / check / work: the pieces that make /drama behave the same in any clone."""

    def setUp(self) -> None:
        with open(DEMO_SCRIPT_PATH, "r", encoding="utf-8") as fp:
            self.demo_script = json.load(fp)

    def test_doctor_self_test_passes(self) -> None:
        from drama_forge.workflow import doctor

        with tempfile.TemporaryDirectory() as tmp:
            res = doctor(os.path.join(tmp, "output"))
        self.assertTrue(res["ok"], res)
        self.assertTrue(any(c["check"] == "export + check (example)" and c["ok"] for c in res["checks"]))

    def test_no_home_paths_in_package(self) -> None:
        src = os.path.join(os.path.dirname(__file__), "..", "src", "drama_forge")
        for name in os.listdir(src):
            if name.endswith(".py"):
                with open(os.path.join(src, name), encoding="utf-8") as fp:
                    text = fp.read()
                self.assertNotIn("/Users/", text, name)
                self.assertNotIn("~/.claude", text, name)

    def test_builtin_templates_and_night_scene(self) -> None:
        script = copy.deepcopy(self.demo_script)
        script["bible"]["scenes"][0]["ambience"] = "室内，深夜，窗外暴雨"
        with tempfile.TemporaryDirectory() as tmp:
            res = export_jimeng_project(script, tmp)
            self.assertEqual(res["templates"], "built-in")
            alias = os.path.basename([f for f in res["files"] if f.startswith("cast/") and "办公室" in f][0])
            with open(os.path.join(tmp, "cast", alias), encoding="utf-8") as fp:
                text = fp.read()
            self.assertIn("## 夜", text)
            self.assertIn("## 夜·主机位", text)
            self.assertIn("【交付形态】", text)
            self.assertNotIn("，白天", text.split("## 夜")[1])
            self.assertIn("夜晚", text.split("## 夜")[1])
            with open(os.path.join(tmp, "NEXT.md"), encoding="utf-8") as fp:
                self.assertIn(".夜·主机位", fp.read())

    def test_check_project_and_staging_lifecycle(self) -> None:
        from drama_forge import workflow

        with tempfile.TemporaryDirectory() as root:
            topic = "以为被裁 结果升职"
            first = workflow.work_start(topic, root=root)
            self.assertEqual(first["status"], "start")
            wd = first["work_dir"]
            self.assertTrue(os.path.basename(wd).startswith(".work-"))
            # an unfinished folder never passes the check and is never renamed
            self.assertFalse(workflow.work_finish(topic, "layoff", root=root)["ok"])
            self.assertEqual([d for d in os.listdir(root) if not d.startswith(".")], [])
            with open(os.path.join(wd, "script.json"), "w", encoding="utf-8") as fp:
                json.dump(self.demo_script, fp, ensure_ascii=False)
            export_all(self.demo_script, wd)
            # lint and timing pass, but no fresh reader has heard it yet: refused
            refused = workflow.work_finish(topic, "layoff", root=root)
            self.assertFalse(refused["ok"])
            self.assertTrue(any("gate cold" in p for p in refused["problems"]), refused)
            # verdicts written into script.json without `gate record` (no gate log beside it): refused
            with open(os.path.join(wd, "script.json"), "w", encoding="utf-8") as fp:
                json.dump(_heard(self.demo_script), fp, ensure_ascii=False)
            nolog = workflow.work_finish(topic, "layoff", root=root)
            self.assertTrue(any("gate_log.jsonl" in p for p in nolog["problems"]), nolog)
            # a failed round, then a rebuilt script that passes: the log keeps the failed round
            from drama_forge.gates import append_gate_log, record_gate

            failed = copy.deepcopy(self.demo_script)
            append_gate_log(wd, "cold", record_gate(failed, "cold", dict(PASSING_COLD, contradictions=["两句打架"])))
            heard = _heard(self.demo_script, folder=wd)
            with open(os.path.join(wd, "script.json"), "w", encoding="utf-8") as fp:
                json.dump(heard, fp, ensure_ascii=False)
            done = workflow.work_finish(topic, "layoff", root=root, date="2026-01-02")
            self.assertTrue(done["ok"], done)
            self.assertEqual(done["gate_rounds"], 2)
            self.assertEqual(done["gate_failed"], [{"gate": "cold", "failures": ["LISTENER_CONTRADICTION"]}])
            self.assertTrue(done["folder"].endswith("2026-01-02-layoff"))
            self.assertFalse(os.path.exists(os.path.join(done["folder"], "attempt.json")))
            self.assertFalse(os.path.exists(wd))
            self.assertTrue(workflow.check_project(done["folder"])["ok"])
            # an edit after finish is caught, even one that keeps the dialogue
            with open(os.path.join(done["folder"], "review.md"), "a", encoding="utf-8") as fp:
                fp.write("\n后来改的一行\n")
            late = workflow.check_project(done["folder"])
            self.assertFalse(late["ok"])
            self.assertTrue(any("edited after" in p and "review.md" in p for p in late["problems"]), late)

    def test_dead_run_retries_once_then_gives_up_cleanly(self) -> None:
        """A run killed mid-way (tool error, refusal, safeguard stop) leaves only the hidden staging folder."""
        from drama_forge import workflow

        with tempfile.TemporaryDirectory() as root:
            topic = "独居老人"
            a1 = workflow.work_start(topic, root=root)  # attempt 1 dies: no finish, no abort
            self.assertFalse(a1["rephrase"])
            a2 = workflow.work_start(topic, root=root)
            self.assertEqual(a2["status"], "retry")
            self.assertTrue(a2["rephrase"])
            self.assertEqual(a2["work_dir"], a1["work_dir"])
            workflow.work_note(topic, "改写为：一个人住的老人和楼下邻居", root=root)
            a3 = workflow.work_start(topic, root=root)  # attempt 2 died too
            self.assertEqual(a3["status"], "give_up")
            self.assertIn("一个人住的老人", a3["reason"])
            self.assertEqual([d for d in os.listdir(root) if not d.startswith(".")], [])
            self.assertFalse(os.path.exists(a1["work_dir"]))
            with open(os.path.join(root, ".failures.log"), encoding="utf-8") as fp:
                self.assertIn("独居老人", fp.read())
            # CLI: give-up exits 3 so a caller can't mistake it for success
            buf = io.StringIO()
            workflow.work_start(topic, root=root)
            workflow.work_start(topic, root=root)
            with contextlib.redirect_stdout(buf):
                code = cli_main(["work", "start", "--topic", topic, "--output-root", root])
            self.assertEqual(code, 3)

    def test_aborted_run_keeps_its_count_then_gives_up(self) -> None:
        """An agent that is stopped but can still act aborts; the abort must not reset the attempt count."""
        from drama_forge import workflow

        with tempfile.TemporaryDirectory() as root:
            topic = "说不上来，就是有点累"
            a1 = workflow.work_start(topic, root=root)
            with open(os.path.join(a1["work_dir"], "blueprint.json"), "w") as fp:
                fp.write("{}")  # half-written work
            ab = workflow.work_abort(topic, "写作被安全拦截打断", root=root)
            self.assertFalse(os.path.exists(a1["work_dir"]))
            self.assertIn("rephrase", ab["next"])
            a2 = workflow.work_start(topic, root=root)
            self.assertTrue(a2["rephrase"])
            self.assertEqual(os.listdir(a2["work_dir"]), ["tmp"])  # the retry starts clean
            workflow.work_abort(topic, "改写后又被打断", root=root)
            a3 = workflow.work_start(topic, root=root)
            self.assertEqual(a3["status"], "give_up")
            self.assertIn("安全拦截", a3["reason"])
            self.assertEqual(sorted(os.listdir(root)), [".failures.log"])  # no staging, no attempt records
            # a later request on the same topic starts fresh
            self.assertEqual(workflow.work_start(topic, root=root)["status"], "start")

    def test_draw_opinion_situation_and_gate_log(self) -> None:
        from drama_forge import gates, modes
        from drama_forge.linter import lint_script
        from drama_forge.schema import create_blueprint

        # each blueprint draws its own narrowed menu; the old-object callback is one skeleton among several
        skeletons = {create_blueprint("搬家 最后一个纸箱", mode="D", form="story")["skeleton"]["strategy"]["draw"]["skeleton"]
                     for _ in range(40)}
        self.assertGreaterEqual(len(skeletons), 4)
        bp = create_blueprint("搬家 最后一个纸箱", mode="D", form="story", seed=3)
        draw = bp["skeleton"]["strategy"]["draw"]
        self.assertEqual(bp["skeleton"]["strategy"]["draw"], create_blueprint("搬家 最后一个纸箱", mode="D", form="story", seed=3)["skeleton"]["strategy"]["draw"])
        self.assertEqual((len(draw["story_device"]), len(draw["reveal_shape"]), len(draw["ending_shape"])), (3, 3, 2))
        self.assertNotIn("奇幻来客定规则", draw["story_device"])
        self.assertNotIn("早就知道", draw["reveal_shape"])
        for dev in modes.STORY_DEVICES:
            if dev not in draw["story_device"]:
                self.assertNotIn(f"**{dev}**", bp["system_prompt"])
        for seed in range(30):
            d = modes.draw_story_choices("外星人来收记忆税", "story", __import__("random").Random(seed))
            if "奇幻来客定规则" in d["story_device"]:
                break
        else:
            self.fail("a fantastical topic should be able to draw the visitor device")
        self.assertEqual(list(modes.draw_story_choices("x", "gag")), ["ending_shape"])
        # mode D keeps its old-object lock only under 物件回扣
        d_mode = modes.get_mode("D")
        other = modes.mode_for_draw(d_mode, {"skeleton": "交易谈判"})
        self.assertFalse(any("核心情感道具前后强回扣" in x for x in other.structural_locks))
        self.assertNotIn("道具锚定与藏刀", [b.name for b in other.beats])
        self.assertIs(modes.mode_for_draw(d_mode, {"skeleton": "物件回扣"}), d_mode)

        # an opinion topic becomes a situation before writing
        rec = modes.recommend_mode("科普一下为什么年轻人不爱接电话")
        self.assertTrue(rec["situation_note"])
        self.assertFalse(modes.recommend_mode("我是代驾，今晚的客人是我前老板")["situation_note"])
        opinion_bp = create_blueprint("年轻人该不该存钱？", seed=1)
        self.assertIn("situation", opinion_bp["skeleton"]["strategy"])
        self.assertIn("strategy.situation", opinion_bp["task_prompt"])

        script = copy.deepcopy(self.demo_script)
        script["meta"]["topic"] = "年轻人该不该存钱？"
        codes = [i["code"] for i in lint_script(script)["issues"]]
        self.assertIn("OPINION_NO_SITUATION", codes)
        script["strategy"]["situation"] = {"want": "月底前凑齐房租", "obstacle": "工资被扣", "loss": "被赶出去"}
        script["strategy"]["draw"] = {"ending_shape": ["硬切", "无声反应"]}
        codes = [i["code"] for i in lint_script(script)["issues"]]
        self.assertNotIn("OPINION_NO_SITUATION", codes)
        self.assertEqual(script["strategy"].get("ending_shape") in ("硬切", "无声反应"), "OFF_DRAW" not in codes)
        script["strategy"]["ending_shape"] = "硬切"
        self.assertNotIn("OFF_DRAW", [i["code"] for i in lint_script(script)["issues"]])

        # a speaker in a mask gets no lip line (the model would draw lips through the mask or drop it)
        masked = copy.deepcopy(self.demo_script)
        first = next(x for x in masked["shots"] if str(x.get("dialogue") or "").strip())
        first["visual_action"] = "王总戴着黑色口罩站在桌后，把一个信封推到小蒋面前"
        with tempfile.TemporaryDirectory() as tmpdir:
            export_jimeng_project(masked, tmpdir)
            with open(os.path.join(tmpdir, "shots", "E01.md"), encoding="utf-8") as fp:
                md = fp.read()
        self.assertIn("戴着口罩说话", md)
        self.assertNotIn("嘴唇随每个字清晰地一开一合，说：“小蒋，这是人事部刚给我的。”", md)

        # gate log: a script rebuilt after its verdicts no longer matches the last recorded round
        with tempfile.TemporaryDirectory() as wd:
            heard = _heard(self.demo_script, folder=wd)
            self.assertEqual(gates.gate_log_report(wd, heard)["problems"], [])
            rebuilt = _heard(self.demo_script)
            rebuilt["meta"]["gates"]["cold"]["hash"] = "0" * 16
            self.assertTrue(gates.gate_log_report(wd, rebuilt)["problems"])


class TestSelectionAndRepairs(unittest.TestCase):
    """Select, don't veto: blind ranking among references; holes need two readers; repairs may not explain."""

    def setUp(self) -> None:
        with open(DEMO_SCRIPT_PATH, "r", encoding="utf-8") as fp:
            self.demo = json.load(fp)

    def _variant(self, k):
        sc = copy.deepcopy(self.demo)
        first = next(x for x in sc["shots"] if str(x.get("dialogue") or "").strip())
        first["dialogue"] = f"小蒋，这是第{k}版。"
        return sc

    def test_selection_ranks_candidates_blind_among_references(self) -> None:
        from drama_forge import selection

        cands = [(f"c{k}", self._variant(k)) for k in (1, 2, 3)]
        prompts, key = selection.select_prompts(cands, readers=3, refs=5, seed=7)
        self.assertEqual(len(prompts), 3)
        self.assertEqual(len(key["items"]), 8)
        self.assertNotIn("c1", prompts[0])  # readers see neutral IDs only
        self.assertIn("第1版", prompts[0])
        self.assertIn("参考", prompts[0])
        refs = [it["label"] for it in key["items"] if it["kind"] == "reference"]
        self.assertTrue(all(r in ("p0", "p1", "p2", "p3", "p4", "p5") for r in refs))  # a gag sits among the short references

        def answer(panel, best_first):
            order = sorted(panel, key=lambda rid: best_first.index(key["items"][panel[rid]]["label"]))
            return {"ranking": order, "items": {rid: {"reason": key["items"][panel[rid]]["label"], "confusing": False}
                                                 for rid in panel}}

        labels = ["c2"] + refs[:2] + ["c1"] + refs[2:] + ["c3"]
        res = selection.judge_selection(key, [answer(p, labels) for p in key["panels"]])
        self.assertEqual(res["winner"], "c2")
        self.assertEqual(res["winner_mean_rank"], 1.0)
        self.assertTrue(res["above_median"])
        self.assertEqual([c["label"] for c in res["candidates"]], ["c2", "c1", "c3"])
        # a candidate two readers cannot follow is not picked, whatever its rank
        lost = [answer(p, labels) for p in key["panels"]]
        for a, panel in zip(lost[:2], key["panels"]):
            rid = next(r for r in panel if key["items"][panel[r]]["label"] == "c2")
            a["items"][rid]["confusing"] = True
        self.assertEqual(selection.judge_selection(key, lost)["winner"], "c1")
        # behind every reference: picked anyway, but not above the median
        last = ["c2"]
        tail = refs + ["c1", "c3"]
        res = selection.judge_selection(key, [answer(p, tail[:5] + last + tail[5:]) for p in key["panels"]])
        self.assertFalse(res["above_median"])
        with self.assertRaises(ValueError):
            selection.judge_selection(key, [{"ranking": ["X01"]}] * 3)

    def test_select_cli_stamps_the_winner(self) -> None:
        with tempfile.TemporaryDirectory() as wd:
            paths = []
            for k in (1, 2, 3):
                pth = os.path.join(wd, f"cand{k}.json")
                with open(pth, "w", encoding="utf-8") as fp:
                    json.dump(self._variant(k), fp, ensure_ascii=False)
                paths.append(pth)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(cli_main(["select", "prompt", *paths, "--out", os.path.join(wd, "select"), "--seed", "3", "--json"]), 0)
            made = json.loads(buf.getvalue())
            with open(made["key"], encoding="utf-8") as fp:
                key = json.load(fp)
            answers = []
            for k, panel in enumerate(key["panels"], 1):
                order = sorted(panel, key=lambda rid: (key["items"][panel[rid]]["label"] != paths[2], rid))
                ap = os.path.join(wd, f"a{k}.json")
                with open(ap, "w", encoding="utf-8") as fp:
                    json.dump({"ranking": order, "items": {}}, fp)
                answers += ["--answer", ap]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli_main(["select", "record", made["key"], *answers]), 0)
            with open(paths[2], encoding="utf-8") as fp:
                won = json.load(fp)
            self.assertEqual(won["meta"]["selection"]["winner_mean_rank"], 1.0)
            self.assertIn("小蒋，这是第3版。", won["meta"]["selection"]["lines"])
            self.assertTrue(os.path.isfile(os.path.join(wd, "selection_log.jsonl")))
            self.assertTrue(os.path.isfile(os.path.join(wd, "select", "select_r1_result.json")))

    def test_opening_ranked_among_reference_openings(self) -> None:
        from drama_forge import gates, selection

        prompt = gates.gate_prompt(self.demo, "opening")
        self.assertIn("小蒋，这是人事部刚给我的", prompt)
        self.assertNotIn("任命书", prompt)
        _, key = selection.opening_panel(self.demo)
        self.assertEqual(len(key), 6)
        self.assertTrue(gates.judge(self.demo, "opening", _top_opening(self.demo))["passed"])
        bottom = {"ranking": sorted(key, key=lambda k: key[k] == "ours")}
        self.assertEqual([f["code"] for f in gates.judge(self.demo, "opening", bottom)["failures"]], ["OPENING_BOTTOM"])
        fourth = sorted(key, key=lambda k: key[k] == "ours")
        fourth.insert(3, fourth.pop())
        self.assertTrue(gates.judge(self.demo, "opening", {"ranking": fourth})["passed"])

    def test_room_counts_what_two_readers_find(self) -> None:
        from drama_forge import gates

        hole = {"lines": ["这是你二十万奖金"], "problem": "人事部怎么会让老板递", "aloud": True}
        other = {"lines": ["这破班谁爱上谁上"], "problem": "别的", "aloud": True}
        one = [dict(PASSING_ROOM, holes=[hole]), PASSING_ROOM, PASSING_ROOM]
        self.assertTrue(gates.judge(self.demo, "room", one)["passed"])  # one reader's hole is taste
        apart = [dict(PASSING_ROOM, holes=[hole]), dict(PASSING_ROOM, holes=[other]), PASSING_ROOM]
        self.assertTrue(gates.judge(self.demo, "room", apart)["passed"])  # two holes, but not the same one
        two = [dict(PASSING_ROOM, holes=[hole]), dict(PASSING_ROOM, holes=[dict(hole, problem="说法不同")]), PASSING_ROOM]
        res = gates.judge(self.demo, "room", two)
        self.assertEqual([f["code"] for f in res["failures"]], ["ROOM_HOLE"])
        self.assertIn("2 of 3", res["failures"][0]["detail"])
        # the same doubt pinned to different lines is still one hole two readers found
        rent1 = {"lines": ["这破班谁爱上谁上"], "problem": "下个月房租怎么交，没交代", "aloud": True}
        rent2 = {"lines": ["意思是，谁抢我这班"], "problem": "辞职了房租怎么交没交代", "aloud": True}
        same = [dict(PASSING_ROOM, holes=[rent1]), dict(PASSING_ROOM, holes=[rent2]), PASSING_ROOM]
        self.assertEqual([f["code"] for f in gates.judge(self.demo, "room", same)["failures"]], ["ROOM_HOLE"])
        debate = dict(PASSING_ROOM, debate={"from": "x", "to": "y", "lines": 12})
        self.assertTrue(gates.judge(self.demo, "room", [debate, PASSING_ROOM, PASSING_ROOM])["passed"])
        self.assertFalse(gates.judge(self.demo, "room", [debate, debate, PASSING_ROOM])["passed"])
        with self.assertRaises(ValueError):
            gates.record_gate(copy.deepcopy(self.demo), "room", PASSING_ROOM)

    def test_changed_lines_are_heard_alone(self) -> None:
        from drama_forge import gates

        heard = _heard(self.demo)
        cut = copy.deepcopy(heard)
        spoken = [x for x in cut["shots"] if str(x.get("dialogue") or "").strip()]
        spoken[2]["dialogue"] = ""  # a cut is not a change
        self.assertEqual(gates.gate_text(cut, "lines"), "")
        fixed = copy.deepcopy(heard)
        spoken = [x for x in fixed["shots"] if str(x.get("dialogue") or "").strip()]
        spoken[3]["dialogue"] = "我鼻塞，以为油是精华。"
        prompt = gates.gate_prompt(fixed, "lines")
        self.assertIn("我鼻塞，以为油是精华", prompt)
        self.assertIn("上一句", prompt)
        self.assertEqual(gates.gate_status(fixed)["gates"]["lines"], "missing")
        bad = gates.judge(fixed, "lines", {"lines": [{"n": 1, "for": "audience", "why": "替观众解释"}]})
        self.assertEqual([f["code"] for f in bad["failures"]], ["LINE_FOR_AUDIENCE"])
        gates.record_gate(fixed, "lines", {"lines": [{"n": 1, "for": "room", "why": "吵架时会说"}]})
        self.assertEqual(gates.gate_status(fixed)["gates"]["lines"], "passed")
        with self.assertRaises(ValueError):
            gates.judge(fixed, "lines", {"lines": []})

    def test_cold_reader_on_times_amounts_and_who_could_know(self) -> None:
        from drama_forge import gates

        prompt = gates.gate_prompt(self.demo, "cold")
        self.assertIn("day_or_night", prompt)
        self.assertIn("二十万", prompt.split("下面这张表")[1])
        self.assertIn("cannot_know", prompt)
        codes = lambda a: [f["code"] for f in gates.judge(self.demo, "cold", a)["failures"]]  # noqa: E731
        self.assertEqual(codes(dict(PASSING_COLD, cannot_know=[{"line": "他就是想甩锅", "who": "邻居", "why": "邻居不可能知道"}])),
                         ["LISTENER_CANNOT_KNOW"])
        self.assertEqual(codes(dict(PASSING_COLD, amounts=[{"amount": "二十万", "what": "听不出"}])), ["LISTENER_AMOUNT"])
        self.assertEqual(codes(dict(PASSING_COLD, clock=dict(PASSING_COLD["clock"], conflict="十二点开席，一点多才到"))), ["LISTENER_CLOCK"])
        no_clock = copy.deepcopy(PASSING_COLD)
        del no_clock["clock"]
        with self.assertRaises(ValueError):
            gates.judge(self.demo, "cold", no_clock)
        timed = copy.deepcopy(self.demo)
        next(x for x in timed["shots"] if str(x.get("dialogue") or "").strip())["dialogue"] = "小蒋，三点前签字。"
        self.assertEqual([f["code"] for f in gates.judge(timed, "cold", dict(PASSING_COLD, clock=dict(PASSING_COLD["clock"], day_or_night="听不出")))["failures"]],
                         ["LISTENER_CLOCK"])

    def test_a_reader_who_knows_is_not_counted_as_lost(self) -> None:
        """「听不出」 about a side detail (which day, who pays) is not "cannot tell" (holdout-4 P03, P04, P10, P12)."""
        from drama_forge import gates

        timed = copy.deepcopy(self.demo)
        next(x for x in timed["shots"] if str(x.get("dialogue") or "").strip())["dialogue"] = "小蒋，三点前签字。"
        codes = lambda a: [f["code"] for f in gates.judge(timed, "cold", a)["failures"]]  # noqa: E731
        clock = lambda now: dict(PASSING_COLD, clock=dict(PASSING_COLD["clock"], event="三点签字", now=now))  # noqa: E731
        for now in ("大半夜（凌晨，早于六点），哪天听不出", "上午，九点半之前；哪天听不出", "今天晚上，十点之前（具体几点听不出）"):
            self.assertEqual(codes(clock(now)), [], now)
        for now in ("听不出", "听不出（没说几点）", "白天还是晚上听不出", ""):
            self.assertEqual(codes(clock(now)), ["LISTENER_CLOCK"], now)
        knows = [{"amount": "二十万", "what": "把没来的同桌P进照片的费用，谁付听不出"}]
        self.assertEqual(codes(dict(PASSING_COLD, amounts=knows)), [])
        self.assertEqual(codes(dict(PASSING_COLD, amounts=[{"amount": "二十万", "what": "听不出是什么钱"}])), ["LISTENER_AMOUNT"])

    def test_amounts_said_the_way_money_is_said(self) -> None:
        from drama_forge import gates

        found = lambda s: gates._AMOUNT_RE.findall(s)  # noqa: E731
        self.assertEqual(found("一万二，开春的补课费。"), ["一万二"])
        self.assertEqual(found("押金三千不退"), ["三千"])
        self.assertEqual(found("我身上就三百二。"), ["三百二"])
        self.assertEqual(found("罚款两千块，两万块钱，2000元，3万"), ["两千块", "两万块钱", "2000元", "3万"])
        for counted in ("八千步", "千年虫", "三千遍", "第一百", "十万八千里", "1999年"):
            self.assertEqual(found(counted), [], counted)

    def test_a_named_genre_routes_to_a_genre_piece(self) -> None:
        from drama_forge.modes import recommend_mode

        d = recommend_mode("来个细思极恐的，不要血腥")
        self.assertEqual(d["decided_by"], "shape")
        self.assertIn("不是喜剧", d["tone_note"])

    def test_a_new_addressee_is_a_new_turn(self) -> None:
        from drama_forge import gates

        sc = copy.deepcopy(self.demo)
        spoken = [x for x in sc["shots"] if str(x.get("dialogue") or "").strip()]
        spoken[1]["speaker"], spoken[1]["characters"] = spoken[0]["speaker"], [spoken[0]["speaker"]]
        spoken[1]["dialogue"] = "妈，我晚点回。"
        rows = [r[2] for r in gates.blind_rows(sc)]
        self.assertTrue(any(r.startswith("妈，我晚点回。") for r in rows), rows)  # not glued onto the line before
        self.assertEqual(rows[0], "小蒋，这是人事部刚给我的。")
        self.assertEqual(gates.vocative("我妈，昨天来了", []), "")
        self.assertEqual(gates.vocative("葛经理！口罩呢", []), "葛经理")

    def test_by_ear_lint(self) -> None:
        sc = copy.deepcopy(self.demo)
        spoken = [x for x in sc["shots"] if str(x.get("dialogue") or "").strip()]
        spoken[0]["dialogue"] = "没空，我爸六十大寿我都赶不上。爸？车晚点四个小时。"
        spoken[1]["dialogue"] = "十二点开席。"
        sc["meta"]["form"] = "story"
        sc["strategy"]["turn_object"] = "任命书"
        codes = [i["code"] for i in lint_script(sc)["issues"]]
        for c in ("FIRST_LINE_SETUP", "ADDRESSEE_SWITCH", "CLOCK_NO_DAYPART"):
            self.assertIn(c, codes)
        self.assertNotIn("TURN_OBJECT_UNSAID", codes)
        sc["strategy"]["turn_object"] = "口罩"
        self.assertIn("TURN_OBJECT_UNSAID", [i["code"] for i in lint_script(sc)["issues"]])
        clean = [i["code"] for i in lint_script(self.demo)["issues"]]
        for c in ("FIRST_LINE_SETUP", "ADDRESSEE_SWITCH", "CLOCK_NO_DAYPART", "TURN_OBJECT_UNSAID"):
            self.assertNotIn(c, clean)

    def test_cut_a_beat(self) -> None:
        from drama_forge.editor import cut_shot

        sc = copy.deepcopy(self.demo)
        sc["production_notes"] = dict(sc.get("production_notes") or {}, editing_cues=["Shot 3 BGM 骤停", "第5镜 定格", "Shot 7 急推"])
        out = cut_shot(sc, 3)
        self.assertEqual(len(out["shots"]), len(sc["shots"]) - 1)
        self.assertEqual([s["shot_id"] for s in out["shots"]], list(range(1, len(out["shots"]) + 1)))
        self.assertEqual([seg["shot_ids"] for seg in out["segments"]], [[1, 2], [3, 4], [5, 6], [7]])
        self.assertEqual(out["production_notes"]["editing_cues"], ["第4镜 定格", "Shot 6 急推"])
        self.assertEqual(out["shots"][2]["start_sec"], out["shots"][1]["end_sec"])
        with self.assertRaises(ValueError):
            cut_shot(sc, 99)

    def test_out_of_rounds_delivers_with_flaws(self) -> None:
        from drama_forge import workflow
        from drama_forge.gates import append_gate_log, record_gate

        with tempfile.TemporaryDirectory() as wd:
            export_all(self.demo, wd)
            heard = _heard(self.demo, folder=wd)
            entry = record_gate(heard, "cold", dict(PASSING_COLD, contradictions=["两句打架"]))
            append_gate_log(wd, "cold", entry)
            with open(os.path.join(wd, "script.json"), "w", encoding="utf-8") as fp:
                json.dump(heard, fp, ensure_ascii=False)
            early = workflow.check_project(wd)
            self.assertFalse(early["ok"])  # rounds left: rewrite and hear again
            for _ in range(2):
                append_gate_log(wd, "cold", entry)
            out = workflow.check_project(wd)
            self.assertTrue(out["ok"], out)
            self.assertTrue(any("LISTENER_CONTRADICTION" in f for f in out["flaws"]))
            self.assertEqual(out["selection"]["winner_mean_rank"], 2.0)
            bare = copy.deepcopy(heard)
            del bare["meta"]["selection"]
            with open(os.path.join(wd, "script.json"), "w", encoding="utf-8") as fp:
                json.dump(bare, fp, ensure_ascii=False)
            self.assertTrue(any("no selection record" in p for p in workflow.check_project(wd)["problems"]))


if __name__ == "__main__":
    unittest.main()
