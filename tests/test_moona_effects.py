"""ムーナ・ホシノヴァ的卡片效果，和一起用的こぼ・かなえる。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import dataclasses
import unittest
from unittest import mock

from effect_helpers import arts, go, hm, make_state, perform
from helpers import BLUE, GIGI_1, LIZ_1, OSHI_LIZ, RED, A, numbers, uid

from holotcg.cards import card_db
from holotcg.engine import apply, legal_actions

SD, GREEN, MOONA_BUZZ, MOONA_BUZZ91, KOBO = "hBP04-050", "hY02-006", "hBP06-052", "hBP01-091", "hBP01-008"
OSHI_MOONA, MOONA_51 = "hBP06-006", "hBP06-051"


def use_arts(state, art=0, pos="center", target="center"):
    apply(state, A("arts", uid(state, 0, pos), art, uid(state, 1, target)))


class MoonaBuzz(unittest.TestCase):
    """hBP06-052：ギフト「新月」和藝能「下弦の月」。"""

    def moona(self, n, **kw):
        return {"card": MOONA_BUZZ, "cheers": [BLUE] * n, **kw}

    def test_arts_bonus_needs_oshi_moona_and_4_cheers(self):
        for oshi, n, want in ((OSHI_MOONA, 4, 80), (OSHI_MOONA, 3, 20), (OSHI_LIZ, 4, 20)):
            with self.subTest(oshi=oshi, n=n):
                state = perform({"oshi": oshi, "center": self.moona(n), "collab": SD})
                t = uid(state, 1, "center")
                use_arts(state)
                go(state, "use_gift", A("no"))
                self.assertEqual(hm(state, t).damage, want)

    def test_gift_deals_the_damage_already_taken(self):
        """受けているダメージと同じ数値：之前受的傷也算，(30 + 20) × 2 = 100。"""
        state = perform({"center": self.moona(2), "collab": SD}, {"center": {"card": LIZ_1, "damage": 30}})
        t = uid(state, 1, "center")
        use_arts(state)
        self.assertEqual(hm(state, t).damage, 50)
        go(state, "use_gift", A("yes"))
        self.assertEqual(hm(state, t).damage, 100)

    def test_gift_can_down_the_target_by_special_damage(self):
        state = perform({"center": self.moona(2), "collab": SD}, {"center": {"card": LIZ_1, "damage": 80}, "back": [SD]})
        t = uid(state, 1, "center")
        use_arts(state)
        go(state, "use_gift", A("yes"))
        self.assertNotIn(t, [h.uid for h in state.players[1].holomems()])
        self.assertEqual(len(state.players[1].life), 4)

    def test_no_gift_when_the_arts_already_downed_the_target(self):
        """擊倒是規則處理，比自動能力先做（10.6.3）：對象已經不在，不用問。"""
        state = perform({"center": self.moona(2), "collab": SD}, {"center": {"card": LIZ_1, "damage": 160}, "back": [SD]})
        use_arts(state)
        self.assertNotEqual(state.pending.kind, "use_gift")
        self.assertEqual(len(state.players[1].life), 4)

    def test_special_damage_does_not_trigger(self):
        """Q525：藝能能力造成的特殊傷害不是「アーツダメージ」；別的成員的藝能也不觸發。"""
        state = perform({"center": {"card": MOONA_BUZZ91, "cheers": [BLUE] * 3}, "collab": MOONA_BUZZ})
        use_arts(state, 0)
        self.assertNotEqual(state.pending.kind, "use_gift")

    def test_down_costs_2_life(self):
        for n in (MOONA_BUZZ, MOONA_BUZZ91):
            state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 4}, "collab": SD},
                            {"center": {"card": n, "damage": 230}, "back": [SD]})
            use_arts(state)
            self.assertEqual(len(state.players[1].life), 3, n)


class KoboAndMoona91(unittest.TestCase):
    def start(self, oshi=KOBO, holo=1, cheers=(BLUE, BLUE, GREEN), **opp):
        state = perform({"oshi": oshi, "holopower": [SD] * holo, "center": {"card": MOONA_BUZZ91, "cheers": list(cheers)},
                         "collab": SD}, {"center": LIZ_1, "back": [GIGI_1, GIGI_1], **opp})
        use_arts(state, 1)
        return state

    def test_moona_archives_blue_or_green_for_30(self):
        state = self.start(oshi=OSHI_LIZ, cheers=(BLUE, GREEN, RED))
        self.assertEqual({a for a in legal_actions(state)}, {A("pay_cheers", (BLUE,)), A("pay_cheers", (GREEN,)), A("skip")})
        go(state, "pay_cost", A("pay_cheers", (GREEN,)))
        b = uid(state, 1, "back", 1)
        go(state, "choose_holomem", A("choose_holomem", b))
        self.assertEqual((hm(state, b).damage, state.players[1].center.damage), (30, 80))
        self.assertIn(GREEN, numbers(state, state.players[0].archive))

    def test_moona_may_skip(self):
        state = self.start(oshi=OSHI_LIZ)
        go(state, "pay_cost", A("skip"))
        self.assertEqual([h.damage for h in state.players[1].holomems()], [80, 0, 0])

    def test_kobo_oshi_skill_after_blue_member_archives_cheer(self):
        state = self.start()
        go(state, "pay_cost", A("pay_cheers", (BLUE,)))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        self.assertEqual(state.players[1].center.damage, 80)  # 藝能傷害先結算，推し技能在之後的檢查時機
        go(state, "use_oshi_skill", A("yes"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 100)
        self.assertEqual((len(state.players[0].holopower), state.players[0].oshi_skill_done), (0, True))

    def test_kobo_declining_is_not_counted(self):
        """12.1.5.3：不用就不算次數，也不付ホロパワー。"""
        state = self.start()
        go(state, "pay_cost", A("pay_cheers", (BLUE,)))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        go(state, "use_oshi_skill", A("no"))
        self.assertEqual((len(state.players[0].holopower), state.players[0].oshi_skill_done), (1, False))

    def test_kobo_not_asked_without_cost_or_archive(self):
        state = self.start(holo=0)
        go(state, "pay_cost", A("pay_cheers", (BLUE,)))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        self.assertNotEqual(state.pending.kind if state.pending else None, "use_oshi_skill")
        state = self.start()
        go(state, "pay_cost", A("skip"))
        self.assertNotEqual(state.pending.kind if state.pending else None, "use_oshi_skill")

    def test_kobo_only_counts_blue_members(self):
        """支援卡（hSD01-019）把吶喊送進存檔區，不是青ホロメン的能力；紅色成員也不算。"""
        state = make_state({"oshi": KOBO, "holopower": [SD], "center": {"card": SD, "cheers": [BLUE]}, "deck": [LIZ_1] * 5,
                            "hand": ["hSD01-019", SD]}, {"center": LIZ_1})
        go(state, "main", A("support", "hSD01-019"))
        go(state, "search_deck", A("skip"))
        self.assertEqual(state.pending.kind, "main")
        red = dataclasses.replace(card_db()[MOONA_BUZZ91], colors=("red",))
        with mock.patch.dict(card_db(), {MOONA_BUZZ91: red}):
            state = self.start()
            go(state, "pay_cost", A("pay_cheers", (BLUE,)))
            go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
            self.assertNotEqual(state.pending.kind if state.pending else None, "use_oshi_skill")

    def sp(self, archive, back=(MOONA_BUZZ91, MOONA_BUZZ)):
        state = make_state({"oshi": KOBO, "holopower": [SD] * 3, "center": SD, "back": list(back), "archive": archive,
                            "hand": [SD], "deck": [SD] * 3})
        go(state, "main", A("oshi_skill", "sp"))
        return state

    def test_kobo_sp_sends_up_to_5_to_id_members(self):
        """Q42：全部送給同一位也可以；只有 #ID 的成員能收；1～5 張，第 1 張之後可以停。"""
        state = self.sp([BLUE] * 6)
        a, b = uid(state, 0, "back", 0), uid(state, 0, "back", 1)
        self.assertEqual(set(legal_actions(state)), {A("cheer_to", BLUE, a), A("cheer_to", BLUE, b)})
        for _ in range(5):
            go(state, "cheer_from_archive", A("cheer_to", BLUE, a))
        self.assertEqual((state.pending.kind, len(hm(state, a).attached)), ("main", 5))
        state = self.sp([BLUE, GREEN])
        go(state, "cheer_from_archive", A("cheer_to", GREEN, uid(state, 0, "back", 1)))
        go(state, "cheer_from_archive", A("skip"))
        self.assertEqual(numbers(state, hm(state, uid(state, 0, "back", 1)).attached), [GREEN])

    def test_kobo_sp_with_an_empty_archive(self):
        """Q43：存檔區沒有吶喊也可以用。"""
        state = self.sp([])
        self.assertTrue(state.players[0].sp_skill_done)
        self.assertEqual(state.pending.kind, "main")


class Moona51(unittest.TestCase):
    def test_arts_may_pay_a_cheer_to_draw_with_oshi_moona(self):
        state = perform({"oshi": OSHI_MOONA, "center": {"card": MOONA_51, "cheers": [BLUE] * 3}, "collab": SD})
        c, t = uid(state, 0, "center"), uid(state, 1, "center")
        arts(state, 1)
        go(state, "pay_cost", A("pay_cheers", (BLUE,)))
        self.assertEqual((len(hm(state, c).attached), len(state.players[0].hand), hm(state, t).damage), (2, 1, 50))

    def test_no_choice_without_oshi_moona(self):
        state = perform({"oshi": OSHI_LIZ, "center": {"card": MOONA_51, "cheers": [BLUE] * 3}, "collab": SD})
        arts(state, 1)
        self.assertNotEqual(state.pending.kind, "pay_cost")


if __name__ == "__main__":
    unittest.main()
