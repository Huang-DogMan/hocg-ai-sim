"""鈴鳴つづり牌組的卡片效果。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import acts, board, go, hm
from helpers import BLUE, LIZ_2, LIZ_D, RED, SHIORI_D, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.engine import apply
from holotcg.human import copies, prompt_text
from holotcg.view import observe

OSHI, D72, D73, F74, F75, BUZZ, S77, S78 = ("hBP10-006", "hBP10-072", "hBP10-073", "hBP10-074", "hBP10-075", "hBP10-076", "hBP10-077", "hBP10-078")
EVENT, RIFLE, NYAN, CROSS = "hBP10-088", "hBP10-102", "hSD03-013", "hBP07-095"
SD = SHIORI_D
SECOND_FIRST = {"turn_player": 0, "first_player": 1, "turns_taken": (1, 1)}  # 玩家 0 後攻的第一回合


def cheers(state, u):
    return [n for n in numbers(state, hm(state, u).attached) if n.startswith("hY")]


def play(state, number):
    go(state, "main", next(a for a in acts(state, "support") if a.args[0] == number))


def collab(state, i=0):
    go(state, "main", next(a for a in acts(state, "collab") if a.args[0] == uid(state, 0, "back", i)))


def pick(state, side, pos, i=0):
    go(state, "choose_holomem", A("choose_holomem", uid(state, side, pos, i)))


def settle(state, limit=30):
    """剩下的選擇都選第一個，直到回到主要或表演步驟。"""
    while state.pending and state.pending.kind not in ("main", "performance") and limit:
        apply(state, state.pending.options[0])
        limit -= 1


class Playable(unittest.TestCase):
    def test_all_twelve_are_playable(self):
        for n in (OSHI, D72, D73, F74, F75, BUZZ, S77, S78, EVENT, RIFLE, NYAN, CROSS):
            self.assertIn(n, F.PLAYABLE_CARDS)


class Oshi(unittest.TestCase):
    def start(self, cheer_deck, **opp):
        return board({"oshi": OSHI, "holopower": [SD] * 4, "center": D72, "deck": [SD] * 5, "hand": [SD]},
                     {"center": LIZ_D, "back": [SD], "cheer_deck": cheer_deck, **opp})

    def test_i_choose_who_gets_both_cheers_q779(self):
        state = self.start([RED, BLUE, YELLOW])
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(state.pending.player, 0)
        pick(state, 1, "back")
        self.assertEqual(cheers(state, uid(state, 1, "back")), [RED, BLUE])
        self.assertEqual((len(state.players[0].hand), len(state.players[1].cheer_deck)), (3, 1))

    def test_draws_only_for_cheers_really_sent(self):
        state = self.start([RED])
        go(state, "main", A("oshi_skill", "oshi"))
        pick(state, 1, "center")
        self.assertEqual(len(state.players[0].hand), 2)

    def test_not_usable_when_nothing_would_change(self):  # 10.7.2.3.7
        self.assertNotIn(A("oshi_skill", "oshi"), acts(self.start([]), "oshi_skill"))

    def test_sp_30_for_each_cheer(self):
        state = self.start([RED], center={"card": LIZ_D, "cheers": [RED, RED, BLUE]})
        go(state, "main", A("oshi_skill", "sp"))
        pick(state, 1, "center")
        self.assertEqual(state.players[1].center.damage, 90)


class Collab(unittest.TestCase):
    def test_73_only_on_the_second_players_first_turn(self):
        for when, got in ((SECOND_FIRST, 2), ({}, 0)):
            state = board({"center": SD, "back": [D73], "hand": [SD], "deck": [SD, F74, SD, F75, SD]}, {"center": SD, "cheer_deck": [RED, RED]}, **when)
            collab(state)
            settle(state)
            self.assertEqual((sum(n in (F74, F75) for n in numbers(state, state.players[0].hand)), len(cheers(state, uid(state, 1, "center")))), (got, got // 2))

    def test_74_draws_one_or_two_and_returns_one(self):
        for theirs, hand, deck in (([], 2, 3), ([RED], 2, 3)):
            state = board({"center": SD, "back": [F74], "hand": [LIZ_D], "deck": [SD, BUZZ, SD, SD, SD]}, {"center": {"card": SD, "cheers": theirs}})
            collab(state)
            if theirs:
                go(state, "to_deck_bottom", A("to_deck_bottom", LIZ_D))
                self.assertIn(BUZZ, numbers(state, state.players[0].hand))
                self.assertEqual(numbers(state, state.players[0].deck)[-1], LIZ_D)
            self.assertEqual((state.pending.kind, len(state.players[0].hand), len(state.players[0].deck)), ("main", hand, deck))

    def test_77_one_to_three_from_their_archive(self):
        state = board({"center": SD, "back": [S77], "hand": [SD]}, {"center": SD, "back": [LIZ_D], "archive": [SD, RED, BLUE, RED, RED]})
        collab(state)
        pick(state, 1, "back")
        self.assertNotIn(A("skip"), state.pending.options)
        go(state, "choose_cheer", A("choose_card", RED))
        go(state, "choose_cheer", A("choose_card", BLUE))
        go(state, "choose_cheer", A("skip"))
        self.assertEqual(cheers(state, uid(state, 1, "back")), [RED, BLUE])
        self.assertEqual(numbers(state, state.players[1].archive), [SD, RED, RED])


class Bloom(unittest.TestCase):
    def start(self):
        return board({"center": D72, "back": [D73], "hand": [F75, F75, SD]}, {"center": LIZ_D, "back": [SD], "cheer_deck": [RED] * 3})

    def bloom(self, state, pos):
        go(state, "main", A("bloom", F75, uid(state, 0, pos)))

    def test_75_sends_and_hits_once_per_turn(self):
        state = self.start()
        self.bloom(state, "center")
        pick(state, 1, "back")
        got = hm(state, uid(state, 1, "back"))
        self.assertEqual((got.damage, len(cheers(state, got.uid))), (30, 1))
        self.bloom(state, "back")
        self.assertEqual((state.pending.kind, len(state.players[1].cheer_deck)), ("main", 2))

    def test_75_declining_does_not_use_it_up(self):
        state = self.start()
        self.bloom(state, "center")
        go(state, "choose_holomem", A("skip"))
        self.bloom(state, "back")
        self.assertEqual(state.pending.kind, "choose_holomem")


class Arts(unittest.TestCase):
    def damage(self, me, theirs, art=0):
        state = board({"center": me, "deck": [SD] * 6}, {"center": {"card": BUZZ, "cheers": list(theirs)}, "back": [SD]}, at="performance")
        me = state.players[0].center
        guess = est_damage(observe(state, 0), observe(state, 0)["you"]["stage"]["center"], art, None)
        go(state, "performance", A("arts", me.uid, art, uid(state, 1, "center")))
        while state.pending.kind == "choose_holomem":
            own = A("choose_holomem", me.uid)
            apply(state, own if own in state.pending.options else state.pending.options[0])
        target = state.players[1].center
        self.assertEqual(guess, target.damage)
        return target.damage

    def test_72_20_more_with_fewer_cheers(self):
        me = {"card": D72, "cheers": [YELLOW]}
        self.assertEqual([self.damage(me, [RED] * n) for n in (0, 1, 2)], [20, 20, 40])

    def test_75_30_more_from_five(self):
        me = {"card": F75, "cheers": [YELLOW, RED]}
        self.assertEqual([self.damage(me, [RED] * n) for n in (4, 5)], [40, 70])

    def test_77_can_choose_itself(self):
        me = {"card": S77, "cheers": [YELLOW]}
        self.assertEqual([self.damage(me, [RED] * n) for n in (1, 2)], [60, 90])

    def test_78_80_replaces_50(self):
        me = {"card": S78, "cheers": [YELLOW, YELLOW]}
        self.assertEqual([self.damage(me, [RED] * n) for n in (4, 5, 7)], [110, 160, 190])


class Guard(unittest.TestCase):
    def hit(self, target, mine_cheers=2, theirs=(), pos="center"):
        """玩家 0 用 LIZ_D 的 30 打玩家 1。"""
        spec = {"center": target, "back": [SD]} if pos == "center" else {"center": SD, "collab": target}
        state = board({"center": {"card": LIZ_D, "cheers": [RED] * mine_cheers}}, {**spec, "cheer_deck": [RED]}, at="performance")
        target = uid(state, 1, pos)
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, target))
        return hm(state, target).damage

    def test_78_minus_20_in_the_center_with_fewer_cheers(self):
        self.assertEqual(self.hit(S78), 10)
        self.assertEqual(self.hit({"card": S78, "cheers": [RED] * 2}), 30)
        self.assertEqual(self.hit(S78, pos="collab"), 30)

    def test_okanyan_minus_10_in_front_q258(self):
        self.assertEqual(self.hit({"card": SD, "cheers": [NYAN]}), 20)
        self.assertEqual(self.hit({"card": SD, "cheers": [NYAN]}, pos="collab"), 20)
        self.assertEqual(self.hit({"card": S78, "cheers": [NYAN]}), 0)

    def test_okanyan_also_against_special_damage_but_not_in_the_back(self):
        for pos, damage in (("center", 20), ("back", 30)):
            opp = {"center": SD, "back": [SD], "cheer_deck": [RED]}
            opp[pos] = {"card": LIZ_D, "cheers": [NYAN]} if pos == "center" else [{"card": LIZ_D, "cheers": [NYAN]}]
            state = board({"center": D72, "hand": [F75, SD]}, opp)
            go(state, "main", A("bloom", F75, uid(state, 0, "center")))
            pick(state, 1, pos)
            self.assertEqual(hm(state, uid(state, 1, pos)).damage, damage)


class PerformanceEnd(unittest.TestCase):
    def run_it(self, attacker_cheers, **when):
        state = board({"center": {"card": LIZ_D, "cheers": [RED] * attacker_cheers}, "deck": [SD] * 3},
                      {"center": SD, "back": [BUZZ], "archive": [RED], "deck": [SD] * 5}, at="performance", **when)
        if state.pending.kind == "performance":  # 沒有藝能可用時會自動結束
            go(state, "performance", A("end_performance"))
        return len(cheers(state, uid(state, 1, "back")))

    def test_76_takes_a_cheer_when_they_have_more(self):
        self.assertEqual((self.run_it(1), self.run_it(0)), (1, 0))

    def test_76_arts_finds_tsuzuri(self):
        state = board({"center": {"card": BUZZ, "cheers": [YELLOW, RED]}, "deck": [SD, F74, SD, SD, BUZZ]}, {"center": LIZ_D}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual([a.args for a in state.pending.options if a.kind == "choose_card"], [(F74,)])

    def test_76_costs_two_lives(self):
        state = board({"center": {"card": LIZ_D, "cheers": [RED]}, "deck": [SD]},
                      {"center": {"card": BUZZ, "damage": 240}, "back": [SD], "life": 5}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        settle(state)
        self.assertEqual(len(state.players[1].life), 3)


class CheerChoice(unittest.TestCase):
    """選吶喊時寫清楚從哪裡選，同一種有幾張就擺幾張。"""

    def test_from_my_archive(self):
        state = board({"center": SD, "back": [BUZZ], "archive": [YELLOW] * 4 + [RED] * 2, "cheer_deck": [BLUE] * 5}, {"center": {"card": SD, "cheers": [RED]}},
                      turn_player=1, at="performance")
        go(state, "performance", A("end_performance"))
        self.assertEqual({a.args[0]: copies(state, state.pending, a) for a in state.pending.options}, {YELLOW: 4, RED: 2})
        self.assertIn("從存檔區選一張吶喊", prompt_text(state, state.pending))

    def test_from_the_opponents_archive(self):
        state = board({"center": SD, "back": [S77], "archive": [YELLOW]}, {"center": SD, "archive": [YELLOW] * 4 + [RED] * 2})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual({a.args[0]: copies(state, state.pending, a) for a in state.pending.options if a.args}, {YELLOW: 4, RED: 2})
        self.assertIn("從對手的存檔區選一張吶喊", prompt_text(state, state.pending))


class Support(unittest.TestCase):
    def test_event_needs_the_whole_team(self):
        self.assertFalse([a for a in acts(board({"center": D72, "back": [SD], "hand": [EVENT], "deck": [SD]}), "support")])

    def test_event_draws_two_and_hits_with_fewer_cheers(self):
        for theirs, damage in (([], 0), ([RED], 20)):
            state = board({"center": D72, "hand": [EVENT], "deck": [SD] * 3}, {"center": {"card": LIZ_D, "cheers": theirs}, "back": [SD]})
            play(state, EVENT)
            if theirs:
                pick(state, 1, "center")
            self.assertEqual((len(state.players[0].hand), state.players[1].center.damage), (2, damage))

    def test_rifle_bonus_only_on_tsuzuri(self):
        state = board({"center": {"card": D72, "cheers": [RIFLE]}, "back": [{"card": SD, "cheers": [RIFLE]}]})
        self.assertEqual([F.arts_other_bonus(state, x) for x in state.players[0].holomems()], [10, 0])

    def rifle(self, card, theirs):
        state = board({"center": {"card": card, "cheers": [YELLOW, YELLOW, RIFLE]}, "deck": [SD]},
                      {"center": BUZZ, "back": [{"card": LIZ_D, "cheers": [RED] * theirs}]}, at="performance")
        go(state, "performance", A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        settle(state)
        return hm(state, uid(state, 1, "back")).damage

    def test_rifle_hits_a_member_with_three_cheers(self):
        self.assertEqual([self.rifle(F75, n) for n in (2, 3)], [0, 20])
        self.assertEqual(self.rifle(D72, 3), 0)  # Debut 沒有追加能力

    def test_cross_impact_needs_both_centers_2nd(self):
        for mine, theirs, ok in ((S78, LIZ_2, True), (S78, SD, False), (D72, LIZ_2, False)):
            self.assertEqual(bool(acts(board({"center": mine, "hand": [CROSS]}, {"center": theirs}), "support")), ok)

    def test_cross_impact_win_or_lose(self):
        seen = set()
        for seed in range(30):
            state = board({"center": S78, "back": [SD], "hand": [CROSS, SD], "cheer_deck": [RED, RED]}, {"center": LIZ_2}, seed=seed)
            play(state, CROSS)
            mine, theirs = state.dice[-2:]
            settle(state)
            me = state.players[0].center
            plus = sum(e["amount"] for e in state.turn_effects if e["kind"] == "arts_plus" and e["uid"] == me.uid)
            win = mine >= theirs
            self.assertEqual((plus, len(state.players[0].cheer_deck)), (100, 2) if win else (0, 1))
            seen.add((mine > theirs) - (mine < theirs))
        self.assertEqual(seen, {-1, 0, 1})


if __name__ == "__main__":
    unittest.main()
