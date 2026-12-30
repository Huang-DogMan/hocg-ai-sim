"""通用支援卡的效果。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import dataclasses
import unittest
from unittest import mock

from effect_helpers import FixedDie, acts, arts, board, firsts, go, hm, make_state, perform, refresh
from helpers import BLUE, GIGI_1, LIZ_1, LIZ_2, LIZ_D, RED, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.cards import card_db
from holotcg.engine import apply, legal_actions
from holotcg.replay_view import describe
from holotcg.view import observe

SD, GREEN, MOONA_BUZZ91, BAKUHATSU, BUHI = "hBP04-050", "hY02-006", "hBP01-091", "hBP02-079", "hBP07-099"
COMBI, MICKOR, AXE, ARCHIVE_PC, CREATOR_PC = "hBP09-097", "hBP02-084", "hBP01-114", "hBP07-092", "hBP08-091"
MIORE, OMURICE, STELLAR, D38, D39 = "hBP05-079", "hBP06-086", "hSD17-010", "hBP09-038", "hBP04-039"
K40, SUPPORT_ANY, WHITE, OSHI, S12 = "hBP09-040", "hBP01-104", "hY01-001", "hBP09-001", "hBP09-012"
S67, S9, POLICE, RAMDUCK, RING, SPEED = "hBP04-067", "hBP09-009", "hBP09-094", "hBP06-096", "hSD01-020", "hBP09-099"
TORI, SPARK, LAMBDUCK, WATAME, SWORD = "hBP08-099", "hBP02-086", "hBP06-083", "hBP03-067", "hBP09-107"
AKI_2, KAELA_D = "hBP01-032", "hBP04-039"


def use_arts(state, art=0, pos="center", target="center"):
    apply(state, A("arts", uid(state, 0, pos), art, uid(state, 1, target)))


def play(state, n):
    go(state, "main", A("support", n))


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def attached(state, u):
    return sorted(numbers(state, hm(state, u).attached))


def downed(state):
    """自己在前一個對手回合有成員被擊倒。"""
    state.players[0].down_turns.append(state.turn - 1)
    refresh(state)


class DrawAndMagicEvents(unittest.TestCase):
    def play(self, card, p0, p1=None, **kw):
        state = make_state({"center": LIZ_D, "hand": [card, SD], **p0}, p1, **kw)
        go(state, "main", A("support", card))
        return state

    def can_play(self, card, p0, p1=None, **kw):
        state = make_state({"center": LIZ_D, "hand": [card, SD], **p0}, p1, **kw)
        return A("support", card) in legal_actions(state)

    # ---- コンビプレイ

    def test_combi_draws_2_then_swaps_a_cheer(self):
        state = self.play(COMBI, {"center": {"card": LIZ_D, "cheers": [RED]}, "back": [SD], "deck": [SD] * 5,
                                  "cheer_deck": [BLUE, GREEN]})
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        self.assertEqual(len(state.players[0].hand), 3)
        self.assertEqual(numbers(state, state.players[0].cheer_deck), [BLUE, GREEN, RED])  # 只有一張可選，自動放到最下面
        go(state, "cheer_search", A("cheer_to", GREEN, b))
        self.assertEqual((numbers(state, hm(state, b).attached), hm(state, c).attached), ([GREEN], []))
        self.assertEqual(sorted(numbers(state, state.players[0].cheer_deck)), sorted([BLUE, RED]))

    def test_combi_return_is_mandatory_and_can_come_back(self):
        """Q741～Q743：只有 1 位成員、吶喊牌組 0 張時，剛放回去的那張可以再送給同一位。"""
        state = self.play(COMBI, {"center": {"card": LIZ_D, "cheers": [RED, BLUE]}, "deck": [SD] * 5, "cheer_deck": []})
        self.assertFalse(acts(state, "skip"))
        c = uid(state, 0, "center")
        go(state, "pay_cost", A("pay", c, RED))
        go(state, "cheer_search", A("cheer_to", RED, c))
        self.assertEqual(sorted(numbers(state, hm(state, c).attached)), sorted([RED, BLUE]))

    def test_combi_without_stage_cheers(self):
        """Q759：舞台上 0 張吶喊也能從吶喊牌組送 1 張。"""
        state = self.play(COMBI, {"deck": [SD] * 5, "cheer_deck": [BLUE, BLUE]})
        go(state, "cheer_search", A("cheer_to", BLUE, uid(state, 0, "center")))
        self.assertEqual(len(hm(state, uid(state, 0, "center")).attached), 1)

    def test_combi_playable_when_anything_changes(self):
        """10.7.2.3.7：用了場面完全不變才不能用。"""
        self.assertTrue(self.can_play(COMBI, {"deck": [], "cheer_deck": [BLUE]}))
        self.assertFalse(self.can_play(COMBI, {"deck": [], "cheer_deck": []}))

    # ---- みっころね24

    def mickor(self, die, deck):
        state = make_state({"center": LIZ_D, "hand": [MICKOR, SD], "deck": deck})
        state.rng = FixedDie(die)
        go(state, "main", A("support", MICKOR))
        return state

    def test_mickorone_searches_a_debut_on_3_5_6(self):
        for die in (3, 5, 6):
            state = self.mickor(die, [LIZ_1, LIZ_1, LIZ_1, LIZ_D, LIZ_2])
            self.assertEqual([a for a in legal_actions(state) if a.kind != "skip"], [A("choose_card", LIZ_D)])
            go(state, "search_deck", A("choose_card", LIZ_D))
            self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, LIZ_1, LIZ_1, LIZ_D]))

    def test_mickorone_draws_on_2_4_and_nothing_on_1(self):
        """Q253、Q272。"""
        for die, n in ((2, 4), (4, 4), (1, 3)):
            state = self.mickor(die, [LIZ_1, LIZ_1, LIZ_1, LIZ_D, LIZ_2])
            self.assertEqual((state.pending.kind, len(state.players[0].hand), state.dice), ("main", n, [die]))

    def test_mickorone_with_2_or_0_cards_left(self):
        """Q550：剛好 2 張可以用，擲什麼都不再發生事情；Q551：0 張不能用。"""
        state = self.mickor(3, [LIZ_1, LIZ_D])
        self.assertEqual((state.pending.kind, len(state.players[0].hand), state.dice), ("main", 3, [3]))
        self.assertFalse(self.can_play(MICKOR, {"deck": []}))

    # ---- ブヒー！

    def buhi(self, downed):
        state = make_state({"center": LIZ_D, "back": [SD], "hand": [BUHI, SD], "deck": [SD] * 8})
        for turn, n in downed:
            state.players[0].down_turns.append(turn)
            state.players[0].down_cards.append((turn, n))
        go(state, "main", A("support", BUHI))
        return state

    def test_buhi_only_draws_2_without_a_down(self):
        own = self._opp_turn() - 1  # 自己的回合被擊倒的不算
        for downed in ([], [(own, LIZ_D)]):
            state = self.buhi(downed)
            self.assertEqual((state.pending.kind, len(state.players[0].hand), state.turn_effects), ("main", 3, []))

    def test_buhi_gives_20_after_a_down(self):
        state = self.buhi([(self._opp_turn(), LIZ_D)])
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back")))
        self.assertEqual(F.arts_other_bonus(state, state.players[0].back[0]), 20)
        self.assertEqual(len(state.players[0].hand), 3)

    def test_buhi_draws_2_more_for_laplus(self):
        laplus = dataclasses.replace(card_db()[SD], name="ラプラス・ダークネス")
        with mock.patch.dict(card_db(), {SD: laplus}):
            state = self.buhi([(self._opp_turn(), SD)])
            go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back")))
            self.assertEqual(len(state.players[0].hand), 5)

    def _opp_turn(self):
        state = make_state({"center": LIZ_D})
        return max(t for t in range(1, state.turn) if state.turn_owners[t] == 1)

    def test_down_is_recorded_with_the_card(self):
        state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 4}, "collab": SD},
                        {"center": {"card": GIGI_1, "damage": 170}, "back": [SD]})
        use_arts(state)
        self.assertEqual(state.players[1].down_cards, [(state.players[1].down_turns[0], GIGI_1)])

    # ---- 爆発の魔法

    def test_explosion_hits_center_or_collab(self):
        state = self.play(BAKUHATSU, {}, {"center": LIZ_1, "collab": GIGI_1, "back": [SD]})
        c, k = uid(state, 1, "center"), uid(state, 1, "collab")
        self.assertEqual({a.args[0] for a in legal_actions(state)}, {c, k})
        go(state, "choose_holomem", A("choose_holomem", k))
        self.assertEqual(hm(state, k).damage, 20)

    def test_explosion_down_does_not_cost_life(self):
        state = self.play(BAKUHATSU, {}, {"center": {"card": LIZ_1, "damage": 160}, "back": [SD], "life": 5})
        self.assertEqual((state.players[1].center, len(state.players[1].life)), (None, 5))

    def test_explosion_once_per_turn_for_all_magic_events(self):
        """Q251：這回合所有 #魔法 活動都不能再用；下個回合可以。"""
        state = make_state({"center": LIZ_D, "hand": [BAKUHATSU, BAKUHATSU, SD]}, {"center": LIZ_1})
        go(state, "main", A("support", BAKUHATSU))
        self.assertEqual(acts(state, "support"), [])
        self.assertFalse(state.players[0].limited_done)
        state.turn += 1
        from holotcg.engine import main_actions
        self.assertIn(A("support", BAKUHATSU), main_actions(state))


