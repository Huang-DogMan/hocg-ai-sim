"""大神ミオ的卡片效果，和她用的支援卡。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import random
import unittest

from effect_helpers import acts, arts, board, firsts, go, hm, make_state, perform
from helpers import BLUE, LIZ_1, LIZ_D, RED, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import RuleAI, est_damage
from holotcg.determinize import determinize
from holotcg.engine import apply, legal_actions, max_hp_of
from holotcg.view import observe

GREEN, WHITE, SD, D23, D32, OSHI = "hY02-006", "hY01-001", "hBP04-050", "hBP07-023", "hBP09-032", "hBP07-003"
D24, D24G, M27, M28, M26, M33 = "hBP02-024", "hBP07-024", "hBP07-027", "hBP07-028", "hBP02-026", "hBP09-033"
M35, M34, HAT, MIOFA, RISU, URANAI = "hBP09-035", "hBP09-034", "hBP07-106", "hBP02-101", "hBP09-093", "hBP07-098"
AXE = "hBP01-114"


def deck(state, p=0):
    return numbers(state, state.players[p].deck)


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def archive(state, p=0):
    return numbers(state, state.players[p].archive)


def on(state, pos="center", p=0, i=0):
    return hm(state, uid(state, p, pos, i))


def collab(p0, p1=None, **kw):
    """後排第一位聯動；牌組最上面的 1 張會先變成ホロパワー，所以多墊 1 張。"""
    p0 = {**p0, "deck": [LIZ_1, *p0.get("deck", [SD] * 8)]}
    state = board(p0, p1, **kw)
    p = state.turn_player
    go(state, "main", A("collab", uid(state, p, "back")))
    return state


def bloom(number, under, pos="back", **p0):
    state = board({"center": D24, "back": [under], **p0, "hand": [number, *p0.get("hand", [SD])]})
    go(state, "main", A("bloom", number, uid(state, 0, pos)))
    return state


class Oshi(unittest.TestCase):
    def test_oshi_looks_at_2_takes_1_and_returns_the_other_to_the_top(self):
        state = board({"oshi": OSHI, "center": D23, "hand": [SD], "deck": [HAT, M27, SD, SD], "holopower": [SD] * 2})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(set(legal_actions(state)), {A("take_card", HAT), A("take_card", M27)})  # 一定要拿
        go(state, "look_take", A("take_card", M27))
        self.assertEqual((hand(state), deck(state), len(state.players[0].holopower)), (sorted([SD, M27]), [HAT, SD, SD], 1))
        self.assertEqual(acts(state, "oshi_skill"), [])  # ターンに1回（SP 要 2 張）

    def test_oshi_with_1_card_in_deck_takes_it(self):
        """Q582：剩 1 張時不能不拿。"""
        state = board({"oshi": OSHI, "center": D23, "hand": [SD], "deck": [M27], "holopower": [SD]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual((hand(state), deck(state)), (sorted([SD, M27]), []))

    def test_taken_and_returned_cards_are_hidden_from_the_opponent(self):
        """原文沒有「公開」：對手看不到拿了哪張、放回的順序。"""
        state = board({"oshi": OSHI, "center": D23, "hand": [SD], "deck": [HAT, M27, M28, MIOFA, SD, D32, SD],
                       "holopower": [SD] * 2})
        go(state, "main", A("oshi_skill", "sp"))
        for n in (M27, M28, D32):
            go(state, "look_take", A("take_card", n))
        go(state, "to_deck_top", A("to_deck_top", MIOFA))
        go(state, "to_deck_top", A("to_deck_top", SD))
        self.assertEqual(deck(state), [MIOFA, SD, HAT, SD])  # 先選的在最上面
        mine, theirs = observe(state, 0)["log"], observe(state, 1)["log"]
        self.assertIn([0, ["take_card", M27]], mine)
        self.assertIn([0, ["take_card", "?"]], theirs)
        self.assertIn([0, ["to_deck_top", "?"]], theirs)
        self.assertFalse([a for _, a in theirs if a[0] in ("take_card", "to_deck_top") and a[1] != "?"])

    def test_sp_heals_everyone_50(self):
        state = board({"oshi": OSHI, "center": {"card": D23, "damage": 60}, "back": [{"card": D32, "damage": 30}],
                       "hand": [SD], "deck": [SD] * 3, "holopower": [SD] * 2})
        go(state, "main", A("oshi_skill", "sp"))
        self.assertEqual((len(state.players[0].hand), deck(state)), (4, []))  # Q583：3 張全拿
        self.assertEqual((on(state).damage, on(state, "back").damage), (10, 0))
        self.assertEqual(acts(state, "oshi_skill"), [])

    def test_sp_needs_deck_or_damage(self):
        kw = {"oshi": OSHI, "hand": [SD], "deck": [], "holopower": [SD] * 2}
        self.assertEqual(acts(board({**kw, "center": D23}), "oshi_skill"), [])
        self.assertEqual(acts(board({**kw, "center": {"card": D23, "damage": 10}}), "oshi_skill"), [A("oshi_skill", "sp")])


class KnownTop(unittest.TestCase):
    def looked(self):
        state = board({"oshi": OSHI, "center": D23, "hand": [SD], "deck": [HAT, M27, SD, LIZ_1, LIZ_D], "holopower": [SD]})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "look_take", A("take_card", M27))
        return state

    def test_player_remembers_the_top_card(self):
        state = self.looked()
        self.assertEqual(observe(state, 0)["you"]["known_deck_positions"], [[3, HAT]])  # 從牌組底數，3 是最上面

    def test_determinize_keeps_the_known_top_only_for_its_owner(self):
        state = self.looked()
        for i in range(20):
            self.assertEqual(deck(determinize(state, 0, random.Random(i)))[0], HAT)
        self.assertGreater(len({deck(determinize(state, 1, random.Random(i)))[0] for i in range(20)}), 1)


class Debuts(unittest.TestCase):
    def test_d24_can_move_a_stage_cheer_to_a_jp_member(self):
        state = perform({"center": {"card": D24, "cheers": [GREEN]}, "back": [D23, LIZ_D]})
        arts(state)
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        self.assertEqual(set(legal_actions(state)), {A("move_cheer", c, GREEN, b), A("skip")})  # リズ不是 #JP
        go(state, "move_cheer", A("move_cheer", c, GREEN, b))
        self.assertEqual(numbers(state, hm(state, b).attached), [GREEN])

    def test_d23_collab_only_on_the_second_players_first_turn(self):
        p1 = {"center": SD, "back": [D23], "hand": [LIZ_D], "deck": [SD, HAT, M27, SD, SD]}
        state = make_state({"center": LIZ_1, "deck": [SD] * 5}, {**p1, "cheer_deck": [BLUE]}, turn_player=1,
                           turns_taken=(1, 1))
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "look_take", A("take_card", M27))
        go(state, "to_deck_top", A("to_deck_top", SD))
        self.assertEqual(deck(state, 1), [SD, HAT, SD])
        state = make_state({"center": LIZ_1, "deck": [SD] * 5}, {**p1, "cheer_deck": [BLUE]}, turn_player=1,
                           turns_taken=(2, 2))
        go(state, "main", A("collab", uid(state, 1, "back")))
        self.assertEqual(hand(state, 1), [LIZ_D])

    def test_d24g_draws_when_a_miofa_is_attached_once_per_turn(self):
        state = board({"center": D24G, "back": [D24G], "hand": [MIOFA] * 3 + [SD]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        go(state, "main", A("support", MIOFA, c))
        self.assertEqual(len(state.players[0].hand), 4)
        go(state, "main", A("support", MIOFA, c))  # 同一位：這回合用過了
        self.assertEqual(len(state.players[0].hand), 3)
        go(state, "main", A("support", MIOFA, b))  # 另一位另外算
        self.assertEqual(len(state.players[0].hand), 3)

    def test_d24g_arts_mill(self):
        for top, choice, dmg in ((HAT, "yes", 40), (SD, "yes", 10), (HAT, "no", 10)):
            with self.subTest(top=top, choice=choice):
                state = perform({"center": {"card": D24G, "cheers": [GREEN]}, "deck": [top, SD]})
                arts(state)
                go(state, "mill_top", A(choice))
                self.assertEqual(on(state, p=1).damage, dmg)
                self.assertEqual(archive(state), [top] if choice == "yes" else [])
                self.assertEqual(state.turn_effects, [])  # 「このアーツ」：用完就沒了

    def test_d24g_arts_without_deck(self):
        state = perform({"center": {"card": D24G, "cheers": [GREEN]}, "deck": []}, {"center": LIZ_1, "deck": [SD]})
        arts(state)
        self.assertEqual(on(state, p=1).damage, 10)

    def test_d32_collab_puts_a_mascot_or_fan_on_top_for_a_cheer(self):
        state = collab({"center": D24, "back": [D32, LIZ_D], "hand": [HAT, MIOFA, AXE, SD], "cheer_deck": [GREEN, BLUE]})
        self.assertEqual(set(legal_actions(state)), {A("pay", HAT), A("pay", MIOFA), A("skip")})  # ツール不行
        go(state, "pay_cost", A("pay", HAT))
        self.assertEqual(deck(state)[0], HAT)
        self.assertEqual({a.args[0] for a in legal_actions(state)}, {uid(state, 0, "center"), uid(state, 0, "collab")})
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "center")))
        self.assertEqual(numbers(state, on(state).attached), [GREEN])

    def test_d32_collab_can_decline(self):
        state = collab({"center": D24, "back": [D32], "hand": [HAT, SD], "cheer_deck": [GREEN]})
        go(state, "pay_cost", A("skip"))
        self.assertEqual((hand(state), len(state.players[0].cheer_deck)), (sorted([HAT, SD]), 1))


class Blooms(unittest.TestCase):
    def test_m26_sends_a_cheer_of_the_gamers_color_to_anyone(self):
        """Q241：顏色要和選的 #ゲーマーズ 成員相同，收的人不限。"""
        state = board({"center": LIZ_D, "back": [D24], "hand": [M26, SD], "cheer_deck": [RED, GREEN, BLUE]})
        go(state, "main", A("bloom", M26, uid(state, 0, "back")))
        c = uid(state, 0, "center")
        self.assertEqual(firsts(state), {GREEN})
        go(state, "cheer_search", A("cheer_to", GREEN, c))
        self.assertEqual(numbers(state, hm(state, c).attached), [GREEN])

    def test_m27_bloom_buffs_another_back_member(self):
        state = board({"center": LIZ_D, "back": [D24, D23, SD], "hand": [M27, SD]})
        a, b, c = (uid(state, 0, "back", i) for i in range(3))
        go(state, "main", A("bloom", M27, a))
        self.assertEqual({x.args[0] for x in legal_actions(state)}, {b, c})  # 中心和自己不行
        go(state, "choose_holomem", A("choose_holomem", b))
        self.assertEqual((F.arts_other_bonus(state, hm(state, b)), F.arts_other_bonus(state, hm(state, a))), (30, 0))

    def test_m27_arts_draws_when_downing_from_the_center(self):
        target = {"center": LIZ_1, "collab": {"card": SD, "damage": 60}, "back": [SD]}
        me = {"card": M27, "cheers": [GREEN, GREEN]}
        for pos, p0 in (("center", {"center": me}), ("collab", {"center": D24, "collab": me})):
            with self.subTest(pos=pos):
                state = perform(p0, target)
                arts(state, pos=pos, target="collab")
                self.assertIsNone(state.players[1].collab)
                self.assertEqual(len(state.players[0].hand), 1 if pos == "center" else 0)

    def test_m33_mills_for_a_cheer(self):
        for top, n in ((HAT, 1), (SD, 0)):
            with self.subTest(top=top):
                state = bloom(M33, D24, deck=[top, SD], cheer_deck=[GREEN])
                go(state, "mill_top", A("yes"))
                if n:
                    go(state, "send_cheer", A("send_cheer", uid(state, 0, "center")))
                self.assertEqual((archive(state), len(on(state).attached)), ([top], n))

    def test_m35_draws_3_and_returns_2(self):
        state = bloom(M35, {"stack": [D24, M27]}, oshi=OSHI, deck=[M28, HAT, D32, LIZ_1])
        go(state, "to_deck_top", A("to_deck_top", HAT))
        go(state, "to_deck_top", A("to_deck_top", SD))
        self.assertEqual((deck(state), hand(state)), ([HAT, SD, LIZ_1], sorted([M28, D32])))
        self.assertEqual(observe(state, 0)["you"]["known_deck_positions"], [[1, SD], [2, HAT]])

    def test_m35_bloom_needs_mio_oshi(self):
        state = bloom(M35, {"stack": [D24, M27]}, deck=[SD] * 4)
        self.assertEqual((state.pending.kind, hand(state)), ("main", [SD]))


