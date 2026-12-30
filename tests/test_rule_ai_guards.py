"""規則式 AI 的共通防呆。每條都用輸牌統計找出來，A/B 測試新版對舊版勝率高於 50% 才加。

牌組防呆：牌組抽完就輸（7.3.2.1）。統計 AZKiカリオペ對カエラ 2,000 場，AZKiカリオペ輸的局有 6.6% 是牌組抽完，
而且輸的時候手上還有 9～12 張牌。牌組剩不到 DECK_RESERVE 張時，不做主要是為了抽牌的事。
"""

import unittest

from effect_helpers import make_state
from helpers import LIZ_2, PURPLE, SHIORI_D, A, uid

from holotcg.ai import DECK_RESERVE, RuleAI, deck_cost
from holotcg.engine import legal_actions
from holotcg.view import observe

OSHI_AZKI, AZKI_2, CALLI_1, SORAZ = "hBP07-006", "hBP07-069", "hBP06-058", "hBP05-080"


def choose(state, p=0, guard=True):
    ai = RuleAI()
    ai.deck_guard = guard
    return ai.choose(observe(state, p, log=False))


class DeckGuard(unittest.TestCase):
    def test_deck_cost_reads_effect_data(self):
        self.assertEqual(deck_cost(AZKI_2, "arts0"), 2)  # 自分のデッキを2枚引く
        self.assertEqual(deck_cost(AZKI_2, "arts1"), 0)
        self.assertEqual(deck_cost(CALLI_1, "collab"), 3)  # 3枚引いた後、手札2枚をアーカイブ
        self.assertEqual(deck_cost(CALLI_1, "arts0"), 3)  # 1枚引く＋上から2枚をアーカイブ

    def test_no_draw_collab_when_deck_is_low(self):
        """カリオペ hBP06-058 聯動要拿走 4 張（ホロパワー 1＋抽 3）：牌組太少就不聯動。"""
        for deck_n, want in ((DECK_RESERVE + 4, True), (DECK_RESERVE + 3, False)):
            state = make_state({"oshi": OSHI_AZKI, "center": SHIORI_D, "back": [CALLI_1], "deck": [SHIORI_D] * deck_n, "hand": []},
                               {"center": LIZ_2})
            collab = A("collab", uid(state, 0, "back"))
            self.assertIn(collab, legal_actions(state))
            self.assertEqual(choose(state) == collab.to_json(), want, deck_n)
            self.assertEqual(choose(state, guard=False), collab.to_json())  # 舊版照樣聯動

    def test_prefers_arts_without_draw_when_deck_is_low(self):
        """2nd AZKi 兩招都打得倒對手時，牌組少就選不抽牌的 200 那招。"""
        cheers = [PURPLE] * 4
        for deck_n, want in ((DECK_RESERVE + 2, 0), (DECK_RESERVE + 1, 1)):
            state = make_state({"oshi": OSHI_AZKI, "center": {"card": AZKI_2, "cheers": cheers},
                                "deck": [SHIORI_D] * deck_n}, {"center": SHIORI_D, "back": [SHIORI_D]}, at="performance")
            got = choose(state)
            self.assertEqual(got[0], "arts")
            self.assertEqual(got[2], want, deck_n)

    def test_draw_support_not_played_later_when_deck_is_low(self):
        """手牌多時「其他事做完再抽」的 SorAZ：牌組少就不用。"""
        ai = RuleAI()
        hand = [SHIORI_D] * 7
        for deck_n, ok in ((40, True), (DECK_RESERVE + 3, False)):
            state = make_state({"oshi": OSHI_AZKI, "center": SHIORI_D, "deck": [SHIORI_D] * deck_n, "hand": [SORAZ] + hand},
                               {"center": LIZ_2})
            self.assertEqual(ai._score_later(observe(state, 0, log=False), SORAZ) > 0, ok, deck_n)


if __name__ == "__main__":
    unittest.main()
