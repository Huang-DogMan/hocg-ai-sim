"""天音かなた、獅白ぼたん的卡片效果，和她們用的支援卡。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import FixedDie, acts, arts, board, drain, go, hm, perform
from helpers import BLUE, LIZ_1, LIZ_D, RED, SHIORI_BUZZ, SHIORI_D, SPOT, SUPPORT, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.cards import card_db
from holotcg.deckbuild import max_copies
from holotcg.engine import apply, legal_actions, max_hp_of
from holotcg.view import observe

SD, WHITE, OB, OK, B16, B19 = "hBP04-050", "hY01-001", "hBP10-001", "hBP01-001", "hBP03-016", "hBP03-019"
B20, B10, B11, B12, B13, B7 = "hBP03-020", "hBP10-010", "hBP10-011", "hBP10-012", "hBP10-013", "hBP10-007"
B8, B9, BATTLE_PC, CUP, PAD, TWO_PC = "hBP10-008", "hBP10-009", "hBP10-085", "hBP10-092", "hBP10-099", "hBP04-089"
WATAME_D, BIG = "hBP07-008", "hSD12-006"
LIZ_HP = 170


def w(card, *more, **kw):
    return {"card": card, "cheers": [WHITE, WHITE, *more], **kw}


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def dmg(state, pos="center"):
    return getattr(state.players[1], pos).damage


def again(state, art=0, target="center", pos="center"):
    go(state, "arts_again", A("arts", uid(state, 0, pos), art, uid(state, 1, target)))


class Kanata(unittest.TestCase):
    def test_all_cards_are_playable(self):
        for n in (OK, OB, B16, B19, B20, B7, B8, B9, B10, B11, B12, B13, TWO_PC, BATTLE_PC, CUP, PAD):
            self.assertIn(n, F.PLAYABLE_CARDS)
        self.assertIn(B16, F.VANILLA)

    def test_oshi_sets_remaining_hp_to_50_q19(self):
        for damage in (0, LIZ_HP - 40):  # 40 以下也變成 50
            state = board({"oshi": OK, "center": SD, "holopower": [SD] * 3}, {"center": {"card": LIZ_1, "damage": damage}})
            go(state, "main", A("oshi_skill", "oshi"))
            c = state.players[1].center
            self.assertEqual((max_hp_of(state, c) - c.damage, state.pending.kind), (50, "main"))

    def test_oshi_is_not_healing_q20(self):
        state = board({"oshi": OK, "center": SD, "holopower": [SD] * 3},
                      {"center": {"card": "hBP01-076" if "hBP01-076" in F.PLAYABLE_CARDS else LIZ_1, "damage": 130,
                                  "cheers": ["hBP01-114"]}})
        n = len(state.players[1].hand)
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(len(state.players[1].hand), n)

    def test_sp_gives_50_and_another_50_to_white(self):
        for card, plus in ((SD, 50), (B16, 50), (B9, 100)):
            state = board({"oshi": OK, "center": LIZ_1, "back": [card], "holopower": [SD] * 2})
            go(state, "main", A("oshi_skill", "sp"))
            u = uid(state, 0, "back")
            go(state, "choose_holomem", A("choose_holomem", u))
            self.assertEqual(F.arts_other_bonus(state, hm(state, u)), plus)


class OldKanata(unittest.TestCase):
    """hBP01-009、013、014：かなた自己的成員卡。"""

    KD, K1, K2 = "hBP01-009", "hBP01-013", "hBP01-014"

    def test_playable_and_debut_has_no_copy_limit(self):
        for n in (self.KD, self.K1, self.K2):
            self.assertIn(n, F.PLAYABLE_CARDS)
        self.assertEqual(max_copies(self.KD), 50)

    def test_debut_arts_only_targets_the_center(self):
        state = perform({"center": w(self.KD)}, {"center": LIZ_1, "collab": LIZ_1, "back": [SD]})
        self.assertEqual([a.args[2] for a in acts(state, "arts")], [uid(state, 1, "center")])

    def test_debut_arts_has_no_target_when_only_collab_can_be_chosen_q44(self):
        """Q44：選不到對象就不算用了藝能。這裡用 hBP05-010（中心是 #3期生 時只能打聯動）。"""
        state = perform({"center": w(self.KD), "collab": w(B16)}, {"center": "hSD07-010", "collab": "hBP05-010"})
        self.assertNotIn(uid(state, 0, "center"), [a.args[0] for a in acts(state, "arts")])

    def bloom(self, target):
        state = board({"center": SD, "back": [self.KD], "hand": [self.K1, SD]}, {"center": target, "back": [SD], "life": [RED] * 5})
        apply(state, next(a for a in acts(state, "bloom")))
        drain(state, "choose_holomem")
        return state

    def test_first_bloom_deals_30_to_center(self):
        self.assertEqual(dmg(self.bloom(LIZ_1)), 30)

    def test_first_bloom_down_never_costs_life_even_buzz_q47(self):
        for card, hp in ((LIZ_1, LIZ_HP), (SHIORI_BUZZ, card_db()[SHIORI_BUZZ].hp)):
            state = self.bloom({"card": card, "damage": hp - 10})
            self.assertEqual((len(state.players[1].life), state.players[1].life_damage), (5, 0))
            self.assertIn(card, numbers(state, state.players[1].archive))

    def test_second_collab_deals_50_and_down_costs_life_q48(self):
        for damage, life in ((0, 5), (LIZ_HP - 50, 4)):
            state = board({"center": SD, "back": [self.K2]}, {"center": {"card": LIZ_1, "damage": damage}, "back": [SD], "life": [RED] * 5})
            apply(state, next(a for a in acts(state, "collab")))
            drain(state, "choose_holomem")
            drain(state, "send_cheer")
            self.assertEqual(len(state.players[1].life), life)
            if not damage:
                self.assertEqual(dmg(state), 50)

    def test_second_arts_takes_one_more_life_when_50_over_q228(self):
        buzz = card_db()[SHIORI_BUZZ].hp
        for card, hp, left, lost in ((B16, card_db()[B16].hp, 60, 1), (B16, card_db()[B16].hp, 50, 2),
                                     (SHIORI_BUZZ, buzz, 60, 2), (SHIORI_BUZZ, buzz, 50, 3)):  # 100 傷害，剩 50 剛好超過 50
            state = perform({"center": w(self.K2, WHITE)}, {"center": {"card": card, "damage": hp - left}, "back": [SD], "life": [RED] * 5})
            arts(state)
            drain(state, "send_cheer")
            self.assertEqual(len(state.players[1].life), 5 - lost, (card, left))


