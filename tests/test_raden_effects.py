"""儒烏風亭らでん的卡片效果，和她用的支援卡。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import acts, arts, board, go, hm, perform
from helpers import BLUE, LIZ_1, LIZ_2, LIZ_D, RED, A, numbers, uid

from holotcg import effects as F
from holotcg.cards import deck_lists
from holotcg.engine import GameDeck, apply, legal_actions, max_hp_of, new_game

SD, OM, M4, M5, M7, OR = "hBP04-050", "hSD21-001", "hSD21-004", "hSD21-005", "hSD21-007", "hBP10-004"
R20, R33, R46, R47, R48, R49 = "hBP04-020", "hBP06-033", "hBP10-046", "hBP10-047", "hBP10-048", "hBP10-049"
R50, R51, R52, ART, COLLAB_PC, MUSEUM = "hBP10-050", "hBP10-051", "hBP10-052", "hBP10-094", "hBP09-090", "hBP10-093"
REGLOSS, SHIMEJI, DANCE, R23, R25, R4 = "hBP08-101", "hBP06-087", "hBP04-094", "hBP04-023", "hBP04-025", "hSD15-004"
R_OSHI, RADEN, BIG = "hBP04-002", "hBP10-046", "hSD12-006"
CULTURE3 = [MUSEUM, ART, ART]
SECOND_FIRST = {"turn_player": 0, "first_player": 1, "turns_taken": (1, 1)}  # 玩家 0 後攻的第一回合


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


def cheers(state, u):
    return [n for n in numbers(state, hm(state, u).attached) if n.startswith("hY")]


def play_support(state, number):
    go(state, "main", next(a for a in acts(state, "support") if a.args[0] == number))


def collab_from_back(state, i=0):
    go(state, "main", next(a for a in acts(state, "collab") if a.args[0] == uid(state, 0, "back", i)))


class Raden(unittest.TestCase):
    def game(self, seed):
        d = deck_lists()["raden"], deck_lists()["mela"]
        return new_game(*(GameDeck(x["oshi_choices"][0], x["main"], x["cheer"]) for x in d), seed=seed)

    def test_oshi_stage_puts_10_cards_before_the_game_q777(self):
        """6.2.1.12：放好生命之後、第一回合之前；一次一張，後放的在上面。"""
        for seed in (1, 2):
            state = self.game(seed)
            while state.turn == 0:
                self.assertEqual(state.players[0].holopower, [])
                deck = state.players[0].deck[:]
                acs = legal_actions(state)
                apply(state, acs[0] if state.pending.kind == "setup_center" else acs[-1])
            self.assertFalse(state.over)
            self.assertEqual((len(state.players[0].holopower), len(state.players[1].holopower)), (10, 0))
            self.assertEqual(state.players[0].holopower, deck[:10][::-1])

    def test_oshi_skill_takes_one_of_the_cards_just_paid_q778(self):
        state = board({"oshi": OR, "center": SD, "collab": R46, "hand": [SD], "archive": [M7],
                       "holopower": [R20, ART, R20, LIZ_D]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual(set(state.pending.options), {A("choose_card", R20), A("choose_card", ART)})
        go(state, "archive_to_hand", A("choose_card", ART))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, ART]), sorted([M7, R20, R20])))

    def test_oshi_skill_without_a_regloss_collab(self):
        state = board({"oshi": OR, "center": R46, "collab": SD, "hand": [SD], "holopower": [R20] * 3})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual((state.pending.kind, hand(state), len(arch(state))), ("main", [SD], 3))

    def test_52_gift_returns_to_hand_from_holopower_on_own_turn(self):
        """推しスキル、費用、能力都算；兩張各自回手牌。"""
        state = board({"oshi": OR, "center": R46, "hand": [SD], "holopower": [R52, R52, R20]})
        go(state, "main", A("oshi_skill", "oshi"))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, R52, R52]), [R20]))
        state = board({"oshi": OR, "center": R46, "hand": [SD, COLLAB_PC], "holopower": [R52], "deck": [SD]})
        play(state, COLLAB_PC)
        self.assertEqual((hand(state), arch(state)), (sorted([SD, R52]), [COLLAB_PC]))

    def test_52_gift_when_an_ability_pays_it(self):
        state = perform({"center": {"card": R51, "cheers": [BLUE, RED]}, "holopower": [R52, R52, SD], "hand": []}, {"center": LIZ_1})
        arts(state)
        go(state, "pay_cost", A("yes"))
        go(state, "pay_cost", A("yes"))
        self.assertEqual([hand(state).count(R52), arch(state).count(R52)], [2, 0])

    def test_49_goes_down_when_the_bonus_is_lost(self):
        state = perform({"center": {"card": R49, "damage": 170, "cheers": [BLUE, RED]}, "archive": CULTURE3}, {"center": LIZ_1})
        player_state = state.players[0]
        self.assertEqual(max_hp_of(state, player_state.center), 190)
        player_state.deck.append(player_state.archive.pop())
        self.assertEqual(max_hp_of(state, player_state.center), 160)
        apply(state, A("end_performance"))
        self.assertTrue(player_state.center is None or state.card_number[player_state.center.top] != R49)

    def test_52_gift_when_the_oshi_skill_took_it_first(self):
        state = board({"oshi": OR, "center": SD, "collab": R46, "hand": [SD], "holopower": [R52, R20, ART]})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "archive_to_hand", A("choose_card", R52))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, R52]), sorted([R20, ART])))

    def test_52_gift_not_on_the_opponents_turn(self):
        """リズ的推し技能在對手回合付ホロパワー：不回手牌。"""
        state = board({"oshi": "hSD13-001", "center": SD, "back": [LIZ_2], "hand": [], "holopower": [R52] * 3},
                      {"center": {"card": LIZ_1, "cheers": [RED]}}, turn_player=1, at="performance")
        apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        go(state, "damage_response", A("redirect", uid(state, 0, "back")))
        self.assertNotIn(R52, hand(state))
        self.assertIn(R52, arch(state))

    def test_52_gift_not_from_deck_or_hand(self):
        state = board({"center": SD, "back": ["hBP08-062"], "hand": [R52, SD], "deck": [SD] * 3})
        collab(state)
        go(state, "archive_hand", A("choose_card", R52))
        self.assertIn(R52, arch(state))

    def big(self, archive, oshi=OR, power=(SD, SD, SD), opp=None):
        state = perform({"oshi": oshi, "center": {"card": R52, "cheers": [BLUE] * 4}, "holopower": list(power), "archive": archive},
                        opp or {"center": LIZ_2, "back": [LIZ_1, LIZ_D, LIZ_2]})
        arts(state)
        return state

    def test_52_arts_hits_two_non_debut_members_q794(self):
        state = self.big([ART] * 4, power=(SD, ART, SD))
        go(state, "pay_cost", A("yes"))
        self.assertEqual(len(state.pending.options), 3)  # Debut 不能選，也不能不選
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 0)))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back", 2)))
        self.assertEqual([h.damage for h in state.players[1].back], [100, 0, 100])
        self.assertEqual(state.players[1].center.damage, 120 + 50)  # 對紅色 +50

    def test_52_arts_conditions(self):
        state = self.big([ART] * 4)  # 付了才發現不夠 5 張
        go(state, "pay_cost", A("yes"))
        self.assertEqual((len(state.players[0].holopower), state.players[1].back[0].damage), (0, 0))
        for kw in ({"oshi": OM}, {"power": (SD, SD)}):
            state = self.big([ART] * 5, **kw)
            self.assertNotEqual(state.pending.kind, "pay_cost")
        state = self.big([ART] * 5, opp={"center": LIZ_1, "back": [LIZ_D]})  # 只有 1 位就選 1 位（10.7.2.3.3）
        go(state, "pay_cost", A("yes"))
        self.assertEqual((state.card_number[state.players[1].center.top], len(state.players[1].life)), (LIZ_D, 4))
        self.assertEqual(state.players[1].center.damage, 0)

    def test_51_arts_decides_the_number_before_seeing_the_cards_q288(self):
        for answers, n in ((("no",), 0), (("yes", "no"), 1), (("yes", "yes"), 2)):
            state = perform({"center": {"card": R51, "cheers": [BLUE, RED]}, "holopower": [ART, SD, SD]}, {"center": LIZ_1})
            arts(state)
            for x in answers:
                self.assertEqual(len(state.players[0].holopower), 3)  # 決定張數之前都還沒翻
                go(state, "pay_cost", A(x))
            self.assertEqual((len(state.players[0].holopower), state.players[1].center.damage), (3 - n, 60 + 50 * n))
        state = perform({"center": {"card": R51, "cheers": [BLUE, RED]}, "holopower": [SD]}, {"center": LIZ_1})
        arts(state)
        go(state, "pay_cost", A("yes"))  # 只有 1 張就不問第 2 張
        self.assertEqual(state.players[1].center.damage, 110)

    def test_51_collab_fetches_a_culture_support(self):
        state = board({"center": SD, "back": [R51], "hand": [SD], "deck": [SD, SHIMEJI, ART, R20]})
        collab(state)
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {ART})
        go(state, "search_deck", A("choose_card", ART))
        self.assertEqual(hand(state), sorted([SD, ART]))

    def test_50_bloom_once_per_turn(self):
        state = bloomed(R50, R46, holopower=[SD] * 5, deck=[M7, M4, SD], hand=[LIZ_D])
        go(state, "to_holopower", A("to_holopower", LIZ_D))
        self.assertEqual((hand(state), len(state.players[0].holopower)), (sorted([M7, M4]), 6))
        self.assertEqual(numbers(state, state.players[0].holopower)[0], LIZ_D)
        state = bloomed(R50, R46, holopower=[SD] * 4)
        self.assertEqual(state.pending.kind, "main")
        state = board({"center": R46, "back": [R47], "hand": [R50, R50, SD], "holopower": [SD] * 5})
        go(state, "main", A("bloom", R50, uid(state, 0, "center")))
        go(state, "to_holopower", A("to_holopower", SD))
        n = len(state.players[0].hand)
        go(state, "main", A("bloom", R50, uid(state, 0, "back")))
        self.assertEqual((state.pending.kind, len(state.players[0].hand)), ("main", n - 1))

    def test_49_hp_and_arts(self):
        for n, hp in ((2, 160), (3, 190)):
            state = perform({"center": {"card": R49, "cheers": [BLUE, RED]}, "archive": CULTURE3[:n] + [SHIMEJI]},
                            {"center": LIZ_1, "back": [LIZ_1]})
            self.assertEqual(max_hp_of(state, state.players[0].center), hp)
            arts(state)
            if n == 3:
                go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "back")))
            self.assertEqual(state.players[1].back[0].damage, 30 if n == 3 else 0)

    def test_48_collab_and_arts(self):
        state = board({"center": SD, "back": [R48, R20], "hand": [SD], "holopower": [], "deck": [R52, SD], "cheer_deck": [RED, BLUE]})
        u, other = uid(state, 0, "back"), uid(state, 0, "back", 1)
        collab(state)
        go(state, "pay_cost", A("yes"))  # 聯動時放上去的那張就能付（Q274、8.4）
        self.assertEqual({a.args[0] for a in state.pending.options}, {u, other})  # 只能送給 #ReGLOSS
        go(state, "send_cheer", A("send_cheer", other))
        self.assertEqual(attached(state, other), [RED])
        self.assertIn(R52, hand(state))
        state = perform({"center": {"card": R48, "cheers": [BLUE]}, "back": [SD], "archive": [RED]})
        arts(state)
        self.assertIn(A("skip"), state.pending.options)
        go(state, "choose_cheer", A("choose_card", RED))
        self.assertEqual(attached(state, uid(state, 0, "center")), sorted([RED, BLUE]))

    def test_47_collab_q793(self):
        """後攻第一回合：聯動時剛放上去的ホロパワー也能拿，之後抽 1。"""
        state = board({"center": SD, "back": [R47], "hand": [SD], "deck": [ART, M7, SD]}, first_player=1, turns_taken=(1, 1))
        collab(state)
        go(state, "holopower_pick", A("choose_card", ART))
        self.assertEqual(hand(state), sorted([SD, ART, M7]))
        state = board({"center": SD, "back": [R47], "hand": [SD], "deck": [SHIMEJI, M7, SD], "holopower": [ART]})
        collab(state)
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {ART})  # しめじダンス不是 #文化
        go(state, "holopower_pick", A("skip"))
        self.assertEqual(hand(state), [SD])

    def test_46_arts_puts_two_debuts_on_stage(self):
        state = perform({"center": {"card": R46, "cheers": [BLUE]}, "holopower": [SD], "deck": [SD, R20, R47, R48, R20]})
        arts(state)
        go(state, "pay_cost", A("yes"))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {R20, R47})  # 1st 和別人不行
        go(state, "search_deck", A("choose_card", R20))
        go(state, "search_deck", A("choose_card", R47))
        self.assertEqual([state.card_number[h.top] for h in state.players[0].back], [R20, R47])
        state = perform({"center": {"card": R46, "cheers": [BLUE]}, "holopower": [], "deck": [R20]})
        arts(state)
        self.assertEqual(state.players[0].back, [])

    def test_33_bloom_needs_a_mushroom_event_this_turn(self):
        def go33(first):
            state = board({"oshi": OR, "center": R20, "hand": [R33, SHIMEJI, SD], "archive": [R20], "deck": [M7, M4, SD]})
            if first:
                play(state, SHIMEJI)
            go(state, "main", A("bloom", R33, uid(state, 0, "center")))
            return state
        self.assertEqual(hand(go33(True)), sorted([SD, R20, M7, M4]))
        self.assertEqual(hand(go33(False)), sorted([SD, SHIMEJI]))

    def test_33_arts(self):
        state = perform({"center": {"card": R33, "cheers": ["hY02-006"]}, "archive": [RED]})
        arts(state)
        go(state, "choose_cheer", A("skip"))
        self.assertEqual(arch(state), [RED])

    def test_shimeji(self):
        state = board({"oshi": OR, "center": SD, "hand": [SHIMEJI, SD], "archive": [R20, R52, M7, MUSEUM], "cheer_deck": [RED, BLUE]})
        play(state, SHIMEJI)
        self.assertEqual(set(state.pending.options), {A("choose_card", R20), A("choose_card", R52)})
        go(state, "archive_to_hand", A("choose_card", R52))
        self.assertEqual((hand(state), arch(state)), (sorted([SD, R52]), sorted([RED, R20, M7, MUSEUM, SHIMEJI])))
        state = board({"oshi": OM, "center": SD, "hand": [SHIMEJI, SD], "archive": [R20]})
        self.assertEqual(acts(state, "support"), [])

    def test_we_are_regloss(self):
        for opp_back, extra in (([], 0), ([LIZ_D], 1)):
            state = board({"center": R20, "hand": [REGLOSS, LIZ_D], "deck": [SD, R46, R52, M7]}, {"center": LIZ_1, "back": opp_back})
            play(state, REGLOSS)
            go(state, "search_deck", A("choose_card", R46))
            go(state, "search_deck", A("choose_card", R52))
            if extra:
                go(state, "archive_hand", A("choose_card", LIZ_D))
            self.assertEqual(len(state.players[0].hand), 3)
            self.assertEqual(LIZ_D in arch(state), bool(extra))
            self.assertTrue(state.players[0].limited_done)
        state = board({"center": R20, "back": [SD], "hand": [REGLOSS, SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_collab_pc_q341(self):
        state = board({"oshi": OR, "center": SD, "hand": [COLLAB_PC, SD], "holopower": [M7, M4], "deck": [R46, R47, R48, M5]})
        play(state, COLLAB_PC)
        self.assertIn(M7, arch(state))  # 從最新的開始（Q182）
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {R47, R48})
        state = board({"oshi": OR, "center": SD, "hand": [COLLAB_PC, SD], "holopower": []})
        self.assertEqual(acts(state, "support"), [])

    def test_museum(self):
        for n, sent in ((2, False), (3, True)):
            state = board({"oshi": OR, "center": R20, "hand": [MUSEUM, LIZ_D], "archive": CULTURE3[:n], "deck": [M7, M4, SD],
                           "cheer_deck": [BLUE]})
            play(state, MUSEUM)  # 使用中的這張還不在存檔區，不算進 3 張
            go(state, "to_holopower", A("to_holopower", LIZ_D))
            self.assertEqual(hand(state), sorted([M7, M4]))
            self.assertEqual(attached(state, uid(state, 0, "center")), [BLUE] if sent else [])
            self.assertEqual(numbers(state, state.players[0].holopower), [LIZ_D])
        state = board({"oshi": OM, "center": R20, "hand": [MUSEUM, ART, SD]})
        self.assertEqual(acts(state, "support"), [])

    def test_art_museum_once_per_turn(self):
        state = board({"oshi": OR, "center": SD, "hand": [ART, ART, SD], "deck": [M7, SD], "holopower": [M4]})
        play(state, ART)
        self.assertEqual(numbers(state, state.players[0].holopower), [M7, M4])
        self.assertEqual(acts(state, "support"), [])


class RadenGreen(unittest.TestCase):
    def test_25_collab_finds_a_mushroom_event(self):
        state = board({"center": SD, "back": [R25], "hand": [SD], "deck": [SD, DANCE, "hBP06-086", SD]})
        collab_from_back(state)
        self.assertEqual({a.args for a in state.pending.options if a.kind == "choose_card"}, {(DANCE,)})
        go(state, "search_deck", A("choose_card", DANCE))
        self.assertEqual(numbers(state, state.players[0].hand), [SD, DANCE])

    def green4(self):
        return {"card": R25, "cheers": ["hY02-001", "hY02-001", RED, RED]}

    def test_25_moves_one_cheer_each_to_two_members_q620(self):
        state = perform({"oshi": R_OSHI, "center": self.green4(), "back": [SD, SD]}, {"center": BIG})
        arts(state)
        first = next(a for a in state.pending.options if a.kind == "move_cheer")
        go(state, "move_cheer", first)
        if state.pending.kind == "move_cheer":
            self.assertNotIn(A("skip"), state.pending.options)
            self.assertNotIn(first.args[2], {a.args[2] for a in state.pending.options})
            apply(state, state.pending.options[0])
        self.assertEqual([len(b.attached) for b in state.players[0].back], [1, 1])
        self.assertEqual(state.players[1].center.damage, 140 + 30)

    def test_sp_shows_every_copy_in_the_archive(self):
        """hBP04-002 的 SP：從整個存檔區選，畫面照實際張數擺（不是只看這次付掉的 Holo 能量）。"""
        from holotcg.human import copies
        state = board({"oshi": R_OSHI, "center": RADEN, "archive": [DANCE] * 3, "holopower": [SD] * 3})
        go(state, "main", A("oshi_skill", "sp"))
        while state.pending.kind != "archive_to_hand":
            apply(state, state.pending.options[0])
        self.assertEqual(copies(state, state.pending, A("choose_card", DANCE)), 2)  # 第一張一定要拿，只有一種時自動拿了，還剩 2 張

    def test_25_may_decline_and_needs_raden_oshi(self):
        state = perform({"oshi": R_OSHI, "center": self.green4(), "back": [SD, SD]}, {"center": BIG})
        arts(state)
        go(state, "move_cheer", A("skip"))
        self.assertEqual(state.players[1].center.damage, 140)
        state = perform({"center": self.green4(), "back": [SD, SD]}, {"center": BIG})
        arts(state)
        self.assertEqual(state.players[1].center.damage, 140)

    def test_25_needs_two_back_members_q383(self):
        state = perform({"oshi": R_OSHI, "center": self.green4(), "back": [SD]}, {"center": BIG})
        arts(state)
        self.assertEqual((state.players[1].center.damage, len(state.players[0].back[0].attached)), (140, 0))

    def test_23_moves_one_cheer_when_downed_in_the_opponents_turn(self):
        hero = {"card": R23, "cheers": [RED, BLUE], "damage": 120}
        state = perform({"center": {"card": LIZ_1, "cheers": [RED] * 4}},
                        {"center": hero, "back": [RADEN, SD]})
        arts(state)
        self.assertEqual(state.pending.kind, "move_cheer")
        self.assertEqual({a.args[2] for a in state.pending.options if a.kind == "move_cheer"}, {uid(state, 1, "back", 0)})
        self.assertIn(A("skip"), state.pending.options)
        to = uid(state, 1, "back", 0)
        apply(state, next(a for a in state.pending.options if a.kind == "move_cheer"))
        self.assertEqual(len(cheers(state, to)) >= 1, True)

    def test_oshi_sends_a_cheer_from_the_archive_to_regloss(self):
        state = board({"oshi": R_OSHI, "center": SD, "back": [RADEN], "holopower": [SD] * 4, "archive": [RED]})
        go(state, "main", A("oshi_skill", "oshi"))
        for _ in range(2):
            if state.pending.kind in ("choose_cheer", "send_cheer"):
                apply(state, state.pending.options[0])
        self.assertEqual((cheers(state, uid(state, 0, "back")), len(state.players[0].holopower)), ([RED], 2))

    def test_oshi_needs_a_target(self):
        for spec in ({"center": SD, "archive": [RED]}, {"center": RADEN, "archive": [SD]}):
            state = board({"oshi": R_OSHI, "holopower": [SD] * 4, **spec})
            self.assertNotIn(A("oshi_skill", "oshi"), legal_actions(state))

    def test_sp_returns_events_and_draws_one_per_two(self):
        for n, drawn in ((1, 0), (2, 1), (3, 1), (4, 2)):
            state = board({"oshi": R_OSHI, "center": SD, "hand": [SD], "holopower": [SD] * 2, "archive": [DANCE] * 5 + ["hBP06-086", "hBP06-085"]})
            go(state, "main", A("oshi_skill", "sp"))
            for _ in range(n - 1):  # 第 1 張一定要拿，只有一種就自動拿了
                go(state, "archive_to_hand", A("choose_card", DANCE))
            if n < 4:
                go(state, "archive_to_hand", A("skip"))
            self.assertEqual((len(state.players[0].hand), state.pending.kind), (1 + n + drawn, "main"))

    def test_4_sends_a_cheer_to_a_back_member_only_on_the_second_players_first_turn(self):
        for kw, n in ((SECOND_FIRST, 1), ({}, 0)):
            state = board({"center": SD, "back": [R4, SD]}, **kw)
            other = uid(state, 0, "back", 1)
            collab_from_back(state)
            if state.pending.kind == "send_cheer":
                apply(state, state.pending.options[0])
            self.assertEqual(len(cheers(state, other)), n)


class MaitakeDance(unittest.TestCase):
    def can(self, center, *back):
        state = board({"hand": [DANCE], "center": center, "back": list(back)})
        return any(a.args[0] == DANCE for a in acts(state, "support"))

    def test_only_raden_with_three_cheers_q406(self):
        state = board({"hand": [DANCE, SD], "center": {"card": RADEN, "cheers": [RED] * 3}})
        play_support(state, DANCE)
        self.assertEqual(state.pending.kind, "main")
        self.assertEqual(F.arts_other_bonus(state, state.players[0].center), 10)

    def test_must_move_when_nothing_else_would_change_q429(self):
        state = board({"hand": [DANCE, SD], "center": {"card": RADEN, "cheers": [RED] * 2}, "back": [{"card": SD, "cheers": [BLUE]}]})
        play_support(state, DANCE)
        if state.pending.kind == "choose_holomem":
            go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
        if state.pending.kind == "move_cheer":
            self.assertNotIn(A("skip"), state.pending.options)
            apply(state, state.pending.options[0])
        me = state.players[0].center
        self.assertEqual((len(cheers(state, me.uid)), F.arts_other_bonus(state, me)), (3, 10))

    def test_not_playable_without_any_change_q429(self):
        self.assertFalse(self.can({"card": RADEN, "cheers": [RED] * 2}))
        self.assertFalse(self.can({"card": SD, "cheers": [RED] * 3}))
        self.assertTrue(self.can({"card": RADEN, "cheers": []}, {"card": SD, "cheers": [RED]}))

    def test_the_bonus_is_decided_when_used_q424(self):
        state = board({"hand": [DANCE, DANCE, SD], "center": {"card": RADEN}, "back": [{"card": SD, "cheers": [BLUE] * 3}]})
        play_support(state, DANCE)
        go(state, "move_cheer", next(a for a in state.pending.options if a.kind == "move_cheer"))  # 第 1 張一定要移，只有一種移法就自動移了
        me = state.players[0].center
        self.assertEqual((len(cheers(state, me.uid)), F.arts_other_bonus(state, me)), (2, 0))
        play_support(state, DANCE)
        if state.pending.kind == "move_cheer":
            apply(state, state.pending.options[0])
        self.assertEqual((len(cheers(state, me.uid)), F.arts_other_bonus(state, me)), (3, 10))


if __name__ == "__main__":
    unittest.main()