class StoneAxe(unittest.TestCase):
    """hBP01-114 石の斧。"""

    def test_plus_20_and_10_self_damage_after_the_arts(self):
        """Q63：藝能傷害先做完，自己才受 10 傷害。"""
        state = perform({"center": {"card": LIZ_1, "cheers": [RED, AXE]}, "collab": SD}, {"center": GIGI_1})
        c, t = uid(state, 0, "center"), uid(state, 1, "center")
        use_arts(state)
        self.assertEqual((hm(state, t).damage, hm(state, c).damage), (60, 10))

    def test_self_damage_can_down_and_costs_life(self):
        """Q61、Q63：剩 10 HP 也打得出傷害，之後自己被擊倒、扣生命。"""
        state = perform({"center": {"card": LIZ_1, "cheers": [RED, AXE], "damage": 160}, "back": [SD]}, {"center": GIGI_1})
        t = uid(state, 1, "center")
        use_arts(state)
        self.assertEqual(hm(state, t).damage, 60)
        self.assertEqual(len(state.players[0].life), 4)

    def test_bonus_is_not_added_to_special_damage(self):
        """Q105。"""
        state = perform({"center": {"card": MOONA_BUZZ91, "cheers": [BLUE] * 3 + [AXE]}, "collab": SD},
                        {"center": LIZ_1, "back": [GIGI_1]})
        c, b = uid(state, 1, "center"), uid(state, 1, "back")
        use_arts(state, 1)
        go(state, "pay_cost", A("pay_cheers", (BLUE,)))
        self.assertEqual((hm(state, c).damage, hm(state, b).damage), (100, 30))

    def test_one_tool_per_member(self):
        state = make_state({"center": {"card": LIZ_D, "cheers": [AXE]}, "back": [SD], "hand": [AXE, SD]})
        self.assertEqual(acts(state, "support"), [A("support", AXE, uid(state, 0, "back"))])

    def heal(self, name, level="first", damage=50, times=1, player=0):
        c = dataclasses.replace(card_db()[LIZ_1], name=name, bloom_level=level)
        with mock.patch.dict(card_db(), {LIZ_1: c}):
            state = make_state({"center": {"card": LIZ_1, "cheers": [AXE], "damage": damage}, "deck": [SD] * 5,
                                "hand": [SD]})
            from holotcg.engine import push, run
            me = uid(state, 0, "center")
            for _ in range(times):
                state.pending = None
                push(state, "check")
                push(state, "effect", eid="hBP07-066:collab", player=player, uid=me, src=None, v={"h": me},
                     ops=[("heal", {"var": "h", "amount": 20})])
                run(state)
            return len(state.players[0].hand) - 1

    def test_aki_draws_when_healed(self):
        """Q225：1st 以上的アキ・ローゼンタール 被自己的能力回復時抽 1 張，每回合 1 次。"""
        aki = "アキ・ローゼンタール"
        self.assertEqual(self.heal(aki), 1)
        self.assertEqual(self.heal(aki, times=2), 1)
        self.assertEqual(self.heal(aki, level="debut"), 0)
        self.assertEqual(self.heal("別人"), 0)
        self.assertEqual(self.heal(aki, damage=0), 0)  # 沒有傷害可以回復
        self.assertEqual(self.heal(aki, player=1), 0)  # 對手的能力不算


