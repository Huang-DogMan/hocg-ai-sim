"""模擬賽：對手照近期入賞比例抽、戰績。"""

import json
import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401

from holotcg.cards import training_decks
from holotcg.training_decks import HALF_LIFE, SHARES, draw_opponent

from holotcg import app


class DrawTest(unittest.TestCase):
    def test_oshi_follows_the_prize_share_and_lists_vary(self):
        rng, share = random.Random(1), json.loads(SHARES.read_text(encoding="utf-8"))["shares"]
        keys = Counter(draw_opponent(rng) for _ in range(20000))
        got = Counter()
        for k, n in keys.items():
            got[training_decks()[k]["group"]] += n
        for g, v in share.items():
            self.assertAlmostEqual(got[g] / 20000, v / sum(share.values()), delta=0.015, msg=g)
        self.assertEqual(set(keys), {k for k, d in training_decks().items() if d["group"] in share})  # 每副入賞牌組都抽得到

    def test_recent_lists_are_drawn_more_often(self):
        """同一種推し裡，最近入賞日差一個半衰期，機會是 2 比 1；舊的仍抽得到。牌組和日期都是假的。"""
        decks = {k: {"group": "mela", "exam": k == "old", "decklog": f"https://decklog/view/{k}"} for k in ("old", "new")}
        results = {"old": {"date": "2026/11/01"}, "new": {"date": "2026/10/01", "last": "2026/12/01"}}
        self.assertEqual(HALF_LIFE, 30)
        with (mock.patch("holotcg.training_decks.training_decks", return_value=decks), mock.patch("holotcg.training_decks.results", return_value=results),
              mock.patch("holotcg.training_decks.groups", lambda exam=False: {"mela": ("old",) if exam else ("new",)})):
            draw = lambda seed: [draw_opponent(rng) for rng in [random.Random(seed)] for _ in range(6000)]  # noqa: E731
            got = draw(1)
            self.assertEqual(got, draw(1))
        self.assertAlmostEqual(got.count("new") / 6000, 2 / 3, delta=0.03)


class MatchesTest(unittest.TestCase):
    def test_most_lost_first_and_only_finished_matches(self):
        def rec(oshi, result, **kw):
            return {"players": ["a", "b"], "human_seat": 0, "actions": [], "decks": [{"oshi": "x"}, {"oshi": oshi}], "result": result, **kw}
        games = [rec("A", ["win", 0], match=True), rec("B", ["win", 1], match=True), rec("B", ["win", 0], match=True), rec("A", ["draw"], match=True),
                 rec("A", ["win", 1]), rec("A", None, match=True)]  # 不是模擬賽、沒打完：不算
        with tempfile.TemporaryDirectory() as d, mock.patch.object(app, "REPLAYS", Path(d)):
            self.assertIsNone(app.matches())
            for i, g in enumerate(games):
                (Path(d) / f"human_2026_{i}.json").write_text(json.dumps(g), encoding="utf-8")
            self.assertEqual(app.matches(), {"won": 2, "lost": 1, "draw": 1, "rows": [
                {"oshi": "B", "won": 1, "lost": 1, "draw": 0}, {"oshi": "A", "won": 1, "lost": 0, "draw": 1}]})

    def test_new_match_ignores_the_chosen_opponent(self):
        with mock.patch.object(app, "HumanGame") as game, mock.patch.object(app, "has_model", lambda: True):
            app.Server().new({"deck": "kaela", "ai_deck": "kaela", "ai": "random", "match": True})
        kw = game.call_args.kwargs
        self.assertTrue(kw["match"])
        self.assertEqual(kw["ai"], "policy")
        self.assertIn(kw["ai_deck"][0], training_decks())


if __name__ == "__main__":
    unittest.main()
