"""白銀ノエル牌組的 20 種卡。每種有能力的卡至少一個測試；Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import acts, arts, board, go, hm, make_state, perform, refresh
from helpers import BLUE, LIZ_1, LIZ_D, OSHI_LIZ, RED, SHIORI_BUZZ, SHIORI_D, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.engine import apply, max_hp_of, legal_actions
from holotcg.view import observe

SD, GREEN, WHITE = SHIORI_D, "hY02-006", "hY01-001"
OSHI = "hBP09-003"
D14, F16, F10, F11, S22 = "hBP02-014", "hBP02-016", "hBP05-010", "hBP05-011", "hBP07-022"
D25, D26, F28, BUZZ, S30, S31, S27 = "hBP09-025", "hBP09-026", "hBP09-028", "hBP09-029", "hBP09-030", "hBP09-031", "hBP10-027"
GYU, BIG_GYU, MACE, FAN = "hBP05-075", "hBP09-100", "hBP05-081", "hBP02-100"
MOVE, BIG3, CHICKEN = "hBP09-103", "hBP09-105", "hBP10-095"
ALL = (OSHI, D14, F16, F10, F11, S22, D25, D26, F28, BUZZ, S30, S31, S27, GYU, BIG_GYU, MACE, FAN, MOVE, BIG3, CHICKEN)
ARTS4 = [GREEN] * 4


def g(card, *more, n=2, **kw):
    return {"card": card, "cheers": [GREEN] * n + list(more), **kw}


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def dmg(state, p=1, pos="center"):
    return getattr(state.players[p], pos).damage


def end_turn(state):
    """結束這回合，其他選擇都選第一個，直到換人的主要步驟。"""
    me = state.turn_player
    while not state.over and not (state.turn_player != me and state.pending.kind == "main"):
        k = {"main": "end_main", "performance": "end_performance"}.get(state.pending.kind)
        apply(state, A(k) if k else state.pending.options[0])


class Oshi(unittest.TestCase):
    def test_all_cards_are_playable(self):
        for n in ALL:
            self.assertIn(n, F.PLAYABLE_CARDS)

    def use(self, state, card=GYU):
        go(state, "main", A("support", card))
        while state.pending.kind == "choose_holomem":
            apply(state, state.pending.options[0])

    def test_stage_skill_sends_a_cheer_once_per_turn(self):
        state = board({"oshi": OSHI, "center": D14, "hand": [GYU, BIG_GYU, SD], "cheer_deck": [GREEN] * 3})
        self.use(state)
        self.assertEqual((numbers(state, state.players[0].center.attached), len(state.players[0].deck)), ([GREEN], 10))  # 沒有 2nd 不抽
        self.assertTrue(observe(state, 0)["you"]["used"]["oshi_stage"])
        self.use(state, BIG_GYU)
        self.assertEqual(len(state.players[0].center.attached), 1)

    def test_stage_skill_works_with_the_special_bowl_and_draws_with_a_2nd(self):
        """「このイベントは〈牛丼〉としても扱う」；「2ndホロメン」沒有限定名字。"""
        state = board({"oshi": OSHI, "center": D14, "back": [S30], "hand": [BIG_GYU, SD], "cheer_deck": [GREEN] * 3})
        self.use(state, BIG_GYU)
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual((len(state.players[0].back[0].attached), len(state.players[0].deck)), (1, 9))

    def test_stage_skill_draws_even_without_noel(self):
        """沒有白銀ノエル送不出去，「さらに」的抽牌照做（1.3.2）。"""
        state = board({"oshi": OSHI, "center": LIZ_1, "back": ["hSD13-007"], "hand": [GYU, SD], "cheer_deck": [GREEN] * 3})
        self.use(state)
        self.assertEqual((len(state.players[0].cheer_deck), len(state.players[0].deck)), (3, 9))

    def test_other_oshi_has_no_stage_skill(self):
        state = board({"oshi": OSHI_LIZ, "center": D14, "hand": [GYU, SD]})
        self.use(state)
        self.assertEqual(state.players[0].center.attached, [])

    def skill(self, bowls, cheers=3):
        state = board({"oshi": OSHI, "center": D14, "back": [D25, LIZ_D], "holopower": [SD] * 2,
                       "archive": [GYU] * bowls + [GREEN] * cheers})
        go(state, "main", A("oshi_skill", "oshi"))
        return state

    def test_oshi_skill_sends_one(self):
        state = self.skill(2)
        self.assertEqual({a.args[1] for a in state.pending.options}, {uid(state, 0, "center"), uid(state, 0, "back")})
        apply(state, A("cheer_to", GREEN, uid(state, 0, "center")))
        self.assertEqual((state.pending.kind, len(state.players[0].center.attached)), ("main", 1))

    def test_oshi_skill_splits_up_to_two_with_three_bowls(self):
        """「かわりに、1～2枚を割り振って送る」：可以給同一位，也可以只送 1 張。"""
        for second, want in (("center", 2), (None, 1)):
            state = self.skill(3)
            apply(state, A("cheer_to", GREEN, uid(state, 0, "center")))
            apply(state, A("cheer_to", GREEN, uid(state, 0, second)) if second else A("skip"))
            self.assertEqual((state.pending.kind, len(state.players[0].center.attached)), ("main", want))

    def test_oshi_skill_with_no_cheer_in_the_archive(self):
        """比照 Q43：存檔區 0 張也能用。"""
        state = self.skill(3, cheers=0)
        self.assertEqual((state.pending.kind, len(state.players[0].archive)), ("main", 5))


class Members(unittest.TestCase):
    def test_f16_searches_gen3_only_from_debut(self):
        for under, asks in ((D14, True), (F28, False)):
            state = board({"center": under, "hand": [F16, SD], "deck": [F10, S30, LIZ_D, D25]})
            go(state, "main", A("bloom", F16, uid(state, 0, "center")))
            self.assertEqual(state.pending.kind == "search_deck", asks)
            if asks:
                self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {F10, D25})  # 2nd 和其他標籤不行

    def lock(self, **kw):
        state = make_state({"center": {"card": "hSD12-006", "cheers": [BLUE] * 5}},
                           {"center": D14, "collab": F10, "back": [D14], **kw}, at="performance")
        return state, {a.args[2] for a in legal_actions(state) if a.kind == "arts"}

    def test_f10_only_collab_can_be_targeted(self):
        state, t = self.lock()
        self.assertEqual(t, {uid(state, 1, "collab")})

    def test_f10_needs_a_gen3_center_and_the_collab_position(self):
        state, t = self.lock(center=LIZ_D)
        self.assertEqual(t, {uid(state, 1, "center"), uid(state, 1, "collab")})
        state, t = self.lock(center=F10, collab=D14)
        self.assertEqual(t, {uid(state, 1, "center"), uid(state, 1, "collab")})

    def test_f10_arts_after_a_beef_bowl(self):
        for bowl, want in ((False, 20), (True, 50)):
            state = board({"center": g(F10), "hand": [GYU, SD]})
            if bowl:
                go(state, "main", A("support", GYU))
            go(state, "main", A("end_main"))
            self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), want)
            arts(state)
            self.assertEqual(dmg(state), want)

    def test_f11_bloom_and_arts(self):
        state = board({"center": D14, "collab": g(D14), "back": [D14], "hand": [F11, SD]})
        go(state, "main", A("bloom", F11, uid(state, 0, "center")))
        got = [F.arts_other_bonus(state, hm(state, uid(state, 0, *x))) for x in (("center",), ("collab",), ("back",))]
        self.assertEqual(got, [10, 10, 0])
        state = perform({"center": g(F11, WHITE), "back": [D14, LIZ_D]})
        self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), 50)
        arts(state)
        self.assertEqual(dmg(state), 50)  # 異なるカード名：同名只算 1 種（Q602）

    def test_f11_counts_members_who_move_up_after_the_bloom(self):
        """用藝能時才看位置：Bloom 時在後台，之後聯動或交棒到中心的也有 +10（OPEN_QUESTIONS，同 hBP01-030）。"""
        state = board({"center": g(D14), "back": [D14, D25], "hand": [F11, SD]})
        old, a, b = uid(state, 0, "center"), uid(state, 0, "back"), uid(state, 0, "back", 1)
        go(state, "main", A("bloom", F11, old))
        go(state, "main", A("collab", a))
        apply(state, next(x for x in acts(state, "baton") if x.args[0] == b))
        self.assertEqual([F.arts_other_bonus(state, hm(state, u)) for u in (old, a, b)], [0, 10, 10])

    def down_center(self, **kw):
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                           {"center": {"stack": [D14, F28], "damage": 140, "cheers": [GREEN]}, "collab": S22,
                            "back": [SD], **kw}, at="performance")
        arts(state, 1)
        return state

    def test_s22_returns_the_whole_stack_and_life_is_lost_q592(self):
        state = self.down_center()
        self.assertEqual((hand(state, 1), len(state.players[1].life)), (sorted([D14, F28]), 4))
        self.assertIn(GREEN, numbers(state, state.players[1].archive))
        self.assertNotIn(F28, numbers(state, state.players[1].archive))

    def test_s22_after_the_opponent_swaps_the_center_away_q818_q819(self):
        """hBP10-092 先交換、再做擊倒處理：倒下的那位已經不是中心，牌不回手牌。"""
        state = board({"oshi": "hBP10-001", "center": {"card": "hBP10-012", "cheers": [WHITE] * 4}, "hand": ["hBP10-092", SD]},
                      {"center": {"stack": [D14, F28], "damage": 149}, "collab": S22, "back": [SD, LIZ_D]})
        go(state, "main", A("support", "hBP10-092"))
        go(state, "main", A("end_main"))
        arts(state)
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back")))
        self.assertEqual((hand(state, 1), len(state.players[1].life)), ([], 4))
        self.assertIn(F28, numbers(state, state.players[1].archive))

    def test_s22_needs_collab_and_gen3(self):
        state = self.down_center(collab=SD, back=[S22])
        self.assertEqual(hand(state, 1), [])
        state = self.down_center(center={"stack": [LIZ_D], "damage": 130})
        self.assertNotIn(LIZ_D, hand(state, 1))

    def test_s22_arts_reduce_colorless(self):
        """2nd の〈白銀ノエル〉は無色-2、それ以外の#3期生は-1。"""
        for card, want in ((S30, ("green",)), (F16, ("colorless",)), (S31, ("green",) * 3)):
            state = perform({"center": {"card": S22, "cheers": [WHITE]}, "collab": g(card, n=4), "back": [LIZ_D]})
            arts(state)
            self.assertNotIn(uid(state, 0, "back"), [a.args[0] for a in state.pending.options])
            go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "collab")))
            self.assertEqual(F.arts_cost(state, state.players[0].collab, 0), want)

    def test_d25_hp(self):
        for oshi, want in ((OSHI, 150), (OSHI_LIZ, 130)):
            state = board({"oshi": oshi, "center": D25})
            self.assertEqual(max_hp_of(state, state.players[0].center), want)

    def test_d26_collab_only_on_the_second_players_first_turn(self):
        for taken, asks in (((1, 1), True), ((2, 2), False)):
            state = board({"center": D14, "back": [D26], "deck": [SD, D14, F16, GYU, BIG_GYU, SD]}, first_player=1, turns_taken=taken)
            go(state, "main", A("collab", uid(state, 0, "back")))
            self.assertEqual(state.pending.kind == "search_deck", asks)
            if asks:
                self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {D14})
                go(state, "search_deck", A("choose_card", D14))
                go(state, "search_deck", A("choose_card", BIG_GYU))
                self.assertTrue({D14, BIG_GYU} <= set(hand(state)))

    def test_f28_bloom_searches_a_bowl(self):
        state = board({"center": D14, "hand": [F28, SD], "deck": [GYU, SD, BIG_GYU]})
        go(state, "main", A("bloom", F28, uid(state, 0, "center")))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {GYU, BIG_GYU})

    def test_buzz_arts_search_and_life_minus_2(self):
        state = perform({"center": g(BUZZ, n=3), "deck": [S30, F28, SD]})
        arts(state)
        go(state, "search_deck", A("choose_card", S30))
        self.assertEqual((hand(state)[-1:], dmg(state)), ([S30], 100))
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}}, {"center": {"card": BUZZ, "damage": 200}, "back": [SD]},
                           at="performance")
        arts(state, 1)
        self.assertEqual(len(state.players[1].life), 3)  # 2.11.2.2

    def test_s30_collab_heal_and_arts(self):
        state = board({"center": {"card": D14, "damage": 60}, "back": [g(S30)], "archive": [GYU, BIG_GYU, GYU, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(dmg(state, 0), 30)
        go(state, "main", A("end_main"))
        self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["collab"], 0, None), 130)
        arts(state, pos="collab")
        self.assertEqual(dmg(state), 130)

    def test_s31_heals_100_more_once_per_turn(self):
        state = board({"center": {"card": S31, "damage": 210}, "hand": [GYU, GYU, SD]})
        go(state, "main", A("support", GYU))
        self.assertEqual(dmg(state, 0), 90)
        go(state, "main", A("support", GYU))
        self.assertEqual(dmg(state, 0), 70)

    def test_s31_special_bowl_heals_150_and_s30_does_not_count(self):
        state = board({"center": {"card": S31, "damage": 210}, "hand": [BIG_GYU, SD]})
        go(state, "main", A("support", BIG_GYU))
        self.assertEqual(dmg(state, 0), 60)
        state = board({"center": {"card": S31, "damage": 210}, "back": [S30], "archive": [GYU]})  # 〈牛丼〉の能力ではない
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(dmg(state, 0), 200)

    def test_s31_arts_needs_oshi_and_200_hp(self):
        for oshi, damage, want in ((OSHI, 20, 210), (OSHI, 30, 10), (OSHI_LIZ, 0, 10)):
            state = perform({"oshi": oshi, "center": g(S31, n=4, damage=damage)}, {"center": SHIORI_BUZZ, "back": [SD]})
            self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), want)
            u = uid(state, 1, "center")
            arts(state)
            if want == 210:  # 剋藍 +50 = 260，HP 250 的對手倒下
                self.assertEqual(len(state.players[1].life), 3)
            else:
                self.assertEqual(hm(state, u).damage, 60)

    def test_s27_bloom_pays_up_to_two(self):
        for pay, found in ((2, 2), (1, 1), (0, 0)):
            state = board({"center": F28, "hand": [S27, SD], "holopower": [SD] * 3, "deck": [GYU, GYU, GYU, SD]})
            go(state, "main", A("bloom", S27, uid(state, 0, "center")))
            for i in range(2):
                if state.pending.kind == "pay_cost":
                    apply(state, A("yes") if i < pay else A("no"))
            while state.pending.kind == "search_deck":
                apply(state, A("choose_card", GYU))
            self.assertEqual((hand(state).count(GYU), len(state.players[0].holopower)), (found, 3 - pay))

    def test_s27_arts(self):
        for bowl, want in ((False, 100), (True, 160)):
            state = board({"center": g(S27), "hand": [BIG_GYU, SD]}, {"center": LIZ_1, "back": [SD]})
            if bowl:
                go(state, "main", A("support", BIG_GYU))
                want += 10  # 特盛牛丼本身的 +10
            go(state, "main", A("end_main"))
            self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), want)
            arts(state)
            if want < 170:
                self.assertEqual(dmg(state), want)
            else:  # HP 170 的對手倒下
                self.assertEqual(len(state.players[1].life), 4)


