"""卡片效果（クロニー一副和通用卡）。每種有能力的卡至少一個測試；Q 編號指 data/all_qna.json。"""

import dataclasses
import unittest
from unittest import mock

from effect_helpers import FixedDie, acts, drain, go, hm, make_state, refresh, second_first_turn
from helpers import BLUE, LIZ_1, LIZ_2, LIZ_D, PURPLE, RED, SHIORI_D, SUPPORT, A, numbers, uid
from test_meta_effects import BOROS, KRONII_1_94, KRONII_2_95, KRONII_D92, OSHI_KRONII

from holotcg.cards import card_db
from holotcg.effects import BAE_SP
from holotcg.engine import apply
from holotcg.validate import check_invariants
from holotcg.view import observe

SD = SHIORI_D
KRONII_1_93, KRONII_1_52, KRONII_BUZZ = "hBP01-093", "hBP07-052", "hBP07-054"
MUMEI_D, MUMEI_1, MUMEI_2 = "hBP01-016", "hBP01-019", "hBP01-020"
IRYS_D08, IRYS_D07, IRYS_2 = "hBP08-008", "hSD01-007", "hBP01-031"
BAE_D40, BAE_D41, BAE_1, BAE_2 = "hBP06-040", "hBP06-041", "hBP06-043", "hBP06-045"
PROMISE, KRONIES = "hBP01-113", "hBP07-109"
GORGEOUS, SUPER, WORK_PC, CUSTOM = "hBP03-084", "hBP03-085", "hBP04-090", "hBP02-076"
PENLIGHT, CALL, SWAP = "hBP01-105", "hBP03-087", "hBP01-106"
WORKOUT, SUIKAWARI, PAPA = "hBP06-094", "hEB01-028", "hBP08-094"
LIFE = {"cheer_deck": [BLUE] * 5, "deck": [SD] * 10}


def perform(p0, p1=None, **kw):
    return make_state(p0, p1 or {"center": LIZ_1}, at="performance", **kw)


def use_arts(state, art=0, pos="center", target="center"):
    apply(state, A("arts", uid(state, 0, pos), art, uid(state, 1, target)))


