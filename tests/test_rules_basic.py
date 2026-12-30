"""基本規則（不含卡片效果）。條號指總合規則 ver. 1.10.1。"""

import random
import unittest

from helpers import (BLUE, FUWAWA_D, GIGI_1, LIZ_1, LIZ_2, LIZ_D, PURPLE, RED, SHIORI_BUZZ, SHIORI_D, SPOT,
                     SUPPORT, YELLOW, A, make_state, numbers, uid)

from holotcg.cards import deck_lists
from holotcg.engine import GameDeck, apply, legal_actions, new_game, record, replay


def deck(key, i=0):
    d = deck_lists()[key]
    return GameDeck(d["oshi_choices"][i], d["main"], d["cheer"])


def play_random(state, seed, limit=100000):
    r = random.Random(seed)
    n = 0
    while not state.over and n < limit:
        apply(state, r.choice(legal_actions(state)))
        n += 1
    return state


def kinds(state):
    return {a.kind for a in legal_actions(state)}


# ---------------------------------------------------------------- 開局


class Setup(unittest.TestCase):
    def finish_setup(self, state):
        """先攻、不重抽、放中心、不放後排。"""
        while state.pending and state.step == "setup":
            opts = legal_actions(state)
            pick = next((a for a in opts if a.kind in ("go_first", "setup_center", "setup_done")), None)
            pick = pick or next((a for a in opts if a.kind == "mulligan" and not a.args[0]), opts[0])
            apply(state, pick)
        return state

    def test_counts_after_setup(self):
        # 6.2.1.6 起手 7 張、6.2.1.11 生命 = 推し的 LIFE
        state = self.finish_setup(new_game(deck("justice"), deck("advent"), seed=3))
        for p, player_state in enumerate(state.players):
            self.assertEqual(len(player_state.life), 5)
            self.assertEqual(len(player_state.life) + len(player_state.cheer_deck) + sum(len(h.attached) for h in player_state.holomems()), 20)
            on_stage = sum(len(h.stack) for h in player_state.holomems())
            self.assertEqual(len(player_state.hand) + len(player_state.deck) + on_stage, 50)

    def test_decider_chooses_first(self):
        # 6.2.1.5
        state = new_game(deck("justice"), deck("advent"), seed=1)
        self.assertEqual(state.pending.kind, "choose_first")
        p = state.pending.player
        apply(state, A("go_first", False))
        self.assertEqual(state.first_player, 1 - p)

    def test_no_debut_loses_after_six_redraws(self):
        # 6.2.1.9.1：牌組沒有 Debut，強制重抽 6 次後判敗；雙方都這樣就平手（1.2.2）
        no_debut = GameDeck("hSD13-001", {SUPPORT: 50}, {RED: 20})
        good = deck("justice")
        state = new_game(no_debut, good, seed=1)
        while state.pending:
            apply(state, legal_actions(state)[0])
        self.assertEqual(state.result, ("win", 1))
        self.assertEqual(state.players[0].mulligan_count, 6)
        state = new_game(no_debut, no_debut, seed=1)
        while state.pending:
            apply(state, legal_actions(state)[0])
        self.assertEqual(state.result, ("draw",))

    def test_first_hand_without_debut_must_redraw(self):
        """Q120：第一手沒有 Debut「必ず引き直し」，不公開也不算次數（6.2.1.8）。有 Debut 才能選。"""
        no_debut, good = GameDeck("hSD13-001", {SUPPORT: 50}, {RED: 20}), GameDeck("hSD13-001", {LIZ_D: 50}, {RED: 20})
        state = new_game(no_debut, good, seed=1, manual_steps=(0, 1))
        apply(state, legal_actions(state)[0])
        for _ in range(2):
            p = state.pending.player
            self.assertEqual(legal_actions(state), [A("mulligan", True)] if p == 0 else [A("mulligan", False), A("mulligan", True)])
            self.assertEqual(state.players[p].mulligan_count, 0)
            apply(state, legal_actions(state)[0])

    def test_forced_first_redraw_is_logged(self):
        """AI 沒得選的重抽也要留在紀錄裡，看起來和自己選的重抽一樣：對手知道有重抽，不知道原因。"""
        no_debut, good = GameDeck("hSD13-001", {SUPPORT: 50}, {RED: 20}), GameDeck("hSD13-001", {LIZ_D: 50}, {RED: 20})
        state = new_game(no_debut, good, seed=1)
        while state.pending:
            apply(state, legal_actions(state)[0])
        self.assertIn([0, ["mulligan", True]], record(state, no_debut, good)["actions"])

    def test_old_records_still_replay(self):
        """format 1 的紀錄沒有 Debut 時可以選「不重抽」，要照當時的規則重現。"""
        no_debut, good = GameDeck("hSD13-001", {SUPPORT: 50}, {RED: 20}), GameDeck("hSD13-001", {LIZ_D: 50}, {RED: 20})
        for old in (True, False):
            state = new_game(no_debut, good, seed=1, old_record=old)
            while state.pending:
                apply(state, legal_actions(state)[0])
            rec = record(state, no_debut, good)
            self.assertEqual(rec["format"], 1 if old else 2)
            self.assertEqual(["mulligan", False] in [a for p, a in rec["actions"] if p == 0], old)
            self.assertEqual(replay(rec).players, state.players)

    def test_voluntary_mulligan_not_counted(self):
        # 6.2.1.7～6.2.1.8：自願重抽不算進引き直し回数
        all_debut = GameDeck("hSD13-001", {LIZ_D: 50}, {RED: 20})
        state = new_game(all_debut, all_debut, seed=1)
        apply(state, A("go_first", True))
        apply(state, A("mulligan", True))
        apply(state, A("mulligan", True))
        self.assertEqual([player_state.mulligan_count for player_state in state.players], [0, 0])

    def test_redraw_penalty_goes_to_deck_bottom(self):
        # 6.2.1.10.2：先放中心，再把「重抽次數」張手牌放到牌組底
        for seed in range(500):
            state = new_game(deck("justice"), deck("advent"), seed=seed)
            while state.pending and state.pending.kind in ("choose_first", "mulligan"):
                apply(state, legal_actions(state)[0])
            if state.pending and state.pending.kind == "setup_center":
                p = state.pending.player
                n = state.players[p].mulligan_count
                if n >= 1:
                    break
        else:
            self.skipTest("找不到需要強制重抽的種子")
        apply(state, next(a for a in legal_actions(state) if a.kind == "setup_center"))
        player_state = state.players[p]
        moved = []
        while state.pending.kind == "to_deck_bottom":
            a = legal_actions(state)[0]
            moved.append(a.args[0])
            apply(state, a)
        self.assertEqual(len(moved), n)
        self.assertEqual(numbers(state, player_state.deck[-n:]), moved)
        self.assertEqual(len(player_state.hand), 7 - 1 - n)


