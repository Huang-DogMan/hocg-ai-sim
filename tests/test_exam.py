"""練完一段後的考試（tools/exam.py）：牌局的安排和判定。"""

import sys
import unittest
from collections import Counter
from pathlib import Path

import helpers  # noqa: F401
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import exam  # noqa: E402

from holotcg import training_decks as td  # noqa: E402


class Exam(unittest.TestCase):
    def test_games_are_balanced(self):
        """每種對手場次相同、兩個座位各打一場；種子不重複。"""
        every = list(td.groups())
        gs = exam.games(every, every, 5, 0)
        self.assertEqual(set(gs), set(every))
        for g, rows in gs.items():
            self.assertEqual({td.group_of(r[0]) for r in rows}, {g})
            self.assertEqual(Counter(td.group_of(r[1]) for r in rows), {h: 10 for h in every if h != g})
            for a, b in zip(rows[::2], rows[1::2]):
                self.assertEqual((a[:3], a[3], b[3]), (b[:3], 0, 1))
        seeds = [r[2] for rows in gs.values() for r in rows[::2]]
        self.assertEqual(len(seeds), len(set(seeds)))

    def test_new_oshi_uses_exam_lists_only(self):
        tests = {k for v in td.groups(exam=True).values() for k in v}
        rows = exam.games(["moona"], [g for g in td.groups() if g != "moona"], 9, 0, exam=True)["moona"]
        self.assertEqual({r[0] for r in rows}, set(td.groups(exam=True)["moona"]))
        self.assertFalse({r[1] for r in rows} & tests)

    def test_only_clear_differences_count(self):
        rng = np.random.default_rng(0)
        old = {g: rng.integers(0, 3, 400) / 2 for g in "abc"}
        noise = lambda: rng.choice([-0.5, 0, 0.5], 400, p=[.1, .8, .1])  # noqa: E731
        c = exam.compare({"a": old["a"] + 0.2 + noise(), "b": old["b"] - 0.2 + noise(), "c": old["c"] + noise()}, old)
        self.assertEqual((c["better"], c["worse"], c["games"]), (["a"], ["b"], 2400))


if __name__ == "__main__":
    unittest.main()