class Members(unittest.TestCase):
    def test_kronii_093_has_no_effect_text(self):
        state = perform({"center": {"card": KRONII_1_93, "cheers": [BLUE, RED]}, "collab": SD})
        t = uid(state, 1, "center")
        use_arts(state, 1)
        self.assertEqual(hm(state, t).damage, 60)

    def test_kronii_052_collab_attaches_mascot_from_archive(self):
        state = make_state({"center": SD, "back": [KRONII_1_52], "archive": [BOROS, SUPPORT], "deck": [SD] * 3})
        u = uid(state, 0, "back")
        go(state, "main", A("collab", u))
        go(state, "archive_attach", A("attach", BOROS, u))
        self.assertEqual(numbers(state, hm(state, u).attached), [BOROS])
        self.assertEqual(numbers(state, state.players[0].archive), [SUPPORT])

    def test_kronii_052_collab_is_optional_and_one_mascot_per_member(self):
        state = make_state({"center": SD, "back": [KRONII_1_52], "archive": [BOROS], "deck": [SD] * 3})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "archive_attach", A("skip"))
        self.assertEqual(numbers(state, state.players[0].archive), [BOROS])
        # 5.17.3.2：マスコット一人一張，已經有就不能再付
        state = make_state({"center": SD, "back": [{"card": KRONII_1_52, "cheers": [BOROS]}], "archive": [BOROS],
                            "deck": [SD] * 3})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")

    def test_kronii_052_arts_needs_another_promise_name(self):
        for other, dmg in ((KRONII_D92, 30), (MUMEI_D, 40), (SD, 30)):
            with self.subTest(other=other):
                state = perform({"center": {"card": KRONII_1_52, "cheers": [BLUE]}, "back": [other]})
                t = uid(state, 1, "center")
                use_arts(state)
                self.assertEqual(hm(state, t).damage, dmg)

    def test_kronii_buzz_sends_cheer_to_promise_buzz(self):
        state = perform({"center": {"card": KRONII_BUZZ, "cheers": [BLUE]}, "back": [KRONII_D92], "cheer_deck": [RED]})
        u, t = uid(state, 0, "center"), uid(state, 1, "center")
        use_arts(state)
        self.assertEqual(numbers(state, hm(state, u).attached), [BLUE, RED])
        self.assertEqual(hm(state, t).damage, 50)

    def test_kronii_buzz_down_costs_two_lives(self):  # 2.11.2.2
        state = perform({"center": {"card": LIZ_2, "cheers": [RED] * 4}}, {
            "center": {"card": KRONII_BUZZ, "damage": 240}, "back": [SD], "life": 5, **LIFE})
        use_arts(state)
        drain(state, "send_cheer")
        self.assertEqual(len(state.players[1].life), 3)

    def test_mumei_016_collab_draws_when_center_is_promise(self):
        for center, n in ((KRONII_D92, 2), (SD, 1)):
            state = make_state({"center": center, "back": [MUMEI_D], "deck": [SD] * 5, "hand": [SD]})
            go(state, "main", A("collab", uid(state, 0, "back")))
            self.assertEqual(len(state.players[0].hand), n)

    def test_mumei_019_bloom_from_debut_searches(self):
        deck = [SD, KRONII_BUZZ, KRONII_D92, KRONII_1_94, KRONII_2_95]
        state = make_state({"center": MUMEI_D, "hand": [MUMEI_1, SD], "deck": deck})
        go(state, "main", A("bloom", MUMEI_1, uid(state, 0, "center")))
        self.assertEqual(state.pending.kind, "search_deck")  # Buzz 和 2nd 不能拿
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {KRONII_D92, KRONII_1_94})
        apply(state, A("choose_card", KRONII_1_94))
        self.assertIn(KRONII_1_94, numbers(state, state.players[0].hand))

    def test_mumei_019_not_from_first_q52(self):
        state = make_state({"center": {"stack": [MUMEI_D, MUMEI_1]}, "hand": [MUMEI_1, SD], "deck": [KRONII_D92] * 3})
        go(state, "main", A("bloom", MUMEI_1, uid(state, 0, "center")))
        self.assertEqual(state.pending.kind, "main")

    def test_mumei_020_collab_searches_any_promise(self):
        state = make_state({"center": SD, "back": [MUMEI_2], "deck": [SD, SD, KRONII_BUZZ, KRONII_2_95]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "search_deck", A("choose_card", KRONII_BUZZ))
        self.assertIn(KRONII_BUZZ, numbers(state, state.players[0].hand))

    def test_mumei_020_arts_buffs_center_and_collab(self):
        state = perform({"center": {"card": MUMEI_2, "cheers": ["hY01-001", RED, RED]},
                         "collab": {"card": SD, "cheers": [RED]}, "back": [SD, SD, SD]}, {"center": LIZ_2, "back": [SD]})
        t = uid(state, 1, "center")
        use_arts(state)
        self.assertEqual(hm(state, t).damage, 100)
        use_arts(state, pos="collab")
        self.assertEqual(hm(state, t).damage, 160)

    def test_irys_008_first_turn_buff_and_purple_draw(self):
        def play(cheer):
            state = second_first_turn({}, {"center": {"card": KRONII_D92, "cheers": [cheer]}, "back": [IRYS_D08],
                                           "deck": [SD] * 5})
            c = uid(state, 1, "center")
            go(state, "main", A("collab", uid(state, 1, "back")))
            go(state, "choose_holomem", A("choose_holomem", c))
            self.assertEqual([(e["uid"], e["amount"]) for e in state.turn_effects], [(c, 30)])
            return len(state.players[1].hand)
        self.assertEqual(play(PURPLE), 2)
        self.assertEqual(play(BLUE), 1)

    def test_irys_008_not_first_turn(self):
        state = make_state({"center": {"card": KRONII_D92, "cheers": [PURPLE]}, "back": [IRYS_D08], "deck": [SD] * 5})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual((state.pending.kind, state.turn_effects, len(state.players[0].hand)), ("main", [], 1))

    def test_irys_007_swaps_holopower_q6(self):
        state = make_state({"center": SD, "back": [IRYS_D07], "deck": [SD, SD], "holopower": [SUPPORT, LIZ_1],
                            "hand": [LIZ_D]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertNotIn(A("skip"), state.pending.options)  # Q59 同樣的寫法：一定要拿 1 張
        go(state, "holopower_pick", A("choose_card", SUPPORT))
        self.assertIn(A("to_holopower", SUPPORT), state.pending.options)  # Q6：剛拿的也可以放回去
        go(state, "to_holopower", A("to_holopower", LIZ_D))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.hand), [SUPPORT])
        self.assertEqual(numbers(state, player_state.holopower), [LIZ_D, SD, LIZ_1])  # 4.15.2：順序有管理，沒寫洗牌就不洗

    def test_irys_pick_is_revealed(self):
        """hSD01-007、hBP01-031「1枚を公開し、手札に加える」：一定要拿，也要給對手看。"""
        for n in (IRYS_D07, IRYS_2):
            state = make_state({"center": SD, "back": [n], "deck": [SD, SD, SD], "holopower": [SUPPORT, LIZ_1], "hand": [LIZ_D]})
            state.fired = []
            go(state, "main", A("collab", uid(state, 0, "back")))
            go(state, "holopower_pick", A("choose_card", SUPPORT))
            self.assertEqual([(x["player"], x["cards"], x["zone"]) for x in state.shown], [(0, [SUPPORT], "holo")])

    def test_irys_007_hand_card_is_secret(self):  # 4.15.2：ホロパワー是非公開領域
        state = make_state({"center": SD, "back": [IRYS_D07], "deck": [SD, SD], "holopower": [SUPPORT, LIZ_1],
                            "hand": [LIZ_D]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "holopower_pick", A("choose_card", SUPPORT))
        go(state, "to_holopower", A("to_holopower", LIZ_D))
        self.assertIn([0, ["to_holopower", "?"]], observe(state, 1)["log"])
        self.assertIn([0, ["to_holopower", LIZ_D]], observe(state, 0)["log"])

    def test_irys_031_collab_mandatory_q59(self):
        state = make_state({"center": SD, "back": [IRYS_2], "deck": [SD, LIZ_1, LIZ_2], "holopower": [SUPPORT]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertNotIn(A("skip"), state.pending.options)
        go(state, "holopower_pick", A("choose_card", SUPPORT))
        player_state = state.players[0]
        self.assertIn(SUPPORT, numbers(state, player_state.hand))
        self.assertEqual(numbers(state, player_state.holopower), [LIZ_1, SD])

    def test_irys_031_arts_per_promise(self):
        state = perform({"center": {"card": IRYS_2, "cheers": ["hY01-001", BLUE, BLUE]}, "back": [KRONII_D92, MUMEI_D, SD]},
                        {"center": SD, "back": [SD]})
        state.players[1].center.damage = 0
        self.assertEqual(self._bonus(state), 60)

    @staticmethod
    def _bonus(state):
        from holotcg import effects as F
        return F.arts_text_bonus(state, state.players[0].center, 0)

    def test_bae_040_odd_roll_hits_center_and_collab(self):
        for die, want in ((3, 10), (4, 0)):
            state = perform({"center": {"card": BAE_D40, "cheers": [RED]}}, {"center": LIZ_1, "collab": LIZ_1})
            state.rng = FixedDie(die)
            c, k = uid(state, 1, "center"), uid(state, 1, "collab")
            use_arts(state)
            self.assertEqual((hm(state, c).damage, hm(state, k).damage), (30 + want, want))

    def test_bae_041_draw_3_archive_2(self):
        state = second_first_turn({}, {"center": SD, "back": [BAE_D41], "deck": [LIZ_1] * 6, "hand": [SD, LIZ_D]})
        go(state, "main", A("collab", uid(state, 1, "back")))
        go(state, "archive_hand", A("choose_card", SD))
        go(state, "archive_hand", A("choose_card", LIZ_D))
        player_state = state.players[1]
        self.assertEqual(numbers(state, player_state.hand), [LIZ_1] * 3)
        self.assertEqual(numbers(state, player_state.archive), [SD, LIZ_D])

    def test_bae_041_not_first_turn(self):
        state = make_state({"center": SD, "back": [BAE_D41], "deck": [LIZ_1] * 6})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(len(state.players[0].hand), 1)

    def test_bae_043_archives_a_promise_member(self):
        state = make_state({"center": SD, "back": [BAE_1], "deck": [SD] * 3, "hand": [SD, KRONII_D92, PROMISE]},
                           {"center": LIZ_1, "collab": LIZ_1, "back": [LIZ_1]})
        k = uid(state, 1, "collab")
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(set(state.pending.options), {A("choose_card", KRONII_D92), A("skip")})
        go(state, "archive_hand", A("choose_card", KRONII_D92))
        self.assertEqual(len(state.pending.options), 2)
        go(state, "choose_holomem", A("choose_holomem", k))
        self.assertEqual(hm(state, k).damage, 30)

    def test_bae_045_returns_archive_members(self):
        state = perform({"center": {"card": BAE_2, "cheers": [RED, RED]}, "archive": [SD, LIZ_1, LIZ_D, SUPPORT],
                         "deck": [LIZ_2]}, {"center": LIZ_2, "back": [SD]})
        t = uid(state, 1, "center")
        use_arts(state)
        self.assertNotIn(A("skip"), state.pending.options)  # 1～5 枚：至少 1 張
        go(state, "archive_to_deck_bottom", A("choose_card", LIZ_1))
        go(state, "archive_to_deck_bottom", A("choose_card", SD))
        old = state.copy()
        go(state, "archive_to_deck_bottom", A("skip"))
        self.assertEqual(numbers(state, state.players[0].deck), [LIZ_2])  # 同時離開存檔區，再排順序；對手看不到順序（4.1.5.1）
        go(state, "to_deck_bottom", A("to_deck_bottom", SD))
        self.assertEqual(numbers(state, state.players[0].deck), [LIZ_2, SD, LIZ_1])
        self.assertEqual([a for _, a in observe(state, 1)["log"] if a[0] == "to_deck_bottom"], [["to_deck_bottom", "?"]])
        check_invariants(old)
        self.assertEqual(hm(state, t).damage, 90)
        self.assertEqual(state.turn_effects, [])  # 「このアーツ+10」只算這一次

    def test_bae_045_second_arts_needs_bae_sp(self):
        kronii = card_db()[OSHI_KRONII]
        bae = dataclasses.replace(kronii, raw={"oshi_skills": [{"kind": "special", "name": {"jp": BAE_SP}}]})
        for oshi, sp, want in ((kronii, True, 100), (bae, False, 100), (bae, True, 200)):  # 卡池沒有ベールズ推し，用假的
            with mock.patch.dict(card_db(), {OSHI_KRONII: oshi}):
                state = perform({"oshi": OSHI_KRONII, "center": {"card": BAE_2, "cheers": [RED, RED, RED]}},
                                {"center": KRONII_BUZZ, "back": [SD]})
                state.players[0].sp_skill_done = sp
                t = uid(state, 1, "center")
                use_arts(state, 1)
                self.assertEqual(hm(state, t).damage, want)


class Supports(unittest.TestCase):
    def use(self, card, p0=None, p1=None, **kw):
        p0 = dict(p0 or {})
        p0.setdefault("center", SD)
        p0["hand"] = [card] + list(p0.get("hand", [SD]))
        state = make_state(p0, p1, **kw)
        go(state, "main", A("support", card))
        return state

    def usable(self, card, p0, p1=None, **kw):
        p0 = dict(p0)
        p0["hand"] = [card] + list(p0.get("hand", [SD]))
        return A("support", card) in acts(make_state(p0, p1, **kw), "support")

    def test_promise_q104(self):
        self.assertTrue(self.usable(PROMISE, {"center": SD, "hand": [SD] * 6, "deck": [SD]}))
        self.assertFalse(self.usable(PROMISE, {"center": SD, "hand": [SD] * 7, "deck": [SD]}))
        state = self.use(PROMISE, {"deck": [KRONII_D92, SD, MUMEI_2, SUPPORT, KRONII_D92]})
        go(state, "look_pick", A("choose_card", KRONII_D92))
        go(state, "look_pick", A("choose_card", MUMEI_2))
        drain(state, "to_deck_bottom")
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, KRONII_D92, MUMEI_2]))
        self.assertEqual(numbers(state, state.players[0].deck)[0], KRONII_D92)

    def test_kronies_fan(self):  # 只能付給クロニー，張數不限，每張 +10
        state = make_state({"center": SD, "back": [KRONII_D92], "hand": [KRONIES, SD]})
        k = uid(state, 0, "back")
        self.assertEqual(acts(state, "support"), [A("support", KRONIES, k)])
        state = perform({"center": {"card": KRONII_1_93, "cheers": [BLUE, KRONIES, KRONIES]}})
        t = uid(state, 1, "center")
        use_arts(state)
        self.assertEqual(hm(state, t).damage, 60)

    def test_gorgeous_pc(self):
        state = self.use(GORGEOUS, {"oshi": OSHI_KRONII, "holopower": [LIZ_D, LIZ_1],
                                    "deck": [LIZ_1, KRONII_1_94, KRONII_D92, KRONII_BUZZ]})
        self.assertEqual(numbers(state, state.players[0].archive), [LIZ_D])
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {KRONII_1_94, KRONII_BUZZ})
        go(state, "search_deck", A("choose_card", KRONII_1_94))
        self.assertIn(KRONII_1_94, numbers(state, state.players[0].hand))

    def test_gorgeous_pc_needs_holopower_and_deck_q341(self):
        self.assertFalse(self.usable(GORGEOUS, {"center": SD, "holopower": [], "deck": [SD]}))
        self.assertFalse(self.usable(GORGEOUS, {"center": SD, "holopower": [SD], "deck": []}))

    def test_super_pc_one_of_each_q342(self):
        state = self.use(SUPER, {"deck": [SD, LIZ_D, LIZ_1, LIZ_2, SD]})
        go(state, "look_pick", A("choose_card", LIZ_D))
        self.assertEqual(set(state.pending.options), {A("choose_card", LIZ_1), A("skip")})  # 已拿 Debut，只剩 1st
        go(state, "look_pick", A("skip"))
        drain(state, "to_deck_bottom")
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, LIZ_D]))

    def test_work_pc(self):
        self.assertFalse(self.usable(WORK_PC, {"center": SD, "hand": [SD] * 7, "deck": [SD]}))
        state = self.use(WORK_PC, {"deck": [LIZ_2, BOROS, SUPPORT, KRONIES, SD]})
        go(state, "look_pick", A("choose_card", BOROS))
        self.assertEqual(set(state.pending.options), {A("choose_card", LIZ_2), A("skip")})
        go(state, "look_pick", A("choose_card", LIZ_2))
        drain(state, "to_deck_bottom")
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, BOROS, LIZ_2]))

    def test_custom_pc_q248(self):
        self.assertFalse(self.usable(CUSTOM, {"center": SD, "hand": [LIZ_1], "deck": [SD]}))
        state = self.use(CUSTOM, {"hand": [KRONII_D92, SD], "deck": [KRONII_BUZZ, KRONII_1_94, MUMEI_1]})
        self.assertNotIn(A("skip"), state.pending.options)  # 10.7.2.4.1：使用的條件，一定要付
        go(state, "pay_cost", A("pay", KRONII_D92))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {KRONII_1_94})  # 同名、Buzz 以外
        go(state, "search_deck", A("choose_card", KRONII_1_94))
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, KRONII_1_94]))

    def test_penlight_q223(self):
        state = self.use(PENLIGHT, {"center": SD, "back": [LIZ_D], "holopower": [SD], "cheer_deck": [RED, BLUE]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        go(state, "choose_holomem", A("choose_holomem", b))
        go(state, "cheer_search", A("cheer_to", RED, c))  # 指定紅色成員，紅エール送給藍色成員
        self.assertEqual(numbers(state, hm(state, c).attached), [RED])
        self.assertEqual(numbers(state, state.players[0].archive), [SD, PENLIGHT])

    def test_penlight_cost(self):
        self.assertFalse(self.usable(PENLIGHT, {"center": SD, "holopower": [], "cheer_deck": [RED]}))
        self.assertFalse(self.usable(PENLIGHT, {"center": SD, "holopower": [SD], "cheer_deck": []}))

    def test_call_and_response_q344(self):
        self.assertFalse(self.usable(CALL, {"center": {"card": SD, "cheers": [RED]}}))
        self.assertFalse(self.usable(CALL, {"center": SD, "back": [SD]}))
        state = self.use(CALL, {"center": {"card": SD, "cheers": [RED]}, "back": [SD, LIZ_D]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back", 1)
        go(state, "move_cheer", A("move_cheer", c, RED, b))
        self.assertEqual(numbers(state, hm(state, b).attached), [RED])

    def test_swap_center_with_active_back(self):
        self.assertFalse(self.usable(SWAP, {"center": SD, "back": [{"card": SD, "rested": True}]}))
        state = self.use(SWAP, {"center": SD, "back": [{"card": LIZ_D, "rested": True}, LIZ_1, LIZ_2]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back", 1)
        self.assertEqual(len(state.pending.options), 2)
        go(state, "choose_holomem", A("choose_holomem", b))
        player_state = state.players[0]
        self.assertEqual(player_state.center.uid, b)
        self.assertIn(c, [h.uid for h in player_state.back])
        self.assertFalse(player_state.baton_done)  # 不是交棒

    def test_workout_condition(self):
        self.assertTrue(self.usable(WORKOUT, {"center": SD}, {"center": SD}))
        self.assertFalse(self.usable(WORKOUT, {"center": SD}, {"center": SD, "collab": SD}))
        self.assertTrue(self.usable(WORKOUT, {"center": SD, "collab": SD}, {"center": SD, "collab": SD}))

    def test_workout_amount(self):
        for n, want in ((SD, 20), (KRONII_1_93, 20), (KRONII_BUZZ, 50), (LIZ_2, 50)):
            state = self.use(WORKOUT, {"center": n})
            self.assertEqual([e["amount"] for e in state.turn_effects], [want])

    def test_suikawari_needs_second(self):
        self.assertFalse(self.usable(SUIKAWARI, {"center": KRONII_BUZZ}))
        state = self.use(SUIKAWARI, {"center": {"card": LIZ_2, "cheers": [RED] * 4}, "deck": [SD] * 6},
                         {"center": {"card": SD, "damage": 100}, "back": [SD], **LIFE})
        go(state, "main", A("end_main"))
        n = len(state.players[0].hand)
        use_arts(state)
        self.assertEqual(len(state.players[0].hand), n + 2)

    def test_suikawari_special_damage_does_not_draw(self):
        from holotcg import effects as F
        state = self.use(SUIKAWARI, {"center": LIZ_2, "deck": [SD] * 6}, {"center": SD, "back": [SD], **LIFE})
        t = state.players[1].center
        t.last_hit = (uid(state, 0, "center"), "special", None, False)
        self.assertEqual(F.more_down_abilities(state, 1, t), [])

    def papa(self, **kw):
        """玩家 0 用完「パパは仕事を辞める」，到玩家 1 的表演步驟。"""
        state = self.use(PAPA, {"center": LIZ_1, "collab": SD, "back": [SD], "deck": [SD] * 9, "cheer_deck": [RED] * 9},
                         {"center": {"card": LIZ_1, "cheers": [RED] * 4}, "collab": {"card": LIZ_1, "cheers": [RED]},
                          "back": [{"card": LIZ_1, "cheers": [RED]}], "deck": [SD] * 9, "cheer_deck": [RED] * 9}, **kw)
        return state

    def to_opp_performance(self, state):
        while not (state.turn_player == 1 and state.pending.kind == "performance"):
            opts = state.pending.options
            end = [a for a in opts if a.kind in ("end_main", "end_performance")]
            back = [a for a in opts if a.kind == "collab"] if state.turn_player == 1 else []
            apply(state, (back or end or opts)[0])
        return state

    def test_papa_condition(self):
        self.assertFalse(self.usable(PAPA, {"center": SD, "back": [SD]}))

    def test_papa_reduces_only_first_arts_damage(self):  # 5.22.3
        state = self.to_opp_performance(self.papa())
        c = uid(state, 0, "center")
        a1 = [a for a in acts(state, "arts") if a.args[2] == c]
        apply(state, a1[0])
        self.assertEqual(hm(state, c).damage, 0)
        a2 = [a for a in acts(state, "arts") if a.args[2] == c]
        apply(state, a2[0])
        self.assertGreater(hm(state, c).damage, 0)

    def test_papa_ignores_special_damage_q678(self):
        from holotcg import engine
        state = self.to_opp_performance(self.papa())
        c = uid(state, 0, "center")
        state.pending = None
        engine.push(state, "damage", target=c, amount=20, kind="special", src_player=1, src_uid=uid(state, 1, "center"))
        refresh(state)
        self.assertEqual(hm(state, c).damage, 20)
        self.assertTrue(any(e["kind"] == "first_arts_minus" for e in state.turn_effects))  # 還沒用掉

    def test_papa_lasts_through_extra_turn_and_ends_after_opp_turn(self):
        """「次の相手のターン」：中間插入自己的額外回合（5.26）也要留著；對手回合結束就消失（7.7.4）。"""
        state = self.papa()
        state.players[0].extra_turn = True
        turn = state.turn
        self.to_opp_performance(state)
        self.assertEqual(state.turn, turn + 2)
        self.assertTrue(any(e["kind"] == "first_arts_minus" for e in state.turn_effects))
        go(state, "performance", A("end_performance"))
        while state.turn_player == 1:
            apply(state, state.pending.options[0])
        self.assertFalse(any(e["kind"] == "first_arts_minus" for e in state.turn_effects))

    def test_papa_liz_redirect_first_q680(self):
        state = self.papa()
        state.players[0].center.stack  # 中心 LIZ_1；舞台加一位紅色 2nd 當承受的人
        from helpers import _hm
        state.players[0].back.append(_hm(state, 0, LIZ_2))
        state.players[0].holopower = [state.players[0].deck.pop() for _ in range(3)]
        self.to_opp_performance(state)
        c = uid(state, 0, "center")
        apply(state, [a for a in acts(state, "arts") if a.args[2] == c][0])
        self.assertEqual(state.pending.kind, "damage_response")
        apply(state, state.pending.options[0])
        self.assertEqual(hm(state, c).damage, 0)
        self.assertTrue(any(e["kind"] == "first_arts_minus" for e in state.turn_effects))  # 還能用


if __name__ == "__main__":
    unittest.main()
