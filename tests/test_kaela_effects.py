"""カエラ・コヴァルスキア的卡片效果，和她用的ツール。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import acts, arts, board, firsts, go, hm, perform, second_first_turn
from helpers import BLUE, LIZ_1, LIZ_D, RED, SHIORI_BUZZ, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import RuleAI, best_hit
from holotcg.engine import legal_actions, max_hp_of
from holotcg.validate import check_invariants
from holotcg.view import observe

SD, D39, OSHI, D38, D39W, K41J = "hBP04-050", "hBP04-039", "hBP09-004", "hBP09-038", "hBP09-039", "hBP04-041"
K42B, K40, K43, K41, K42, K44 = "hBP04-042", "hBP09-040", "hBP09-043", "hBP09-041", "hBP09-042", "hBP09-044"
AXE, SHIELD, SWORD, HAMMER, SUPPORT_ANY = "hBP01-114", "hBP09-106", "hBP09-107", "hBP04-098", "hBP01-104"
BASE = {"cheer_deck": [BLUE] * 5, "deck": [SD] * 10}


def with_tools(number, *tools, **kw):
    return {"card": number, "cheers": [*kw.pop("cheers", []), *tools], **kw}


def tools_on(state, u):
    return [n for n in numbers(state, hm(state, u).attached) if F.card_db()[n].support_type == "tool"]


class KaelaOshi(unittest.TestCase):
    """hBP09-004。"""

    def test_stage_skill_draws_2_once_per_turn(self):
        state = board({"oshi": OSHI, "hand": [SWORD, SHIELD, SD], "center": D39, "back": [D39]})
        go(state, "main", A("support", SWORD, uid(state, 0, "center")))
        self.assertEqual(len(state.players[0].hand), 4)
        go(state, "main", A("support", SHIELD, uid(state, 0, "back")))
        self.assertEqual(len(state.players[0].hand), 3)

    def test_stage_skill_needs_the_tag_and_kaela(self):
        state = board({"oshi": OSHI, "hand": [AXE, SWORD, SD], "center": D39, "back": [SD]})
        go(state, "main", A("support", AXE, uid(state, 0, "center")))  # 沒有 #カエラ'sアームズ
        self.assertEqual(len(state.players[0].hand), 2)
        go(state, "main", A("support", SWORD, uid(state, 0, "back")))  # 不是カエラ
        self.assertEqual(len(state.players[0].hand), 1)

    def skill(self, p0, p1):
        state = board({"oshi": OSHI, "holopower": [SD] * 2, "hand": [SD], **p0}, p1)
        go(state, "main", A("oshi_skill", "oshi"))
        return state

    def test_oshi_skill_archives_2_tools_for_100(self):
        state = self.skill({"center": with_tools(D39, SWORD), "back": [with_tools(SD, SHIELD), with_tools(D39, AXE)]},
                           {"center": LIZ_1, "collab": LIZ_1, "back": [LIZ_1]})
        self.assertEqual({a.args[1] for a in legal_actions(state)}, {SWORD, SHIELD})  # 石の斧沒有標籤
        go(state, "archive_tool", A("pay", uid(state, 0, "center"), SWORD))
        t = uid(state, 1, "collab")
        self.assertEqual(firsts(state), {uid(state, 1, "center"), t})
        go(state, "choose_holomem", A("choose_holomem", t))
        self.assertEqual(hm(state, t).damage, 100)
        self.assertEqual(sorted(numbers(state, state.players[0].archive)), sorted([SD, SD, SWORD, SHIELD]))

    def test_oshi_skill_with_one_tool_only_archives_it(self):
        """Q708。"""
        state = self.skill({"center": with_tools(D39, SWORD)}, {"center": LIZ_1})
        self.assertIn(SWORD, numbers(state, state.players[0].archive))
        self.assertEqual(state.players[1].center.damage, 0)

    def test_oshi_skill_skips_debut(self):
        """Q763：聯動是 Debut 時只能打中心。"""
        state = self.skill({"center": with_tools(D39, SWORD), "back": [with_tools(D39, SWORD)]}, {"center": LIZ_1, "collab": SD})
        go(state, "archive_tool", legal_actions(state)[0])
        self.assertEqual((state.players[1].center.damage, state.players[1].collab.damage), (100, 0))

    def test_oshi_skill_needs_a_tagged_tool(self):
        state = board({"oshi": OSHI, "holopower": [SD] * 2, "hand": [SD], "center": with_tools(D39, AXE)})
        self.assertNotIn(A("oshi_skill", "oshi"), legal_actions(state))


class KaelaCollabAndBloom(unittest.TestCase):
    def collab(self, state):
        u = uid(state, 0, "back")
        go(state, "main", A("collab", u))
        return u

    def test_blacksmith_draws_with_any_tool(self):
        for tools, n in (((), 1), ((AXE,), 2)):
            state = board({"center": LIZ_D, "back": [with_tools(D38, *tools)], "hand": [SD]})
            self.collab(state)
            self.assertEqual(len(state.players[0].hand), n)

    def test_workaholic_finds_2_tools_on_second_players_first_turn(self):
        p1 = {**BASE, "center": LIZ_D, "back": [D39W], "hand": [SD], "deck": [SWORD, SD, SHIELD, AXE]}
        state = second_first_turn({**BASE, "center": LIZ_D}, p1)
        go(state, "main", A("collab", uid(state, 1, "back")))  # 牌組頂的 SWORD 變成ホロパワー
        go(state, "search_deck", A("choose_card", AXE))
        go(state, "search_deck", A("choose_card", SHIELD))
        self.assertEqual(sorted(numbers(state, state.players[1].hand)), sorted([SD, AXE, SHIELD]))
        state = board({"center": LIZ_D, "back": [D39W], "hand": [SD], "deck": [SD, SHIELD]})
        self.collab(state)
        self.assertEqual(state.pending.kind, "main")

    def test_jdon_may_return_any_tool(self):
        for pick, n in ((A("choose_card", AXE), 2), (A("skip"), 1)):
            state = board({"center": D39, "hand": [K41J, SD], "archive": [AXE, SUPPORT_ANY, SD]})
            go(state, "main", A("bloom", K41J, uid(state, 0, "center")))
            go(state, "archive_to_hand", pick)
            self.assertEqual(len(state.players[0].hand), n)

    def test_clever_worker_may_return_a_tagged_tool(self):
        state = board({"center": LIZ_D, "back": [K40], "hand": [SD], "archive": [AXE, SWORD, SD]})
        self.collab(state)
        self.assertEqual(set(legal_actions(state)), {A("choose_card", SWORD), A("skip")})
        go(state, "archive_to_hand", A("choose_card", SWORD))
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, SWORD]))

    def test_happy_summer_days_needs_2_tagged_tools(self):
        state = board({"center": with_tools(D39, SWORD), "back": [with_tools(K43, HAMMER)], "hand": [SD], "archive": [RED]})
        u = self.collab(state)
        go(state, "send_cheer", A("send_cheer", u))
        self.assertIn(RED, numbers(state, hm(state, u).attached))
        state = board({"center": with_tools(D39, SWORD), "back": [with_tools(K43, AXE)], "hand": [SD], "archive": [RED]})
        self.collab(state)
        self.assertEqual(state.pending.kind, "main")


class KaelaArts(unittest.TestCase):
    def test_holoh3ro_draws_with_another_id3_member(self):
        for other, n in ((D39, 1), (SD, 0)):
            state = perform({"center": {"card": K42B, "cheers": [RED]}, "collab": {"card": other, "cheers": [RED]}})
            arts(state, 0)
            self.assertEqual(len(state.players[0].hand), n)

    def test_quality_item_hits_the_collab(self):
        for tool, dmg in ((SWORD, 30), (AXE, 0)):
            state = perform({"center": {"card": K42B, "cheers": [RED] * 3}, "collab": with_tools(SD, tool)},
                            {"center": LIZ_1, "collab": LIZ_1})
            c, t = uid(state, 1, "center"), uid(state, 1, "collab")
            arts(state, 1)
            self.assertEqual((hm(state, c).damage, hm(state, t).damage), (90, dmg))

    def test_vacation_hits_the_collab_for_30(self):
        state = perform({"center": {"card": K43, "cheers": [RED]}, "collab": SD}, {"center": LIZ_1, "collab": LIZ_1})
        c, t = uid(state, 1, "center"), uid(state, 1, "collab")
        arts(state)
        self.assertEqual((hm(state, c).damage, hm(state, t).damage), (60, 30))

    def test_buzz_costs_2_life(self):
        for n in (K42, K42B):
            state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 4}, "collab": SD},
                            {"center": {"card": n, "damage": 230}, "back": [SD]})
            arts(state)
            self.assertEqual(len(state.players[1].life), 3, n)

    def test_k41_costs_one_less_red_with_a_tagged_tool(self):
        """ギフト「美しき装いの職人」：有標籤的ツール時，紅 1 張的藝能不用吶喊。"""
        for tools, ok in (((HAMMER,), True), ((AXE,), False), ((), False)):
            state = perform({"center": with_tools(K41, *tools), "collab": {"card": LIZ_1, "cheers": [RED]}})
            self.assertEqual(any(a.args[0] == uid(state, 0, "center") for a in acts(state, "arts")), ok, tools)

    def test_k41_bonus_needs_a_tool_on_buzz_or_2nd(self):
        for holder, dmg in ((K43, 50), (K42B, 50), (K40, 30)):
            state = perform({"center": {"card": K41, "cheers": [RED]}, "collab": with_tools(holder, SHIELD)})
            t = uid(state, 1, "center")
            arts(state)
            self.assertEqual(hm(state, t).damage, dmg, holder)

    def test_k42_attaches_from_the_archive_and_uses_it_at_once(self):
        """Q721：付上的ソード這次藝能就 +40；Q720：推し舞台技能抽 2。"""
        state = perform({"oshi": OSHI, "center": {"card": K42, "cheers": [RED] * 2}, "collab": SD, "archive": [SWORD, SHIELD, AXE]})
        c, t = uid(state, 0, "center"), uid(state, 1, "center")
        arts(state)
        self.assertEqual(set(legal_actions(state)), {A("attach", SWORD, c), A("attach", SHIELD, c)})  # 強制，不能不付
        go(state, "archive_attach", A("attach", SWORD, c))
        self.assertEqual((hm(state, t).damage, tools_on(state, c), len(state.players[0].hand)), (110, [SWORD], 2))

    def test_k42_cannot_attach_a_second_tool(self):
        """5.17.3.1、5.17.3.4：ツール 1 人 1 張，付不上就什麼都不做。"""
        state = perform({"center": with_tools(K42, HAMMER, cheers=[RED] * 2), "collab": SD, "archive": [SWORD]})
        arts(state)
        self.assertEqual(numbers(state, state.players[0].archive), [SWORD])

    def test_k42_gift_returns_a_member_when_it_downs(self):
        state = perform({"center": {"card": K42, "cheers": [RED] * 2}, "collab": SD, "archive": [LIZ_1, SUPPORT_ANY]},
                        {"center": {"card": LIZ_1, "damage": 100}, "back": [SD]})
        arts(state)
        self.assertEqual(numbers(state, state.players[0].hand), [LIZ_1])

    def test_k44_plus_60_with_a_tagged_tool(self):
        for tools, dmg in (((), 100), ((SHIELD,), 160), ((AXE,), 120), ((SHIELD, SWORD), 200)):
            state = perform({"center": with_tools(K44, *tools, cheers=[RED] * 2), "collab": SD}, {"center": SHIORI_BUZZ})
            t = uid(state, 1, "center")
            arts(state)
            self.assertEqual(hm(state, t).damage, dmg, tools)


class Tools(unittest.TestCase):
    def test_hammer(self):
        """+10；#ID3期生 的 1st 以上再 +10。"""
        for n, bonus in ((K40, 20), (K43, 20), (D39, 10), (LIZ_1, 10)):
            state = board({"center": with_tools(n, HAMMER)})
            self.assertEqual(F.arts_other_bonus(state, state.players[0].center), bonus, n)

    def test_sword_and_shield_only_for_buzz_or_2nd_kaela(self):
        for n, ok in ((K42, True), (K43, True), (K40, False), (D39, False), (SHIORI_BUZZ, False)):
            state = board({"center": with_tools(n, SWORD), "back": [with_tools(n, SHIELD)]})
            c, b = state.players[0].center, state.players[0].back[0]
            self.assertEqual(F.arts_other_bonus(state, c), 40 if ok else 0, n)
            self.assertEqual(max_hp_of(state, b) - max_hp_of(state, c), 40 if ok else 0, n)

    def test_losing_the_shield_can_down_the_holder(self):
        """11.3：HP 變少後，傷害已經達到 HP 就被擊倒。"""
        state = board({"oshi": OSHI, "holopower": [SD] * 2, "hand": [SD], "center": D39,
                       "back": [with_tools(K43, SHIELD, damage=210)]}, {"center": LIZ_1})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual((state.players[0].back, len(state.players[0].life)), ([], 4))