class Collabs(unittest.TestCase):
    def test_m28_collab_looks_at_2(self):
        state = collab({"center": D24, "back": [M28], "hand": [SD], "deck": [HAT, M27, SD]})
        go(state, "look_take", A("take_card", HAT))
        self.assertEqual((hand(state), deck(state)), (sorted([SD, HAT]), [M27, SD]))

    def test_m34_returns_exactly_2_and_heals_100(self):
        state = collab({"center": {"card": D24, "damage": 80}, "back": [M34], "hand": [SD], "archive": [HAT, MIOFA, AXE, SD]})
        self.assertEqual(firsts(state), {HAT, MIOFA})
        go(state, "archive_to_deck_top", A("choose_card", HAT))  # 第 2 張只剩みおふぁ，自動選
        go(state, "to_deck_top", A("to_deck_top", MIOFA))  # 選完才排順序，對手看不到（4.1.5.1）
        self.assertEqual([a for _, a in observe(state, 1)["log"] if a[0] == "to_deck_top"], [["to_deck_top", "?"]])
        self.assertEqual(deck(state)[:2], [MIOFA, HAT])
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(on(state).damage, 0)

    def test_m34_needs_2(self):
        """Q772：只有 1 張不能放。"""
        state = collab({"center": {"card": D24, "damage": 80}, "back": [M34], "hand": [SD], "archive": [HAT, AXE, SD]})
        self.assertEqual((state.pending.kind, len(state.players[0].archive)), ("main", 3))

    def test_m34_costs_2_life(self):
        self.assertEqual(F.card_db()[M34].life_loss_on_down, 2)


