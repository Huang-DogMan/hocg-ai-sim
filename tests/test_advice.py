"""對打畫面的中文說明：卡片用途、選項的小說明；覆盤的AI選擇順序。"""

import json
import tempfile
import unittest

from helpers import LIZ_1, LIZ_D, RED, SHIORI_D, A, make_state, uid

from holotcg.advice import advise, Outcomes, explain
from holotcg.cards import card_db
from holotcg.human import HumanGame
from holotcg.view import observe


def setUpModule():
    global _restore
    from helpers import use_tiny_model
    _restore = use_tiny_model()


def tearDownModule():
    _restore()


class TestExplain(unittest.TestCase):
    def why(self, state, action):
        return explain(observe(state, state.pending.player), action.to_json())

    def test_arts_tells_whether_it_downs_the_target(self):
        for damage, want in ((0, "打不倒，會剩 130"), (140, "打得倒，對手生命 −1")):
            state = make_state({"center": {"card": LIZ_1, "cheers": [RED]}, "back": [SHIORI_D]},
                               {"center": {"card": LIZ_1, "damage": damage}, "back": [SHIORI_D]}, at="performance")
            text = self.why(state, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
            self.assertIn("預估 40 傷害", text)
            self.assertIn(want, text)

    def test_bloom_and_support(self):
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]}, "back": [SHIORI_D], "hand": [LIZ_1, "hSD01-016"],
                            "deck": [SHIORI_D] * 9})
        self.assertIn("HP 140 → 170", self.why(state, A("bloom", LIZ_1, uid(state, 0, "center"))))
        self.assertEqual(self.why(state, A("support", "hSD01-016")), "LIMITED：每回合只能用 1 張")


class TestOutcomes(unittest.TestCase):
    def test_line_follows_the_most_common_rollouts(self):
        """AI選擇的順序（圍棋 AI 的預測變化）：每一步挑「前面都照這樣做」的模擬裡最常見的下一步，不到 3 成就停。"""
        state = make_state({"center": LIZ_1, "back": [LIZ_D], "hand": [SHIORI_D]}, {"center": LIZ_1})
        o = Outcomes(state, 0, 1)
        back = uid(state, 0, "back")
        for k in range(10):
            s = state.copy()
            s.history.append((0, A("place", SHIORI_D)))  # 選項本身，不算「接下來」
            if k < 8:
                s.history.append((0, A("collab", back)))
                if k < 2:
                    s.history.append((0, A("place", LIZ_D)))
            s.history.append((1, A("place", LIZ_D)))  # 對手的動作不算
            o.add(0, s)
        line = o.line(0)
        self.assertEqual(len(line), 1)  # 接著上場的只有 2/10，不到 3 成
        self.assertIn("聯動", line[0][0])
        self.assertEqual(line[0][1], 0.8)

    def test_line_says_which_member_by_position(self):
        """成員幾乎都同名：AI選擇的每一步寫位置和卡號。後台有人聯動走了，後面的往前補號。"""
        state = make_state({"center": LIZ_D, "back": [SHIORI_D, LIZ_D], "hand": [LIZ_1]}, {"center": LIZ_1})
        o = Outcomes(state, 0, 1)
        first, second, center = uid(state, 0, "back", 0), uid(state, 0, "back", 1), uid(state, 0, "center")
        s = state.copy()
        s.history += [(0, A("collab", first)), (0, A("bloom", LIZ_1, second)), (0, A("arts", center, 0, uid(state, 1, "center")))]
        o.add(0, s)
        line = [x for x, _ in o.line(0)]
        self.assertEqual(line[0], f"後台第 1 位的「Debut {card_db()[LIZ_D].name}（{LIZ_D}）」 Bloom 成「1st {card_db()[LIZ_1].name}（{LIZ_1}）」")
        self.assertEqual(line[1], f"中心的「Debut {card_db()[LIZ_D].name}（{LIZ_D}）」攻擊對手中心的「1st {card_db()[LIZ_1].name}（{LIZ_1}）」")

    def test_whole_games_every_option_can_be_explained(self):
        """每副牌打完整場，所有選項都算得出說明、不出錯；advise() 的格式正確。"""
        for k, deck in enumerate(("moona", "watame", "azki", "kronii", "kaela", "mio", "justice", "advent")):
            with tempfile.TemporaryDirectory() as d:
                g = HumanGame(0, (deck, 0), ("advent", 1), "rule", 40 + k, d)
                step = 0
                while not g.st.over:
                    dec = json.loads(json.dumps(g.view()["decision"], ensure_ascii=False))
                    self.assertFalse([o for o in dec["options"] if "None" in (o["why"] or "")])
                    self.assertFalse([o for o in dec["options"] if "combo" in o or "defence" in o])  # 對打時不附推薦理由
                    if step == 25 and len(dec["options"]) > 1:
                        adv = advise(g.st, 0, 5, samples=16, reasons=True)
                        self.assertEqual(set(g.advise(samples=16)) - {"plan"}, {"rates", "best", "close"})
                        self.assertEqual(len(adv["rates"]), len(adv["line"]))
                        self.assertTrue(all(isinstance(x, str) and 0 < r <= 1 for l in adv["line"] for x, r in l))
                        self.assertIn(adv["best"], [o["i"] for o in dec["options"]])
                        self.assertTrue(adv["close"][adv["best"]])
                    choice = g.agent.choose(observe(g.st, 0))
                    g.act(observe(g.st, 0)["decision"]["options"].index(choice))
                    step += 1


if __name__ == "__main__":
    unittest.main()