class SecondTool(unittest.TestCase):
    """hBP09-044 的ギフト：ツール可以付到 2 張。"""

    def can(self, n, has, new):
        state = board({"center": with_tools(n, *has), "hand": [new, SD]})
        return A("support", new, uid(state, 0, "center")) in legal_actions(state)

    def test_limits(self):
        """5.17.3.1、5.17.3.3；Q723：第 2 張要有標籤，原本那張不用。"""
        self.assertTrue(self.can(K44, (SWORD,), SHIELD))
        self.assertTrue(self.can(K44, (SWORD,), SWORD))
        self.assertTrue(self.can(K44, (AXE,), SWORD))
        self.assertFalse(self.can(K44, (SWORD,), AXE))
        self.assertFalse(self.can(K44, (SWORD, SHIELD), HAMMER))
        self.assertFalse(self.can(K43, (SWORD,), SHIELD))

    def test_bloom_to_another_card_archives_one(self):
        """Q722、11.4.2：疊成只能付 1 張的卡，自己選一張送存檔區。"""
        state = board({"center": with_tools(K44, SWORD, SHIELD), "hand": [K43, SD]})
        c = uid(state, 0, "center")
        go(state, "main", A("bloom", K43, c))
        check_invariants(state)
        self.assertEqual(set(legal_actions(state)), {A("pay", c, SWORD), A("pay", c, SHIELD)})
        go(state, "archive_tool", A("pay", c, SHIELD))
        self.assertEqual((tools_on(state, c), numbers(state, state.players[0].archive)), ([SWORD], [SHIELD]))
        check_invariants(state)


