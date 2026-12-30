"""4 副主流牌組的卡片效果。每種有能力的卡至少一個測試；Q 編號指 data/all_qna.json。"""

import unittest

from effect_helpers import FixedDie, acts, drain, go, hm, make_state, refresh, second_first_turn
from helpers import BLUE, LIZ_1, LIZ_2, LIZ_D, PURPLE, RED, SHIORI_BUZZ, SHIORI_D, SUPPORT, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.engine import max_hp_of
from holotcg.view import observe

WHITE, GREEN = "hY01-001", "hY02-006"
SD = SHIORI_D
# 支援卡
HOLOAN, MANE, SUBPC, SORAZ = "hSD14-010", "hSD01-017", "hSD01-018", "hBP05-080"
BLOOM_STAGE, IDENTIFY, ROBO, TOKI = "hBP06-090", "hBP06-095", "hBP07-094", "hBP07-097"
FRONTIER, BESTIE, SUIKA = "hBP07-100", "hBP09-091", "hBP09-098"
FAN, HAMMER, BOROS = "hBP01-124", "hBP07-102", "hBP07-107"
# 推し
OSHI_MOONA, OSHI_WATAME, OSHI_KRONII, OSHI_AZKI = "hBP06-006", "hBP07-001", "hBP07-005", "hBP07-006"
# ムーナ
MOONA_D88, MOONA_1_90, MOONA_D49, MOONA_2_53 = "hBP01-088", "hBP01-090", "hBP06-049", "hBP06-053"
MOONA_2_54, MOONA_D59, MOONA_1_60, MOONA_1_61, MOONA_2_62 = "hBP08-054", "hBP09-059", "hBP09-060", "hBP09-061", "hBP09-062"
# わため
WATAME_D67, WATAME_1_70, LAMBDUCK = "hBP03-067", "hBP03-070", "hBP06-083"
WATAME_D08, WATAME_D09, WATAME_1_10, WATAME_1_11 = "hBP07-008", "hBP07-009", "hBP07-010", "hBP07-011"
WATAME_1_12, WATAME_2_14, WATAME_2_22, WATAME_D_SUMMER = "hBP07-012", "hBP07-014", "hBP09-022", "hSD08-007"
# クロニー
IRYS_1, KRONII_D92, KRONII_1_94, KRONII_2_95 = "hBP01-030", "hBP01-092", "hBP01-094", "hBP01-095"
KRONII_D50, KRONII_D51, KRONII_1_53, KRONII_2_55 = "hBP07-050", "hBP07-051", "hBP07-053", "hBP07-055"
KRONII_2_56, IRYS_D, KRONII_1_63 = "hBP07-056", "hBP08-009", "hBP09-063"
# AZKi
AZKI_D63, AZKI_D64, AZKI_1_65, AZKI_1_66 = "hBP07-063", "hBP07-064", "hBP07-065", "hBP07-066"
AZKI_1_67, AZKI_2_68, AZKI_2_69, IROHA_1 = "hBP07-067", "hBP07-068", "hBP07-069", "hBP09-036"


# ================================================================ 支援卡


