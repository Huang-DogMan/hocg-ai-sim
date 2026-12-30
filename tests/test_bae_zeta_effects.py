"""ハコス・ベールズ和ベスティア・ゼータ的ミオ牌組（244DE0、DBWLU）用的卡。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import FixedDie, acts, arts, board, drain, go, perform, second_first_turn
from helpers import BLUE, LIZ_1, LIZ_D, RED, SHIORI_D, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.cards import card_db
from holotcg.engine import apply, legal_actions, max_hp_of
from holotcg.view import observe

SD, WHITE = SHIORI_D, "hY01-001"
BAE_BUZZ, BAE_1, BAE_D, BAE_D2 = "hBP07-045", "hBP01-074", "hBP06-040", "hBP06-041"
ZETA_BUZZ, ZETA_D, ZETA_D2 = "hBP01-027", "hBP07-015", "hBP07-016"
PARKA, JACKET, MIC, FAV_PC, NAMES = "hBP08-102", "hBP06-097", "hBP07-101", "hBP06-085", "hBP03-090"
MIO_OSHI, KANATA_OSHI, MASCOT, BOTAN_D = "hBP07-003", "hBP01-001", "hBP07-107", "hBP03-016"
LIZ_HP = 170


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def at(state, p, pos="center"):
    return getattr(state.players[p], pos)


def used(kind, state):
    apply(state, next(a for a in acts(state, kind)))


class Playable(unittest.TestCase):
    def test_all_cards_are_playable(self):
        for n in (BAE_BUZZ, BAE_1, BAE_D, BAE_D2, ZETA_BUZZ, ZETA_D, ZETA_D2, PARKA, JACKET, MIC, FAV_PC, NAMES):
            self.assertIn(n, F.PLAYABLE_CARDS)


class Bae(unittest.TestCase):
    def test_buzz_arts_gets_20_per_hand_card(self):
        for n in (0, 3):
            state = perform({"center": {"card": BAE_BUZZ, "cheers": [RED, RED]}, "hand": [SD] * n}, {"center": BOTAN_D, "back": [SD]})
            obs = observe(state, 0)
            me, foe = obs["you"]["stage"]["center"], obs["opponent"]["stage"]["center"]
            self.assertEqual(est_damage(obs, me, 0, foe), 20 + 20 * n)
            arts(state)
            self.assertEqual(at(state, 1).damage, 20 + 20 * n)

    def test_buzz_gift_adds_holopower_when_the_sp_skill_is_used(self):
        for spec, plus in (({"center": BAE_BUZZ, "back": [SD]}, 1), ({"center": SD, "collab": BAE_BUZZ}, 1),
                           ({"center": SD, "back": [BAE_BUZZ]}, 0), ({"center": BAE_BUZZ, "collab": BAE_BUZZ}, 2)):
            state = board({"oshi": MIO_OSHI, "holopower": [SD] * 3, **spec})
            go(state, "main", A("oshi_skill", "sp"))
            while state.pending.kind != "main":
                apply(state, state.pending.options[0])
            self.assertEqual(len(state.players[0].holopower), 1 + plus, spec)

    def test_buzz_gift_ignores_the_normal_oshi_skill(self):
        state = board({"oshi": MIO_OSHI, "holopower": [SD] * 3, "center": BAE_BUZZ})
        go(state, "main", A("oshi_skill", "oshi"))
        while state.pending.kind != "main":
            apply(state, state.pending.options[0])
        self.assertEqual(len(state.players[0].holopower), 2)

    def bloom(self, card, archive, base=BAE_D):
        state = board({"center": SD, "back": [base], "hand": [card, SD], "archive": archive}, {"center": LIZ_1, "collab": LIZ_1})
        apply(state, next(a for a in acts(state, "bloom") if card in a.args))
        return state

    def test_first_returns_a_member_and_hits_the_collab_if_it_was_en(self):
        for back, hit in ((SD, 20), (BOTAN_D, 0)):  # シオリ是 #EN，獅白ぼたん不是
            state = self.bloom(BAE_1, [back, RED])
            go(state, "archive_to_hand", A("choose_card", back))
            self.assertIn(back, hand(state))
            self.assertEqual((at(state, 1, "collab").damage, at(state, 1).damage), (hit, 0))

    def test_first_may_decline(self):
        state = self.bloom(BAE_1, [SD])
        go(state, "archive_to_hand", A("skip"))
        self.assertEqual((numbers(state, state.players[0].archive), at(state, 1, "collab").damage), ([SD], 0))

    def test_first_only_from_debut_q89(self):
        state = self.bloom(BAE_1, [SD], base="hBP06-043")
        self.assertEqual((state.pending.kind, at(state, 1, "collab").damage), ("main", 0))


class Zeta(unittest.TestCase):
    def test_debut_finds_an_id3_buzz_on_the_second_players_first_turn(self):
        deck = [SD, ZETA_BUZZ, ZETA_D, BAE_BUZZ, *[SD] * 5]
        state = second_first_turn({"center": SD}, {"center": SD, "back": [ZETA_D], "deck": deck, "hand": [SD]})
        used("collab", state)
        self.assertEqual(state.pending.options, [A("choose_card", ZETA_BUZZ), A("skip")])
        go(state, "search_deck", A("choose_card", ZETA_BUZZ))
        self.assertIn(ZETA_BUZZ, hand(state, 1))
        state = board({"center": SD, "back": [ZETA_D], "deck": deck})  # 不是第一回合
        used("collab", state)
        self.assertEqual(state.pending.kind, "main")

    def test_debut_hp_with_a_mascot(self):
        state = board({"center": ZETA_D2, "back": [{"card": ZETA_D2, "cheers": [MASCOT]}, {"card": ZETA_D2, "cheers": [PARKA]}]})
        self.assertEqual([max_hp_of(state, m) for m in state.players[0].holomems()], [120, 120 + 30 + 20, 120])

    def test_buzz_arts_bonus_needs_an_id_center(self):
        for center, plus in ((ZETA_D, 50), (SD, 0)):
            state = perform({"center": center, "collab": {"card": ZETA_BUZZ, "cheers": [WHITE] * 3}}, {"center": LIZ_1, "back": [SD]})
            obs = observe(state, 0)
            self.assertEqual(est_damage(obs, obs["you"]["stage"]["collab"], 0, obs["opponent"]["stage"]["center"]), 70 + plus)
            arts(state, pos="collab")
            self.assertEqual(at(state, 1).damage, 70 + plus)


class V7(unittest.TestCase):
    """hBP01-027 ギフト「V.7」。"""

    def attacked(self, die, foe=None, pos="collab", **kw):
        """對手（玩家 0）用 LIZ_1 的藝能（40）打中心。"""
        front = {"center": SD, "collab": ZETA_BUZZ} if pos == "collab" else {"center": ZETA_BUZZ, "collab": SD}
        state = perform({"center": foe or {"card": LIZ_1, "cheers": [RED] * 3}, "collab": {"card": LIZ_1, "cheers": [RED] * 3}},
                        {**front, "back": [SD]}, **kw)
        state.rng = FixedDie(die)
        arts(state)
        return state

    def test_odd_takes_nothing_even_takes_it_all(self):
        for die, hurt in ((1, 0), (3, 0), (5, 0), (2, 40), (6, 40)):
            state = self.attacked(die)
            go(state, "damage_response", A("dodge", uid(state, 1, "collab")))
            self.assertEqual(at(state, 1).damage, hurt, die)
            self.assertEqual(state.dice[-1], die)

    def test_only_from_the_collab_position(self):
        state = self.attacked(1, pos="center")
        self.assertEqual(at(state, 1).damage, 40)

    def test_once_per_turn_but_declining_keeps_it_q55_q211(self):
        state = self.attacked(1)
        go(state, "damage_response", A("no_response"))
        self.assertEqual(at(state, 1).damage, 40)
        arts(state, pos="collab")
        go(state, "damage_response", A("dodge", uid(state, 1, "collab")))
        self.assertEqual(at(state, 1).damage, 40)
        state = self.attacked(1)  # 第一次就用掉，第二次不能再用
        go(state, "damage_response", A("dodge", uid(state, 1, "collab")))
        arts(state, pos="collab")
        self.assertEqual(at(state, 1).damage, 40)

    def test_special_damage_counts_too_q55(self):
        state = board({"center": SD, "back": ["hBP01-014"]}, {"center": LIZ_1, "collab": ZETA_BUZZ})
        state.rng = FixedDie(1)
        used("collab", state)
        drain(state, "choose_holomem")
        go(state, "damage_response", A("dodge", uid(state, 1, "collab")))
        self.assertEqual(at(state, 1).damage, 0)

    def test_not_against_kanata_oshi_q18_q22(self):
        state = board({"oshi": KANATA_OSHI, "center": SD, "holopower": [SD] * 3}, {"center": LIZ_1, "collab": ZETA_BUZZ})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual((state.pending.kind, at(state, 1).damage), ("main", LIZ_HP - 50))

    def test_not_against_damage_that_cannot_be_reduced_q539(self):
        """Q539 問的是 hBP06-027；hBP10-026 是同樣的寫法「アーツダメージは軽減されない」（5.22.4）。"""
        state = perform({"center": {"card": "hBP10-026", "cheers": ["hY02-006", "hY02-006", BLUE, BLUE, "hY06-001", "hY06-001"]},
                         "cheer_deck": []}, {"center": LIZ_1, "collab": ZETA_BUZZ, "back": [SD]})
        life = len(state.players[1].life)
        arts(state)
        for _ in range(40):
            if state.pending is None or state.turn_player != 0 or len(state.players[1].life) < life:
                break
            self.assertNotIn("dodge", [a.kind for a in legal_actions(state)])
            apply(state, state.pending.options[0])
        self.assertLess(len(state.players[1].life), life)  # 240 傷害擊倒了

    def test_the_minus_300_is_kept_when_v7_works_q681(self):
        state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 3}, "collab": {"card": LIZ_1, "cheers": [RED] * 3}},
                        {"center": SD, "collab": ZETA_BUZZ, "back": [SD]})
        state.rng = FixedDie(1)
        state.turn_effects.append({"kind": "first_arts_minus", "uid": uid(state, 1, "center"), "amount": 300, "eid": "hBP08-094:support"})
        arts(state)
        go(state, "damage_response", A("dodge", uid(state, 1, "collab")))
        arts(state, pos="collab")
        self.assertEqual(at(state, 1).damage, 0)


class BuzzGoods(unittest.TestCase):
    def test_parka_bonus_and_draw_once_per_turn_on_buzz(self):
        weak = {"card": SD, "damage": card_db()[SD].hp - 10}
        for card, cheers, draws in ((BAE_BUZZ, [RED, RED], 2), (LIZ_1, [RED] * 3, 0)):
            state = perform({"center": {"card": card, "cheers": [*cheers, PARKA]}, "hand": []}, {"center": weak, "back": [SD]})
            self.assertEqual(F.arts_other_bonus(state, at(state, 0)), 10)
            arts(state)
            self.assertEqual(len(state.players[0].hand), draws, card)

    def test_jacket_gives_30_hp_to_buzz_only(self):
        state = board({"center": {"card": BAE_BUZZ, "cheers": [JACKET]}, "back": [{"card": LIZ_1, "cheers": [JACKET]}]})
        self.assertEqual([max_hp_of(state, m) for m in state.players[0].holomems()], [260, LIZ_HP])

    def test_jacket_blocks_opponents_abilities_in_their_main_step_q536(self):
        for card, blocked in ((BAE_BUZZ, True), (LIZ_1, False)):
            target = {"card": card, "cheers": [JACKET]}
            state = board({"center": SD, "back": ["hBP01-014"]}, {"center": target, "back": [SD]})
            used("collab", state)
            drain(state, "choose_holomem")
            self.assertEqual(at(state, 1).damage, 0 if blocked else 50)
            state = board({"oshi": KANATA_OSHI, "center": SD, "holopower": [SD] * 3}, {"center": target, "back": [SD]})
            go(state, "main", A("oshi_skill", "oshi"))
            self.assertEqual(at(state, 1).damage, 0 if blocked else LIZ_HP - 50)

    def test_jacket_does_not_block_the_performance_step(self):
        state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 3}}, {"center": {"card": BAE_BUZZ, "cheers": [JACKET]}, "back": [SD]})
        arts(state)
        self.assertEqual(at(state, 1).damage, 40)

    def test_mic_saves_a_colorless_on_buzz_only(self):
        for card, minus in ((BAE_BUZZ, 1), (ZETA_BUZZ, 1), (LIZ_1, 0)):
            state = board({"center": {"card": card, "cheers": [MIC]}})
            want = card_db()[card].arts[0].cheers
            self.assertEqual(len(F.arts_cost(state, at(state, 0), 0)), len(want) - minus)
            m = observe(state, 0)["you"]["stage"]["center"]
            self.assertEqual("costs" in m and len(m["costs"]["arts"][0]) == len(want) - 1, bool(minus))


class Search(unittest.TestCase):
    def use(self, number, deck):
        state = board({"center": SD, "hand": [number, SD], "deck": deck})
        go(state, "main", next(a for a in acts(state, "support") if a.args[0] == number))
        return state

    def test_favorite_pc_takes_a_debut_the_same_named_buzz_and_a_goods(self):
        state = self.use(FAV_PC, [BAE_D, ZETA_D, BAE_BUZZ, ZETA_BUZZ, PARKA, "hBP04-098", SD])
        go(state, "search_deck", A("choose_card", ZETA_D))
        self.assertEqual(state.pending.options, [A("choose_card", ZETA_BUZZ), A("skip")])
        go(state, "search_deck", A("choose_card", ZETA_BUZZ))
        self.assertEqual(state.pending.options, [A("choose_card", PARKA), A("skip")])  # ツール不是全部都有 #Buzzグッズ
        go(state, "search_deck", A("choose_card", PARKA))
        self.assertEqual(hand(state), sorted([SD, ZETA_D, ZETA_BUZZ, PARKA]))
        self.assertTrue(card_db()[FAV_PC].limited)

    def test_favorite_pc_may_take_only_some(self):
        state = self.use(FAV_PC, [BAE_D, ZETA_D, BAE_BUZZ, PARKA, SD])
        go(state, "search_deck", A("skip"))
        go(state, "search_deck", A("choose_card", BAE_BUZZ))
        go(state, "search_deck", A("skip"))
        self.assertEqual(hand(state), sorted([SD, BAE_BUZZ]))

    def test_names_event_takes_any_number_of_debuts_from_the_top_4(self):
        state = self.use(NAMES, [BAE_D, LIZ_1, ZETA_D, SD, LIZ_D, SD])
        for n in (BAE_D, ZETA_D):
            go(state, "look_pick", A("choose_card", n))
        self.assertNotIn(A("choose_card", LIZ_1), state.pending.options)
        go(state, "look_pick", A("skip"))
        drain(state, "to_deck_bottom")
        self.assertEqual(hand(state), sorted([SD, BAE_D, ZETA_D]))
        self.assertEqual(numbers(state, state.players[0].deck[:2]), [LIZ_D, SD])


if __name__ == "__main__":
    unittest.main()