class RuleAiUsesThem(unittest.TestCase):
    def pick(self, state):
        return RuleAI().choose(observe(state, state.pending.player))

    def test_attaches_a_sword_where_it_works(self):
        state = board({"oshi": OSHI, "hand": [SWORD], "center": {"card": K42, "cheers": [RED] * 2}, "back": [D39, SD]})
        self.assertEqual(self.pick(state), ["support", SWORD, uid(state, 0, "center")])

    def test_archives_tools_only_for_a_knock_out(self):
        for dmg, want in ((80, True), (0, False)):
            state = board({"oshi": OSHI, "holopower": [SD] * 2, "hand": [SD], "center": with_tools(D39, SWORD),
                           "back": [with_tools(D39, SHIELD)] + [SD] * 4}, {"center": {"card": LIZ_1, "damage": dmg}})
            self.assertEqual(self.pick(state) == ["oshi_skill", "oshi"], want)

    def test_counts_the_tool_bonuses(self):
        for n, tools, cheers, want in ((K44, (SWORD, SHIELD), [RED] * 2, 200), (K41, (HAMMER,), [], 50),
                                       (K43, (SWORD,), [RED], 100)):
            state = perform({"center": with_tools(n, *tools, cheers=cheers), "collab": {"card": LIZ_1, "cheers": [RED]}})
            obs = observe(state, 0)
            self.assertEqual(best_hit(obs, obs["you"]["stage"]["center"]), want, n)


if __name__ == "__main__":
    unittest.main()