class SecondArts(unittest.TestCase):
    def test_m28_arts(self):
        for top, dmg in ((HAT, 140), (SD, 90)):
            state = perform({"center": {"card": M28, "cheers": [GREEN, GREEN]}, "deck": [top, SD]})
            arts(state)
            go(state, "mill_top", A("yes"))
            self.assertEqual(on(state, p=1).damage, dmg)

    def m35(self, deck_, back=()):
        state = perform({"center": {"card": M35, "cheers": [GREEN] * 4}, "collab": {"card": D24, "cheers": [GREEN]},
                         "deck": deck_}, {"center": {"card": M34, "cheers": [HAT]}, "back": [SD]})
        arts(state)
        return state

    def test_m35_arts_boosts_itself_or_someone_else(self):
        state = self.m35([HAT, MIOFA, SD])
        go(state, "mill_top", A("yes"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        self.assertEqual(on(state, p=1).damage, 240)
        state = self.m35([HAT, SD, SD])
        go(state, "mill_top", A("yes"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "collab")))
        self.assertEqual((on(state, p=1).damage, F.arts_other_bonus(state, on(state, "collab"))), (180, 30))

    def test_m35_arts_cost_needs_2_cards(self):
        """「2枚をアーカイブできる:」是費用，不夠 2 張不能付（同 Q772 的道理）。"""
        state = self.m35([HAT])
        self.assertEqual((on(state, p=1).damage, deck(state)), (180, [HAT]))


class Supports(unittest.TestCase):
    def test_uranai(self):
        state = board({"oshi": OSHI, "center": D24, "back": [SD], "hand": [URANAI, SD], "deck": [HAT, M27, MIOFA, SD]})
        go(state, "main", A("support", URANAI))
        for n in (MIOFA, HAT):
            go(state, "to_deck_top", A("to_deck_top", n))
        self.assertEqual(deck(state), [MIOFA, HAT, M27, SD])
        self.assertEqual([F.arts_other_bonus(state, h) for h in state.players[0].holomems()], [40, 40])
        self.assertTrue(state.players[0].limited_done)

    def test_uranai_needs_mio_oshi_and_deck(self):
        self.assertEqual(acts(board({"center": D24, "hand": [URANAI, SD]}), "support"), [])
        self.assertEqual(acts(board({"oshi": OSHI, "center": D24, "hand": [URANAI, SD], "deck": []}), "support"), [])

    def test_hat_gives_20_hp_to_anyone(self):
        state = board({"center": {"card": LIZ_D, "cheers": [HAT]}})
        self.assertEqual(max_hp_of(state, on(state)), 160)

    def test_hat_returns_to_the_top_when_mio_collabs(self):
        state = collab({"center": D24, "back": [{"card": D24, "cheers": [HAT]}], "hand": [SD], "archive": [M27, M28, AXE]})
        go(state, "pay_cost", A("yes"))
        self.assertEqual(deck(state)[0], HAT)
        go(state, "archive_to_hand", A("choose_card", M28))
        self.assertEqual((hand(state), on(state, "collab").attached), (sorted([SD, M28]), []))

    def test_hat_does_nothing_on_others(self):
        state = collab({"center": D24, "back": [{"card": SD, "cheers": [HAT]}], "hand": [SD], "archive": [M27]})
        self.assertEqual(state.pending.kind, "main")

    def test_hat_and_collab_effect_in_any_order(self):
        """Q614。"""
        state = collab({"center": D24, "back": [{"card": M28, "cheers": [HAT]}], "hand": [SD], "archive": [M27]})
        self.assertEqual((state.pending.kind, {a.args[0] for a in legal_actions(state)}),
                         ("trigger_order", {"hBP07-106:attached_collab", "hBP07-028:collab"}))

    def test_hat_can_leave_a_member_with_0_hp(self):
        """Q615：先拿回成員，再處理擊倒。"""
        state = collab({"center": D24, "back": [{"card": D24, "cheers": [HAT], "damage": 100}], "hand": [SD],
                        "archive": [M27]})
        go(state, "pay_cost", A("yes"))
        self.assertIn(M27, hand(state))
        self.assertIsNone(state.players[0].collab)

    def test_miofa_attaches_only_to_mio_any_number(self):
        state = board({"center": {"card": D24, "cheers": [MIOFA, MIOFA]}, "back": [SD], "hand": [MIOFA, SD]})
        self.assertEqual(acts(state, "support"), [A("support", MIOFA, uid(state, 0, "center"))])

    def test_miofa_draws_before_the_life_cheer(self):
        """Q278：先抽牌，再從生命送吶喊。"""
        state = make_state({"center": {"card": D24, "cheers": [MIOFA, MIOFA], "damage": 80}, "back": [SD, SD], "deck": [SD] * 5},
                           {"center": {"card": SD, "cheers": [BLUE]}, "deck": [SD] * 5}, turn_player=1, at="performance")
        apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        self.assertEqual((state.pending.kind, state.pending.info["source"], len(state.players[0].hand)), ("send_cheer", "life", 2))

    def risu(self, **p0):
        return board({"hand": [RISU, SD], **p0})

    def test_risu_must_move_at_least_one(self):
        """Q736、Q737：能付け替え就一定要做。"""
        state = self.risu(center={"card": D24, "cheers": [GREEN]}, back=[D23, SD, SD])
        go(state, "main", A("support", RISU))
        self.assertEqual({a.kind for a in legal_actions(state)}, {"move_cheer"})
        apply(state, legal_actions(state)[0])  # 只有 1 張：不能再搬同一張，也不滿 4 人
        self.assertEqual(state.pending.kind, "main")

    def test_risu_then_sends_from_the_archive_with_4_cheered_members(self):
        state = self.risu(center={"card": D24, "cheers": [GREEN, GREEN, BLUE]}, back=[D23, {"card": SD, "cheers": [BLUE]}, SD],
                          archive=[WHITE])
        c, b0, b2 = uid(state, 0, "center"), uid(state, 0, "back"), uid(state, 0, "back", 2)
        go(state, "main", A("support", RISU))
        go(state, "move_cheer", A("move_cheer", c, GREEN, b0))
        go(state, "move_cheer", A("move_cheer", c, BLUE, b2))
        go(state, "send_cheer", A("send_cheer", b2))
        self.assertEqual(sorted(numbers(state, hm(state, b2).attached)), sorted([BLUE, WHITE]))

    def test_risu_unplayable_without_a_possible_move(self):
        """Q735：只有 1 人；另外，舞台沒有吶喊也不行。"""
        self.assertEqual(acts(self.risu(center={"card": D24, "cheers": [GREEN]}, archive=[GREEN]), "support"), [])
        self.assertEqual(acts(self.risu(center=D24, back=[SD, SD, SD], archive=[GREEN]), "support"), [])


class RuleAi(unittest.TestCase):
    def test_estimate_uses_the_known_top(self):
        state = perform({"center": {"card": M28, "cheers": [GREEN, GREEN]}, "deck": [HAT, SD]})
        obs = observe(state, 0)
        me, opp = obs["you"]["stage"]["center"], obs["opponent"]["stage"]["center"]
        self.assertEqual(est_damage(obs, me, 0, opp), 90)  # 不知道牌組頂：不算
        state.players[0].known_deck_bottom.append(state.players[0].deck[0])
        self.assertEqual(est_damage(observe(state, 0), me, 0, opp), 140)

    def test_does_not_mill_a_known_member(self):
        for top, want in ((HAT, "yes"), (M27, "no")):
            state = perform({"center": {"card": M28, "cheers": [GREEN, GREEN]}, "deck": [top, SD]})
            state.players[0].known_deck_bottom.append(state.players[0].deck[0])
            arts(state)
            self.assertEqual(RuleAI().choose(observe(state, 0)), [want])

    def test_puts_a_support_on_top_for_the_second(self):
        state = bloom(M35, {"stack": [D24, M27]}, oshi=OSHI, deck=[M28, HAT, D32, LIZ_1])
        self.assertEqual(RuleAI().choose(observe(state, 0)), ["to_deck_top", HAT])


if __name__ == "__main__":
    unittest.main()