class ArtsAgain(unittest.TestCase):
    """5.25：同じアーツをもう1回使える。"""

    def test_twice_and_no_third_time_q780_q783_q786(self):
        for card, each in ((B7, 10), (B11, 10), (B12, 20)):
            with self.subTest(card=card):
                state = perform({"center": w(card), "collab": w(B8)}, {"center": BIG})
                arts(state)
                self.assertEqual((dmg(state), state.pending.kind), (each, "arts_again"))
                again(state)
                self.assertEqual((dmg(state), state.pending.kind), (each * 2, "performance"))
                self.assertEqual({a.args[0] for a in acts(state, "arts")}, {uid(state, 0, "collab")})

    def test_the_second_may_hit_the_collab_q781_q784_q787(self):
        state = perform({"center": w(B11), "collab": w(B8)}, {"center": BIG, "collab": BIG})
        arts(state)
        again(state, target="collab")
        self.assertEqual((dmg(state), dmg(state, "collab")), (10, 10))

    def test_not_after_another_members_arts_q782_q785_q788(self):
        state = perform({"center": w(B11), "collab": w(B8)}, {"center": BIG})
        arts(state)
        self.assertEqual({a.args[0] for a in acts(state, "arts")}, {uid(state, 0, "center")})  # 這時只有自己能用
        go(state, "arts_again", A("skip"))
        self.assertEqual({a.args[0] for a in acts(state, "arts")}, {uid(state, 0, "collab")})

    def test_7_only_in_the_center(self):
        state = perform({"center": w(B9), "collab": w(B7)}, {"center": BIG})
        arts(state, pos="collab")
        self.assertEqual(state.pending.kind, "performance")

    def test_13_uses_the_other_arts_when_the_cost_is_paid(self):
        state = perform({"center": w(B13), "collab": w(B8)}, {"center": BIG})
        arts(state)
        self.assertEqual({a.args[1] for a in acts(state, "arts")}, {1})
        again(state, art=1)
        self.assertEqual((dmg(state), state.pending.kind), (20 + 100, "performance"))
        state = perform({"center": {"card": B13, "cheers": [WHITE]}, "collab": w(B8)}, {"center": BIG})
        arts(state)
        self.assertEqual(state.pending.kind, "performance")  # 5.25.1.1：費用不夠

    def test_13_starting_with_the_big_arts_does_not_repeat(self):
        state = perform({"center": w(B13), "collab": w(B8)}, {"center": BIG})
        arts(state, 1)
        self.assertEqual(state.pending.kind, "performance")

    def test_nobody_left_to_hit(self):
        state = perform({"center": w(B11), "collab": w(B8)}, {"center": {"card": LIZ_1, "damage": 165}, "back": [SD]})
        arts(state)
        self.assertNotEqual(state.pending.kind, "arts_again")