class StaffAndItems(unittest.TestCase):
    def miore(self, downed=True, life=3, archive=(BLUE,), **kw):
        state = board({"hand": [MIORE, SD], "center": LIZ_D, "back": [LIZ_1], "life": life, "archive": list(archive), **kw},
                      turns_taken=(2, 1))  # 第 3 回合；第 2 回合是對手的
        if downed:
            state.players[0].down_turns.append(state.turn - 1)
        refresh(state)
        return state

    def test_miore_draws_2_then_sends_a_cheer_from_the_archive(self):
        state = self.miore()
        go(state, "main", A("support", MIORE))
        self.assertEqual(len(state.players[0].hand), 3)
        b = uid(state, 0, "back")
        go(state, "send_cheer", A("send_cheer", b))
        self.assertEqual(numbers(state, hm(state, b).attached), [BLUE])

    def test_miore_second_half_needs_a_down_and_less_life(self):
        for kw in ({"downed": False}, {"life": 5}, {"archive": ()}):
            with self.subTest(**kw):
                state = self.miore(**kw)
                go(state, "main", A("support", MIORE))
                self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", 3))

    def test_miore_playable_only_when_something_changes(self):
        """10.7.2.3.7：牌組 0 張時，後半做得到才能用。"""
        self.assertIn(A("support", MIORE), legal_actions(self.miore(deck=[])))
        self.assertNotIn(A("support", MIORE), legal_actions(self.miore(deck=[], downed=False)))
        self.assertNotIn(A("support", MIORE), legal_actions(self.miore(deck=[], archive=())))

    def test_creator_pc_places_from_deck_then_archive(self):
        state = board({"hand": [CREATOR_PC, SD], "center": LIZ_D, "deck": [D39, D38, LIZ_1], "archive": [D38, K40]})
        go(state, "main", A("support", CREATOR_PC))
        self.assertEqual(firsts(state), {D39})  # 只有「何枚でも入れられる」的 Debut
        go(state, "search_deck", A("choose_card", D39))
        self.assertEqual([state.card_number[h.top] for h in state.players[0].back], [D39, D38])

    def test_creator_pc_deck_part_can_be_skipped(self):
        """Q677：不從牌組出，也能從存檔區出。"""
        state = board({"hand": [CREATOR_PC, SD], "center": LIZ_D, "deck": [D39, SD], "archive": [D38]})
        go(state, "main", A("support", CREATOR_PC))
        go(state, "search_deck", A("skip"))
        self.assertEqual([state.card_number[h.top] for h in state.players[0].back], [D38])

    def test_creator_pc_playable(self):
        def can(**kw):
            state = board({"hand": [CREATOR_PC, SD], "center": LIZ_D, **kw})
            return A("support", CREATOR_PC) in legal_actions(state)
        self.assertTrue(can())
        self.assertTrue(can(deck=[], archive=[D38]))
        self.assertFalse(can(deck=[], archive=[K40]))
        self.assertFalse(can(back=[SD] * 5))  # 舞台滿 6 人（Q115）

    def test_creator_pc_stops_when_the_stage_is_full(self):
        state = board({"hand": [CREATOR_PC, SD], "center": LIZ_D, "back": [SD] * 4, "deck": [D39], "archive": [D38]})
        go(state, "main", A("support", CREATOR_PC))
        go(state, "search_deck", A("choose_card", D39))
        self.assertEqual((state.players[0].stage_count(), numbers(state, state.players[0].archive)), (6, [D38, CREATOR_PC]))

    def test_stellar_hits_a_non_debut_back_once_per_turn(self):
        state = board({"hand": [STELLAR, STELLAR, SD], "center": LIZ_D}, {"center": LIZ_1, "back": [SD, LIZ_1, LIZ_1]})
        go(state, "main", A("support", STELLAR))
        b = [h.uid for h in state.players[1].back]
        self.assertEqual(firsts(state), {b[1], b[2]})
        go(state, "choose_holomem", A("choose_holomem", b[1]))
        self.assertEqual(hm(state, b[1]).damage, 20)
        self.assertNotIn(A("support", STELLAR), legal_actions(state))

    def test_stellar_needs_a_non_debut_back(self):
        """Q637：只有 Debut 不能用；Q766：也當作 2nd 的 Debut 還是 Debut，不能選。"""
        state = board({"hand": [STELLAR, SD], "center": LIZ_D}, {"center": LIZ_1, "back": [SD]})
        self.assertNotIn(A("support", STELLAR), legal_actions(state))
        state.turn_effects.append({"kind": "also_second", "uid": uid(state, 1, "back")})
        refresh(state)
        self.assertNotIn(A("support", STELLAR), legal_actions(state))

    def test_omurice_draws_1_and_heals_100(self):
        state = board({"hand": [OMURICE, SD], "center": {"card": LIZ_D, "damage": 120}, "back": [{"card": SD, "damage": 10}]})
        go(state, "main", A("support", OMURICE))
        c = uid(state, 0, "center")
        go(state, "choose_holomem", A("choose_holomem", c))
        self.assertEqual((hm(state, c).damage, len(state.players[0].hand)), (20, 2))

    def test_archive_pc_returns_1_to_3_members_then_draws_2(self):
        state = board({"hand": [ARCHIVE_PC, SD], "center": LIZ_D, "archive": [LIZ_1, LIZ_D, SD, SD, BLUE, SUPPORT_ANY]})
        go(state, "main", A("support", ARCHIVE_PC))
        self.assertNotIn(A("skip"), legal_actions(state))  # 1 張以上
        self.assertEqual(firsts(state), {LIZ_1, LIZ_D, SD})
        go(state, "archive_to_deck", A("choose_card", LIZ_1))
        self.assertIn(A("skip"), legal_actions(state))
        go(state, "archive_to_deck", A("choose_card", SD))
        go(state, "archive_to_deck", A("choose_card", SD))
        player_state = state.players[0]
        self.assertEqual((len(player_state.deck), len(player_state.hand), state.pending.kind), (10 + 3 - 2, 3, "main"))
        self.assertEqual(sorted(numbers(state, player_state.archive)), sorted([LIZ_D, BLUE, SUPPORT_ANY, ARCHIVE_PC]))

    def test_archive_pc_playable(self):
        """Q606：存檔區沒有成員也能用（洗牌、抽 2）；Q607：牌組 0 張、存檔區有成員也能用。"""
        state = board({"hand": [ARCHIVE_PC, SD], "center": LIZ_D, "archive": [BLUE]})
        go(state, "main", A("support", ARCHIVE_PC))
        self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", 3))
        state = board({"hand": [ARCHIVE_PC, SD], "center": LIZ_D, "archive": [LIZ_1], "deck": []})
        go(state, "main", A("support", ARCHIVE_PC))
        self.assertEqual(sorted(numbers(state, state.players[0].hand)), sorted([SD, LIZ_1]))
        state = board({"hand": [ARCHIVE_PC, SD], "center": LIZ_D, "archive": [BLUE], "deck": []})
        self.assertNotIn(A("support", ARCHIVE_PC), legal_actions(state))


