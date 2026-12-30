"""組牌規則（總合規則 6.1）。"""

import unittest

import helpers  # noqa: F401

from holotcg.cards import deck_lists
from holotcg.deckbuild import DeckList, problems


def listed(key):
    d = deck_lists()[key]
    return DeckList.of(d["oshi_choices"][0], d["main"], d["cheer"])


def changed(d, main=None, cheer=None):
    m, c = dict(d.main), dict(d.cheer)
    m.update(main or {})
    c.update(cheer or {})
    return DeckList.of(d.oshi, m, c)


class TestRules(unittest.TestCase):
    def test_every_deck_is_legal(self):
        for key in deck_lists():
            self.assertEqual(problems(listed(key)), [], key)

    def test_main_deck_is_exactly_50_rule_6_1_4_2(self):
        d = listed("kronii")
        self.assertTrue(problems(changed(d, {"hBP01-104": 3})))
        self.assertTrue(problems(changed(d, {"hBP01-105": 1})))

    def test_at_most_4_copies_rule_6_1_4_3(self):
        d = listed("kronii")
        self.assertTrue(problems(changed(d, {"hBP07-050": 5, "hBP01-092": 2})))
        # 「デッキに何枚でも入れられる」的卡不受限（hBP04-050）
        self.assertEqual(problems(changed(d, {"hBP04-050": 7, "hBP07-050": 0, "hBP01-092": 0})), [])

    def test_restricted_cards_at_most_1(self):
        """現行限制卡（hBP01-030 IRyS、hBP07-101 ASMRマイク）每副各限 1 張。"""
        d = listed("kronii")
        self.assertTrue(problems(changed(d, {"hBP07-101": 2, "hBP07-050": 2})))

    def test_any_number_cards(self):
        """max_amount 為 50 的卡（「デッキに何枚でも入れられる」）沒有 4 張上限（2.11.2.1）。"""
        from holotcg.cards import card_db
        from holotcg.deckbuild import max_copies
        from holotcg.effects import PLAYABLE_CARDS
        for n in PLAYABLE_CARDS:
            c = card_db()[n]
            if c.card_type in ("holomem", "support"):
                self.assertEqual(max_copies(n), 50 if c.raw["max_amount"]["jp"] == 50 else 4, n)
        self.assertEqual(max_copies("hSD13-003"), 50)

    def test_cards_without_effects_cannot_be_used(self):
        from holotcg.cards import card_db
        from holotcg.effects import PLAYABLE_CARDS
        n = next(n for n, c in sorted(card_db().items()) if c.card_type == "holomem" and n not in PLAYABLE_CARDS)
        d = listed("kronii")
        self.assertEqual(problems(changed(d, {n: 1, "hBP07-050": 3})), [f"{n} 的效果還沒做好，不能對戰"])

    def test_cheer_deck_is_exactly_20_rule_6_1_3_2(self):
        d = listed("kronii")  # 這副用兩種卡號的青エール
        self.assertTrue(problems(changed(d, cheer={"hY04-004": 11})))
        self.assertEqual(problems(changed(d, cheer={"hY04-004": 20, "hY04-006": 0})), [])  # 吶喊沒有同名上限


if __name__ == "__main__":
    unittest.main()