class Supports(unittest.TestCase):
    def batons(self, state):
        return [a.args[1] for a in acts(state, "baton")]

    def test_bowl_heals_20_and_baton_minus_2(self):
        """Q471、Q472：費用少 2 張；沒受傷、本來就不用付的也能選。"""
        state = board({"center": {"card": S31, "damage": 0}, "back": [D14], "hand": [GYU, GYU, SD]})
        self.assertEqual(self.batons(state), [])
        go(state, "main", A("support", GYU))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(self.batons(state), [])  # 3 張變 1 張，身上沒有吶喊
        go(state, "main", A("support", GYU))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(self.batons(state), [()])
        state = board({"center": {"card": LIZ_D, "damage": 50}, "back": [D14], "hand": [GYU, SD]})
        go(state, "main", A("support", GYU))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual((dmg(state, 0), self.batons(state)), (30, [()]))

    def test_bowl_baton_ends_with_the_turn(self):
        state = board({"center": LIZ_D, "hand": [GYU, SD]})
        go(state, "main", A("support", GYU))
        end_turn(state)
        self.assertEqual([e for e in state.turn_effects if e["kind"] == "baton_minus"], [])

    def test_special_bowl(self):
        for card, left in ((F28, 60), (S30, 10), (BUZZ, 10)):
            state = board({"center": {"card": card, "damage": 60}, "back": [LIZ_D], "hand": [BIG_GYU, SD]})
            go(state, "main", A("support", BIG_GYU))
            self.assertEqual((dmg(state, 0), F.arts_other_bonus(state, state.players[0].center)), (left, 10))
        state = board({"center": LIZ_D, "hand": [BIG_GYU, SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_mace(self):
        for card, n, want in ((F28, 3, 30), (F28, 2, 10), (D14, 3, 10), (LIZ_1, 3, 10)):
            state = board({"center": g(card, MACE, n=n)})
            self.assertEqual(F.arts_other_bonus(state, state.players[0].center), want)
            o = observe(state, 0)
            m = o["you"]["stage"]["center"]
            self.assertEqual(est_damage(o, m, 0, None), F.card_db()[card].arts[0].power + want)

    def test_fan_reduces_each_damage_q246_q256(self):
        """傷害 -10，貼幾張減幾次；藝能和特殊傷害都算，每次處理各減一次。"""
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}}, {"center": {"card": D14, "cheers": [FAN, FAN]}, "back": [SD]},
                           at="performance")
        o = observe(state, 0)
        self.assertEqual(est_damage(o, o["you"]["stage"]["center"], 0, o["opponent"]["stage"]["center"]), 20)
        arts(state)
        self.assertEqual(dmg(state), 20)
        for n, want in ((50, 30), (10, 0)):
            d = {"target": uid(state, 1, "center"), "amount": n, "kind": "special", "src_player": 0, "src_uid": None}
            F.reduce_damage(state, 1, d)
            self.assertEqual(d["amount"], want)

    def test_fan_goes_only_on_noel(self):
        state = board({"center": {"card": D14, "cheers": [FAN]}, "back": [LIZ_D], "hand": [FAN, SD]})
        self.assertEqual(acts(state, "support"), [A("support", FAN, uid(state, 0, "center"))])

    def test_move_returns_one_each(self):
        state = board({"oshi": OSHI, "center": D14, "hand": [MOVE, SD], "archive": [F28, SD, BIG_GYU, GYU]})
        go(state, "main", A("support", MOVE))
        go(state, "archive_to_hand", A("choose_card", BIG_GYU))  # 成員只有 1 種，自動拿
        self.assertEqual(hand(state), sorted([F28, SD, BIG_GYU]))

    def test_move_playable(self):
        for oshi, archive, n in ((OSHI_LIZ, [F28, GYU], 0), (OSHI, [SD], 0), (OSHI, [GYU], 1)):
            state = board({"oshi": oshi, "center": D14, "hand": [MOVE, SD], "archive": archive})
            self.assertEqual(len(acts(state, "support")), n)

    def test_big3(self):
        """推し同名的成員；抽 2 張之後才看 3 張。スバル推し也能用。"""
        for oshi, card in ((OSHI, F28), ("hBP09-001", "hBP04-067")):
            state = board({"oshi": oshi, "center": D14, "hand": [BIG3, LIZ_D], "deck": [SD, SD, F28, "hBP04-067", GYU, RED]})
            go(state, "main", A("support", BIG3))
            self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {card})
            go(state, "look_pick", A("choose_card", card))
            while state.pending.kind == "to_deck_bottom":
                apply(state, state.pending.options[0])
            self.assertEqual((hand(state), len(state.players[0].deck)), (sorted([SD, SD, card, LIZ_D]), 3))
        state = board({"oshi": OSHI_LIZ, "center": D14, "hand": [BIG3, LIZ_D]})
        self.assertEqual(acts(state, "support"), [])

    def chicken(self, down=True):
        state = board({"center": {"card": F28}, "back": [D14, D25], "hand": [CHICKEN, SD]}, turns_taken=(2, 1))
        if down:
            state.players[0].down_turns.append(state.turn - 1)
        refresh(state)
        return state

    def test_chicken_needs_a_down_in_the_last_opponent_turn(self):
        self.assertEqual(len(acts(self.chicken(), "support")), 1)
        self.assertEqual(acts(self.chicken(down=False), "support"), [])

    def to_performance(self, state):
        end_turn(state)
        go(state, "main", A("end_main"))

    def test_chicken_moves_the_center_q807_and_it_stays_rested(self):
        """使用時沒有聯動，之後才聯動也可以（Q807）；下次自己的重置步驟不會恢復。"""
        state = self.chicken()
        u = uid(state, 0, "center")
        go(state, "main", A("support", CHICKEN))
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.to_performance(state)
        self.assertIsNone(state.players[0].center)
        self.assertTrue(hm(state, u).rested and state.find_holomem(u)[1] == "back")
        end_turn(state)
        self.assertTrue(hm(state, u).rested)
        end_turn(state)
        end_turn(state)
        self.assertFalse(hm(state, u).rested)

    def test_chicken_without_a_collab_q808(self):
        state = self.chicken()
        u = uid(state, 0, "center")
        go(state, "main", A("support", CHICKEN))
        self.to_performance(state)
        self.assertEqual((state.players[0].center.uid, state.players[0].center.rested), (u, False))

    def test_chicken_follows_the_chosen_member_q809_q810(self):
        """看的是選到的那位：換上來的新中心不會動；選到的被移到聯動位置，照樣休息並移到後台。"""
        for to in ("back", "collab"):
            state = self.chicken()
            u = uid(state, 0, "center")
            go(state, "main", A("support", CHICKEN))
            go(state, "main", A("collab", uid(state, 0, "back")))
            end_turn(state)
            player_state = state.players[0]
            if to == "back":
                player_state.center, player_state.back[0] = player_state.back[0], player_state.center
                new = player_state.center.uid
            else:
                player_state.center, player_state.collab = player_state.collab, player_state.center
                new = player_state.center.uid
            go(state, "main", A("end_main"))
            self.assertEqual((player_state.center.uid, state.find_holomem(u)[1], hm(state, u).rested), (new, "back", True))


if __name__ == "__main__":
    unittest.main()