class Supports(unittest.TestCase):
    def test_holoan(self):
        state = make_state({"center": SD, "hand": [HOLOAN], "deck": [SD] * 5})
        go(state, "main", A("support", HOLOAN))
        self.assertEqual(len(state.players[0].hand), 3)

    def test_mane_q14_q549(self):
        state = make_state({"center": SD, "hand": [MANE], "deck": [SD] * 5})
        self.assertEqual(acts(state, "support"), [])  # 只有這張不能用
        state = make_state({"center": SD, "hand": [MANE, LIZ_D]})  # Q549：牌組 0 張也能用
        go(state, "main", A("support", MANE))
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_D])

    def test_sub_pc(self):
        state = make_state({"center": SD, "hand": [SUBPC], "deck": [SD, HOLOAN, SUPPORT, SD, SD, LIZ_D]})
        go(state, "main", A("support", SUBPC))
        go(state, "look_pick", A("choose_card", HOLOAN))
        drain(state, "to_deck_bottom")
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [HOLOAN])
        self.assertEqual(numbers(state, player_state.deck)[0], LIZ_D)

    def test_soraz_celebration(self):
        state = make_state({"center": SD, "hand": [SORAZ], "deck": [SD, SD, LIZ_1, SUPPORT, SD, SD, SD]})
        go(state, "main", A("support", SORAZ))
        go(state, "look_pick", A("choose_card", LIZ_1))
        drain(state, "to_deck_bottom")
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, SD, LIZ_1]))

    def test_bloom_stage_life_le_4(self):
        def setup(life):
            state = make_state({"center": LIZ_D, "hand": [LIZ_1, LIZ_1, BLOOM_STAGE], "deck": [SD, SD], "life": life})
            c = uid(state, 0, "center")
            go(state, "main", A("bloom", LIZ_1, c))
            go(state, "main", A("support", BLOOM_STAGE))
            return state, c
        state, c = setup(5)
        self.assertEqual(len(hm(state, c).stack), 2)  # 生命 5：只抽牌
        state, c = setup(4)
        go(state, "effect_bloom", A("bloom", LIZ_1, c))
        self.assertEqual(len(hm(state, c).stack), 3)

    def test_bloom_stage_q559_only_from_debut(self):
        state = make_state({"center": {"stack": [LIZ_D, LIZ_1]}, "hand": [LIZ_1, BLOOM_STAGE], "deck": [SD, SD], "life": 3})
        c = uid(state, 0, "center")
        hm(state, c).bloom_log.append((state.turn, "first"))  # 這回合 1st→1st
        hm(state, c).bloomed_turn = state.turn
        go(state, "main", A("support", BLOOM_STAGE))
        self.assertEqual(state.pending.kind, "main")
        self.assertEqual(len(hm(state, c).stack), 2)

    def test_identify_q_life_minus_on_center_down(self):
        state = make_state({"center": {"card": MOONA_D49, "cheers": [BLUE]}, "hand": [IDENTIFY],
                            "deck": [MOONA_1_60, MOONA_1_61, SD]},
                           {"center": {"card": LIZ_D, "damage": 130}, "back": [SD]})
        go(state, "main", A("support", IDENTIFY))
        go(state, "search_deck", A("choose_card", MOONA_1_60))
        go(state, "search_deck", A("choose_card", MOONA_1_61))
        self.assertTrue(any(e["kind"] == "down_center_life" for e in state.turn_effects))
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(len(state.players[1].life), 3)  # Debut 1 + 這張卡 1

    def test_identify_needs_all_id1(self):
        state = make_state({"center": MOONA_D49, "back": [SD], "hand": [IDENTIFY], "deck": [SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_giriwaru_robo(self):
        p1 = {"center": LIZ_D, "hand": [LIZ_D, LIZ_D], "deck": [LIZ_1] * 5}
        state = make_state({"center": SD, "hand": [ROBO, SD], "deck": [SD] * 6, "life": 3}, p1)
        go(state, "main", A("support", ROBO))
        self.assertEqual((len(state.players[0].hand), len(state.players[1].hand)), (4, 4))
        state = make_state({"center": SD, "hand": [ROBO, SD], "deck": [SD] * 6}, p1)
        go(state, "main", A("support", ROBO))
        self.assertEqual((len(state.players[0].hand), len(state.players[1].hand)), (4, 2))

    def test_toki_no_shihaisha(self):
        state = make_state({"center": KRONII_D50, "hand": [TOKI], "deck": [KRONII_1_53, KRONII_2_55, SD], "life": 4})
        go(state, "main", A("support", TOKI))
        go(state, "search_deck", A("choose_card", KRONII_1_53))
        go(state, "search_deck", A("choose_card", KRONII_2_55))
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 20)
        state = make_state({"center": KRONII_D50, "back": [SD], "hand": [TOKI], "deck": [SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_frontier_q610_q612(self):
        state = make_state({"center": AZKI_D63, "hand": [FRONTIER], "archive": [FRONTIER]})
        self.assertEqual(acts(state, "support"), [])  # Q612
        state = make_state({"center": AZKI_D63, "hand": [FRONTIER], "archive": [AZKI_D64]})
        go(state, "main", A("support", FRONTIER))  # Q610
        self.assertEqual(numbers(state, state.players[0].hand), [AZKI_D64])

    def test_frontier_sends_cheer_per_copy(self):
        state = make_state({"center": AZKI_D63, "back": [AZKI_D64], "hand": [FRONTIER, FRONTIER],
                            "archive": [AZKI_D64, FRONTIER, FRONTIER, PURPLE, PURPLE, PURPLE]})
        go(state, "main", A("support", FRONTIER))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].center.attached), [PURPLE, PURPLE])
        self.assertEqual(acts(state, "support"), [])  # 同名卡每回合 1 次

    def test_bestie_days_q734(self):
        # 原文「前の相手のターンに自分のホロメンがダウンしていなければ使えない」＝有被擊倒才能用
        def setup(down):
            state = make_state({"oshi": OSHI_AZKI, "center": AZKI_D63, "hand": [BESTIE, SD], "deck": [AZKI_1_65, IROHA_1]})
            if down:
                state.players[0].down_turns.append(2)  # 前一個對手回合
                refresh(state)
            return state
        self.assertEqual(acts(setup(False), "support"), [])
        state = setup(True)
        go(state, "main", A("support", BESTIE))
        go(state, "search_deck", A("choose_card", AZKI_1_65))
        go(state, "search_deck", A("choose_card", IROHA_1))
        self.assertEqual([numbers(state, h.stack) for h in state.players[0].back], [[AZKI_1_65], [IROHA_1]])

    def test_suika_bubble_q744(self):
        state = make_state({"center": SD, "hand": [SUIKA], "deck": [SD] * 6})
        go(state, "main", A("support", SUIKA))
        self.assertEqual(len(state.players[0].hand), 4)  # Q744：處理中本卡不在存檔區
        state = make_state({"center": SD, "hand": [SUIKA], "deck": [SD] * 6, "archive": [HOLOAN]})
        go(state, "main", A("support", SUIKA))
        drain(state, "to_deck_bottom")
        self.assertEqual(len(state.players[0].hand), 0)


# ================================================================ 付ける支援卡


class Attachments(unittest.TestCase):
    def test_fan_only_azki_unlimited(self):
        state = make_state({"center": AZKI_D64, "back": [SD], "hand": [FAN, FAN]})
        self.assertEqual(acts(state, "support"), [A("support", FAN, uid(state, 0, "center"))])
        go(state, "main", A("support", FAN, uid(state, 0, "center")))
        go(state, "main", A("support", FAN, uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].center.attached), [FAN, FAN])

    def test_fan_moves_cheer_when_downed_on_opp_turn(self):
        state = make_state({"center": {"card": AZKI_D64, "cheers": [PURPLE, FAN], "damage": 120}, "back": [SD]},
                           {"center": {"card": LIZ_1, "cheers": [RED]}}, turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        self.assertIn(PURPLE, numbers(state, state.players[0].holomems()[0].attached))

    def test_hammer(self):
        state = make_state({"center": {"card": WATAME_D09, "cheers": [WHITE]}, "back": [SD], "hand": [HAMMER, HAMMER]},
                           {"center": LIZ_1})
        self.assertEqual(acts(state, "support"), [A("support", HAMMER, uid(state, 0, "center"))])  # 只能付給わため
        go(state, "main", A("support", HAMMER, uid(state, 0, "center")))
        self.assertEqual(acts(state, "support"), [])  # 工具每人 1 張
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 60)  # 20 + 中心 20 + ハンマー 20
        self.assertEqual(state.dice, [])  # Debut：沒有擲骰

    def test_hammer_on_2nd_center(self):
        for die, hurt in ((3, 50), (4, 0)):
            with self.subTest(die=die):
                state = make_state({"center": {"stack": [WATAME_D67, WATAME_1_12, WATAME_2_14],
                                               "cheers": [WHITE, WHITE, WHITE, HAMMER]}, "back": [SD]},
                                   {"center": SHIORI_BUZZ, "back": [SD]}, at="performance")
                state.rng = FixedDie(die)
                go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
                self.assertEqual(state.players[1].center.damage, 210)  # 160 + 20 + 30
                self.assertEqual(state.dice, [die])
                self.assertEqual(state.players[0].back[0].damage, hurt)

    def test_boros(self):
        state = make_state({"oshi": OSHI_KRONII, "center": {"stack": [KRONII_D50, KRONII_1_53, KRONII_2_55],
                                                            "cheers": [BOROS]}})
        c = state.players[0].center
        self.assertEqual(max_hp_of(state, c), 210)
        self.assertEqual(F.arts_other_bonus(state, c), 0)
        state.players[0].sp_skill_done = True
        self.assertEqual(F.arts_other_bonus(state, c), 20)


# ================================================================ 推し


class Oshi(unittest.TestCase):
    def test_moona_oshi_after_single_special_hit(self):
        state = make_state({"oshi": OSHI_MOONA, "center": SD, "back": [MOONA_2_53], "holopower": [SD], "deck": [SD]},
                           {"center": {"card": LIZ_1, "damage": 30}, "collab": LIZ_D})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "center")))
        go(state, "use_oshi_skill", A("yes"))
        opp = state.players[1]
        self.assertEqual((opp.center.damage, opp.collab.damage), (80, 20))
        self.assertTrue(state.players[0].oshi_skill_done)

    def test_moona_oshi_q752_not_after_two_hits(self):
        state = make_state({"oshi": OSHI_MOONA, "center": {"card": MOONA_1_60, "cheers": [BLUE, BLUE]}, "holopower": [SD]},
                           {"center": LIZ_1, "collab": LIZ_D}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 60)
        self.assertFalse(state.players[0].oshi_skill_done)

    def test_moona_sp(self):
        state = make_state({"oshi": OSHI_MOONA, "center": {"card": MOONA_1_61, "cheers": [BLUE] * 2},
                            "holopower": [SD, SD], "cheer_deck": [BLUE] * 4},
                           {"center": {"card": LIZ_D, "cheers": [RED] * 3}})
        self.assertEqual(acts(state, "oshi_skill"), [])  # 合計 5 張
        state.players[0].center.attached.append(state.players[0].cheer_deck.pop())
        refresh(state)
        c = uid(state, 0, "center")
        go(state, "main", A("oshi_skill", "sp"))
        for _ in range(3):
            go(state, "cheer_search", A("cheer_to", BLUE, c))
        self.assertEqual(len(state.players[0].center.attached), 6)

    def test_watame_stage_and_oshi(self):
        state = make_state({"oshi": OSHI_WATAME, "center": {"card": WATAME_D09, "cheers": [WHITE]},
                            "holopower": [SD] * 6, "deck": [SD, SD]}, {"center": LIZ_1})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 140)  # 20 + 中心 20 + 100
        self.assertEqual(len(state.players[0].holopower), 1)

    def test_kronii_oshi_q588(self):
        state = make_state({"oshi": OSHI_KRONII, "center": SD, "holopower": [SD, SD], "deck": [SD, LIZ_1, LIZ_D],
                            "hand": []})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "archive_hand", A("choose_card", LIZ_D))
        player_state = state.players[0]
        self.assertEqual((numbers(state, player_state.hand), numbers(state, player_state.archive)[-1], numbers(state, player_state.deck)),
                         ([LIZ_1], LIZ_D, [SD]))

    def test_kronii_sp_extra_turn_q589(self):
        state = make_state({"oshi": OSHI_KRONII, "center": {"stack": [KRONII_D50, KRONII_1_53, KRONII_2_55]},
                            "holopower": [SD] * 4, "deck": [SD] * 3}, {"center": LIZ_D, "deck": [SD] * 3})
        turn = state.turn
        go(state, "main", A("oshi_skill", "sp"))
        go(state, "main", A("end_main"))
        self.assertEqual((state.turn, state.turn_player, state.players[0].turns_taken), (turn + 1, 0, 3))
        go(state, "main", A("end_main"))
        self.assertEqual(state.turn_player, 1)  # 額外回合之後換對手

    def test_kronii_sp_needs_2nd_center(self):
        state = make_state({"oshi": OSHI_KRONII, "center": KRONII_D50, "holopower": [SD] * 4})
        self.assertEqual(acts(state, "oshi_skill"), [])

    def test_azki_stage(self):
        state = make_state({"oshi": OSHI_AZKI, "center": AZKI_D64, "collab": AZKI_D63, "holopower": [SD] * 3})
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 60)
        self.assertEqual(F.arts_other_bonus(state, state.players[0].collab), 0)

    def test_azki_oshi_after_own_down(self):
        state = make_state({"oshi": OSHI_AZKI, "center": AZKI_D64, "holopower": [SD], "deck": [ROBO, SD]})
        self.assertEqual(acts(state, "oshi_skill"), [])
        state.players[0].down_turns.append(2)
        refresh(state)
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "search_deck", A("choose_card", ROBO))
        self.assertIn(ROBO, numbers(state, state.players[0].hand))


