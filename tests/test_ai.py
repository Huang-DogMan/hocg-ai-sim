"""規則式 AI 與重播。"""

import unittest

from helpers import BLUE, LIZ_1, LIZ_2, LIZ_D, OSHI_LIZ, RED, SHIORI_BUZZ, SHIORI_D, A, make_state, uid

from holotcg.ai import RandomAI, RuleAI
from holotcg.engine import apply, legal_actions, record
from holotcg.play import deck, play_game
from holotcg.replay_view import build_replay, write_html
from holotcg.state import Action
from holotcg.view import observe


def rule_choice(state):
    p = state.pending.player
    return Action.from_json(RuleAI().choose(observe(state, p)))


class Watcher:
    """包住一個 AI，檢查它每次拿到的都是 observe() 的結果，而且回傳合法選項。"""

    def __init__(self, inner, test):
        self.inner, self.test = inner, test

    def choose(self, obs):
        self.test.assertIsInstance(obs, dict)
        self.test.assertNotIn("hand", obs["opponent"])  # 對手手牌看不到
        self.test.assertNotIn("deck", obs["you"])  # 自己牌組的順序也看不到
        a = self.inner.choose(obs)
        self.test.assertIn(a, obs["decision"]["options"])
        return a


class TestRuleAI(unittest.TestCase):
    def test_only_observation_and_legal_choices(self):
        """AI 只拿到看得到的場面（PLAN「AI 不能偷看」），而且每次都選合法動作。四種推し組合、兩個座位。"""
        for g in range(8):
            d0 = deck("justice", g % 2)
            d1 = deck("advent", (g // 2) % 2)
            decks = (d0, d1) if g < 4 else (d1, d0)
            state = play_game(decks[0], decks[1], [Watcher(RuleAI(), self), Watcher(RuleAI(), self)], seed=g)
            self.assertTrue(state.over)

    def test_beats_random(self):
        """規則式 AI 對隨機 AI 勝率 90% 以上。"""
        wins = 0
        n = 80
        for g in range(n):
            seat = g % 2
            mine, theirs = ("justice", "advent") if (g // 2) % 2 == 0 else ("advent", "justice")
            decks, agents = [None, None], [None, None]
            decks[seat], decks[1 - seat] = deck(mine, (g // 4) % 2), deck(theirs, (g // 8) % 2)
            agents[seat], agents[1 - seat] = RuleAI(), RandomAI(g)
            state = play_game(decks[0], decks[1], agents, seed=500 + g)
            wins += state.result == ("win", seat)
        self.assertGreaterEqual(wins / n, 0.9)

    def test_same_seed_same_game(self):
        a = play_game(deck("justice"), deck("advent"), [RuleAI(), RuleAI()], seed=11)
        b = play_game(deck("justice"), deck("advent"), [RuleAI(), RuleAI()], seed=11)
        self.assertEqual(a.history, b.history)

    def test_prefers_knockout(self):
        """打得倒的目標優先：中心 HP 250 打不倒，聯動 HP 110 打得倒（12.3.3.2 可以選中心或聯動）。"""
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                           {"center": SHIORI_BUZZ, "collab": SHIORI_D}, at="performance")
        self.assertEqual(state.pending.kind, "performance")
        a = rule_choice(state)
        self.assertEqual(a.kind, "arts")
        self.assertEqual(a.args[1], 1)  # 140 的那個藝能
        self.assertEqual(a.args[2], uid(state, 1, "collab"))

    def test_cheer_to_member_that_needs_it(self):
        """吶喊送給差一張就能用大藝能的中心，不送給後台。"""
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 3}, "back": [LIZ_D], "cheer_deck": [RED, RED]},
                           {"center": SHIORI_D}, at="cheer")
        self.assertEqual(state.pending.kind, "send_cheer")
        self.assertEqual(rule_choice(state), A("send_cheer", uid(state, 0, "center")))

    def _liz_defense(self, damage_taken):
        state = make_state({"oshi": OSHI_LIZ, "holopower": [LIZ_D] * 3,
                            "center": {"card": LIZ_D, "damage": damage_taken}, "back": [LIZ_2]},
                           {"center": {"card": SHIORI_D, "cheers": [BLUE]}, "hand": [SHIORI_D]},
                           turn_player=1, at="performance")
        target = uid(state, 0, "center")
        arts = [a for a in legal_actions(state) if a.kind == "arts" and a.args[2] == target]
        apply(state, arts[0])
        self.assertEqual(state.pending.kind, "damage_response")
        return state, rule_choice(state)

    def test_liz_redirect_only_when_lethal(self):
        """hSD13-001 推し技能：會被打倒才轉移傷害；打不倒就留著聯動能量。"""
        state, a = self._liz_defense(120)  # 剩 20，會被 30 打倒
        self.assertEqual(a, A("redirect", uid(state, 0, "back")))
        state, a = self._liz_defense(0)
        self.assertEqual(a, A("no_response"))


class TestReplay(unittest.TestCase):
    def _game(self, seed=3):
        d0, d1 = deck("advent"), deck("justice")
        state = play_game(d0, d1, [RuleAI(), RuleAI()], seed=seed)
        return state, record(state, d0, d1)

    def test_frames_follow_record(self):
        """重播的每一格對應紀錄的每個選擇；最後一格就是對局結果。"""
        state, rec = self._game()
        data = build_replay(rec)
        self.assertEqual(len(data["frames"]), len(rec["actions"]) + 1)
        self.assertEqual(data["frames"][-1]["snap"]["result"], list(state.result))
        for f, (p, a) in zip(data["frames"][1:], rec["actions"]):
            self.assertEqual(f["actor"], p)
            self.assertEqual(f["raw"], a)
        # 每張出現的卡都有資料可以顯示
        for f in data["frames"]:
            for player_state in f["snap"]["players"]:
                for n in player_state["hand"] + player_state["archive"]:
                    self.assertIn(n, data["cards"])

    def test_every_action_has_description(self):
        """所有動作都有文字說明（不是退回成原始資料）。"""
        for seed in range(6):
            agents = [RandomAI(seed), RandomAI(seed + 99)] if seed % 2 else [RuleAI(), RuleAI()]
            d0, d1 = deck("justice", seed % 2), deck("advent", (seed // 2) % 2)
            state = play_game(d0, d1, agents, seed=seed)
            for f in build_replay(record(state, d0, d1))["frames"][1:]:
                self.assertFalse(f["action"].startswith(f["raw"][0]), f["action"])

    def test_changes_report_damage_and_life(self):
        state, rec = self._game()
        text = "\n".join(c for f in build_replay(rec)["frames"] for c in f["changes"])
        self.assertIn("傷害", text)
        self.assertIn("生命 -", text)
        self.assertIn("獲勝", text)

    def test_write_html(self):
        import tempfile
        from pathlib import Path
        _, rec = self._game()
        with tempfile.TemporaryDirectory() as d:
            path = write_html(rec, Path(d) / "r.html", title="測試")
            html = path.read_text(encoding="utf-8")
        self.assertNotIn("__REPLAY_DATA__", html)
        self.assertNotIn("__TITLE__", html)
        self.assertIn('"frames"', html)
        self.assertNotIn("</script><", html.split("const DATA = ")[1].split(";\nconst CARDS")[0])


if __name__ == "__main__":
    unittest.main()