# ---------------------------------------------------------------- 回合流程


class TurnFlow(unittest.TestCase):
    def test_first_player_first_turn(self):
        # 7.2.1 第一回合跳過重置；7.6.1 先攻第一回合跳過表演；5.14.1.1 第一回合不能 Bloom
        state = make_state({"center": LIZ_D, "hand": [LIZ_1, LIZ_D], "deck": [LIZ_D] * 5, "cheer_deck": [RED] * 3},
                           {"center": SHIORI_D, "deck": [SHIORI_D] * 5, "cheer_deck": [BLUE] * 3},
                           turns_taken=(1, 0), at="start")
        self.assertEqual(state.pending.kind, "main")  # 抽牌、送吶喊（只有一位成員）都自動完成
        self.assertEqual(len(state.players[0].center.attached), 1)
        self.assertNotIn("bloom", kinds(state))
        apply(state, A("end_main"))
        self.assertEqual(state.turn_player, 1)  # 沒有表演就換人
        self.assertEqual(state.pending.kind, "main")
        self.assertNotIn("bloom", kinds(state))
        apply(state, A("end_main"))
        self.assertEqual(state.pending.kind, "performance")  # 後攻第一回合可以表演

    def test_reset_returns_collab_rested(self):
        # 7.2.2、7.2.3
        state = make_state({"center": {"card": LIZ_D, "rested": True}, "collab": LIZ_D, "back": [LIZ_D],
                            "deck": [LIZ_D] * 5, "hand": [LIZ_D]},
                           {"center": SHIORI_D}, at="start")
        player_state = state.players[0]
        self.assertIsNone(player_state.collab)
        self.assertFalse(player_state.center.rested)
        self.assertEqual([h.rested for h in player_state.back], [False, True])
        # 剛退回的成員在休息：不能聯動（8.4.2）
        self.assertEqual([a.args[0] for a in legal_actions(state) if a.kind == "collab"], [player_state.back[0].uid])

    def test_reset_refills_center(self):
        # 7.2.6：中心空著，優先補沒休息的後排
        state = make_state({"collab": LIZ_D, "back": [LIZ_1], "deck": [LIZ_D] * 5},
                           {"center": SHIORI_D}, at="start")
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.center.stack), [LIZ_1])
        self.assertTrue(player_state.back[0].rested)

    def test_empty_deck_at_hand_step_loses(self):
        # 7.3.2.1
        state = make_state({"center": LIZ_D, "deck": []}, {"center": SHIORI_D}, at="start")
        self.assertEqual(state.result, ("win", 1))

    def test_cheer_step_sends_top_cheer(self):
        # 7.4.2
        state = make_state({"center": LIZ_D, "back": [LIZ_D], "deck": [LIZ_D] * 3, "cheer_deck": [YELLOW, RED]},
                           {"center": SHIORI_D}, at="start")
        self.assertEqual(state.pending.kind, "send_cheer")
        target = uid(state, 0, "back")
        apply(state, A("send_cheer", target))
        self.assertEqual(numbers(state, state.players[0].back[0].attached), [YELLOW])
        self.assertEqual(numbers(state, state.players[0].cheer_deck), [RED])

    def test_end_step_refill_prefers_active_and_ignores_collab(self):
        # 7.7.5.1：優先沒休息的；7.7.5.3：後排沒人時不把聯動移到中心
        state = make_state({"collab": LIZ_D, "back": [{"card": LIZ_D, "rested": True}, LIZ_1]},
                           {"center": SHIORI_D, "deck": [SHIORI_D] * 3}, at="end")
        self.assertEqual(numbers(state, state.players[0].center.stack), [LIZ_1])
        state = make_state({"collab": LIZ_D}, {"center": SHIORI_D, "deck": [SHIORI_D] * 3}, at="end")
        self.assertIsNone(state.players[0].center)
        self.assertIsNotNone(state.players[0].collab)