class Count(unittest.TestCase):
    """このターンに使うN回目のアーツ：自己這回合的藝能合計。"""

    def combo(self, oshi=OB, center=B13, **kw):
        state = perform({"oshi": oshi, "center": w(center), "collab": w(B12), "deck": [SD] * 5, "hand": [], **kw},
                        {"center": BIG, "collab": {"card": BIG}, "back": [LIZ_1, LIZ_1]})
        arts(state, pos="collab", target="collab")
        again(state, pos="collab", target="collab")
        self.assertEqual(dmg(state, "collab"), 40)
        return state

    def test_third_draws_and_fourth_hits_hard(self):
        state = self.combo()
        self.assertEqual(hand(state), [])
        arts(state)  # 第 3 個
        self.assertEqual((dmg(state), len(state.players[0].hand), state.pending.kind), (20, 1, "arts_again"))  # 抽牌在「もう1回」之前（5.25.1）
        again(state, art=1)  # 第 4 個：100+70+30
        self.assertEqual((dmg(state), len(state.players[0].hand), len(state.players[0].holopower)), (20 + 200, 1, 1))

    def test_third_arts_bonus(self):
        state = self.combo()
        arts(state, 1)
        self.assertEqual((dmg(state), len(state.players[0].holopower)), (150, 0))
        state = self.combo(center=B9)
        arts(state)
        self.assertEqual(dmg(state), 70)

    def test_no_oshi_bonus_with_another_oshi_or_member(self):
        state = self.combo(oshi=OK)
        arts(state)
        again(state, art=1)
        self.assertEqual((dmg(state), hand(state)), (20 + 170, []))
        state = self.combo(center=LIZ_1)
        state.players[0].center.attached = state.players[0].center.attached[:1]
        arts(state)
        self.assertEqual((dmg(state), hand(state)), (40, []))  # 第 3 個不是獅白ぼたん用的

    def mixed(self, center=B13, **kw):
        """別的成員先用 1 個藝能，獅白ぼたん再用。"""
        state = perform({"oshi": OB, "center": w(center), "collab": w(LIZ_1), "deck": [SD] * 6, "hand": [], **kw},
                        {"center": BIG, "collab": BIG, "back": [LIZ_1, LIZ_1]})
        arts(state, pos="collab", target="collab")
        return state

    def test_oshi_counts_other_members_arts_too(self):
        """hBP10-001：別的成員用的也算，第 3 個由獅白ぼたん用就抽 1 張（比照 hBP09-101 的 Q745）。"""
        state = self.mixed()
        arts(state)  # 第 2 個
        self.assertEqual(hand(state), [])
        again(state, art=1)  # 第 3 個：100+50
        self.assertEqual((dmg(state), hand(state)), (20 + 150, [SD]))

    def test_estimate_with_another_member_first(self):
        state = self.mixed()
        arts(state)
        obs, t = observe(state, 0), state.players[1].center
        want, before = est_damage(obs, obs["you"]["stage"]["center"], 1, obs["opponent"]["stage"]["center"]), t.damage
        again(state, art=1)
        self.assertEqual(t.damage - before, want)

    def test_estimate_is_the_real_damage(self):
        for center in (B13, B9):
            state = self.combo(center=center)
            while state.pending and state.pending.kind in ("performance", "arts_again") and acts(state, "arts"):
                a = acts(state, "arts")[-1]
                obs = observe(state, 0)
                t = hm(state, a.args[2])
                target = next(m for m in (obs["opponent"]["stage"]["center"], obs["opponent"]["stage"]["collab"]) if m["uid"] == t.uid)
                want, before = est_damage(obs, obs["you"]["stage"]["center"], a.args[1], target), t.damage
                apply(state, a)
                self.assertEqual(t.damage - before, want)

    def test_count_starts_over_next_turn(self):
        state = self.combo()
        self.assertEqual(observe(state, 0)["arts_used"], 2)
        go(state, "performance", A("end_performance"))
        while state.pending.kind != "main":
            apply(state, legal_actions(state)[0])
        self.assertEqual(observe(state, 0)["arts_used"], 0)
        self.assertEqual(F.arts_text_bonus(state, state.players[0].center, 1), 0)