class Events(unittest.TestCase):
    def test_tori_first_mode(self):
        state = board({"center": {"card": S12, "cheers": [WHITE]}, "back": [{"card": LIZ_1, "cheers": [RED]}],
                       "hand": [TORI, TORI, LIZ_1], "deck": [S9, S67, SD], "archive": [YELLOW]})
        play(state, TORI)
        self.assertEqual(len({describe(state, 0, a) for a in state.pending.options}), 2)
        go(state, "choose_mode", A("mode", True))  # #トリ 的吶喊只有 1 張，自動付
        self.assertEqual(attached(state, uid(state, 0, "center")), [])
        self.assertEqual(attached(state, uid(state, 0, "back")), [RED])
        go(state, "to_deck_bottom", A("to_deck_bottom", LIZ_1))
        self.assertEqual(hand(state), sorted([TORI, S9, S67]))
        self.assertEqual(numbers(state, state.players[0].deck), [SD, LIZ_1])
        self.assertNotIn(A("support", TORI), legal_actions(state))  # 每回合 1 次

    def test_tori_second_mode(self):
        state = board({"center": {"card": S12, "cheers": [WHITE]}, "back": [LIZ_1], "hand": [TORI, SD], "archive": [YELLOW]})
        play(state, TORI)
        go(state, "choose_mode", A("mode", False))
        self.assertEqual(attached(state, uid(state, 0, "center")), sorted([WHITE, YELLOW]))  # 只能給 #トリ

    def test_tori_only_modes_that_do_something(self):
        """10.7.2.3.7：場面不會變就不能用。"""
        for cheers, archive, member, ok in (([], [], S12, False), ([WHITE], [], S12, True), ([], [RED], S12, True),
                                            ([WHITE], [RED], LIZ_1, False)):
            with self.subTest(cheers=cheers, archive=archive, member=member):
                state = board({"center": {"card": member, "cheers": cheers}, "hand": [TORI, SD], "archive": archive})
                self.assertEqual(A("support", TORI) in legal_actions(state), ok)
        play(state := board({"center": S12, "hand": [TORI, SD], "archive": [RED]}), TORI)
        self.assertEqual(attached(state, uid(state, 0, "center")), [RED])  # 只剩一種能選，自動選

    def test_speed_needs_subaru_oshi_and_fewer_cheers(self):
        for oshi, mine, theirs, archive, ok in ((OSHI, 0, 1, 2, True), (OSHI, 1, 1, 2, False), (OSHI, 2, 1, 2, False),
                                                ("hBP09-004", 0, 1, 2, False), (OSHI, 0, 1, 0, False)):
            with self.subTest(oshi=oshi, mine=mine, theirs=theirs, archive=archive):
                state = board({"oshi": oshi, "center": {"card": S12, "cheers": [RED] * mine}, "hand": [SPEED, SD],
                               "archive": [WHITE] * archive}, {"center": {"card": LIZ_1, "cheers": [RED] * theirs}})
                self.assertEqual(A("support", SPEED) in legal_actions(state), ok)

    def test_speed_sends_2_cheers_to_one_member(self):
        for archive, want in (([WHITE, RED, S12], 2), ([WHITE], 1)):  # 不夠就有幾張送幾張（1.3.2）
            with self.subTest(archive=archive):
                state = board({"oshi": OSHI, "center": S12, "back": [LIZ_1], "hand": [SPEED, SD], "archive": archive},
                              {"center": {"card": LIZ_1, "cheers": [RED]}})
                play(state, SPEED)
                u = uid(state, 0, "back")
                go(state, "choose_holomem", A("choose_holomem", u))
                while state.pending.kind == "choose_cheer":
                    self.assertNotIn(A("skip"), state.pending.options)
                    apply(state, state.pending.options[0])
                self.assertEqual(len(attached(state, u)), want)

    def police(self, back=(LIZ_1, LIZ_2), oshi=OSHI, down=True, **opp):
        state = board({"oshi": oshi, "center": {"card": LIZ_1, "cheers": [RED] * 4}, "hand": [POLICE, SD]},
                      {"center": SD, "back": list(back), "hand": [SD], **opp}, turns_taken=(2, 1))
        if down:
            downed(state)
        return state

    def test_police_conditions(self):
        """推し是スバル、前一個對手回合自己有成員被擊倒、對手有後台。"""
        self.assertIn(A("support", POLICE), legal_actions(self.police()))
        for kw in ({"oshi": "hBP09-004"}, {"down": False}, {"back": ()}):
            with self.subTest(kw):
                self.assertNotIn(A("support", POLICE), legal_actions(self.police(**kw)))

    def to_opponents_main(self, state):
        for _ in range(60):
            if state.over or (state.turn_player == 1 and state.step in ("cheer", "main")):
                return
            d = state.pending
            end = [a for a in d.options if a.kind in ("end_main", "end_performance")]
            apply(state, (end or d.options)[0])
        self.fail("沒有走到對手的回合")

    def test_police_rests_and_skips_one_reset(self):
        state = self.police()
        play(state, POLICE)
        u, other = uid(state, 1, "back", 0), uid(state, 1, "back", 1)
        hm(state, other).rested = True
        go(state, "choose_holomem", A("choose_holomem", u))
        self.assertTrue(hm(state, u).rested)
        self.to_opponents_main(state)
        self.assertTrue(hm(state, u).rested)
        self.assertFalse(hm(state, other).rested)
        self.assertNotIn(A("collab", u), legal_actions(state))
        for _ in range(200):  # 再下一個對手回合就恢復
            if state.over or (state.turn_player == 1 and state.turn >= 6 and state.step in ("cheer", "main")):
                break
            end = [a for a in state.pending.options if a.kind in ("end_main", "end_performance")]
            apply(state, (end or state.pending.options)[0])
        self.assertFalse(state.over)
        self.assertFalse(hm(state, u).rested)

    def test_police_member_moved_to_the_center_stays_rested(self):
        """Q738：後台只有 1 人，中心被擊倒後補上中心，仍然休息。"""
        state = self.police(back=(LIZ_1,), center={"card": SD, "damage": 100})
        play(state, POLICE)
        u = uid(state, 1, "back")
        go(state, "main", A("end_main"))
        apply(state, next(a for a in legal_actions(state) if a.kind == "arts"))
        self.to_opponents_main(state)
        self.assertEqual(state.players[1].center.uid, u)
        self.assertTrue(state.players[1].center.rested)

    def test_police_can_choose_a_rested_member(self):
        """Q760。"""
        state = self.police(back=({"card": LIZ_1, "rested": True}, LIZ_2))
        play(state, POLICE)
        u = uid(state, 1, "back", 0)
        go(state, "choose_holomem", A("choose_holomem", u))
        self.to_opponents_main(state)
        self.assertTrue(hm(state, u).rested)

    def ramduck(self, archive=(RED, WHITE), **p0):
        return board({"hand": [RAMDUCK, SD], "archive": list(archive), **p0}, first_player=1)

    def test_ramduck_sends_one_cheer_each_and_plus_20(self):
        state = self.ramduck(center=WATAME, back=[S12, SD])
        play(state, RAMDUCK)
        go(state, "cheer_from_archive", A("cheer_to", WHITE, uid(state, 0, "center")))
        w, s, other = uid(state, 0, "center"), uid(state, 0, "back", 0), uid(state, 0, "back", 1)
        self.assertEqual((attached(state, w), attached(state, s), attached(state, other)), ([WHITE], [RED], []))
        self.assertEqual([F.arts_other_bonus(state, hm(state, u)) for u in (w, s, other)], [20, 20, 0])

    def test_ramduck_one_lambduck_counts_once(self):
        """Q535：同一張ラムダック不能選兩次；只有一位時只送 1 張（10.7.2.3.3）。"""
        state = self.ramduck(center=LAMBDUCK, back=[SD], archive=(RED, RED))
        play(state, RAMDUCK)
        u = uid(state, 0, "center")
        self.assertEqual((attached(state, u), F.arts_other_bonus(state, hm(state, u))), ([RED], 20))

    def test_ramduck_must_leave_someone_for_the_other_name(self):
        """10.7.2.3.1：能選到兩位就一定要選兩位。場上是ラムダック和わため時，わため只能選わため。"""
        state = self.ramduck(center=LAMBDUCK, back=[WATAME], archive=(RED, RED))
        play(state, RAMDUCK)
        while state.pending.kind != "main":
            apply(state, state.pending.options[0])
        self.assertEqual([len(attached(state, h.uid)) for h in state.players[0].holomems()], [1, 1])

    def test_ramduck_without_either_member_or_cheers(self):
        self.assertNotIn(A("support", RAMDUCK), legal_actions(self.ramduck(center=LIZ_1)))
        state = self.ramduck(center=S12, archive=())  # 沒有吶喊也有 +20
        play(state, RAMDUCK)
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 20)

    def test_ring_rolls_3_or_more(self):
        for die, sent in ((2, 0), (3, 1), (6, 1)):
            with self.subTest(die=die):
                state = board({"center": SD, "hand": [RING, SD], "archive": [RED]})
                state.rng = FixedDie(die)
                play(state, RING)
                self.assertEqual(len(attached(state, uid(state, 0, "center"))), sent)
                self.assertEqual(state.dice, [die])

    def test_ring_needs_a_cheer_in_the_archive(self):
        """Q554。"""
        self.assertNotIn(A("support", RING), legal_actions(board({"center": SD, "hand": [RING, SD], "archive": [S12]})))