# ---------------------------------------------------------------- 主要步驟


class MainStep(unittest.TestCase):
    def test_place_only_debut_or_spot(self):
        # 8.2.1～8.2.2
        state = make_state({"center": LIZ_D, "hand": [LIZ_D, SPOT, LIZ_1, SUPPORT]}, {"center": SHIORI_D})
        placed = {a.args[0] for a in legal_actions(state) if a.kind == "place"}
        self.assertEqual(placed, {LIZ_D, SPOT})

    def test_stage_limit_six(self):
        # 4.6.2.1
        state = make_state({"center": LIZ_D, "back": [LIZ_D] * 5, "hand": [LIZ_D]}, {"center": SHIORI_D})
        self.assertNotIn("place", kinds(state))

    def test_bloom_conditions(self):
        # 5.14.1.2～5.14.1.3
        state = make_state({"center": LIZ_D,
                            "back": [{"card": LIZ_D, "entered_turn": 4},  # 本回合才上場（make_state 的 turn=4）
                                     {"stack": [LIZ_D, LIZ_1], "bloomed_turn": 4},  # 本回合已 Bloom
                                     {"card": LIZ_D, "damage": 170},  # 傷害不小於新卡 HP
                                     SPOT, SHIORI_D],
                            "hand": [LIZ_1, LIZ_2]},
                           {"center": SHIORI_D})
        blooms = {(a.args[0], a.args[1]) for a in legal_actions(state) if a.kind == "bloom"}
        self.assertEqual(blooms, {(LIZ_1, uid(state, 0, "center"))})  # 2nd 不能直接疊在 Debut 上

    def test_bloom_keeps_damage_and_identity(self):
        # 5.14.3
        state = make_state({"center": {"card": LIZ_D, "damage": 50}, "hand": [LIZ_1]}, {"center": SHIORI_D})
        u = uid(state, 0, "center")
        apply(state, A("bloom", LIZ_1, u))
        member = state.players[0].center
        self.assertEqual((member.uid, member.damage, numbers(state, member.stack)), (u, 50, [LIZ_D, LIZ_1]))
        self.assertNotIn("bloom", kinds(state))

    def test_collab(self):
        # 8.4：牌組頂放到ホロパワー、每回合一次、聯動位置要空
        state = make_state({"center": LIZ_D, "back": [LIZ_D, LIZ_D], "deck": [LIZ_1, LIZ_D]}, {"center": SHIORI_D})
        apply(state, A("collab", uid(state, 0, "back")))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.holopower), [LIZ_1])
        self.assertEqual(len(player_state.back), 1)
        self.assertNotIn("collab", kinds(state))

    def test_collab_with_empty_deck(self):
        # 8.4.3：牌組沒牌也能聯動，只是不累積
        state = make_state({"center": LIZ_D, "back": [LIZ_D], "deck": []}, {"center": SHIORI_D})
        apply(state, A("collab", uid(state, 0, "back")))
        self.assertEqual(state.players[0].holopower, [])
        self.assertIsNotNone(state.players[0].collab)

    def test_baton_pass_pays_and_swaps(self):
        # 8.7：從中心支付費用，和後排交換，每回合一次
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED, YELLOW, RED]}, "back": [SHIORI_D, LIZ_1]},
                           {"center": SHIORI_D})
        pays = {a.args[1] for a in legal_actions(state) if a.kind == "baton" and a.args[0] == uid(state, 0, "back")}
        self.assertEqual(pays, {("red", "red"), ("red", "yellow")})
        old = uid(state, 0, "center")
        apply(state, A("baton", uid(state, 0, "back"), ("red", "yellow")))
        player_state = state.players[0]
        self.assertEqual(numbers(state, player_state.center.stack), [SHIORI_D])
        self.assertEqual(player_state.back[0].uid, old)
        self.assertEqual(numbers(state, player_state.back[0].attached), [RED])
        self.assertEqual(sorted(numbers(state, player_state.archive)), sorted([RED, YELLOW]))
        self.assertNotIn("baton", kinds(state))

    def test_baton_pass_needs_active_members(self):
        # 8.7.1～8.7.2：中心和被選的後排都不能在休息
        state = make_state({"center": {"card": SHIORI_D, "cheers": [BLUE], "rested": True}, "back": [LIZ_D],
                            "hand": [LIZ_D]}, {"center": SHIORI_D})
        self.assertNotIn("baton", kinds(state))
        state = make_state({"center": {"card": SHIORI_D, "cheers": [BLUE]}, "back": [{"card": LIZ_D, "rested": True}],
                            "hand": [LIZ_D]}, {"center": SHIORI_D})
        self.assertNotIn("baton", kinds(state))

    def test_baton_pass_needs_cost(self):
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]}, "back": [SHIORI_D], "hand": [LIZ_D]},
                           {"center": SHIORI_D})
        self.assertNotIn("baton", kinds(state))

    def test_fuwawa_free_baton_pass(self):
        # OPEN_QUESTIONS：hSD12-014 沒有交棒費用，推定免費（8.7.2、1.3.2.2）
        state = make_state({"center": FUWAWA_D, "back": [SHIORI_D]}, {"center": SHIORI_D})
        self.assertIn(A("baton", uid(state, 0, "back"), ()), legal_actions(state))


