"""熱千めら的卡片效果。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import random
import unittest

from effect_helpers import acts, arts, board, go, hm, perform
from helpers import BLUE, LIZ_1, LIZ_D, PURPLE, RED, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.cards import card_db, deck_lists
from holotcg.engine import GameDeck, apply, legal_actions, new_game, record, replay
from holotcg.human import copies
from holotcg.validate import check_invariants
from holotcg.view import observe

SD, M69, M70, M71, OM, CLAP = "hBP04-050", "hBP10-069", "hBP10-070", "hBP10-071", "hSD21-001", "hSD21-008"
M2, M3, M4, M5, M6, M7 = "hSD21-002", "hSD21-003", "hSD21-004", "hSD21-005", "hSD21-006", "hSD21-007"
GURU, OR, R20, R33, R46, R47 = "hSD20-013", "hBP10-004", "hBP04-020", "hBP06-033", "hBP10-046", "hBP10-047"
R48, R49, R50, R51, R52, ART = "hBP10-048", "hBP10-049", "hBP10-050", "hBP10-051", "hBP10-052", "hBP10-094"
COLLAB_PC, MUSEUM, REGLOSS, SHIMEJI = "hBP09-090", "hBP10-093", "hBP08-101", "hBP06-087"


def hp_of_card(n):
    return int(card_db()[n].hp)


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def arch(state, p=0):
    return sorted(numbers(state, state.players[p].archive))


def attached(state, u):
    return sorted(numbers(state, hm(state, u).attached))


def play(state, n):
    go(state, "main", A("support", n))


def collab(state):
    go(state, "main", A("collab", uid(state, 0, "back")))


def bloomed(card, under, **kw):
    """手上的 card 疊到中心的 under（Bloom 效果用）。"""
    kw.setdefault("hand", [SD])
    state = board({"center": under, **kw, "hand": [card, *kw["hand"]]})
    go(state, "main", A("bloom", card, uid(state, 0, "center")))
    return state


def hit(target, power_card=LIZ_1, cheers=(RED,), other=None, **kw):
    """對手回合：對手中心的 LIZ_1 用 40 點藝能打自己（玩家 0）的中心。回傳用完藝能的場面。"""
    state = board({"center": target, "collab": SD, "back": [SD], **kw},  # 雙方都有聯動：打完還停在表演步驟
                  {"center": {"card": power_card, "cheers": list(cheers)}, "collab": {"card": LIZ_1, "cheers": [RED]},
                   **(other or {})}, turn_player=1, at="performance")
    apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
    return state


class Mela(unittest.TestCase):
    def test_data(self):
        self.assertIn(R20, F.VANILLA)
        for n in (OM, M69, M70, M71, M2, M3, M4, M5, M6, M7, CLAP, GURU, OR, R20, R33, R46, R47, R48, R49, R50, R51,
                  R52, SHIMEJI, REGLOSS, COLLAB_PC, MUSEUM, ART):
            self.assertIn(n, F.PLAYABLE_CARDS)

    def test_oshi_stage_draws_then_archives_when_center_is_mela(self):
        state = board({"oshi": OM, "center": M2, "back": [SD], "hand": [LIZ_D], "deck": [SD, M7, SD]})
        collab(state)
        go(state, "archive_hand", A("choose_card", LIZ_D))
        self.assertEqual((hand(state), arch(state)), ([M7], [LIZ_D]))
        state = board({"oshi": OM, "center": SD, "back": [M2], "hand": [LIZ_D], "deck": [SD, M7, SD]})
        collab(state)
        self.assertEqual((state.pending.kind, hand(state)), ("main", [LIZ_D]))

    def test_oshi_stage_and_collab_effect_in_any_order_q754(self):
        state = board({"oshi": OM, "center": M2, "back": [M3], "hand": [LIZ_D], "deck": [SD, M7, M4, SD]},
                      first_player=1, turns_taken=(1, 1))
        collab(state)
        self.assertEqual(state.pending.kind, "trigger_order")
        self.assertEqual({a.args[0] for a in state.pending.options}, {f"{OM}:stage", f"{M3}:collab"})

    def bless(self, archive, power, target="center"):
        state = board({"oshi": OM, "center": M7, "back": [LIZ_1], "hand": [SD], "archive": archive, "holopower": power})
        go(state, "main", A("oshi_skill", "oshi"))
        u = uid(state, 0, target)
        go(state, "choose_holomem", A("choose_holomem", u))
        return state, hm(state, u)

    def test_oshi_skill_counts_the_paid_holopower_q755_q756_q768(self):
        for archive, power, plus in (([], [SD, SD], 0), ([], [M2, M4], 20), ([M7, M70, SD], [M2, SD], 20)):
            with self.subTest(archive=archive, power=power):  # M70 沒有ギフト
                state, h = self.bless(archive, power)
                self.assertEqual(F.arts_other_bonus(state, h), plus)
                self.assertEqual(F.arts_cost(state, h, 0), ("purple",))  # 0 張也減無色（Q768）
                self.assertEqual([list(c) for c in observe(state, 0)["you"]["stage"]["center"]["costs"]["arts"]], [["purple"]])

    def test_oshi_skill_on_another_member_does_not_cut_the_cost(self):
        state, h = self.bless([M2], [SD, SD], "back")
        self.assertEqual(F.arts_other_bonus(state, h), 10)
        self.assertEqual(F.arts_cost(state, h, 0), card_db()[LIZ_1].arts[0].cheers)

    def test_cost_returns_to_normal_next_turn(self):
        state, h = self.bless([], [SD, SD])
        go(state, "main", A("end_main"))
        while state.turn_player == 0:
            apply(state, legal_actions(state)[-1])
        self.assertEqual(F.arts_cost(state, h, 0), ("purple", "colorless"))
        self.assertNotIn("costs", observe(state, 0)["you"]["stage"]["center"])

    def test_69_draws_once_per_turn_when_it_takes_arts_damage(self):
        state = hit(M69, hand=[])
        self.assertEqual((state.players[0].center.damage, len(state.players[0].hand)), (40, 1))
        apply(state, A("arts", uid(state, 1, "collab"), 0, uid(state, 0, "center")))
        self.assertEqual((state.turn_player, len(state.players[0].hand)), (0, 2))  # 第二下沒抽；多的 1 張是輪到自己時抽的

    def test_69_draws_even_when_downed(self):  # 10.7.2.5.3、Q290：被擊倒也已經誘發
        state = hit({"card": M69, "damage": 100}, hand=[])
        self.assertIsNone(state.players[0].center)
        self.assertEqual(state.pending.kind, "send_cheer")  # 先處理完擊倒（生命的吶喊），再處理待機中的ギフト
        apply(state, legal_actions(state)[0])
        self.assertEqual(len(state.players[0].hand), 1)

    def test_70_bloom_archives_up_to_3_members_with_gift(self):
        state = bloomed(M70, M2, deck=[SD, M2, M4, M7, M70, M69])
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {M2, M4, M7, M69})  # M70 只有 Bloom 效果
        for n in (M2, M4, M7):
            go(state, "search_deck", A("choose_card", n))
        self.assertEqual((arch(state), state.pending.kind), (sorted([M2, M4, M7]), "main"))
        self.assertEqual(sorted(numbers(state, state.players[0].deck)), sorted([SD, M70, M69]))
        state = bloomed(M70, M2, deck=[M2, M4])
        go(state, "search_deck", A("choose_card", M2))
        go(state, "search_deck", A("skip"))
        self.assertEqual(arch(state), [M2])

    def test_70_arts_draws_with_4_gift_members_in_archive(self):
        for n, drawn in ((3, 0), (4, 1)):
            state = perform({"center": {"card": M70, "cheers": [PURPLE]}, "hand": [], "archive": [M2] * n + [M70, SD]})
            arts(state)
            self.assertEqual((len(state.players[0].hand), state.players[1].center.damage), (drawn, 30))

    def test_71_gift_returns_a_mela_already_in_the_archive_q797(self):
        state = hit({"stack": [M2, M4, M71], "damage": 200}, hand=[], archive=[M7, SD])
        self.assertEqual(set(state.pending.options), {A("choose_card", M7), A("skip")})  # 被擊倒的自己還在舞台
        go(state, "archive_to_hand", A("choose_card", M7))
        self.assertEqual(hand(state), [M7])
        self.assertEqual(arch(state), sorted([SD, M2, M4, M71]))

    def life_arts(self, archive):
        state = perform({"center": {"card": M71, "cheers": [PURPLE, RED, RED]}, "archive": archive},
                        {"center": {"card": LIZ_1}, "back": [LIZ_D]})
        arts(state)
        return state

    def test_71_arts_needs_exactly_20_q815(self):
        state = self.life_arts([M2] * 19 + [M70, SD])
        self.assertNotEqual(state.pending.kind, "pay_cost")
        self.assertEqual(len(state.players[1].life), 5)

    def test_71_arts_returns_20_and_takes_a_life(self):
        state = self.life_arts([M2] * 20 + [SD])
        go(state, "pay_cost", A("yes"))
        self.assertEqual(arch(state), [SD])
        self.assertEqual(len(state.players[1].life), 4)
        self.assertEqual(numbers(state, state.players[0].deck).count(M2), 20)
        self.assertEqual(state.players[1].center.damage, 150)
        state = self.life_arts([M2] * 20)
        go(state, "pay_cost", A("no"))
        self.assertEqual((len(arch(state)), len(state.players[1].life)), (20, 5))

    def test_71_arts_with_more_than_20_choose_what_stays(self):
        state = self.life_arts([M2] * 20 + [M7, M4])
        go(state, "pay_cost", A("yes"))
        go(state, "leave_in_archive", A("choose_card", M7))
        go(state, "leave_in_archive", A("choose_card", M4))
        self.assertEqual(arch(state), sorted([M7, M4]))
        check_invariants(state)

    def test_oshi_skill_stays_after_bloom(self):  # 5.14.3
        state = board({"oshi": OM, "center": M2, "back": [SD], "hand": [M4, SD], "archive": [M2], "holopower": [SD, SD]})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        go(state, "main", A("bloom", M4, uid(state, 0, "center")))
        h = state.players[0].center
        self.assertEqual((F.arts_other_bonus(state, h), sum(e["kind"] == "colorless_minus" and e["uid"] == h.uid
                                                          for e in state.turn_effects)), (10, 1))

    def test_clappers_also_with_special_damage_q207(self):
        state = board({"center": SD, "back": [{"card": M5, "cheers": [CLAP]}], "hand": [LIZ_D], "archive": [M2] * 3},
                      {"center": {"card": LIZ_1, "damage": hp_of_card(LIZ_1) - 10}, "back": [SD]})
        collab(state)
        while state.pending.kind != "archive_hand":
            apply(state, legal_actions(state)[0])
        go(state, "archive_hand", A("choose_card", LIZ_D))

    def test_page_shows_how_many_copies_there_are(self):
        state = board({"center": SD, "back": [M3], "deck": [SD, M7, M7, M7, M4, M4], "hand": [SD]}, first_player=1, turns_taken=(1, 1))
        collab(state)
        go(state, "search_deck", A("choose_card", M7))
        self.assertEqual({a.args[0]: copies(state, state.pending, a) for a in state.pending.options if a.args}, {M7: 2, M4: 2})
        go(state, "search_deck", A("choose_card", M4))
        self.assertEqual({a.args[0]: copies(state, state.pending, a) for a in state.pending.options if a.args}, {M7: 1, M4: 1})
        state = board({"oshi": OR, "center": SD, "collab": R46, "hand": [SD], "archive": [R20] * 3, "holopower": [R20, ART, R52]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(copies(state, state.pending, A("choose_card", R20)), 1)
        state = self.life_arts([M2] * 20 + [M4])
        go(state, "pay_cost", A("yes"))
        self.assertEqual(copies(state, state.pending, A("choose_card", M2)), 20)

    def test_2_and_4_reduce_arts_damage_only(self):
        for card, left in ((M2, 30), (M4, 20)):
            state = hit(card)
            self.assertEqual(state.players[0].center.damage, left)
        # 特殊傷害不減
        state = perform({"center": {"card": "hBP09-010", "cheers": []}}, {"center": M4})
        from holotcg.engine import push, run
        state.pending = None
        push(state, "damage", target=uid(state, 1, "center"), amount=30, kind="special", src_player=0, src_uid=None)
        run(state)
        self.assertEqual(state.players[1].center.damage, 30)

    def test_3_collab_takes_one_and_archives_the_other(self):
        kw = dict(first_player=1, turns_taken=(1, 1))
        state = board({"center": SD, "back": [M3], "deck": [SD, M7, M4, M70, SD], "hand": [SD]}, **kw)
        collab(state)
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {M7, M4})
        go(state, "search_deck", A("choose_card", M7))
        go(state, "search_deck", A("choose_card", M4))
        go(state, "look_pick", A("choose_card", M4))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, M4]), [M7]))
        state = board({"center": SD, "back": [M3], "deck": [SD, M7, SD], "hand": [SD]}, **kw)  # 只有 1 張：加入手牌
        collab(state)
        go(state, "search_deck", A("choose_card", M7))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, M7]), []))
        state = board({"center": SD, "back": [M3], "deck": [SD, M7, M4], "hand": [SD]})
        collab(state)
        self.assertEqual(state.pending.kind, "main")

    def test_4_arts_draws_and_archives(self):
        state = perform({"center": {"card": M4, "cheers": [PURPLE]}, "hand": [LIZ_D], "deck": [M7]})
        arts(state)
        go(state, "archive_hand", A("choose_card", LIZ_D))
        self.assertEqual((hand(state), arch(state), state.players[1].center.damage), ([M7], [LIZ_D], 30))

    def test_5_collab(self):
        for n, dmg in ((2, 0), (3, 20)):
            state = board({"center": SD, "back": [M5], "hand": [SD], "archive": [M2] * n},
                          {"center": LIZ_1, "collab": LIZ_1, "back": [LIZ_1]})
            collab(state)
            if n == 3:
                self.assertEqual(len(state.pending.options), 2)
                go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "collab")))
            self.assertEqual(state.players[1].collab.damage, dmg)

    def test_6_gift_moves_up_to_2_cheers_when_downed(self):
        state = hit({"card": M6, "damage": 150, "cheers": [PURPLE, RED, BLUE]}, back=[SD, LIZ_D])
        c, b0, b1 = uid(state, 0, "center"), uid(state, 0, "back", 0), uid(state, 0, "back", 1)
        self.assertIn(A("skip"), state.pending.options)
        go(state, "move_cheer", A("move_cheer", c, PURPLE, b0))
        go(state, "move_cheer", A("move_cheer", c, BLUE, b1))
        self.assertEqual((attached(state, b0), attached(state, b1)), ([PURPLE], [BLUE]))
        self.assertEqual(arch(state), sorted([M6, RED]))

    def test_7_gift_draws_2_and_arts_bonus(self):
        state = hit({"card": M7, "damage": 200}, hand=[])
        self.assertEqual(len(state.players[0].hand), 2)
        for n, dmg in ((2, 100), (3, 150)):
            state = perform({"center": {"card": M7, "cheers": [PURPLE, RED]}, "archive": [M2] * n + [M70]},
                            {"center": LIZ_1})
            me = observe(state, 0)
            self.assertEqual(est_damage(me, me["you"]["stage"]["center"], 0, me["opponent"]["stage"]["center"]), dmg)
            arts(state)
            self.assertEqual(state.players[1].center.damage, dmg)

    def test_clappers(self):
        """アーツ+20；1st 以上的めら擊倒對手成員時抽 1 棄 1。付給別人沒有效果，Debut 只有 +20。"""
        for card, plus, asks in ((M4, 20, True), (M2, 20, False), (LIZ_1, 0, False)):
            with self.subTest(card=card):
                state = perform({"center": {"card": card, "cheers": [PURPLE, RED, CLAP]}, "hand": [LIZ_D], "deck": [M7, SD]},
                                {"center": {"card": LIZ_D, "damage": 130}, "back": [SD]})
                self.assertEqual(F.arts_other_bonus(state, state.players[0].center), plus)
                arts(state)
                kinds = 0
                while state.pending and state.pending.kind == "archive_hand":
                    apply(state, state.pending.options[0])
                    kinds += 1
                self.assertEqual(kinds, (2 if card == M4 else 1) if asks else 0)  # M4 的藝能本身也要棄 1

    def test_est_damage_reads_reductions_and_tools(self):
        state = perform({"center": {"card": M2, "cheers": [RED, CLAP]}}, {"center": M4})
        o = observe(state, 0)
        self.assertEqual(est_damage(o, o["you"]["stage"]["center"], 0, o["opponent"]["stage"]["center"]), 20)
        arts(state)
        self.assertEqual(state.players[1].center.damage, 20)

    def test_guruguru(self):
        """強制換對手的中心和後台；猜拳贏了抽 3。成員不全是 #アソビ★まわり隊！就不能用。"""
        drawn = set()
        for seed in range(12):
            state = board({"center": M2, "hand": [GURU, SD], "deck": [M7] * 5}, {"center": LIZ_1, "back": [LIZ_D, SD]}, seed=seed)
            t = uid(state, 1, "back", 1)
            play(state, GURU)
            go(state, "choose_holomem", A("choose_holomem", t))
            self.assertEqual(state.players[1].center.uid, t)
            drawn.add(len(state.players[0].hand) - 1)
        self.assertEqual(drawn, {0, 3})
        state = board({"center": M2, "back": [SD], "hand": [GURU, SD]}, {"center": LIZ_1, "back": [LIZ_D]})
        self.assertEqual(acts(state, "support"), [])


class GamesWithRaden(unittest.TestCase):
    def test_random_games_with_the_two_decks(self):
        """兩副入賞牌組隨機對打：不當機、不違規、紀錄能重現。"""
        lists = {k: GameDeck(d["oshi_choices"][0], d["main"], d["cheer"]) for k, d in deck_lists().items() if k in ("raden", "mela")}
        for g in range(8):
            a, b = [("raden", "mela"), ("mela", "raden"), ("raden", "raden"), ("mela", "mela")][g % 4]
            state, r = new_game(lists[a], lists[b], seed=g), random.Random(g)
            while not state.over:
                for p in (0, 1):
                    observe(state, p)
                apply(state, r.choice(legal_actions(state)))
                check_invariants(state)
            again = replay(record(state, lists[a], lists[b]))
            self.assertEqual((again.result, again.players), (state.result, state.players))


if __name__ == "__main__":
    unittest.main()
