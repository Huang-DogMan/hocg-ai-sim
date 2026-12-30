"""訓練用的牌組：真實入賞牌組、換卡、考試牌組。"""

import unittest
from collections import Counter

import helpers  # noqa: F401
import numpy as np

from holotcg import training_decks as td
from holotcg.cards import training_decks
from holotcg.deckbuild import DeckList, problems
from holotcg.play import deck


def overlap(a, b):
    return sum((Counter(training_decks()[a]["main"]) & Counter(training_decks()[b]["main"])).values())


class TrainingDecks(unittest.TestCase):
    def test_lists_are_legal(self):
        for k, d in training_decks().items():
            self.assertEqual(problems(DeckList.of(d["oshi_choices"][0], d["main"], d["cheer"])), [], k)

    def test_exam_lists_are_not_near_copies_of_training_lists(self):
        train, exam = td.groups(), td.groups(exam=True)
        old = {"kaela": 3, "azki": 2, "subaru": 3}
        self.assertEqual({g: len(v) for g, v in exam.items()}, {**old, "mela": 2, "raden": 1, "moona": 3, "watame": 2,
                                                                   "kanata": 1, "botan": 1, "noel": 2, "risu": 2, "tsuzuri": 1})
        for g in train:
            for e in exam.get(g, ()):  # ミオ只有 3 副，沒有留考試用的
                self.assertLessEqual(max(overlap(e, t) for t in train[g]), 46, e)

    def test_swap_changes_up_to_ten_cards_and_stays_legal(self):
        sizes = Counter()
        for k, d in training_decks().items():
            for seed in range(20):
                new = Counter(td.swapped(k, seed))
                n = sum((Counter(d["main"]) - new).values())
                sizes[n] += 1
                self.assertEqual(problems(DeckList.of(d["oshi_choices"][0], new, d["cheer"])), [])
                self.assertLessEqual(set(new), set(td.pool(d["group"])))
                self.assertEqual(new, Counter(td.swapped(k, seed)))
        self.assertLessEqual(max(sizes), td.MAX_SWAP)  # 後面的可能剛好換回來，所以大多比抽到的張數少一點
        self.assertGreater(min(sizes[k] for k in range(1, 7)), 60)
        self.assertLess(sizes[0], 20)

    def test_sample_never_uses_exam_lists(self):
        exam = {k for v in td.groups(exam=True).values() for k in v}
        for without in ((), ("moona",)):
            with self.subTest(without=without):
                rng = np.random.default_rng(0)
                n = 6000
                ks = [td.sample(rng, 0.5, without) for _ in range(n)]
                self.assertFalse(exam & {k.split("+")[0] for k in ks})
                by = Counter(td.group_of(k) for k in ks)
                want = td.ratios(without)
                self.assertEqual(set(by), set(want))
                for g, r in want.items():
                    self.assertAlmostEqual(by[g] / n, r, delta=0.02)
                self.assertAlmostEqual(sum("+" in k for k in ks) / n, 0.5, delta=0.03)

    def test_sample_prefers_recent_lists_but_still_uses_old_ones(self):
        """同一種推し裡，抽到的機會照 recent_weights：最近入賞日每早 HALF_LIFE 天減半。"""
        group = "subaru"  # 各副的入賞日差最多
        keys = td.groups()[group]
        weights = td.recent_weights([td.last_day(training_decks()[key]) for key in keys])
        self.assertGreater(max(weights), 1.5 * min(weights))  # 有新有舊，才測得出差別
        rng = np.random.default_rng(0)
        others = tuple(g for g in td.groups() if g != group)
        n = 12000
        got = Counter(td.sample(rng, 0.0, others) for _ in range(n))
        self.assertEqual(set(got), set(keys))
        for key, weight in zip(keys, weights):
            self.assertAlmostEqual(got[key] / n, weight / sum(weights), delta=0.015, msg=key)

    def test_ratios_are_half_even_half_prize_share(self):
        """每種推し同一條規則。"""
        for without, want in (((), {"mela": 12.3, "raden": 12.2, "azki": 8.8, "moona": 8.8, "botan": 8.1,
                                    "kanata": 7.7, "noel": 7.1, "risu": 6.4, "subaru": 6.2, "watame": 6.2, "tsuzuri": 5.9, "mio": 5.8, "kaela": 4.8}),
                              (("kanata", "botan"), {"mela": 14.6, "raden": 14.4, "azki": 10.4, "moona": 10.4,
                                                     "noel": 8.4, "risu": 7.6, "subaru": 7.3, "watame": 7.3, "tsuzuri": 7.0, "mio": 6.8, "kaela": 5.7})):
            r = td.ratios(without)
            self.assertEqual(set(r), set(want))
            self.assertAlmostEqual(sum(r.values()), 1)
            for g, x in want.items():
                self.assertAlmostEqual(100 * r[g], x, delta=0.11, msg=g)  # 表是四捨五入過的

    def test_deck_resolves_swapped_keys(self):
        k = td.groups()["kaela"][0]
        self.assertEqual(dict(deck(f"{k}+7").main), td.swapped(k, 7))
        self.assertEqual(dict(deck(k).main), training_decks()[k]["main"])


if __name__ == "__main__":
    unittest.main()