class Oshi(unittest.TestCase):
    def fourth_kill(self, life=5, power=3, deck=6):
        state = perform({"oshi": OB, "center": w(B13), "collab": w(B12), "deck": [SD] * deck, "hand": [], "life": life,
                         "holopower": [SD] * power},
                        {"center": {"card": BIG, "damage": 100}, "collab": BIG, "back": [LIZ_1, LIZ_1]})
        arts(state, pos="collab", target="collab")
        again(state, pos="collab", target="collab")
        arts(state)
        again(state, art=1)
        return state

    def test_draw_three(self):
        state = self.fourth_kill()
        go(state, "use_oshi_skill", A("yes"))
        self.assertEqual((len(state.players[0].hand), len(state.players[0].holopower)), (4, 1))  # 第 3 個抽 1＋3；付 3、第 4 個放 1

    def test_life_1_hits_the_opponents_life(self):
        a, b = (self.fourth_kill(life=1) for _ in range(2))
        go(a, "use_oshi_skill", A("yes"))
        go(b, "use_oshi_skill", A("no"))
        for state in (a, b):
            while state.pending.kind == "send_cheer":
                apply(state, legal_actions(state)[0])
        self.assertEqual(len(b.players[1].life) - len(a.players[1].life), 1)
        self.assertEqual(len(a.players[0].hand), 1)

    def test_needs_holopower(self):
        self.assertNotEqual(self.fourth_kill(power=1).pending.kind, "use_oshi_skill")

    def test_not_for_the_third_arts(self):
        state = perform({"oshi": OB, "center": w(B9), "collab": w(B12), "holopower": [SD] * 3, "deck": [SD] * 3},
                        {"center": {"card": BIG, "damage": 200}, "collab": BIG, "back": [LIZ_1, LIZ_1]})
        arts(state, pos="collab", target="collab")
        again(state, pos="collab", target="collab")
        arts(state)
        self.assertNotEqual(state.pending.kind, "use_oshi_skill")
        self.assertNotIn(A("oshi_skill", "oshi"), legal_actions(state))


