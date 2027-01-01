"""自己打 AI、覆盤分析。"""

import json
import tempfile
import unittest
from pathlib import Path

import helpers  # noqa: F401

from holotcg import human
from holotcg.analysis import analyze_frame, state_at
from holotcg.engine import replay
from holotcg.human import PUT_ASKS
from holotcg.state import Action


def setUpModule():
    global _restore
    from helpers import use_tiny_model
    _restore = use_tiny_model()


def tearDownModule():
    _restore()


class HumanGame(human.HumanGame):
    """沒指定牌組就用兩副預組。"""

    def __init__(self, human_seat=0, human_deck=("justice", 0), ai_deck=("advent", 0), **kw):
        super().__init__(human_seat, human_deck, ai_deck, **kw)


def play_out(g: HumanGame):
    """一直選第一個選項（開局不選「不放中心成員」）。"""
    while not g.st.over:
        texts = [o["text"] for o in g.view()["decision"]["options"]]
        g.act(1 if texts[0] == "不放中心成員" else 0)


class TestHumanGame(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def test_view_hides_opponent_secrets(self):
        """送到畫面的資料本身就不含對手手牌、生命、牌組內容（不只是不顯示）。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        for _ in range(30):
            if g.st.over:
                break
            v = g.view()
            opp = v["snap"]["players"][1]
            self.assertTrue(all(x == "?" for x in opp["hand"]))
            for player_state in v["snap"]["players"]:
                self.assertTrue(all(x == "?" for x in player_state["life"]))
                self.assertEqual(player_state["deck_top"], [])
            for m in [opp["center"], opp["collab"], *opp["back"]]:
                if m and m.get("face_down"):
                    self.assertNotIn("stack", m)
            # 對手祕密的選擇在紀錄裡不顯示卡名
            secret = [l["text"] for l in v["log"] if l["actor"] == 1 and "背面朝上" in l["text"]]
            self.assertTrue(all("放一位成員" in t for t in secret))
            texts = [o["text"] for o in v["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)

    def test_frames_cover_every_step_without_secrets(self):
        """動畫用的每一步場面：步數和紀錄一致、最後一格就是現在的場面，而且一樣遮掉對手的祕密。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        seen = 0
        while True:
            v = g.view()
            seen += len(v["frames"])
            self.assertEqual(seen, len(v["log"]))
            if v["frames"]:
                self.assertEqual(v["frames"][-1]["snap"], v["snap"])
            for snap in [v["start"], *(f["snap"] for f in v["frames"])]:
                opp = snap["players"][1]
                self.assertTrue(all(x == "?" for x in opp["hand"]))
                for player_state in snap["players"]:
                    self.assertTrue(all(x == "?" for x in player_state["life"]))
                    self.assertEqual(player_state["deck_top"], [])
                for m in [opp["center"], opp["collab"], *opp["back"]]:
                    if m and m.get("face_down"):
                        self.assertNotIn("stack", m)
                if snap["pending"]:
                    self.assertEqual(snap["pending"]["player"], 0)
            for f in v["frames"]:
                self.assertEqual(f["card"] is not None, f["kind"] in ("place", "bloom", "support"))
                self.assertEqual(f["args"] is not None, f["kind"] in ("arts", "send_cheer", "oshi_skill"))
            if g.st.over:
                break
            texts = [o["text"] for o in v["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)

    def test_must_place_a_center_at_setup(self):
        """快速手冊 ⑦、規則書 p.10：有 Debut 就要放一張在中心。對打時不給「不放」的選項，硬選也不行。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        while g.st.pending.kind != "setup_center":
            g.act(0)
        kinds = [a.kind for a in g.st.pending.options]
        shown = [o["i"] for o in g.view()["decision"]["options"]]
        self.assertEqual(shown, [i for i, k in enumerate(kinds) if k == "setup_center"])
        with self.assertRaises(ValueError):
            g.act(kinds.index("setup_no_center"))

    def test_same_level_cards_are_told_apart_by_number(self):
        """同名同等級的卡（兩種 AZKi 2nd），選項文字要看得出是哪一張。"""
        from helpers import make_state
        from holotcg.replay_view import describe
        from holotcg.state import Action
        state = make_state({"center": "hBP07-067", "hand": ["hBP07-068", "hBP07-069"]})
        uid = state.players[0].center.uid
        texts = [describe(state, 0, Action("bloom", (n, uid))) for n in ("hBP07-068", "hBP07-069")]
        self.assertIn("hBP07-068", texts[0])
        self.assertIn("hBP07-069", texts[1])

    def test_single_choices_wait_for_the_human(self):
        """7.4～7.6：只有一位成員能收吶喊、只剩「結束」可選時也停下來等人按；紀錄照樣能重現。文字用我方、敵方。"""
        for seat in (0, 1):
            g = HumanGame(human_seat=seat, ai="rule", seed=12, save_dir=self.dir.name)
            alone = set()
            while not g.st.over:
                state = g.st
                self.assertEqual(state.pending.player, seat)
                kinds = [a.kind for a in state.pending.options]
                if len(kinds) == 1:
                    alone.add(kinds[0])
                # 先做別的動作，最後才按結束
                g.act(next((i for i, k in enumerate(kinds) if not k.startswith("end_") and k != "setup_no_center"), 0))
            self.assertLessEqual({"end_main", "end_performance"}, alone)
            turns = {t for t, owner in enumerate(state.turn_owners) if owner == seat}
            ends = sum(1 for p, a in state.history if p == seat and a.kind == "end_main")
            self.assertGreaterEqual(ends, len(turns) - 1)  # 每個自己的回合都按過（最後一回合可能沒走完）
            rec = g.record()
            self.assertEqual(replay(rec).players, g.st.players)
            texts = [e["text"] for e in g.log] + [c for e in g.log for c in e["changes"]]
            self.assertFalse([t for t in texts if "P1" in t or "P2" in t])
            self.assertTrue([t for t in texts if "我方" in t] and [t for t in texts if "敵方" in t])

    def game_at(self, p0, p1=None, **kw):
        """把對局換成擺好的場面（人是玩家 0）。"""
        from helpers import make_state
        from holotcg.card_art import Faces
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        g.st = make_state(p0, p1 or {"center": "hBP07-064", "back": ["hBP07-064"], "deck": ["hBP07-064"] * 5}, manual=(0,), **kw)
        g.st.fired, g.hand, g.faces = [], [], Faces(g.st)
        g.start = g._snap()
        return g

    def test_the_clicked_copy_leaves_the_hand(self):
        """手上有好幾張一樣的：打出第幾張，畫面上就少第幾張，其他的順序不動。"""
        a, b, c = "hBP07-063", "hBP07-064", "hBP07-066"
        for spot, left in ((0, [b, a, c, a]), (2, [a, b, c, a]), (4, [a, b, a, c]), (None, [b, a, c, a]), (1, [b, a, c, a])):  # 1 不是這張卡：不理它
            g = self.game_at({"center": b, "hand": [a, b, a, c, a], "deck": [b] * 5})
            i = next(i for i, o in enumerate(g.st.pending.options) if o.kind == "place" and o.args[0] == a)
            g.act(i, spot)
            self.assertEqual(g.start["players"][0]["hand"], [a, b, a, c, a])
            self.assertEqual(g.frames[0]["snap"]["players"][0]["hand"], left)
            self.assertEqual(g.frames[0]["hand"], spot if spot in (0, 2, 4) else 0)
            self.assertEqual(sorted(left), sorted(g.st.card_number[x] for x in g.st.players[0].hand))

    def test_options_count_the_copies(self):
        """從牌組或看到的牌選卡時，同一種卡附上實際張數，畫面才能擺出一樣多張。"""
        a, b = "hBP07-064", "hBP07-063"
        g = self.game_at({"center": a, "hand": [a, "hBP01-104"], "deck": [a, b, a, a, "hBP07-069"]})
        g.act(next(i for i, o in enumerate(g.st.pending.options) if o.kind == "support"))
        self.assertEqual({o["card"]: o["copies"] for o in g.view()["decision"]["options"] if o["card"]}, {a: 3, b: 1})
        g = self.game_at({"center": a, "hand": [a, "hSD01-018"], "deck": ["hSD14-010", a, "hSD14-010", a, a, "hSD14-010"]})
        g.act(next(i for i, o in enumerate(g.st.pending.options) if o.kind == "support"))
        self.assertEqual({o["card"]: o["copies"] for o in g.view()["decision"]["options"] if o["card"]}, {"hSD14-010": 2})  # 只算看到的 5 張

    def test_setup_ends_only_when_the_human_says_so(self):
        """6.2.1.10：沒有 Debut 可以再放時，也等人按「設定完成」才開始。"""
        alone = 0
        for seed in range(12, 30):
            g = HumanGame(human_seat=0, human_deck=("azki", 0), ai="rule", seed=seed, save_dir=self.dir.name)
            while g.st.step == "setup" and not g.st.over:
                kinds = [a.kind for a in g.st.pending.options]
                alone += kinds == ["setup_done"]
                g.act(0)
            self.assertEqual(sum(p == 0 and a.kind == "setup_done" for p, a in g.st.history), 1)
        self.assertGreater(alone, 0)

    def test_cheer_waits_even_with_only_a_center(self):
        """7.4：場上只有中心成員時，吶喊也等人自己送；沒有設定的一方（AI）照舊自動送。"""
        from helpers import make_state
        from holotcg.engine import apply
        from holotcg.state import Action
        for manual in ((), (0,)):
            state = make_state({"center": "hBP07-064", "hand": ["hBP07-064"], "deck": ["hBP07-064"] * 5, "cheer_deck": ["hY05-001"]},
                               {"center": "hBP07-064", "deck": ["hBP07-064"] * 5}, at="start", manual=manual)
            center = state.players[0].center
            if manual:
                self.assertEqual((state.pending.kind, state.pending.options), ("send_cheer", [Action("send_cheer", (center.uid,))]))
                self.assertEqual(center.attached, [])
                apply(state, state.pending.options[0])
            self.assertEqual(state.pending.kind, "main")
            self.assertEqual(len(state.players[0].center.attached), 1)

    def test_last_card_back_to_the_deck_waits_for_the_human(self):
        """「好きな順でデッキの下に戻す」：最後一張也等人放；AI 照舊自動。紀錄能重現，舊紀錄沒有這項設定也照舊。"""
        from helpers import A, make_state
        from holotcg.engine import MANUAL_KINDS, apply
        azki, n = "hBP07-064", "hSD01-018"
        for manual, asked in (((0,), 4), ((), 0)):
            state = make_state({"center": azki, "hand": [azki, n], "deck": ["hSD14-010"] + [azki] * 4 + ["hBP07-069"] * 3},
                               {"center": azki, "deck": [azki] * 5}, manual=manual)
            apply(state, A("support", n))
            apply(state, A("choose_card", "hSD14-010"))
            count = 0
            while state.pending.kind == "to_deck_bottom":
                count += 1
                apply(state, state.pending.options[0])
            self.assertEqual((count, state.pending.kind), (asked, "main"))
        seen = 0
        for seed in range(12, 18):
            g = HumanGame(human_seat=0, human_deck=("mio", 0), ai_deck=("azki", 0), ai="rule", seed=seed, save_dir=self.dir.name)
            while not g.st.over:
                d = g.st.pending
                seen += len(d.options) == 1 and d.kind in ("to_deck_bottom", "to_deck_top", "archive_to_deck_top")
                g.act(g.view()["decision"]["options"][0]["i"])
            rec = g.record()
            self.assertEqual(rec["manual_kinds"], list(MANUAL_KINDS))
            self.assertEqual(replay(rec).players, g.st.players)
        self.assertGreater(seen, 0)
        old = {**rec, "actions": []}
        del old["manual_kinds"]
        self.assertEqual(replay(old).manual_kinds, ("main", "performance", "send_cheer"))

    def ordering(self):
        """打到要把好幾張照順序放回牌組、已經選了第一張。"""
        for seed in range(12, 40):
            g = HumanGame(human_seat=0, human_deck=("mio", 0), ai_deck=("azki", 0), ai="rule", seed=seed, save_dir=self.dir.name)
            while not g.st.over:
                if g.st.pending.kind in PUT_ASKS and len(g.st.pending.options) > 1:
                    before = (g._snap(), g.st.copy(), len(g.log), g.record()["actions"])
                    g.act(g.view()["decision"]["options"][0]["i"])
                    if g.view()["redo"]:
                        return g, before
                    continue
                self.assertFalse(g.view()["redo"])
                g.act(g.view()["decision"]["options"][0]["i"])
        self.fail("沒有遇到要排順序的")

    def test_redo_the_order_of_cards_going_back(self):
        """放回牌組的順序，最後一張放下去之前可以重選：回到開始排之前，其他都不變。"""
        g, (snap, state, n, actions) = self.ordering()
        while len(g.st.pending.options) > 1 and (human.left_to_put(g.st.pending) or 2) > 1:  # 多選幾張也一樣
            g.act(g.view()["decision"]["options"][0]["i"])
        self.assertTrue(g.view()["redo"])
        g.redo()
        self.assertEqual((g.st.players, g.st.pending.options, len(g.log), g.record()["actions"]), (state.players, state.pending.options, n, actions))
        self.assertEqual(g.view()["snap"]["players"][0]["hand"], snap["players"][0]["hand"])
        self.assertEqual(json.loads(g.path.read_text(encoding="utf-8"))["actions"], actions)
        with self.assertRaises(ValueError):
            g.redo()  # 還沒選就沒有東西可以重選
        g.act(g.view()["decision"]["options"][-1]["i"])  # 換個順序
        self.assertTrue(g.view()["redo"])
        while g.view()["redo"]:
            g.act(g.view()["decision"]["options"][0]["i"])
        self.assertRaises(ValueError, g.redo)  # 全部放下去之後不能重選
        play_out(g)
        self.assertEqual(replay(g.record()).players, g.st.players)

    def test_resign(self):
        """投降：算輸，紀錄能重播、能分析、能匯入，不能接著打。"""
        from holotcg.analysis import analyze_frame, state_at
        from holotcg.backup import _good_record
        from holotcg.replay_view import build_replay
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        for _ in range(12):
            g.act(g.view()["decision"]["options"][0]["i"])
        g.resign()
        v, rec = g.view(), json.loads(g.path.read_text(encoding="utf-8"))
        self.assertEqual((v["result"], v["resigned"], v["decision"], v["log"][-1]["text"]), (["win", 1], True, None, "投降"))
        self.assertEqual((v["frames"][0]["snap"]["result"], v["frames"][0]["snap"]["fired"]), (["win", 1], []))
        self.assertEqual((rec["result"], rec["resigned"]), (["win", 1], 0))
        self.assertTrue(_good_record(rec))
        self.assertFalse(_good_record({**rec, "resigned": 1}))
        self.assertIsNone(HumanGame.resume(g.path))
        self.assertEqual(state_at(rec, len(rec["actions"])).result, ("win", 1))
        self.assertEqual(analyze_frame(rec, len(rec["actions"]), 32, 48, (0,))["value"]["rate"], 0.0)
        frames = build_replay(rec, False)["frames"]
        self.assertEqual((len(frames), frames[-1]["snap"]["result"], frames[-1]["changes"][-1]), (len(rec["actions"]) + 1, ["win", 1], "我方 投降"))
        self.assertRaises(ValueError, g.resign)

    def test_a_single_target_is_still_chosen_by_the_human(self):
        """推し技能只有一個目標時也讓人選；AI 照舊自動。用打過的那場同樣的場面：hBP09-004 打對手的 1st。"""
        from holotcg.engine import _must_ask_anyway
        from holotcg.state import Action, GameState
        import random
        state = GameState(seed=0, rng=random.Random(0), manual_steps=(0,), manual_kinds=("main", "*"))
        aim, skip = Action("choose_holomem", (5,)), Action("skip")
        self.assertTrue(_must_ask_anyway(state, "choose_holomem", 0, aim))
        self.assertFalse(_must_ask_anyway(state, "choose_holomem", 1, aim))  # AI
        self.assertFalse(_must_ask_anyway(state, "search_deck", 0, skip))  # 沒有東西可選
        self.assertFalse(_must_ask_anyway(state, "trigger_order", 0, Action("trigger", ("x", 1))))
        state.manual_kinds = ("main", "performance", "send_cheer")  # 舊紀錄照當時的設定重現
        self.assertFalse(_must_ask_anyway(state, "choose_holomem", 0, aim))

    def test_every_choice_has_a_prompt(self):
        """每種選擇都要有中文提示，不能露出英文代號。"""
        import re
        from pathlib import Path
        from holotcg.human import PROMPTS
        src = "".join(p.read_text(encoding="utf-8") for p in (Path(__file__).parent.parent / "holotcg").rglob("*.py"))
        kinds = set(re.findall(r'ask\(state, frame, [^"\n]+?, "([a-z_]+)"', src))
        self.assertGreater(len(kinds), 30)
        self.assertEqual(sorted(kinds - set(PROMPTS)), [])

    def test_options_carry_the_action_for_clicking_and_dragging(self):
        """畫面用滑鼠操作時靠 action 對應選項：和引擎的合法動作一致，指到的成員和手牌畫面上都找得到。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        seen = set()
        while not g.st.over:
            v = json.loads(json.dumps(g.view()))
            uids = {m["uid"] for player_state in v["snap"]["players"] for m in [player_state["center"], player_state["collab"], *player_state["back"]] if m}
            for o in v["decision"]["options"]:
                a = Action.from_json(o["action"])
                self.assertEqual(a, g.st.pending.options[o["i"]])
                seen.add(a.kind)
                if a.kind in ("place", "bloom", "support", "setup_center", "setup_back"):
                    self.assertIn(a.args[0], v["snap"]["players"][0]["hand"])
                if a.kind in ("collab", "baton", "arts", "send_cheer"):
                    self.assertIn(a.args[0], uids)
                if a.kind == "arts":
                    self.assertIn(a.args[2], uids)
                if a.kind in ("bloom", "support") and len(a.args) > 1:
                    self.assertIn(a.args[1], uids)
            g.act(v["decision"]["options"][0]["i"])
        self.assertLessEqual({"place", "collab", "arts", "send_cheer"}, seen)

    def test_revealed_cheer_is_in_the_snapshot_for_both_sides(self):
        """7.4.2、11.5.1：翻開的吶喊是公開的，畫面資料要有，送出去之後就沒有；和實際送到的那張相同。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        sides, n = set(), 0
        while not g.st.over:
            v = g.view()
            sides |= {f["snap"]["held"]["player"] for f in v["frames"] if f["snap"]["held"]}
            held, kind = v["snap"]["held"], v["decision"]["kind"]
            self.assertEqual(held is not None, kind == "send_cheer")
            if held:
                n += 1
                target = g.st.pending.options[0].args[0]
                g.act(0)
                snap = g.frames[0]["snap"]
                members = [m for m in [snap["players"][0]["center"], snap["players"][0]["collab"], *snap["players"][0]["back"]] if m]
                got = next((m for m in members if m["uid"] == target), None)
                if got:
                    self.assertEqual(got["attached"][-1], held["card"])
            else:
                g.act(v["decision"]["options"][0]["i"])
        self.assertGreater(n, 3)
        self.assertEqual(sides, {0, 1})

    def test_resume_unfinished_game(self):
        """伺服器重開：從自動存檔接著打，場面、選項、紀錄都和原本一樣，而且能打完；打完的不接。"""
        g = HumanGame(human_seat=1, ai="rule", seed=12, save_dir=self.dir.name)
        for _ in range(25):
            g.act(g.view()["decision"]["options"][0]["i"])
        self.assertFalse(g.st.over)
        again = HumanGame.resume(g.path)
        a, b = g.view(), again.view()
        for k in ("me", "names", "snap", "decision", "log", "record"):
            self.assertEqual(a[k], b[k], k)
        play_out(again)
        self.assertEqual(replay(json.loads(again.path.read_text(encoding="utf-8"))).players, again.st.players)
        self.assertIsNone(HumanGame.resume(again.path))

    def test_resume_keeps_the_note_of_automatic_choices(self):
        """自動重抽（6.2.1.7）的說明，重新整理後紀錄上還在。"""
        noted = 0
        for seed in range(1, 40):
            g = HumanGame(human_seat=0, ai="rule", seed=seed, save_dir=self.dir.name)
            if any("自動重抽" in line["text"] for line in g.log):
                noted += 1
                self.assertEqual(HumanGame.resume(g.path).log, g.log)
        self.assertGreater(noted, 0)

    def test_arts_bonus_is_shown_on_the_member(self):
        """hBP07-066 コラボエフェクト「選んだホロメンのアーツ+10」：選到的成員在畫面資料上看得到 +10，其他人沒有。"""
        from helpers import make_state
        from holotcg.engine import apply
        from holotcg.replay_view import snapshot
        from holotcg.state import Action
        state = make_state({"center": "hBP07-067", "back": ["hBP07-066", "hBP07-064"], "hand": ["hBP07-064"], "deck": ["hBP07-064"] * 5},
                           {"center": "hBP07-064", "deck": ["hBP07-064"] * 5})
        player_state = state.players[0]
        center, azki = player_state.center.uid, player_state.back[0].uid
        apply(state, Action("collab", (azki,)))
        while state.pending.kind != "main":
            a = next((a for a in state.pending.options if a.args and a.args[0] == center), state.pending.options[0])
            apply(state, a)
        self.assertEqual((state.turn, state.turn_player), (4, 0))  # 還在同一回合（手上有牌才不會自動結束）
        me = snapshot(state)["players"][0]
        self.assertEqual(me["center"]["arts_plus"], 10)
        self.assertEqual(me["collab"]["arts_plus"], 0)
        self.assertEqual([m["arts_plus"] for m in me["back"]], [0])

    def test_collab_frame_moves_deck_top_to_holopower(self):
        """8.4：聯動時牌組最上面 1 張放進 Holo 能量區，成員移到聯動位置，動畫才有東西可以播。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        found = 0
        while not g.st.over:
            v = g.view()
            prev = v["start"]
            for f in v["frames"]:
                if f["kind"] == "collab":
                    p = next(q for q in (0, 1) if not prev["players"][q]["collab"] and f["snap"]["players"][q]["collab"])
                    a, b = prev["players"][p], f["snap"]["players"][p]
                    self.assertEqual(b["holopower"], a["holopower"] + 1)
                    self.assertIn(b["collab"]["uid"], [m["uid"] for m in a["back"]])
                    found += 1
                prev = f["snap"]
            texts = [o["text"] for o in v["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)
        self.assertGreater(found, 0)

    def test_game_is_recorded_and_replayable(self):
        """自己打的對局自動存檔，格式和 AI 對打一樣，可以重現，打完有重播畫面。"""
        g = HumanGame(human_seat=1, ai="rule", seed=4, save_dir=self.dir.name)
        play_out(g)
        rec = json.loads(g.path.read_text(encoding="utf-8"))
        self.assertEqual(rec["format"], 2)
        again = replay(rec)
        self.assertEqual(again.result, g.st.result)
        self.assertTrue(g.path.with_suffix(".html").is_file())

    def test_hint_rates_every_option_without_changing_the_game(self):
        """提示：每個選項一個估計勝率，只用人看得到的資訊，不會改動對局。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        while len(g.st.pending.options) < 2 or g.st.pending.kind != "main":
            texts = [o["text"] for o in g.view()["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)
        before = json.dumps(g.record(), ensure_ascii=False)
        rates = g.advise(samples=32)["rates"]
        self.assertEqual(len(rates), len(g.st.pending.options))
        self.assertTrue(all(0 <= r <= 1 for r in rates))
        self.assertEqual(json.dumps(g.record(), ensure_ascii=False), before)
        self.assertEqual(g.advise(samples=32)["rates"], rates)  # 同一個選擇再問一次，答案相同

    def test_first_pick_is_recorded_only_with_the_answer(self):
        """先想再看：記下看答案前選的，和最後出的分開；接續、覆盤都讀得到，重現不受影響。"""
        g = HumanGame(human_seat=0, ai="rule", seed=12, save_dir=self.dir.name)
        while len(g.st.pending.options) < 3 or g.st.pending.kind != "main":
            texts = [o["text"] for o in g.view()["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)
        h, n, opts = g.advise(), len(g.log), [o.to_json() for o in g.st.pending.options]
        first = next(i for i in range(len(opts)) if i != h["best"])
        g.act(h["best"], first=first)
        self.assertEqual(g.first, [{"n": n, "first": opts[first], "best": opts[h["best"]], "rate": h["rates"][first],
                                    "top": h["rates"][h["best"]]}])
        rec = json.loads(g.path.read_text(encoding="utf-8"))
        self.assertEqual(rec["first_picks"], g.first)
        self.assertEqual(rec["actions"][n][1], opts[h["best"]])
        out = analyze_frame(rec, n, 2, 0, players=(0,))
        self.assertEqual((out["chosen"], out["played"]), (opts[first], opts[h["best"]]))
        self.assertEqual(HumanGame.resume(g.path).first, g.first)
        if not g.st.over:
            g.act(0 if g.view()["decision"]["options"][0]["i"] == 0 else 1, first=0)  # 沒有先算答案：不記
        self.assertEqual(len(g.first), 1)

    def test_match_has_no_hints_and_hides_the_opponents_list(self):
        """模擬賽：沒有提示、開打前只知道對手的推し；打完才看得到牌組。"""
        g = HumanGame(human_seat=0, human_deck=("kaela", 0), ai_deck=("2524TW", 0), ai="rule", seed=3, save_dir=self.dir.name, match=True)
        v = g.view()
        self.assertTrue(v["match"])
        self.assertIsNone(v["decks"][1])
        self.assertIsNotNone(v["decks"][0])
        self.assertNotIn("2524TW", json.dumps(v, ensure_ascii=False))
        self.assertTrue(all(o["why"] is None for o in v["decision"]["options"]))
        with self.assertRaises(ValueError):
            g.advise()
        self.assertTrue(HumanGame.resume(g.path).match)
        play_out(g)
        self.assertIsNotNone(g.view()["decks"][1])
        self.assertTrue(json.loads(g.path.read_text(encoding="utf-8"))["match"])

    def test_choice_given_by_a_rule_not_a_card(self):
        """「再用一次同一個藝能」（5.25）是規則給的選擇，沒有卡號：說明不能當掉（遇到，之後怎麼按都說「沒有這個選項」）。"""
        from types import SimpleNamespace
        from holotcg.human import prompt_text
        d = SimpleNamespace(kind="arts_again", info={"effect": "rule:arts_again"}, options=[], player=0)
        self.assertEqual(prompt_text(SimpleNamespace(turn=3), d), "要再用一次藝能嗎？")

    def test_every_opponent_level_has_a_name(self):
        """選得到的對手都有中文名稱，不會把檔名寫進畫面。有模型時只有最強的那個。"""
        from unittest import mock
        from holotcg import app
        from holotcg.human import AI_NAMES
        ais = {}
        for model in (True, False):
            with mock.patch.object(app, "has_model", lambda: model):
                ais[model] = app.Server().options()["ais"]
        self.assertEqual(ais[True], ["policy"])
        page = (Path(__file__).resolve().parent.parent / "holotcg" / "play_template.html").read_text(encoding="utf-8")
        for n in ais[True] + ais[False]:
            self.assertIn(n, AI_NAMES)
            self.assertIn(f'["{n}", "{AI_NAMES[n]}"', page)

    def test_options_tell_same_named_members_apart(self):
        """同名成員的選項要分得出是哪一張：後台寫第幾個，並附上卡號給畫面顯示卡圖。"""
        from helpers import make_state
        from holotcg.human import option_card
        from holotcg.replay_view import describe
        from holotcg.state import Action
        state = make_state({"center": "hBP07-064", "back": ["hBP07-063", "hBP07-063", "hBP01-044"]})
        acts = [Action("collab", (h.uid,)) for h in state.players[0].back]
        self.assertEqual(len({describe(state, 0, a) for a in acts}), 3)
        self.assertEqual([option_card(state, a) for a in acts], ["hBP07-063", "hBP07-063", "hBP01-044"])
        self.assertEqual(option_card(state, Action("bloom", ("hBP07-067", acts[0].args[0]))), "hBP07-067")
        self.assertIsNone(option_card(state, Action("end_main", ())))

    def test_saved_after_every_move(self):
        g = HumanGame(human_seat=0, ai="rule", seed=5, save_dir=self.dir.name)
        for _ in range(5):
            texts = [o["text"] for o in g.view()["decision"]["options"]]
            g.act(1 if texts[0] == "不放中心成員" else 0)
            rec = json.loads(g.path.read_text(encoding="utf-8"))
            self.assertEqual(len(rec["actions"]), len(g.st.history))

    def test_wrong_turn_rejected(self):
        g = HumanGame(human_seat=0, ai="rule", seed=6, save_dir=self.dir.name)
        with self.assertRaises(ValueError):
            g.act(999)


class TestAbilityLabels(unittest.TestCase):
    def test_each_ability_is_labelled(self):
        """每段效果都標明是贈禮、聯動效果、Bloom 效果還是藝能，文字照日文原文，順序和卡面一樣。"""
        from holotcg.cards import card_db
        from holotcg.replay_view import abilities
        for n, c in card_db().items():
            with self.subTest(n):
                abs_ = abilities(n)
                self.assertEqual([a["text"] for a in abs_ if a["type"] in ("gift", "collab", "bloom")],
                                 [k["text"]["jp"] for k in c.raw.get("keywords", [])])
                self.assertEqual([(a["name"], a["text"]) for a in abs_ if a["type"] == "arts"], [(a.name, a.text) for a in c.arts])
                self.assertEqual(sum(a["type"] == "oshi" for a in abs_), len(c.raw.get("oshi_skills", [])))
                self.assertTrue(all(a["label"] for a in abs_))
        labels = [a["label"] for a in abilities("hSD13-012")]  # GiGi：贈禮在藝能前面
        self.assertIn("贈禮", labels)
        self.assertLess(labels.index("贈禮"), labels.index("藝能"))


class TestAnalysis(unittest.TestCase):
    def test_curve_while_someone_searches_the_deck(self):
        """勝率曲線剛好停在「從牌組找卡」時，找牌的人看到的牌組要照實，選項才都還在牌組裡。"""
        import random

        from holotcg.agents import make_ai
        from holotcg.determinize import determinize
        from holotcg.engine import apply, new_game
        from holotcg.play import deck
        from holotcg.state import Action
        from holotcg.view import observe
        found = 0
        for seed in range(4):
            state = new_game(deck("azki", 0), deck("moona", 0), seed)
            ai = make_ai("rule", seed)
            while not state.over:
                d = state.pending
                if d.kind == "search_deck":
                    found += 1
                    for k in range(10):
                        s = determinize(state, None, random.Random(k))
                        in_deck = {s.card_number[c] for c in s.players[d.player].deck}
                        self.assertLessEqual({a.args[0] for a in d.options if a.kind == "choose_card"}, in_deck)
                apply(state, Action.from_json(ai.choose(observe(state, d.player))))
        self.assertGreater(found, 5)

    def test_analyze_frame(self):
        """覆盤：某一步每個選項都有模擬場數和信賴區間；勝率曲線的點在 0～1 之間。"""
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(human_seat=0, ai="rule", seed=8, save_dir=d)
            play_out(g)
            rec = g.record()
        i = next(i for i in range(len(rec["actions"]))
                 if (s := state_at(rec, i)).pending.kind == "main" and len(s.pending.options) > 1)
        out = analyze_frame(rec, i, decision_rollouts=2, curve_rollouts=2, players=(0, 1))
        self.assertEqual(len(out["options"]), len(state_at(rec, i).pending.options))
        for o in out["options"]:
            self.assertEqual(o["n"], 2)
            self.assertLessEqual(o["lo"], o["rate"])
            self.assertLessEqual(o["rate"], o["hi"])
            self.assertTrue(o["text"])
        self.assertTrue(0 <= out["value"]["rate"] <= 1)

    def test_review_explains_the_recommendation(self):
        """覆盤附上對打時的推薦：勝率和當時畫面上的一樣，另外有理由；對手的選擇沒有。"""
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(human_seat=0, ai="rule", seed=8, save_dir=d)
            while g.st.pending.kind != "main" or len(g.st.pending.options) < 2:
                g.act(1 if g.view()["decision"]["options"][0]["text"] == "不放中心成員" else 0)
            live, i = g.advise(), len(g.log)
            play_out(g)
            rec = json.loads(json.dumps(g.record()))
        adv = analyze_frame(rec, i, 1, 0, players=(0, 1))["advice"]
        mine = state_at(rec, i).pending.options.index(Action.from_json(rec["actions"][i][1]))
        for k, (a, b) in enumerate(zip(adv["rates"], live["rates"])):
            (self.assertGreaterEqual if k == mine and "own" in adv else self.assertEqual)(a, b)  # 自己選的可以照實際的打法重估
        if "own" not in adv:
            self.assertEqual(adv["best"], live["best"])
        self.assertEqual(len(adv["line"]), len(adv["rates"]))
        j = next(j for j in range(len(rec["actions"])) if rec["actions"][j][0] == 1 and state_at(rec, j).pending.kind == "main"
                 and len(state_at(rec, j).pending.options) > 1)
        self.assertNotIn("advice", analyze_frame(rec, j, 1, 0, players=(0, 1)))
        self.assertTrue(analyze_frame(rec, j, 0, 4, players=(0,))["value"]["model"])

    def test_curve_looks_past_the_reply(self):
        """勝率曲線打完這回合，再多打 2 回合才估，不會一換回合就大跌。"""
        from unittest.mock import patch
        from holotcg import analysis
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(human_seat=0, ai="rule", seed=8, save_dir=d)
            play_out(g)
            rec = g.record()
        i = next(i for i in range(len(rec["actions"])) if state_at(rec, i).pending.kind == "main")
        state, seen = state_at(rec, i), []
        with patch.object(analysis, "values", lambda net, states, me: seen.extend(states) or [0.5] * len(states)):
            analysis.model_value(state, 0, samples=4)
        self.assertEqual(len(seen), 4)
        for s in seen:
            self.assertTrue(s.over or s.turn == state.turn + 3)

    def test_chosen_action_of_old_records(self):
        """舊紀錄改過名的動作，覆盤要換成現在的名字才對得上選項。"""
        from holotcg.analysis import chosen_at
        from holotcg.state import Decision, GameState
        import random
        new = Action("take_card", ("hBP01-104",))
        for kind, want in (("holopower_pick", new), ("search_deck", Action("choose_card", new.args))):
            state = GameState(seed=0, rng=random.Random(0), old_record=True, pending=Decision(0, kind, [want], {}))
            self.assertEqual(chosen_at({"actions": [[0, ["choose_card", "hBP01-104"]]]}, 0, state), want.to_json())
            self.assertIsNone(chosen_at({"actions": []}, 0, state))

    def test_state_at_matches_record(self):
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(human_seat=0, ai="rule", seed=9, save_dir=d)
            play_out(g)
            rec = g.record()
        self.assertEqual(state_at(rec, len(rec["actions"])).players, g.st.players)

    def test_hand_without_debut_is_redrawn_without_asking(self):
        """起手沒有 Debut：自動重抽，每一次都有提示和重抽後的場面（6.2.1.7、6.2.1.9）。"""
        import tempfile
        from holotcg.human import HumanGame
        from holotcg.replay_view import build_replay, has_debut
        own = again = 0
        with tempfile.TemporaryDirectory() as d:
            for seed in range(400):
                g = HumanGame(0, ("justice", 0), ("advent", 0), ai="random", seed=seed, save_dir=d)
                while g.st.pending.player == 0 and g.st.pending.kind == "choose_first":
                    g.act(0)
                if g.st.pending.kind == "mulligan":  # 有 Debut 才會問
                    self.assertTrue(has_debut(g.view()["snap"]["players"][0]["hand"]))
                    continue
                steps = [r for f in g.frames for r in f["redraws"] if r["player"] == 0]
                own += 1
                again += len(steps) > 1
                self.assertIn("沒有 Debut，自動重抽", steps[0]["text"])
                for r in steps:
                    self.assertFalse(has_debut(r["cards"]))
                self.assertEqual(len(steps) - 1, g.st.players[0].mulligan_count)
                for f in g.frames:  # 對手自己選的重抽不能洩漏手牌
                    for r in f["redraws"]:
                        if r["snap"]:
                            self.assertEqual(set(r["snap"]["players"][1]["hand"]), {"?"})
                frames = build_replay(g.record(), images=False)["frames"]
                self.assertEqual(sum(r["player"] == 0 for f in frames for r in f.get("redraws", [])), len(steps))
                if own >= 3 and again:
                    break
        self.assertGreaterEqual(own, 1)
        self.assertTrue(again, "要包含重抽之後還是沒有 Debut 的例子")

    def test_last_life_cheer_is_not_asked(self):
        """生命歸零之後，那張吶喊送給誰都一樣，不必再選（11.2.1）。還有生命時照樣要選。"""
        from types import SimpleNamespace
        from holotcg.replay_view import auto_choice
        from holotcg.state import Action
        opts = [Action("send_cheer", (1,)), Action("send_cheer", (2,))]
        def st(life, damage, source="life"):
            player_state = SimpleNamespace(life=[0] * life, life_damage=damage, hand=[])
            return SimpleNamespace(pending=SimpleNamespace(player=0, kind="send_cheer", options=opts, info={"source": source}), players=[player_state, player_state])
        self.assertEqual(auto_choice(st(0, 0)), opts[0])
        self.assertEqual(auto_choice(st(1, 1)), opts[0])  # 還有一點傷害沒扣，一樣會歸零
        self.assertIsNone(auto_choice(st(1, 0)))
        self.assertIsNone(auto_choice(st(0, 0, "cheer_step")))

    def test_choice_without_effect_is_not_asked(self):
        """hBP09-022：ホロパワー不到 10 張，選哪位對手成員都沒有作用，不必問；滿 10 張照樣要選。hBP10-022 的條件不成立時也一樣。"""
        from helpers import A, make_state, uid
        from holotcg.engine import apply
        from holotcg.replay_view import auto_choice
        rival = {"center": "hBP07-064", "back": ["hBP07-064"], "deck": ["hBP07-064"] * 5}
        for holo, asked in ((9, False), (10, True)):
            state = make_state({"center": "hBP07-012", "hand": ["hBP09-022"], "deck": ["hBP07-064"] * 5, "holopower": ["hBP07-064"] * holo}, rival)
            apply(state, A("bloom", "hBP09-022", uid(state, 0, "center")))
            self.assertEqual(state.pending.kind, "choose_holomem")
            self.assertEqual(auto_choice(state), None if asked else state.pending.options[0])
        state = make_state({"center": "hBP07-064", "back": ["hBP10-022"], "deck": ["hBP07-064"] * 5}, rival)
        apply(state, A("collab", uid(state, 0, "back")))
        self.assertEqual(auto_choice(state), state.pending.options[0])

    def test_forced_redraw_is_explained(self):
        """開局手牌沒有 Debut 的強制重抽（6.2.1.9）要說出來，不然會以為自己重抽了兩次。"""
        from types import SimpleNamespace
        from helpers import make_state
        from holotcg.human import prompt_text
        from holotcg.replay_view import changes, snapshot
        state = make_state({"center": "hSD13-003"})
        before = snapshot(state)
        state.players[0].mulligan_count = 1
        self.assertIn("我方 手牌沒有 Debut，自動公開手牌重抽 1 次", "".join(changes(before, snapshot(state), ["我方", "敵方"])))
        state.turn = 0
        text = prompt_text(state, SimpleNamespace(kind="to_deck_bottom", player=0, info={"remaining": 1}, options=[]))
        self.assertIn("不是你按的重抽", text)
        self.assertIn("選 1 張手牌放到牌組底", text)
        self.assertNotRegex(text, r"\d\.\d")  # 規則編號不給玩家看


if __name__ == "__main__":
    unittest.main()