# ================================================================ ムーナ


class Moona(unittest.TestCase):
    def test_88_dice_even_no_life_loss(self):
        state = make_state({"center": {"card": MOONA_D88, "cheers": [BLUE]}},
                           {"center": LIZ_1, "back": [{"card": LIZ_D, "damage": 130}, SD]}, at="performance")
        state.rng = FixedDie(4)
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "roll_die", A("yes"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        opp = state.players[1]
        self.assertEqual((len(opp.back), len(opp.life)), (1, 5))

    def test_88_dice_odd(self):
        state = make_state({"center": {"card": MOONA_D88, "cheers": [BLUE]}}, {"center": LIZ_1, "back": [SD]},
                           at="performance")
        state.rng = FixedDie(3)
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "roll_die", A("yes"))
        self.assertEqual(state.players[1].back[0].damage, 0)

    def test_90_bloom(self):
        state = make_state({"center": MOONA_D88, "hand": [MOONA_1_90], "cheer_deck": [GREEN, RED, BLUE]})
        go(state, "main", A("bloom", MOONA_1_90, uid(state, 0, "center")))
        go(state, "cheer_search", A("cheer_to", GREEN, uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].center.attached), [GREEN])

    def test_49_collab(self):
        state = second_first_turn({"center": SD}, {"center": LIZ_D, "back": [MOONA_D49], "cheer_deck": [BLUE, RED],
                                                   "deck": [SD]})
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "cheer_search", A("cheer_to", BLUE, uid(state, 1, "collab")))
        self.assertEqual(numbers(state, state.players[1].collab.attached), [BLUE])

    def test_53_collab_and_arts(self):
        state = make_state({"center": {"card": MOONA_2_53, "cheers": [BLUE] * 4}},
                           {"center": SHIORI_BUZZ, "collab": {"card": LIZ_D, "damage": 30}}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "center")))
        self.assertEqual(state.players[1].center.damage, 180)
        state = make_state({"center": SD, "back": [MOONA_2_53], "deck": [SD]},
                           {"center": LIZ_1, "collab": {"card": LIZ_D, "damage": 30}})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "collab")))
        self.assertEqual(state.players[1].collab.damage, 60)

    def test_54_bloom_and_arts(self):
        state = make_state({"oshi": OSHI_MOONA, "center": MOONA_1_90, "back": [MOONA_D88, MOONA_D49],
                            "archive": [BLUE] * 4, "hand": [MOONA_2_54]})
        c, b0 = uid(state, 0, "center"), uid(state, 0, "back", 0)
        go(state, "main", A("bloom", MOONA_2_54, c))
        go(state, "cheer_from_archive", A("cheer_to", BLUE, c))
        go(state, "cheer_from_archive", A("cheer_to", BLUE, b0))
        go(state, "cheer_from_archive", A("skip"))
        self.assertEqual(len(state.players[0].archive), 2)
        state = make_state({"center": {"card": MOONA_2_54, "cheers": [BLUE] * 3}, "deck": [SD] * 3},
                           {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "pay_cost", A("pay_cheers", (BLUE, BLUE, BLUE)))
        self.assertEqual(len(state.players[0].hand), 3)

    def test_59_gift(self):
        state = make_state({"center": {"card": MOONA_D88, "damage": 80}, "back": [MOONA_D59, MOONA_D49],
                            "cheer_deck": [BLUE]},
                           {"center": {"card": LIZ_1, "cheers": [RED]}}, turn_player=1, at="performance")
        go(state, "performance", A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].back[1].attached)[:1], [BLUE])

    def test_60_bloom(self):
        state = make_state({"center": MOONA_D88, "hand": [MOONA_1_60], "deck": [SD, MOONA_D49, LIZ_D]})
        go(state, "main", A("bloom", MOONA_1_60, uid(state, 0, "center")))
        go(state, "look_pick", A("choose_card", MOONA_D49))
        drain(state, "to_deck_bottom")
        self.assertEqual(numbers(state, state.players[0].hand), [MOONA_D49])

    def test_61_collab_and_arts(self):
        state = make_state({"oshi": OSHI_MOONA, "center": SD, "back": [MOONA_1_61], "cheer_deck": [BLUE], "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].collab.attached), [BLUE])
        state = make_state({"center": {"card": MOONA_1_61, "cheers": [BLUE] * 4}, "back": [MOONA_D88, MOONA_D49]},
                           {"center": LIZ_1}, at="performance")
        c, b0 = uid(state, 0, "center"), uid(state, 0, "back", 0)
        go(state, "performance", A("arts", c, 0, uid(state, 1, "center")))
        go(state, "move_cheer", A("move_cheer", c, BLUE, b0))
        self.assertEqual(len(state.players[0].back[0].attached), 2)

    def test_62_gift_repeats_q773(self):
        state = make_state({"oshi": OSHI_MOONA, "center": {"card": MOONA_2_62, "cheers": [BLUE] * 5},
                            "back": [MOONA_D88, MOONA_D49, MOONA_1_61, MOONA_D59]},
                           {"center": {"card": LIZ_D, "damage": 30}, "back": [{"card": LIZ_D, "damage": 100}, LIZ_1]},
                           at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "pay_cost", A("skip"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        opp = state.players[1]
        self.assertEqual(numbers(state, opp.archive).count(LIZ_D), 2)  # 中心和後排都被擊倒
        survivor = next(h for h in opp.holomems() if state.card_number[h.top] == LIZ_1)
        self.assertEqual(survivor.damage, 50)  # Q773：第二次

    def test_62_arts_pay_blue(self):
        state = make_state({"oshi": OSHI_MOONA, "center": {"card": MOONA_2_62, "cheers": [BLUE] * 5},
                            "back": [MOONA_D88, MOONA_D49]}, {"center": SHIORI_BUZZ}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "pay_cost", A("pay_cheers", (BLUE,) * 5))
        self.assertEqual(state.players[1].center.damage, 180)  # 120 + 3 人 × 20


# ================================================================ 角巻わため


class Watame(unittest.TestCase):
    def test_70_bloom_and_arts(self):
        state = make_state({"center": WATAME_D67, "hand": [WATAME_1_70], "deck": [WATAME_D67, SD]})
        go(state, "main", A("bloom", WATAME_1_70, uid(state, 0, "center")))
        go(state, "search_deck", A("choose_card", WATAME_D67))
        self.assertEqual(numbers(state, state.players[0].back[0].stack), [WATAME_D67])
        state = make_state({"center": {"card": WATAME_1_70, "cheers": [YELLOW] * 2}, "back": [WATAME_D67],
                            "cheer_deck": [YELLOW]}, {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [YELLOW])

    def test_lambduck_collab(self):
        state = make_state({"center": SD, "back": [LAMBDUCK], "hand": [LAMBDUCK], "archive": [WATAME_D67],
                            "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "pay_cost", A("pay", LAMBDUCK))
        player_state = state.players[0]
        self.assertEqual((numbers(state, player_state.hand), numbers(state, player_state.deck)[-1]), ([WATAME_D67], LAMBDUCK))

    def test_lambduck_cost(self):
        state = make_state({"oshi": OSHI_WATAME, "center": SD, "collab": {"card": LAMBDUCK, "cheers": [YELLOW] * 2}},
                           at="performance")
        self.assertEqual(F.arts_cost(state, state.players[0].collab, 0), ("yellow", "yellow"))
        state = make_state({"center": {"stack": [WATAME_D67, WATAME_1_12, WATAME_2_14]}, "collab": LAMBDUCK},
                           {"center": LIZ_1}, at="performance")
        self.assertEqual(F.arts_cost(state, state.players[0].collab, 0), ())
        self.assertEqual(F.arts_cost(state, state.players[0].center, 0), ("white", "white", "colorless"))

    def test_08_arts_again_q579(self):
        state = second_first_turn({"center": SHIORI_BUZZ},
                                  {"oshi": OSHI_WATAME, "center": {"card": WATAME_D09, "cheers": [WHITE]},
                                   "back": [WATAME_D08], "deck": [SD] * 5})
        c = uid(state, 1, "center")
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "choose_holomem", A("choose_holomem", c))
        go(state, "main", A("end_main"))
        go(state, "performance", A("arts", c, 0, uid(state, 0, "center")))
        self.assertEqual(len(state.players[1].holopower), 2)  # 5.25.1：其他自動能力都處理完，才能再用一次
        go(state, "arts_again", A("arts", c, 0, uid(state, 0, "center")))
        self.assertEqual(state.players[0].center.damage, 80)
        self.assertEqual(len(state.players[1].holopower), 3)  # 聯動 1 + 兩次藝能各 1（Q579）

    def test_09_center_only(self):
        state = make_state({"center": SD, "collab": WATAME_D09})
        self.assertEqual(F.arts_text_bonus(state, state.players[0].collab, 0), 0)

    def test_10_collab(self):
        """原文沒有「公開し」：對手看不到拿了哪張。"""
        state = make_state({"center": SD, "back": [WATAME_1_10], "holopower": [SUPPORT], "deck": [SD, SD, SD]})
        state.fired = []
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "holopower_pick", A("take_card", SUPPORT))
        self.assertEqual(state.shown, [])
        self.assertIn([0, ["take_card", "?"]], observe(state, 1)["log"])
        self.assertIn(SUPPORT, numbers(state, state.players[0].hand))
        self.assertEqual(len(state.players[0].holopower), 2)

    def test_11_once_per_turn_and_cost(self):
        state = make_state({"center": WATAME_D67, "back": [WATAME_D09], "hand": [WATAME_1_11, WATAME_1_11],
                            "deck": [WATAME_1_12, SD]})
        go(state, "main", A("bloom", WATAME_1_11, uid(state, 0, "center")))
        go(state, "search_deck", A("choose_card", WATAME_1_12))
        go(state, "main", A("bloom", WATAME_1_11, uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")  # 這回合第二次不發揮
        c = make_state({"center": {"card": WATAME_1_11, "cheers": [WHITE, WHITE]}}).players[0].center
        st2 = make_state({"center": {"card": WATAME_1_11, "cheers": [WHITE, WHITE]}})
        self.assertEqual(F.arts_cost(st2, st2.players[0].center, 0), ("colorless", "colorless"))
        del c

    def test_12_bloom_and_arts(self):
        state = make_state({"center": WATAME_D09, "hand": [WATAME_1_12]},
                           {"center": LIZ_1, "collab": LIZ_D, "deck": [SD]})
        go(state, "main", A("bloom", WATAME_1_12, uid(state, 0, "center")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "center")))
        self.assertEqual((state.players[1].center.damage, len(state.players[1].hand)), (30, 1))

    def test_14_hp_and_overkill(self):
        state = make_state({"center": {"stack": [WATAME_D67, WATAME_1_12, WATAME_2_14], "cheers": [WHITE] * 3}},
                           {"center": LIZ_D, "back": [LIZ_2, SD]}, at="performance")
        self.assertEqual(max_hp_of(state, state.players[0].center), 220)
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[1].back[0].damage, 70)  # 160 + 紅色特攻 50 - 140

    def test_22_also_second_and_arts(self):
        state = make_state({"center": WATAME_1_12, "hand": [WATAME_2_22, SD], "holopower": [SD] * 10},
                           {"center": LIZ_D, "back": [SD]})
        t = uid(state, 1, "center")
        go(state, "main", A("bloom", WATAME_2_22, uid(state, 0, "center")))
        go(state, "choose_holomem", A("choose_holomem", t))
        self.assertEqual(F.levels_of(state, state.players[1].center), {"debut", "second"})
        self.assertEqual(F.arts_text_bonus(state, state.players[0].center, 0), 50)

    def test_summer_collab(self):
        state = make_state({"center": {"stack": [WATAME_D67, WATAME_1_12, WATAME_2_14]}, "back": [WATAME_D_SUMMER],
                            "archive": [WHITE], "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_cheer", A("choose_card", WHITE))
        self.assertEqual(numbers(state, state.players[0].center.attached), [WHITE])


# ================================================================ オーロ・クロニー


class Kronii(unittest.TestCase):
    def test_irys_bloom_q58_q210(self):
        state = make_state({"center": KRONII_1_53, "back": [IRYS_D], "hand": [IRYS_1]})
        go(state, "main", A("bloom", IRYS_1, uid(state, 0, "back")))
        player_state = state.players[0]
        self.assertEqual((F.arts_other_bonus(state, player_state.center), F.arts_other_bonus(state, player_state.back[0])), (30, 0))

    def test_92_arts(self):
        state = make_state({"center": {"card": KRONII_D92, "cheers": [BLUE]}, "back": [KRONII_D50]},
                           {"center": LIZ_1}, at="performance")
        c = uid(state, 0, "center")
        go(state, "performance", A("arts", c, 0, uid(state, 1, "center")))
        go(state, "move_cheer", A("move_cheer", c, BLUE, uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [BLUE])

    def test_94_bloom_q224(self):
        state = make_state({"center": KRONII_D50, "back": [IRYS_D], "hand": [KRONII_1_94], "cheer_deck": [WHITE, BLUE]})
        c = uid(state, 0, "center")
        go(state, "main", A("bloom", KRONII_1_94, c))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back")))
        go(state, "cheer_search", A("cheer_to", WHITE, c))
        self.assertEqual(numbers(state, state.players[0].center.attached), [WHITE])

    def test_95_collab_q95_q775(self):
        state = make_state({"center": SD, "back": [KRONII_2_95], "deck": [SD]},
                           {"center": LIZ_D, "back": [{"stack": [LIZ_D, LIZ_1], "cheers": [RED, BOROS], "damage": 50},
                                                      LIZ_1]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        b = state.players[1].back[0]
        self.assertEqual((numbers(state, b.stack), numbers(state, b.attached), b.damage), ([LIZ_D], [RED], 0))
        self.assertEqual(sorted(numbers(state, state.players[1].hand)), sorted([LIZ_1, BOROS]))
        state = make_state({"center": SD, "back": [KRONII_2_95], "deck": [SD]}, {"center": LIZ_D, "back": [LIZ_1, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        self.assertEqual(numbers(state, state.players[1].back[0].stack), [LIZ_1])  # Q95

    def test_95_arts_bloom_q94(self):
        state = make_state({"center": {"card": KRONII_2_95, "cheers": [BLUE] * 3}, "hand": [KRONII_D50, KRONII_1_53]},
                           {"center": SHIORI_BUZZ})
        go(state, "main", A("place", KRONII_D50))
        go(state, "main", A("end_main"))
        b = uid(state, 0, "back")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "effect_bloom", A("bloom", KRONII_1_53, b))
        go(state, "choose_holomem", A("choose_holomem", b))  # 1st 的 Bloom 效果在藝能之後（Q94）
        self.assertEqual(numbers(state, hm(state, b).stack), [KRONII_D50, KRONII_1_53])
        self.assertEqual(state.players[1].center.damage, 60)

    def test_50_first_turn_bloom_q595(self):
        state = second_first_turn({"center": SD}, {"center": KRONII_D51, "back": [KRONII_D50], "hand": [KRONII_1_53],
                                                   "deck": [SD]})
        c = uid(state, 1, "center")
        self.assertEqual(acts(state, "bloom"), [])
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "effect_bloom", A("bloom", KRONII_1_53, c))
        go(state, "choose_holomem", A("choose_holomem", c))
        self.assertEqual(numbers(state, state.players[1].center.stack), [KRONII_D51, KRONII_1_53])

    def test_51_collab(self):
        state = make_state({"center": {"card": KRONII_D50, "cheers": [BLUE]}, "back": [KRONII_D51, KRONII_1_53],
                            "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back", 0)))
        go(state, "move_cheer", A("move_cheer", uid(state, 0, "center"), BLUE, uid(state, 0, "back", 0)))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [BLUE])

    def test_53_55_bloom_buff_and_53_arts(self):
        for card, n in ((KRONII_1_53, 20), (KRONII_2_55, 50)):
            with self.subTest(card=card):
                base = KRONII_D50 if card == KRONII_1_53 else KRONII_1_53
                state = make_state({"center": base, "back": [IRYS_D], "hand": [card]})
                go(state, "main", A("bloom", card, uid(state, 0, "center")))
                go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back")))
                self.assertEqual(F.arts_other_bonus(state, state.players[0].back[0]), n)
        state = make_state({"center": {"card": KRONII_1_53, "cheers": [BLUE, BLUE]}, "back": [IRYS_D],
                            "cheer_deck": [BLUE]}, {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [BLUE])

    def test_56_gift_q601_and_arts(self):
        state = make_state({"oshi": OSHI_KRONII, "center": {"stack": [KRONII_D50, KRONII_1_53, KRONII_2_56]},
                            "back": [KRONII_D51]})
        b = uid(state, 0, "back")
        go(state, "main", A("end_main"))
        go(state, "effect_bloom", A("bloom", KRONII_1_53, b))
        go(state, "choose_holomem", A("choose_holomem", b))
        player_state = state.players[0]
        self.assertEqual((numbers(state, player_state.center.stack), numbers(state, player_state.back[0].stack)),
                         ([KRONII_D50, KRONII_2_56], [KRONII_D51, KRONII_1_53]))
        self.assertEqual(F.arts_text_bonus(state, player_state.center, 0), 100)

    def test_irys_d_collab(self):
        state = make_state({"center": SD, "back": [IRYS_D], "holopower": [SUPPORT, SD], "deck": [SD, SD, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "holopower_pick", A("choose_card", SUPPORT))
        self.assertIn(SUPPORT, numbers(state, state.players[0].hand))
        self.assertEqual(len(state.players[0].holopower), 3)

    def test_63_bloom_and_arts(self):
        state = make_state({"center": KRONII_D50, "back": [KRONII_D51], "hand": [KRONII_1_63, KRONII_1_63],
                            "deck": [SD, LIZ_D]})
        go(state, "main", A("bloom", KRONII_1_63, uid(state, 0, "center")))
        go(state, "main", A("bloom", KRONII_1_63, uid(state, 0, "back")))
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_D])  # Q730；第二次不發揮
        state = make_state({"center": {"card": KRONII_1_63, "cheers": [BLUE]}, "deck": [BOROS, SD]},
                           {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "search_attach", A("attach", BOROS, uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].center.attached), [BLUE, BOROS])


# ================================================================ AZKi


class Azki(unittest.TestCase):
    def test_63_collab(self):
        state = second_first_turn({"center": {"card": LIZ_D, "cheers": [RED, BLUE]}},
                                  {"oshi": OSHI_AZKI, "center": SD, "back": [AZKI_D63], "deck": [SD]})
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "opp_cheer", A("choose_cheer_on", uid(state, 0, "center"), RED))
        self.assertEqual(numbers(state, state.players[0].cheer_deck), [RED])

    def test_64_arts(self):
        state = make_state({"center": {"card": AZKI_D64, "cheers": [PURPLE]}, "deck": [FAN, SD]},
                           {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "search_attach", A("attach", FAN, uid(state, 0, "center")))
        self.assertEqual(numbers(state, state.players[0].center.attached), [PURPLE, FAN])

    def test_65_arts(self):
        state = make_state({"center": {"card": AZKI_1_65, "cheers": [PURPLE]}, "hand": [SD], "deck": [LIZ_D]},
                           {"center": LIZ_1}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        go(state, "archive_hand", A("choose_card", SD))
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_D])

    def test_66_collab(self):
        state = make_state({"center": {"card": AZKI_D64, "damage": 50}, "back": [AZKI_1_66], "deck": [SD]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        go(state, "main", A("collab", b))
        go(state, "choose_holomem", A("choose_holomem", c))
        go(state, "choose_holomem", A("choose_holomem", b))
        self.assertEqual((state.players[0].center.damage, F.arts_other_bonus(state, state.players[0].collab)), (20, 10))

    def test_67_bloom_and_arts(self):
        state = make_state({"center": AZKI_D64, "hand": [AZKI_1_67], "deck": [SD, AZKI_D63, LIZ_D]})
        go(state, "main", A("bloom", AZKI_1_67, uid(state, 0, "center")))
        go(state, "look_pick", A("choose_card", AZKI_D63))
        drain(state, "to_deck_bottom")
        self.assertEqual(numbers(state, state.players[0].hand), [AZKI_D63])
        state = make_state({"center": {"card": AZKI_1_67, "cheers": [PURPLE, PURPLE]}, "hand": [SD]},
                           {"center": LIZ_1, "collab": LIZ_D}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        t = uid(state, 1, "collab")
        go(state, "archive_hand", A("choose_card", SD))
        go(state, "choose_holomem", A("choose_holomem", t))
        self.assertEqual(hm(state, t).damage, 20)

    def test_68_collab_q602(self):
        state = make_state({"center": AZKI_D64, "back": [AZKI_2_68, IROHA_1], "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(F.arts_other_bonus(state, state.players[0].collab), 20)  # AZKi 一個名字

    def test_69_arts_q611(self):
        state = make_state({"oshi": OSHI_AZKI, "center": {"card": AZKI_2_69, "cheers": [PURPLE] * 4},
                            "archive": [FRONTIER] * 3, "holopower": [FRONTIER, SD, SD, SD]},
                           {"center": SHIORI_BUZZ}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        go(state, "pay_cost", A("yes"))
        self.assertEqual(len(state.players[1].life), 4)

    def test_iroha_collab_and_arts(self):
        state = make_state({"center": {"card": AZKI_D64, "cheers": [PURPLE]}, "back": [IROHA_1],
                            "cheer_deck": [PURPLE, GREEN], "deck": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "cheer_search", A("cheer_to", PURPLE, uid(state, 0, "center")))
        player_state = state.players[0]
        self.assertEqual(len(player_state.center.attached), 2)
        self.assertEqual(F.arts_text_bonus(state, player_state.collab, 0), 40)


if __name__ == "__main__":
    unittest.main()