class Members(unittest.TestCase):
    def bloom(self, card, under=B8, opp=None, **kw):
        state = board({"center": under, "hand": [card, SD], **kw}, opp)
        go(state, "main", A("bloom", card, uid(state, 0, "center")))
        return state

    def test_7_and_8_debuts(self):
        state = board({"center": SD, "back": [B8], "hand": [SD], "deck": [SD, B9, B13, PAD]},
                      first_player=1, turns_taken=(1, 1))
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "search_deck", A("choose_card", B9))
        go(state, "search_deck", A("choose_card", PAD))
        self.assertEqual(hand(state), sorted([SD, B9, PAD]))
        state = board({"center": SD, "back": [B8], "hand": [SD], "deck": [SD, B9, PAD]})  # 不是最初的回合
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")

    def test_8_moves_a_cheer(self):
        state = perform({"center": w(B8), "collab": SD, "back": [SD]}, {"center": BIG})
        arts(state)
        b = uid(state, 0, "back")
        go(state, "move_cheer", A("move_cheer", uid(state, 0, "center"), WHITE, b))
        self.assertEqual(numbers(state, hm(state, b).attached), [WHITE])

    def test_19_bloom_costs_a_back_cheer_once_per_turn(self):
        state = board({"center": B8, "back": [{"card": B8, "cheers": [RED]}, {"card": SD, "cheers": [BLUE]}],
                       "hand": [B19, B19, SD]}, {"center": BIG, "collab": BIG})
        go(state, "main", A("bloom", B19, uid(state, 0, "center")))
        go(state, "pay_cost", A("pay", uid(state, 0, "back", 1), BLUE))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "collab")))
        self.assertEqual(dmg(state, "collab"), 30)
        go(state, "main", A("bloom", B19, uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")

    def test_19_arts_heals_with_watame(self):
        state = perform({"center": w(B19, damage=30), "collab": w(B8), "hand": [WATAME_D, SD], "deck": [SD]}, {"center": BIG})
        arts(state)
        go(state, "pay_cost", A("pay", WATAME_D))
        self.assertEqual((state.players[0].center.damage, numbers(state, state.players[0].deck)), (10, [SD, WATAME_D]))

    def test_20_sends_a_cheer_to_a_back_botan(self):
        state = self.bloom(B20, back=[SD, B8], cheer_deck=[RED, BLUE])
        self.assertEqual(numbers(state, hm(state, uid(state, 0, "back", 1)).attached), [RED])
        state = self.bloom(B20, back=[SD], cheer_deck=[RED, BLUE])
        self.assertEqual(numbers(state, state.players[0].cheer_deck), [RED, BLUE])

    def test_9_bloom_only_in_the_center(self):
        self.assertEqual(dmg(self.bloom(B9, opp={"center": BIG})), 30)
        state = board({"center": SD, "back": [B8], "hand": [B9, SD]}, {"center": BIG})
        go(state, "main", A("bloom", B9, uid(state, 0, "back")))
        self.assertEqual(dmg(state), 0)

    def guard(self, art_plus, pos="center"):
        state = board({"center": B10 if pos == "center" else SD, "collab": B10, "back": [SD]},
                      {"center": {"card": LIZ_1, "cheers": [RED]}, "collab": {"card": LIZ_1, "cheers": [RED]}},
                      turn_player=1, at="performance")
        state.turn_effects.append({"kind": "arts_plus", "uid": uid(state, 1, "center"), "amount": art_plus})
        apply_est = observe(state, 1)
        want = est_damage(apply_est, apply_est["you"]["stage"]["center"], 0, apply_est["opponent"]["stage"][pos])
        t = getattr(state.players[0], pos)
        apply(state, A("arts", uid(state, 1, "center"), 0, t.uid))
        self.assertEqual(t.damage, want)
        return t.damage

    def test_10_guards_30_to_50_in_the_center(self):  # LIZ_1 的藝能是 40
        self.assertEqual([self.guard(n) for n in (-20, -10, 0, 10, 20)], [20, 0, 0, 0, 60])
        self.assertEqual(self.guard(0, "collab"), 40)

    def test_10_guard_after_another_reduction(self):  # 10.11.2.3：-300 之後落在 30～50 也不受
        for power, want in ((340, 0), (350, 0), (360, 60)):
            state = board({"center": B10, "collab": SD, "back": [SD]},
                          {"center": {"card": LIZ_1, "cheers": [RED]}, "collab": {"card": LIZ_1, "cheers": [RED]}},
                          turn_player=1, at="performance")
            t = state.players[0].center
            state.turn_effects += [{"kind": "arts_plus", "uid": uid(state, 1, "center"), "amount": power - 40},
                                   {"kind": "first_arts_minus", "uid": t.uid, "amount": 300, "player": 0, "eid": "hBP08-094:support"}]
            apply(state, A("arts", uid(state, 1, "center"), 0, t.uid))
            self.assertEqual(t.damage, want)

    def stun(self, downed=True, target="center", **opp):
        state = perform({"center": w(B10), "collab": w(B8)}, {"center": BIG, "collab": LIZ_1, "back": [SD], **opp})
        if downed:
            state.players[0].down_turns.append(max(t for t in range(1, state.turn) if state.turn_owners[t] == 1))
        u = uid(state, 1, target)
        arts(state, target=target)
        return state, u

    def test_10_pushes_the_target_to_the_back(self):
        for target in ("center", "collab"):
            state, u = self.stun(target=target)
            q, pos, h = state.find_holomem(u)
            self.assertEqual((pos, h.rested, h.damage), ("back", True, 20))
            go(state, "performance", A("end_performance"))
            while not (state.turn_player == 1 and state.step == "main"):
                apply(state, legal_actions(state)[0])
            self.assertTrue(hm(state, u).rested)

    def test_10_needs_a_down_last_turn_and_a_living_target(self):
        state, u = self.stun(downed=False)
        self.assertEqual(state.find_holomem(u)[1], "center")
        state, u = self.stun(center={"card": LIZ_1, "damage": 160})
        self.assertRaises(KeyError, state.find_holomem, u)

    def test_11_attaches_the_controller(self):
        state = board({"center": SD, "back": [B11, w(B9, PAD)], "deck": [SD, PAD, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(acts(state, "attach"), [A("attach", PAD, uid(state, 0, "collab"))])  # 已經有ツール的不行
        go(state, "search_attach", A("attach", PAD, uid(state, 0, "collab")))
        self.assertEqual(F.arts_other_bonus(state, state.players[0].collab), 20)

    def test_12_finds_a_second(self):
        state = board({"center": SD, "back": [B12], "deck": [SD, B13, B9, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual({a.args[0] for a in acts(state, "choose_card")}, {B13})


class Supports(unittest.TestCase):
    def test_two_color_pc(self):
        state = board({"center": LIZ_1, "back": [B8, SPOT], "hand": [TWO_PC, SD], "deck": [B9, LIZ_1, B20, SHIORI_BUZZ]})
        go(state, "main", A("support", TWO_PC))
        found = set()
        while state.pending.kind == "search_deck":
            found |= {a.args[0] for a in acts(state, "choose_card")}
            apply(state, acts(state, "choose_card")[0])
        self.assertEqual((found, hand(state)), ({B9, LIZ_1}, sorted([SD, B9, LIZ_1])))

    def test_two_color_pc_three_colors_asks(self):
        state = board({"center": LIZ_1, "back": [B8, SD], "hand": [TWO_PC, SD], "deck": [B9, LIZ_1]})
        go(state, "main", A("support", TWO_PC))
        self.assertEqual(len(acts(state, "choose_holomem")), 3)
        go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "back", 0)))
        self.assertEqual(len(acts(state, "choose_holomem")), 2)

    def test_two_color_pc_needs_two_colors_q403(self):
        state = board({"center": LIZ_1, "back": [LIZ_D, SPOT], "hand": [TWO_PC, SD], "deck": [B9]})
        self.assertNotIn(A("support", TWO_PC), legal_actions(state))

    def test_battle_pc(self):
        for die, want in ((1, {B9}), (2, {B16}), (6, {B16})):
            state = board({"center": LIZ_1, "hand": [BATTLE_PC, SD], "deck": [B9, B16, B8, B13]})
            state.rng = FixedDie(die)
            go(state, "main", A("support", BATTLE_PC))
            self.assertEqual({a.args[0] for a in acts(state, "choose_card")}, want)

    def cup(self, center=w(B13), opp_center=None, **kw):
        state = board({"oshi": OB, "center": center, "collab": w(B8), "hand": [CUP, SD], "deck": [SD] * 3},
                      {"center": opp_center or {"card": LIZ_1, "damage": 160}, "back": [SHIORI_D, LIZ_1]}, **kw)
        go(state, "main", A("support", CUP))
        go(state, "main", A("end_main"))
        return state

    def test_cup_swaps_the_downed_center_before_it_leaves_q818_q819(self):
        state = self.cup()
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 20)
        arts(state, target="center")
        self.assertEqual((state.pending.kind, state.pending.player), ("choose_holomem", 1))  # 對手自己選
        u = uid(state, 1, "back", 0)
        go(state, "choose_holomem", A("choose_holomem", u))
        self.assertEqual(state.players[1].center.uid, u)
        while state.pending.kind == "send_cheer":
            apply(state, legal_actions(state)[0])
        self.assertEqual((len(state.players[1].back), state.pending.kind), (1, "arts_again"))  # 新的中心馬上能打

    def test_cup_is_for_botan_only(self):
        state = self.cup(center={"card": LIZ_1, "cheers": [RED]})
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 0)
        arts(state)
        while state.pending.kind == "send_cheer":
            apply(state, legal_actions(state)[0])
        self.assertIsNone(state.players[1].center)
        state = board({"oshi": OK, "center": B8, "hand": [CUP, SD]})
        self.assertNotIn(A("support", CUP), legal_actions(state))

    def test_cup_not_for_special_damage_q806(self):
        state = board({"oshi": OB, "center": B8, "hand": [CUP, B9, SD]},
                      {"center": {"card": LIZ_1, "damage": 160}, "back": [SHIORI_D, LIZ_1]})
        go(state, "main", A("support", CUP))
        go(state, "main", A("bloom", B9, uid(state, 0, "center")))
        self.assertNotEqual(state.pending.kind, "choose_holomem")

    def downed(self, holder, hand_cards):
        state = board({"center": {"card": holder, "damage": 100, "cheers": [PAD]}, "collab": SD, "back": [SD], "hand": hand_cards},
                      {"center": {"card": LIZ_1, "cheers": [RED]}, "collab": {"card": LIZ_1, "cheers": [RED]}},
                      turn_player=1, at="performance")
        apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        return state

    def test_controller_comes_back_for_a_card(self):
        state = self.downed(B8, [SUPPORT])
        go(state, "archive_hand", A("choose_card", SUPPORT))
        self.assertEqual(hand(state), [PAD])
        self.assertIn(SUPPORT, numbers(state, state.players[0].archive))
        state = self.downed(B8, [SUPPORT])
        go(state, "archive_hand", A("skip"))
        self.assertIn(PAD, numbers(state, state.players[0].archive))
        self.assertNotEqual(self.downed(B8, []).pending.kind, "archive_hand")

    def test_controller_bonus_only_for_botan(self):
        state = board({"center": w(B9, PAD), "back": [w(LIZ_1, PAD)]})
        self.assertEqual([F.arts_other_bonus(state, h) for h in state.players[0].holomems()], [20, 0])


if __name__ == "__main__":
    unittest.main()
