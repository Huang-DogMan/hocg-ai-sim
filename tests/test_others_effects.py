"""其他成員，和跨牌組的卡片效果。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import random
import unittest

from effect_helpers import acts, arts, board, firsts, go, hm, make_state, perform
from helpers import BLUE, LIZ_1, LIZ_D, RED, SUPPORT, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import RuleAI, est_damage
from holotcg.cards import ANY_NUMBER, card_db
from holotcg.determinize import determinize
from holotcg.engine import _shuffle, apply, legal_actions
from holotcg.replay_view import describe
from holotcg.validate import check_invariants
from holotcg.view import observe

SD, D23, D24, M28, AKI_AXE, AXE = "hBP04-050", "hBP07-023", "hBP02-024", "hBP07-028", "hBP05-082", "hBP01-114"
AZKI, FLARE, LUI, AZKI_1, AZKI_2 = "hBP01-045", "hSD09-007", "hBP08-062", "hBP07-065", "hBP07-068"
WHITE, OSHI, S10, S12, B49, C35 = "hY01-001", "hBP09-001", "hBP09-010", "hBP09-012", "hBP09-049", "hBP02-035"
C38, K41, TORI, SWORD, HAMMER = "hBP02-038", "hBP10-041", "hBP08-099", "hBP09-107", "hBP04-098"
KAELA_D, DANCE, R23, R25, R4, R_OSHI = "hBP04-039", "hBP04-094", "hBP04-023", "hBP04-025", "hSD15-004", "hBP04-002"
AZ71, LAMY, N10, S14, S79, TEAM = "hBP09-071", "hBP09-078", "hSD07-010", "hBP10-014", "hBP06-079", "hSD20-012"
YAMENA, BAE, BIG = "hBP04-102", "hBP01-072", "hSD12-006"
SECOND_FIRST = {"turn_player": 0, "first_player": 1, "turns_taken": (1, 1)}  # 玩家 0 後攻的第一回合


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


def attached(state, u):
    return sorted(numbers(state, hm(state, u).attached))


def has(name, level=None, tag=None):
    """卡表裡第一張符合的成員。"""
    from holotcg.cards import card_db
    return next(n for n, c in sorted(card_db().items()) if c.is_holomem and (name is None or c.has_name(name))
                and level in (None, c.bloom_level) and (tag is None or tag in c.tags))


def play(state, number):
    go(state, "main", next(a for a in acts(state, "support") if a.args[0] == number))


def collab_from_back(state, i=0):
    go(state, "main", next(a for a in acts(state, "collab") if a.args[0] == uid(state, 0, "back", i)))


class Generic(unittest.TestCase):
    def test_lui_discards_to_fetch_an_any_number_debut(self):
        state = collab({"center": D24, "back": [LUI], "hand": [SD, LIZ_1], "deck": [D24, D23, SUPPORT]})
        go(state, "archive_hand", A("choose_card", LIZ_1))
        self.assertEqual(firsts(state), {D24})
        go(state, "search_deck", A("choose_card", D24))
        self.assertEqual((state.card_number[on(state, "back").top], archive(state)), (D24, [LIZ_1]))

    def test_lui_with_a_full_stage_only_shuffles(self):
        """Q660。"""
        state = collab({"center": D24, "back": [LUI, SD, SD, SD, SD], "hand": [SD, LIZ_1], "deck": [D24, D24]})
        go(state, "archive_hand", A("choose_card", LIZ_1))
        self.assertEqual((state.pending.kind, deck(state)), ("main", [D24, D24]))

    def flare(self, pos="collab", life=(3, 5), turn_player=1):
        me = {"card": FLARE, "damage": 90}
        p0 = {"center": SD, "collab": me, "life": life[0]} if pos == "collab" else {"center": me, "back": [SD], "life": life[0]}
        state = make_state({**p0, "deck": [SD] * 5}, {"center": {"card": SD, "cheers": [BLUE]}, "deck": [SD] * 5,
                                                      "life": life[1]}, turn_player=turn_player, at="performance")
        apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, pos)))
        return state

    def test_flare_reduces_the_life_loss(self):
        for pos, life, lost in (("collab", (3, 5), 0), ("collab", (5, 5), 1), ("center", (3, 5), 1)):
            with self.subTest(pos=pos, life=life):
                state = self.flare(pos, life)
                self.assertEqual(life[0] - len(state.players[0].life), lost)

    def azki(self, life, number=AZKI_2, **kw):
        return board({"center": {"card": AZKI, **kw}, "hand": [number, SD], "life": life})

    def test_azki_blooms_into_a_second_with_3_lives(self):
        """Q72：剛好 3 張也算；Q71：1st 照樣可以。"""
        c = lambda state: uid(state, 0, "center")  # noqa: E731
        self.assertEqual(acts(self.azki(4), "bloom"), [])
        state = self.azki(3)
        go(state, "main", A("bloom", AZKI_2, c(state)))
        self.assertEqual(state.card_number[on(state).top], AZKI_2)
        self.assertEqual(len(acts(self.azki(3, AZKI_1), "bloom")), 1)
        self.assertEqual(acts(self.azki(3, entered_turn=4), "bloom"), [])  # 剛上場照樣不行（5.14.1）
        self.assertEqual(acts(self.azki(3, M28), "bloom"), [])  # 只限〈AZKi〉

    def test_aki_axe_costs_a_hand_card(self):
        state = board({"center": D24, "hand": [AKI_AXE, SD, LIZ_1]})
        go(state, "main", A("support", AKI_AXE, uid(state, 0, "center")))
        self.assertEqual(set(legal_actions(state)), {A("pay", SD), A("pay", LIZ_1)})
        go(state, "pay_cost", A("pay", SD))
        self.assertEqual((hand(state), archive(state), F.arts_other_bonus(state, on(state))), ([LIZ_1], [SD], 10))

    def test_aki_axe_unplayable_without_a_cost(self):
        state = board({"center": D24, "hand": [AKI_AXE, SD]})
        state.players[0].hand.pop()  # 手上只剩這張
        self.assertFalse(F.axe_targets(state, 0, AKI_AXE))

    def test_aki_axe_replaces_a_stone_axe(self):
        """Q475：已經付有石の斧的成員，存檔那把石の斧再付上；手牌不能當這位的費用。"""
        state = board({"center": {"card": D24, "cheers": [AXE]}, "back": [SD], "hand": [AKI_AXE, SD]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        self.assertEqual(set(acts(state, "support")), {A("support", AKI_AXE, c), A("support", AKI_AXE, b)})
        go(state, "main", A("support", AKI_AXE, c))
        self.assertEqual((numbers(state, hm(state, c).attached), archive(state), hand(state)), ([AKI_AXE], [AXE], [SD]))
        check_invariants(state)

    def test_aki_axe_cannot_join_another_tool(self):
        state = board({"center": {"card": D24, "cheers": ["hBP04-098"]}, "hand": [AKI_AXE, SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_aki_axe_counts_as_a_stone_axe(self):
        self.assertTrue(F.card_db()[AKI_AXE].has_name("石の斧"))
        state = board({"center": {"card": D24, "cheers": [AKI_AXE]}, "back": [SD], "hand": [AKI_AXE, SD]})
        go(state, "main", A("support", AKI_AXE, uid(state, 0, "back")))
        self.assertIn(A("pay", uid(state, 0, "center"), AKI_AXE), legal_actions(state))


class BaeKaelaChloe(unittest.TestCase):
    def test_b49_arts_free_and_returns_a_card_with_subaru_oshi(self):
        state = perform({"oshi": OSHI, "center": B49, "archive": [S12, B49, KAELA_D, RED]})
        arts(state)
        self.assertEqual(set(state.pending.options), {A("choose_card", S12), A("choose_card", B49)})
        go(state, "archive_to_hand", A("choose_card", S12))
        self.assertIn(S12, hand(state))
        self.assertEqual(state.players[1].center.damage, 80)

    def test_b49_other_oshi_pays_3_and_returns_nothing(self):
        for n, ok in ((0, False), (2, False), (3, True)):
            with self.subTest(n=n):
                state = perform({"center": {"card": B49, "cheers": [RED] * n}, "archive": [S12]})
                self.assertEqual(bool(acts(state, "arts")), ok)
        before = hand(state)
        arts(state)
        self.assertNotIn(S12, before)
        self.assertIn(S12, numbers(state, state.players[0].archive))

    def test_b49_observed_cost(self):
        """AI 看到的費用和引擎相同。"""
        state = perform({"oshi": OSHI, "center": B49})
        self.assertEqual([list(c) for c in observe(state, 0)["you"]["stage"]["center"]["costs"]["arts"]], [[]])

    def test_k41_collab_looks_at_3_for_an_id3_member(self):
        state = board({"center": SD, "back": [K41], "hand": [SD], "deck": [SD, KAELA_D, SWORD, S12, KAELA_D]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(set(state.pending.options), {A("choose_card", KAELA_D), A("skip")})
        go(state, "look_pick", A("choose_card", KAELA_D))
        go(state, "to_deck_bottom", A("to_deck_bottom", S12))
        self.assertEqual(hand(state), sorted([SD, KAELA_D]))
        self.assertEqual(numbers(state, state.players[0].deck), [KAELA_D, S12, SWORD])

    def test_c35_has_no_limit_in_the_deck(self):
        self.assertIn(C35, F.VANILLA)
        self.assertEqual(card_db()[C35].extra, ANY_NUMBER)

    def chloe(self, cheer_deck):
        state = board({"center": SD, "back": [C35], "hand": [C38], "cheer_deck": cheer_deck})
        go(state, "main", A("bloom", C38, uid(state, 0, "back")))
        return state

    def test_c38_bloom_sends_1_of_the_top_3_cheers(self):
        state = self.chloe([RED, WHITE, YELLOW, WHITE])
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        self.assertEqual(len([a for a in state.pending.options if a.kind == "cheer_to"]), 6)  # 3 色 × 2 位成員
        self.assertNotIn("skip", [a.kind for a in state.pending.options])  # 一定要送（10.7.2.3.1）
        go(state, "look_cheer", A("cheer_to", WHITE, c))
        go(state, "to_cheer_deck_bottom", A("cheer_to_bottom", YELLOW))
        self.assertEqual((attached(state, c), attached(state, b)), ([WHITE], []))
        self.assertEqual(numbers(state, state.players[0].cheer_deck), [WHITE, YELLOW, RED])

    def test_c38_bottom_is_secret_but_remembered(self):
        """看過但沒公開的吶喊（4.1.2）：對手的紀錄看不到是哪張；自己記得位置，猜牌時不動。洗牌後才忘記。"""
        state = self.chloe([RED, WHITE, YELLOW, WHITE, WHITE, RED])
        go(state, "look_cheer", A("cheer_to", WHITE, uid(state, 0, "center")))
        go(state, "to_cheer_deck_bottom", A("cheer_to_bottom", YELLOW))
        logs = [[a for _, a in observe(state, p)["log"] if a[0] == "cheer_to_bottom"] for p in (0, 1)]
        self.assertEqual(logs[0][0], ["cheer_to_bottom", YELLOW])
        self.assertEqual({a[1] for a in logs[1]}, {"?"})
        self.assertEqual(observe(state, 0)["you"]["known_cheer_positions"], [[0, RED], [1, YELLOW]])
        for seed in range(8):
            self.assertEqual(numbers(state, determinize(state, 0, random.Random(seed)).players[0].cheer_deck)[-2:],
                             [YELLOW, RED])
        _shuffle(state, state.players[0].deck)
        self.assertEqual(len(observe(state, 0)["you"]["known_cheer_positions"]), 2)
        _shuffle(state, state.players[0].cheer_deck)
        self.assertEqual(observe(state, 0)["you"]["known_cheer_positions"], [])

    def test_c38_bloom_with_an_empty_cheer_deck(self):
        self.assertNotEqual(getattr(self.chloe([]).pending, "kind", None), "look_cheer")


class RuleAiChoices(unittest.TestCase):
    def test_rule_ai_and_text_handle_every_new_choice(self):
        """規則式 AI 會選，選項的中文說明彼此不同。"""
        cases = [board({"center": {"card": S12, "cheers": [WHITE]}, "hand": [TORI, SD], "archive": [YELLOW]}),
                 board({"center": SD, "back": [C35], "hand": [C38], "cheer_deck": [RED, WHITE, YELLOW]})]
        apply(cases[0], A("support", TORI))
        apply(cases[1], A("bloom", C38, uid(cases[1], 0, "back")))
        state = perform({"center": {"card": S10, "cheers": [WHITE] * 2}},
                        {"center": {"card": LIZ_1, "cheers": [HAMMER]}, "back": [{"card": KAELA_D, "cheers": [SWORD]}]})
        arts(state)
        for state, kind in ((cases[0], "choose_mode"), (cases[1], "look_cheer"), (state, "opp_tool")):
            with self.subTest(kind):
                self.assertEqual(state.pending.kind, kind)
                texts = [describe(state, 0, a) for a in state.pending.options]
                self.assertEqual(len(set(texts)), len(texts))
                self.assertIn(RuleAI().choose(observe(state, 0)), [a.to_json() for a in state.pending.options])


class Playable(unittest.TestCase):
    def test_all_twelve_are_playable(self):
        for n in (DANCE, R23, R25, R_OSHI, R4, TEAM, AZ71, LAMY, S79, S14, YAMENA, N10):
            self.assertIn(n, F.PLAYABLE_CARDS)


class Others(unittest.TestCase):
    def test_asobi_team_takes_any_number_of_members(self):
        mela = has("熱千めら", "debut")
        state = board({"center": SD, "hand": [TEAM], "deck": [mela, SD, mela, SD, SD, SD]})
        play(state, TEAM)
        for _ in range(2):
            apply(state, next(a for a in state.pending.options if a.kind != "skip"))
        self.assertEqual(numbers(state, state.players[0].hand), [mela] * 2)
        state = board({"center": SD, "hand": [TEAM] + [SD] * 7})
        self.assertFalse([a for a in acts(state, "support") if a.args[0] == TEAM])

    def test_azki_buffs_iroha_and_keeps_it_q731(self):
        iroha = has("風真いろは", "debut")
        state = board({"center": iroha, "back": [AZ71], "holopower": [SD] * 3})
        collab_from_back(state)
        me = state.players[0].center
        self.assertEqual(F.arts_other_bonus(state, me), 10 * 4)  # 聯動放上去的那張也算
        state.players[0].holopower.clear()
        self.assertEqual(F.arts_other_bonus(state, me), 40)

    def test_azki_draws_when_iroha_is_on_stage(self):
        for back, n in ((has("風真いろは", "debut"), 1), (SD, 0)):
            state = perform({"center": {"card": AZ71, "cheers": [RED]}, "back": [back]}, {"center": BIG})
            arts(state)
            self.assertEqual(len(state.players[0].hand), n)

    def lamy(self, hand, archived, **kw):
        state = board({"center": SD, "back": [LAMY], "hand": hand, "deck": [SD] * 10}, **(kw or SECOND_FIRST))
        collab_from_back(state)
        for n in archived:
            go(state, "archive_hand", A("choose_card", n))
        return state

    def test_lamy_archives_a_second_card_unless_it_is_her_sake(self):
        sake = next(n for n, c in F.core.card_db().items() if "#ラミィのお酒" in c.tags)
        state = self.lamy([sake], [sake])
        self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", 3))
        state = self.lamy([sake], [SD, sake])
        self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", 2))

    def test_lamy_only_on_the_second_players_first_turn(self):
        state = board({"center": SD, "back": [LAMY], "hand": [SD]})
        collab_from_back(state)
        self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", 1))

    def test_subaru_79_may_take_a_cheer_from_the_archive(self):
        for pick, n in ((A("choose_card", RED), 1), (A("skip"), 0)):
            state = board({"center": SD, "back": [S79], "archive": [RED]})
            collab_from_back(state)
            go(state, "choose_cheer", pick)
            self.assertEqual(len(state.players[0].collab.attached), n)

    def test_subaru_14_needs_four_subarus(self):
        cost = [WHITE, RED, RED]
        for n, dmg in ((3, 140), (2, 70)):
            state = perform({"center": {"card": S14, "cheers": cost}, "back": [S79] * n}, {"center": BIG})
            self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), dmg)
            arts(state)
            self.assertEqual(state.players[1].center.damage, dmg)

    def cost14(self, state, me):
        return len(F.arts_cost(state, hm(state, me), 0))

    def test_subaru_14_costs_one_less_while_in_the_collab_position(self):
        """採用的解釋（docs/OPEN_QUESTIONS.md）：在聯動位置時少付 1 個無色，離開就恢復。"""
        for back, n in ((BAE, 2), (SD, 3)):
            state = board({"center": SD, "back": [S14, back], "deck": [SD] * 20}, {"center": LIZ_1, "deck": [SD] * 20})
            me = uid(state, 0, "back")
            self.assertEqual(self.cost14(state, me), 3)
            collab_from_back(state)
            self.assertEqual(self.cost14(state, me), n)
            turn, seen = state.turn, set()

            def until(t):
                for _ in range(200):
                    if state.turn >= t and state.pending.kind == "main":
                        return
                    if state.find_holomem(me)[1] == "collab":
                        seen.add(self.cost14(state, me))
                    opts = legal_actions(state)
                    apply(state, next((a for a in opts if a.kind in ("end_main", "end_performance", "skip", "end")), opts[0]))
            until(turn + 2)
            self.assertEqual((state.turn, state.find_holomem(me)[1]), (turn + 2, "back"))  # 自己的下一回合，重置步驟回到後台
            self.assertEqual((seen, self.cost14(state, me)), ({n}, 3))
            if back == BAE:  # 休息完再聯動一次：又少 1 個，不會累積
                until(turn + 4)
                go(state, "main", next(a for a in acts(state, "collab") if a.args[0] == me))
                self.assertEqual(self.cost14(state, me), 2)

    def test_subaru_14_goes_back_at_once_when_moved_by_an_effect(self):
        state = board({"center": SD, "back": [S14, BAE]})
        me = uid(state, 0, "back")
        collab_from_back(state)
        ps = state.players[0]
        ps.back.append(ps.collab)
        ps.collab = None
        go(state, "main", next(a for a in state.pending.options if a.kind == "place")) if acts(state, "place") else None
        self.assertEqual(self.cost14(state, me), 3)

    def test_yamena_plus_10_for_anyone(self):
        state = perform({"center": {"card": LIZ_D, "cheers": [RED, YAMENA]}}, {"center": BIG})
        self.assertEqual(est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], 0, None), 40)
        arts(state)
        self.assertEqual(state.players[1].center.damage, 40)

    def hit(self, card, pos="back", attached=(YAMENA,), kind="special", src=0):
        from holotcg.engine import push, run
        spec = {"card": card, "cheers": list(attached)}
        state = board({"center": LIZ_1}, {"center": spec} if pos == "center" else {"center": SD, "back": [spec]})
        target = uid(state, 1, pos)
        state.pending = None
        push(state, "damage", target=target, amount=20, kind=kind, src_player=src, src_uid=uid(state, src, "center"))
        run(state)
        return hm(state, target).damage

    def test_yamena_protects_gen5_first_in_the_back_q408(self):
        polka, debut = has(None, "first", "#5期生"), has(None, "debut", "#5期生")
        self.assertEqual(self.hit(polka), 0)
        self.assertEqual(self.hit(polka, kind="arts"), 0)
        self.assertEqual(self.hit(polka, attached=()), 20)
        self.assertEqual(self.hit(debut), 20)
        self.assertEqual(self.hit(LIZ_1), 20)
        self.assertEqual(self.hit(polka, pos="center"), 20)
        self.assertEqual(self.hit(polka, src=1), 20)  # 只擋對手的傷害

    def test_yamena_also_stops_redirected_damage_q565(self):
        polka = {"card": "hBP01-071", "cheers": [YAMENA]}
        state = perform({"center": {"card": LIZ_1, "cheers": [RED]}},
                        {"oshi": "hSD13-001", "center": SD, "back": [polka], "holopower": [SD] * 3})
        arts(state)
        go(state, "damage_response", A("redirect", uid(state, 1, "back")))
        self.assertEqual((state.players[1].center.damage, state.players[1].back[0].damage), (0, 0))

    def test_noel_buffs_the_center_this_turn(self):
        state = board({"center": SD, "back": [N10]})
        collab_from_back(state)
        self.assertEqual((F.arts_other_bonus(state, state.players[0].center), F.arts_other_bonus(state, state.players[0].collab)), (10, 0))


if __name__ == "__main__":
    unittest.main()
