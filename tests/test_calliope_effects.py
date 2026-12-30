"""森カリオペ 2 種（AZKiカリオペ一副，DeckLog 1ZGTRJ）的卡片效果。依日文原文；這兩張沒有官方 Q&A。"""

import unittest

from effect_helpers import go, hm, make_state
from helpers import LIZ_1, LIZ_2, LIZ_D, PURPLE, RED, SHIORI_D, SUPPORT, A, numbers, uid

from holotcg.engine import apply

SD = SHIORI_D
CALLI_D, CALLI_1 = "hBP02-054", "hBP06-058"


def perform(p0, p1=None, **kw):
    return make_state(p0, p1 or {"center": LIZ_2, "back": [SD]}, at="performance", **kw)


def use_arts(state, art=0):
    t = uid(state, 1, "center")
    apply(state, A("arts", uid(state, 0, "center"), art, t))
    return t


class Calliope(unittest.TestCase):
    def test_058_collab_draws_3_then_archives_2(self):
        """コラボエフェクト「Yes, Chef.」：自分のデッキを3枚引いた後、手札2枚をアーカイブする。"""
        state = make_state({"center": SD, "back": [CALLI_1], "deck": [LIZ_1] * 6, "hand": [SD, LIZ_D]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "archive_hand", A("choose_card", SD))
        go(state, "archive_hand", A("choose_card", LIZ_D))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1] * 3)
        self.assertEqual(numbers(state, player_state.archive), [SD, LIZ_D])
        self.assertEqual(len(player_state.deck), 2)  # 聯動先放 1 張到ホロパワー，再抽 3 張

    def test_058_arts_with_purple_draws_1_then_mills_2(self):
        """このホロメンに紫エールが付いているなら、1枚引く。その後、デッキの上から2枚をアーカイブする。"""
        state = perform({"center": {"card": CALLI_1, "cheers": [PURPLE]}, "deck": [LIZ_1, SUPPORT, LIZ_D, SD]})
        t = use_arts(state)
        player_state = state.players[0]
        self.assertEqual(hm(state, t).damage, 30)
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1])
        self.assertEqual(numbers(state, player_state.archive), [SUPPORT, LIZ_D])
        self.assertEqual(numbers(state, player_state.deck), [SD])

    def test_058_arts_without_purple_does_nothing(self):
        """沒有紫エール時，抽牌和「その後」的送存檔區都不做（OPEN_QUESTIONS）。"""
        state = perform({"center": {"card": CALLI_1, "cheers": [RED]}, "deck": [LIZ_1, SUPPORT, LIZ_D]})
        t = use_arts(state)
        player_state = state.players[0]
        self.assertEqual(hm(state, t).damage, 30)
        self.assertEqual(player_state.hand, [])
        self.assertEqual(player_state.archive, [])
        self.assertEqual(numbers(state, player_state.deck), [LIZ_1, SUPPORT, LIZ_D])

    def test_058_arts_mills_what_is_left(self):
        """牌組不夠 2 張時，能送幾張就送幾張（1.3.2）。"""
        state = perform({"center": {"card": CALLI_1, "cheers": [PURPLE]}, "deck": [LIZ_1, SD]})
        use_arts(state)
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1])
        self.assertEqual(numbers(state, player_state.archive), [SD])
        self.assertEqual(player_state.deck, [])

    def test_054_plus_10_with_holomem_in_archive(self):
        """自分のアーカイブにホロメンがあるなら、このアーツ+10。"""
        for archive, want in (([], 30), ([SUPPORT], 30), ([SUPPORT, LIZ_D], 40)):
            state = perform({"center": {"card": CALLI_D, "cheers": [PURPLE]}, "archive": archive})
            t = use_arts(state)
            self.assertEqual(hm(state, t).damage, want, archive)
            self.assertEqual(state.turn_effects, [])  # 只算這一次


if __name__ == "__main__":
    unittest.main()