# ---------------------------------------------------------------- 表演與擊倒


class Performance(unittest.TestCase):
    def test_arts_cost_and_damage(self):
        # 12.3.3.1：エール要附著；12.3.3.1.1：不會被丟掉；12.3.4.5：造成傷害
        state = make_state({"center": {"card": GIGI_1, "cheers": [YELLOW]}},
                           {"center": LIZ_D, "collab": LIZ_D}, at="performance")
        arts = [a for a in legal_actions(state) if a.kind == "arts"]
        self.assertEqual({a.args[1] for a in arts}, {0})  # 第二個藝能要黃+無，只有 1 張
        self.assertEqual(len(arts), 2)  # 對象：對手的中心或聯動
        me, target = uid(state, 0, "center"), uid(state, 1, "collab")
        apply(state, A("arts", me, 0, target))
        self.assertEqual(state.find_holomem(target)[2].damage, 40)
        self.assertEqual(len(state.find_holomem(me)[2].attached), 1)

    def test_each_member_once_and_rested_cannot(self):
        # 9.2.1.2、9.2.1.5
        state = make_state({"center": {"card": LIZ_D, "cheers": [RED]},
                            "collab": {"card": LIZ_D, "cheers": [RED], "rested": True}},
                           {"center": {"card": LIZ_1}}, at="performance")
        self.assertEqual({a.args[0] for a in legal_actions(state) if a.kind == "arts"}, {uid(state, 0, "center")})
        target = uid(state, 1, "center")
        apply(state, A("arts", uid(state, 0, "center"), 0, target))
        self.assertEqual(state.find_holomem(target)[2].damage, 30)
        self.assertEqual(state.turn_player, 1)  # 中心用過、聯動在休息：表演自動結束，換對手

    def test_advantage_adds_damage(self):
        # 12.3.4.3：對象顏色和特攻相同才加
        # Liz 2nd：100 + 吶喊 3 張 × 20（藝能文字）= 160，對紫色再 +50
        def hit(target):
            state = make_state({"center": {"card": LIZ_2, "cheers": [RED, RED, RED]}},
                               {"center": {"card": target}, "back": [SHIORI_D]}, at="performance")
            t = uid(state, 1, "center")
            apply(state, A("arts", uid(state, 0, "center"), 0, t))
            return state.find_holomem(t)[2].damage if any(h.uid == t for h in state.players[1].holomems()) else "down"
        self.assertEqual(hit(GIGI_1), 160)  # 黃 1st HP180：沒有特攻
        self.assertEqual(hit("hSD12-011"), "down")  # 紫 2nd HP200：210 點擊倒

    def test_knockdown_sends_life_cheer(self):
        # 11.3、11.5：被擊倒的一方翻開生命頂牌，送給自己的成員
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED, RED, RED, RED]}},
                           {"center": {"card": SHIORI_D, "damage": 0}, "back": [SHIORI_D, SHIORI_D],
                            "life": [BLUE, PURPLE, RED]}, at="performance")
        apply(state, A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))  # 140 ≥ 110
        player_state = state.players[1]
        self.assertIsNone(player_state.center)
        self.assertEqual(numbers(state, player_state.archive), [SHIORI_D])
        self.assertEqual(state.pending.kind, "send_cheer")
        self.assertEqual(state.pending.player, 1)
        apply(state, A("send_cheer", player_state.back[1].uid))
        self.assertEqual(numbers(state, player_state.back[1].attached), [BLUE])
        self.assertEqual(len(player_state.life), 2)

    def test_buzz_loses_two_life(self):
        # 2.11.2.2
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                           {"center": {"card": SHIORI_BUZZ, "damage": 200}, "back": [SHIORI_D], "life": 3},
                           at="performance")
        survivor = uid(state, 1, "back")
        apply(state, A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        self.assertEqual(len(state.players[1].life), 1)
        self.assertEqual(len(state.find_holomem(survivor)[2].attached), 2)

    def test_last_life_loses(self):
        # 11.2.1
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                           {"center": SHIORI_D, "back": [SHIORI_D], "life": 1}, at="performance")
        apply(state, A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        self.assertEqual(state.result, ("win", 0))

    def test_no_holomem_loses(self):
        # 11.2.2
        state = make_state({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                           {"center": SHIORI_D, "life": 5}, at="performance")
        apply(state, A("arts", uid(state, 0, "center"), 1, uid(state, 1, "center")))
        self.assertEqual(state.result, ("win", 0))


# ---------------------------------------------------------------- 存檔、還原與重現


class Determinism(unittest.TestCase):
    def test_same_seed_same_game(self):
        a = play_random(new_game(deck("justice"), deck("advent", 1), seed=42), seed=7)
        b = play_random(new_game(deck("justice"), deck("advent", 1), seed=42), seed=7)
        self.assertEqual(a.history, b.history)
        self.assertEqual(a.result, b.result)

    def test_replay_record(self):
        d0, d1 = deck("justice", 1), deck("advent")
        state = play_random(new_game(d0, d1, seed=5), seed=9)
        again = replay(record(state, d0, d1))
        self.assertEqual(again.result, state.result)
        self.assertEqual(again.players, state.players)

    def test_clone_is_independent(self):
        state = new_game(deck("justice"), deck("advent"), seed=11)
        r = random.Random(0)
        for _ in range(60):
            apply(state, r.choice(legal_actions(state)))
        saved = state.copy()
        follow = [r.choice(range(1000)) for _ in range(200)]

        def go(s):
            for x in follow:
                if s.over:
                    break
                opts = legal_actions(s)
                apply(s, opts[x % len(opts)])
            return s

        first = go(saved.copy())
        second = go(saved.copy())  # 從同一個存檔繼續，結果相同
        self.assertEqual(first.history, second.history)
        self.assertEqual(first.players, second.players)
        self.assertEqual(len(saved.history), 60)  # 存檔本身沒有被後續動作改到


class RandomGames(unittest.TestCase):
    def test_random_games_finish(self):
        for g in range(40):
            state = play_random(new_game(deck("justice", g % 2), deck("advent", g // 2 % 2), seed=g), seed=g)
            self.assertTrue(state.over, f"第 {g} 場沒有結束")


if __name__ == "__main__":
    unittest.main()