class Sparkling(unittest.TestCase):
    def test_arts_plus_20(self):
        state = perform({"center": {"card": LIZ_1, "cheers": [RED, SPARK]}}, {"center": LIZ_2})
        arts(state)
        self.assertEqual(state.players[1].center.damage, 60)

    def test_holder_without_osake_takes_10_more(self):
        for member, dmg in ((LIZ_1, 50), (AKI_2, 40)):
            with self.subTest(member=member):
                state = perform({"center": {"card": LIZ_1, "cheers": [RED]}}, {"center": {"card": member, "cheers": [SPARK]}})
                obs = observe(state, 0)
                self.assertEqual(est_damage(obs, obs["you"]["stage"]["center"], 0, obs["opponent"]["stage"]["center"]), dmg)
                arts(state)
                self.assertEqual(state.players[1].center.damage, dmg)

    def test_special_damage_too(self):
        """和 hBP01-126 座員相同的寫法：Q206 特殊傷害也 +10。"""
        state = board({"oshi": "hBP09-004", "holopower": [SD] * 2, "center": {"card": KAELA_D, "cheers": [SWORD]},
                       "back": [{"card": KAELA_D, "cheers": [SWORD]}]}, {"center": {"card": LIZ_1, "cheers": [SPARK]}})
        apply(state, A("oshi_skill", "oshi"))
        while state.pending and state.pending.kind == "archive_tool":
            apply(state, state.pending.options[0])
        self.assertEqual(state.players[1].center.damage, 110)

    def test_no_damage_stays_zero(self):
        """沒有受到傷害就沒有 +10（5.22.2）。"""
        d = {"kind": "special", "amount": 0}
        state = board({"center": {"card": LIZ_1, "cheers": [SPARK]}})
        d["target"] = uid(state, 0, "center")
        F.reduce_damage(state, 0, d)
        self.assertEqual(d["amount"], 0)


if __name__ == "__main__":
    unittest.main()
