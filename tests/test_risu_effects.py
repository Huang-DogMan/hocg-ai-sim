"""アユンダ・リス牌組的 15 種卡。每種有能力的卡至少一個測試；Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import arts, board, go, make_state, perform
from helpers import BLUE, LIZ_1, LIZ_D, OSHI_LIZ, RED, SHIORI_D, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.ai import est_damage
from holotcg.engine import apply, legal_actions
from holotcg.view import observe

SD, GREEN = SHIORI_D, "hY02-006"
OSHI = "hBP10-002"
D20, D21, F22, BUZZ, F24, S25, S26 = (f"hBP10-0{n}" for n in range(20, 27))
D73, F76, F77, S73, F89 = "hBP03-073", "hBP03-076", "hBP03-077", "hBP05-073", "hBP09-089"
MODE, BANK = "hBP10-086", "hBP10-096"
ALL = (OSHI, D20, D21, F22, BUZZ, F24, S25, S26, D73, F76, F77, S73, F89, MODE, BANK)
GBY = [GREEN, BLUE, YELLOW]
SWORD, FAN, TOUGH = "hBP05-081", "hBP02-100", "hBP08-094"


def g(card, *cheers, **kw):
    return {"card": card, "cheers": list(cheers), **kw}


def on(state, pos="center", p=0, i=0):
    hm_ = state.players[p].back[i] if pos == "back" else getattr(state.players[p], pos)
    return sorted(numbers(state, hm_.attached))


def deck_n(state, p=0):
    """牌組加上ホロパワー：聯動時會把 1 張放進ホロパワー（8.6），不算抽牌。"""
    return len(state.players[p].deck) + len(state.players[p].holopower)


def dmg(state, pos="center"):
    return getattr(state.players[1], pos).damage


def collab(state, i=0):
    go(state, "main", A("collab", uid(state, 0, "back", i)))


def est(state, art=0, pos="center"):
    obs = observe(state, 0)
    return est_damage(obs, obs["you"]["stage"][pos], art, obs["opponent"]["stage"]["center"])


class Oshi(unittest.TestCase):
    def test_all_cards_are_playable(self):
        for n in ALL:
            self.assertIn(n, F.PLAYABLE_CARDS)

    def start(self, center=D21, oshi=OSHI, cheers=3, **kw):
        return make_state({"oshi": oshi, "center": center, "back": [D73], "cheer_deck": [GREEN] * cheers, "deck": [SD] * 9},
                          {"center": LIZ_1, "deck": [SD] * 9}, at="start", **kw)

    def test_stage_skill_starts_a_second_cheer_step(self):
        """7.4：第二次也是翻最上面 1 張，送給自己的成員；每回合 1 次。"""
        state = self.start()
        self.assertFalse(observe(state, 0)["you"]["used"]["oshi_stage"])
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "center")))
        self.assertEqual((state.step, state.pending.kind, state.pending.info["source"]), ("cheer", "send_cheer", "cheer_step"))
        self.assertTrue(observe(state, 0)["you"]["used"]["oshi_stage"])
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual((state.pending.kind, on(state), on(state, "back"), len(state.players[0].cheer_deck)), ("main", [GREEN], [GREEN], 1))

    def test_stage_skill_needs_risu_in_the_center(self):
        for kw in ({"center": LIZ_1}, {"oshi": OSHI_LIZ}):
            state = self.start(**kw)
            go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
            self.assertEqual(state.pending.kind, "main")

    def test_stage_skill_with_one_or_no_cheer_left(self):
        state = self.start(cheers=1)
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")
        self.assertEqual(self.start(cheers=0).pending.kind, "main")

    def test_stage_skill_works_again_on_the_next_own_turn(self):
        state = self.start(cheers=5)
        seen = 0
        while not (state.turn_player == 0 and state.turn >= 6 and state.pending.kind == "main"):
            seen += state.pending.kind == "send_cheer" and state.turn_player == 0
            k = {"main": "end_main", "performance": "end_performance"}.get(state.pending.kind)
            apply(state, A(k) if k else state.pending.options[0])
        self.assertEqual(seen, 4)

    def skill(self, center=D21, archive=(), **kw):
        state = board({"oshi": OSHI, "center": center, "holopower": [SD] * 5, "archive": list(archive), **kw})
        go(state, "main", A("oshi_skill", "oshi"))
        return state

    def test_oshi_skill_sends_every_green_blue_yellow_cheer_to_the_center(self):
        state = self.skill(archive=[GREEN, BLUE, YELLOW, GREEN, RED, SD])
        self.assertEqual((on(state), len(state.players[0].holopower)), (sorted([GREEN, GREEN, BLUE, YELLOW]), 0))
        self.assertEqual(sorted(numbers(state, state.players[0].archive)), sorted([RED, SD] + [SD] * 5))
        self.assertEqual(state.turn_effects, [])  # 場上只有 4 張

    def test_oshi_skill_works_on_any_center(self):
        self.assertEqual(on(self.skill(center=LIZ_1, archive=[GREEN])), [GREEN])

    def test_oshi_skill_buffs_risu_when_the_stage_has_ten_cheers(self):
        """送完之後數場上的吶喊：不限顏色、不限在誰身上。只有アユンダ・リス +50，而且這回合之後才上場的不算（10.10.2）。"""
        for reds, want in ((7, 50), (6, 0)):
            state = self.skill(center=g(F76), archive=GBY, back=[g(LIZ_1, *[RED] * reds)], hand=[D21])
            self.assertEqual(est(state), 20 + want)  # 送完身上有 3 張
        state = self.skill(center=g(LIZ_1, *[RED] * 9), archive=[GREEN], back=[D21])
        self.assertEqual(est(state), 40)  # 中心不是アユンダ・リス
        self.assertEqual(sum(e["kind"] == "arts_plus_group" for e in state.turn_effects), 1)


class Batch10(unittest.TestCase):
    def test_d20_collab_needs_all_three_colors_q816(self):
        for cheers, asks in ((GBY, True), ([GREEN], False), ([GREEN, BLUE, RED], False)):
            state = board({"center": g(LIZ_1, *cheers), "back": [D20], "deck": [SD, D73, F22, LIZ_D]})
            collab(state)
            self.assertEqual(state.pending.kind == "search_deck", asks)
            if asks:
                self.assertEqual({a.args for a in state.pending.options}, {(D73,), ()})
                apply(state, A("choose_card", D73))
                self.assertEqual(numbers(state, [h.top for h in state.players[0].back]), [D73])

    def test_d20_arts_draws_with_a_green_cheer(self):
        for c, n in ((GREEN, 9), (BLUE, 10)):
            state = perform({"center": g(D20, c)})
            arts(state)
            self.assertEqual((dmg(state), deck_n(state)), (20, n))

    def test_d21_collab_on_the_second_players_first_turn(self):
        def make(turns, first):
            state = board({"center": LIZ_1, "back": [D21], "cheer_deck": [GREEN, BLUE, YELLOW]}, turns_taken=turns, first_player=first)
            collab(state)
            return state
        state = make((1, 1), 1)
        self.assertEqual({a.args[:1] for a in state.pending.options}, {(GREEN,), (BLUE,)})  # 一定要送（10.7.2.3.1）
        apply(state, A("cheer_to", BLUE, uid(state, 0, "center")))
        self.assertEqual((on(state), numbers(state, state.players[0].archive), numbers(state, state.players[0].cheer_deck)), ([BLUE], [GREEN], [YELLOW]))
        self.assertEqual(state.pending.kind, "main")
        for turns, first in (((2, 2), 1), ((1, 0), 0)):
            self.assertEqual(make(turns, first).pending.kind, "main")

    def test_f22_collab_heals_30_with_three_colors(self):
        for cheers, left in ((GBY, 20), ([GREEN], 50)):
            state = board({"center": g(LIZ_1, *cheers, damage=50), "back": [F22]})
            collab(state)
            go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
            self.assertEqual(state.players[0].center.damage, left)

    def test_f22_arts_checks_blue_and_yellow_separately(self):
        for extra, d, n in ((RED, 40, 10), (BLUE, 60, 10), (YELLOW, 40, 9)):
            state = perform({"center": g(F22, GREEN, extra)})
            self.assertEqual(est(state), d)
            arts(state)
            self.assertEqual((dmg(state), deck_n(state)), (d, n))

    def test_buzz_sends_first_and_then_counts_ten_q817(self):
        """12.3.4.2：先送吶喊再算；10 張同色也算（Q817）；紅色的不算。"""
        for cheers, want in (([GREEN] * 9, 260), ([GREEN] * 8, 60), ([GREEN] * 8 + [RED], 60), ([GREEN] * 10, 260)):
            state = perform({"center": g(BUZZ, *cheers), "back": [D73, F76], "cheer_deck": [GREEN]}, {"center": LIZ_1, "back": [LIZ_1]})
            state.fired = []  # 要記下每一擊的數字
            self.assertEqual(est(state), want)
            arts(state)  # 只能送給 Buzz，只有 1 位就不用選
            self.assertEqual(state.strikes[0]["amount"], want)

    def test_buzz_can_send_to_another_id1_buzz(self):
        state = perform({"center": g(BUZZ, *[GREEN] * 9), "back": [BUZZ], "cheer_deck": [GREEN]}, {"center": g(BUZZ)})
        arts(state)
        go(state, "send_cheer", A("send_cheer", uid(state, 0, "back")))
        self.assertEqual((dmg(state), on(state, "back")), (60, [GREEN]))

    def test_buzz_down_costs_two_lives(self):
        self.assertEqual(F.card_db()[BUZZ].life_loss_on_down, 2)

    def test_f24_bloom_pays_a_cheer_and_looks_at_four(self):
        def make(*cheers):
            state = board({"center": g(D21, *cheers), "hand": [F24], "deck": [LIZ_D, S26, SD, D73, F22]})
            go(state, "main", A("bloom", F24, uid(state, 0, "center")))
            return state
        self.assertEqual(make().pending.kind, "main")  # 沒有吶喊付不出來
        state = make(GREEN)
        apply(state, A("skip"))
        self.assertEqual((state.pending.kind, on(state)), ("main", [GREEN]))
        state = make(GREEN)
        apply(state, A("pay_cheers", (GREEN,)))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {S26, D73})  # 第 5 張看不到
        apply(state, A("choose_card", S26))
        while state.pending.kind == "to_deck_bottom":
            apply(state, state.pending.options[0])
        self.assertEqual((numbers(state, state.players[0].hand), numbers(state, state.players[0].deck)[0], deck_n(state)), ([S26], F22, 4))

    def test_s25_bloom_moves_up_to_three(self):
        state = board({"center": g(F22, *GBY), "back": [D73], "hand": [S25]})
        go(state, "main", A("bloom", S25, uid(state, 0, "center")))
        c, b = uid(state, 0, "center"), uid(state, 0, "back")
        go(state, "move_cheer", A("move_cheer", c, GREEN, b))
        self.assertNotIn(A("move_cheer", b, GREEN, c), state.pending.options)  # 選 1～3 張：同一張不能搬兩次
        go(state, "move_cheer", A("move_cheer", c, BLUE, b))
        go(state, "move_cheer", A("skip"))
        self.assertEqual((on(state), on(state, "back")), ([YELLOW], sorted([GREEN, BLUE])))

    def test_s25_arts_draws_two_with_three_colors(self):
        for cheers, n in ((GBY, 8), ([GREEN, GREEN, BLUE], 10)):
            state = perform({"center": g(S25, *cheers)})
            arts(state)
            self.assertEqual((dmg(state), deck_n(state)), (140, n))

    def six(self, pos="center", foe=None, cheer_deck=(), **kw):
        me = {pos: g(S26, *GBY, *GBY), "back": [D73, LIZ_1], "cheer_deck": list(cheer_deck)}
        if pos == "collab":
            me["center"] = g(LIZ_1, RED)  # 還有別人能打，回合不會自己結束
        return perform({**me, **kw}, foe or {"center": g(BUZZ)})

    def test_s26_arts_in_the_center(self):
        state = self.six()
        arts(state)
        self.assertEqual((on(state), deck_n(state), len(state.players[0].holopower), len(state.players[0].hand)), ([], 8, 2, 2))
        self.assertEqual({a.args[0] for a in state.pending.options}, {uid(state, 0, "center"), uid(state, 0, "back")})  # 只有 #ID1期生
        apply(state, A("choose_holomem", uid(state, 0, "back")))
        go(state, "choose_cheer", A("choose_card", GREEN))
        self.assertNotIn(A("skip"), state.pending.options)  # 2 張都要送
        go(state, "choose_cheer", A("choose_card", BLUE))
        self.assertEqual((on(state, "back"), dmg(state)), (sorted([GREEN, BLUE]), 240))

    def test_s26_arts_as_a_collab_does_nothing_else_q791(self):
        state = self.six("collab")
        arts(state, pos="collab")
        self.assertEqual((len(on(state, "collab")), deck_n(state), dmg(state)), (6, 10, 240))

    def test_s26_damage_cannot_be_reduced_with_an_empty_cheer_deck(self):
        """5.22.3.1：軽減されない；5.22.4、Q539、Q613：「受けない」也是全部軽減。牌組還有吶喊就照樣會減。"""
        foe = {"center": g("hBP09-029", FAN, FAN)}
        for deck, want in (((), 240), ((GREEN,), 220)):
            state = self.six("collab", foe, deck)
            self.assertEqual(est(state, pos="collab"), want)
            arts(state, pos="collab")
            self.assertEqual(dmg(state), want)

    def test_s26_ignores_the_minus_300_guard(self):
        for deck, want in (((), 240), ((GREEN,), 0)):
            state = self.six("collab", None, deck)
            state.turn_effects.append({"kind": "first_arts_minus", "uid": uid(state, 1, "center"), "amount": 300, "player": 1,
                                       "eid": f"{TOUGH}:support", "until": "next_opp_turn"})
            self.assertEqual(max(0, est(state, pos="collab")), want)
            arts(state, pos="collab")
            self.assertEqual(dmg(state), want)
            self.assertEqual(any(e["kind"] == "first_arts_minus" for e in state.turn_effects), not deck)  # 沒減到就沒用掉（Q680）


class Yellow(unittest.TestCase):
    def test_d73_moves_a_cheer_to_korone(self):
        korone = next(n for n, c in sorted(F.card_db().items()) if c.is_holomem and c.has_name("戌神ころね"))  # 還沒收錄，直接擺上場
        state = perform({"center": g(D73, *GBY), "back": [korone, D21]})
        arts(state, 1)
        self.assertEqual({a.args[2] for a in state.pending.options if a.kind == "move_cheer"}, {uid(state, 0, "back")})
        apply(state, A("move_cheer", uid(state, 0, "center"), BLUE, uid(state, 0, "back")))
        self.assertEqual((on(state, "back"), dmg(state)), ([BLUE], 60))

    def test_d73_without_korone(self):
        state = perform({"center": g(D73, *GBY), "back": [D21]})
        arts(state, 1)
        self.assertEqual((len(on(state)), dmg(state)), (3, 60))

    def test_f76_bloom_searches_green_or_yellow(self):
        state = board({"center": D21, "hand": [F76], "cheer_deck": [BLUE, GREEN, YELLOW, RED]})
        go(state, "main", A("bloom", F76, uid(state, 0, "center")))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {GREEN, YELLOW})
        apply(state, A("cheer_to", YELLOW, uid(state, 0, "center")))
        self.assertEqual((on(state), len(state.players[0].cheer_deck)), ([YELLOW], 3))

    def test_f77_bloom_brings_an_id1_debut_q335(self):
        def make(backs):
            state = board({"center": D21, "back": [SD] * backs, "hand": [F77], "deck": [D20, F22, LIZ_D]})
            go(state, "main", A("bloom", F77, uid(state, 0, "center")))
            return state
        state = make(4)
        self.assertEqual({a.args for a in state.pending.options}, {(D20,), ()})  # 可以不選
        apply(state, A("choose_card", D20))
        self.assertEqual(state.players[0].stage_count(), 6)
        self.assertEqual(make(5).pending.kind, "main")  # 已經 6 人

    def test_s73_collab_sends_to_risu_and_draws(self):
        state = board({"center": LIZ_1, "back": [S73, D21], "cheer_deck": [GREEN, BLUE, YELLOW, RED]})
        collab(state)
        self.assertEqual({a.args for a in state.pending.options if a.args},
                         {(c, uid(state, 0, *w)) for c in GBY for w in (("collab",), ("back",))})
        self.assertNotIn("skip", [a.kind for a in state.pending.options])  # 一定要送（10.7.2.3.1）
        apply(state, A("cheer_to", BLUE, uid(state, 0, "back")))
        go(state, "to_cheer_deck_bottom", A("cheer_to_bottom", YELLOW))
        while state.pending.kind == "to_cheer_deck_bottom":
            apply(state, state.pending.options[0])
        self.assertEqual((numbers(state, state.players[0].cheer_deck), deck_n(state), state.pending.kind), ([RED, YELLOW, GREEN], 9, "main"))

    def test_s73_collab_draws_with_an_empty_cheer_deck_q468(self):
        state = board({"center": LIZ_1, "back": [S73], "cheer_deck": []})
        collab(state)
        self.assertEqual((deck_n(state), state.pending.kind), (9, "main"))

    def test_s73_arts_counts_up_to_ten_cheers_on_id1_members(self):
        for back, oshi, want in ((3, OSHI, 100), (9, OSHI, 150), (3, OSHI_LIZ, 50)):
            state = perform({"oshi": oshi, "center": g(S73, YELLOW, GREEN), "back": [g(D21, *[GREEN] * back), g(LIZ_1, RED)]})
            self.assertEqual(est(state), want)
            arts(state)
            self.assertEqual(dmg(state), want)

    def test_f89_bloom_buffs_with_three_colors(self):
        for cheers, want in ((GBY, 80), ([YELLOW, GREEN], 50)):
            state = board({"center": g(D21, *cheers), "back": [D73], "hand": [F89]})
            go(state, "main", A("bloom", F89, uid(state, 0, "center")))
            if want == 80:
                go(state, "choose_holomem", A("choose_holomem", uid(state, 0, "center")))
            self.assertEqual((state.pending.kind, est(state)), ("main", want))

    def test_f89_arts_sends_a_cheer_to_id1(self):
        for oshi, n in ((OSHI, 2), (OSHI_LIZ, 3)):  # リズ是紅色
            state = perform({"oshi": oshi, "center": g(F89, YELLOW, GREEN), "back": [D21, LIZ_1], "cheer_deck": GBY})
            arts(state)
            if n == 2:
                self.assertEqual(len(state.pending.options), 2)
                apply(state, A("send_cheer", uid(state, 0, "back")))
                self.assertEqual(on(state, "back"), [GREEN])
            self.assertEqual((len(state.players[0].cheer_deck), dmg(state)), (n, 50))


class Supports(unittest.TestCase):
    def mode(self, oshi=OSHI, archive=(), foe=None, hand=(MODE, MODE)):
        return board({"oshi": oshi, "center": D21, "hand": list(hand)}, {"center": LIZ_1, **(foe or {}), "archive": list(archive)})

    def use(self, state):
        go(state, "main", A("support", MODE))
        return state

    def can(self, state, card=MODE):
        return A("support", card) in legal_actions(state)

    def test_mode_needs_the_oshi_and_something_to_do(self):
        tool = {"center": g(LIZ_1, SWORD)}
        self.assertFalse(self.can(self.mode(OSHI_LIZ, [SD], tool)))
        self.assertFalse(self.can(self.mode(archive=[GREEN])))  # 只有吶喊（10.7.2.3.7）
        self.assertTrue(self.can(self.mode(archive=[SD])))
        self.assertTrue(self.can(self.mode(foe=tool)))

    def test_mode_returns_an_archived_card_to_the_opponents_deck_bottom(self):
        state = self.use(self.mode(archive=[SD, GREEN, SWORD, LIZ_D], foe={"center": g(LIZ_1, SWORD), "deck": [SD] * 3}))
        self.assertEqual({a.args for a in state.pending.options}, {(True,), (False,)})
        apply(state, A("mode", True))
        self.assertEqual((state.pending.player, {a.args for a in state.pending.options}), (0, {(SD,), (SWORD,), (LIZ_D,)}))  # 吶喊不行，不能不選
        apply(state, A("choose_card", LIZ_D))
        foe = state.players[1]
        self.assertEqual((numbers(state, foe.deck)[-1], len(foe.archive)), (LIZ_D, 3))
        self.assertEqual(observe(state, 1)["you"]["known_deck_positions"], [[0, LIZ_D]])  # 公開的動作，對手知道牌組底是什麼
        self.assertFalse(self.can(state))  # 每回合 1 次

    def test_mode_opponent_chooses_the_tool(self):
        state = self.use(self.mode(foe={"center": g(LIZ_1, SWORD, GREEN), "back": [g(LIZ_D, "hBP01-114")]}))
        self.assertEqual((state.pending.kind, state.pending.player, len(state.pending.options)), ("archive_tool", 1, 2))  # 只有一種做得到，不用問
        apply(state, next(a for a in state.pending.options if a.args[1] == "hBP01-114"))
        self.assertEqual((numbers(state, state.players[1].archive), on(state, p=1)), (["hBP01-114"], sorted([SWORD, GREEN])))

    def test_mode_tool_that_gave_hp_downs_after_archiving_q812_q813(self):
        """Q812、Q813：先存檔，HP 變少才在檢查時機處理擊倒。ティラノサウルス還沒收錄，改用給 HP 的ホロシールド。"""
        shield, kaela = "hBP09-106", "hBP09-044"
        hp = F.card_db()[kaela].hp
        state = self.mode(foe={"center": g(kaela, shield, damage=hp), "back": [LIZ_1]})
        self.assertEqual(state.pending.kind, "main")  # 靠ホロシールド撐著
        self.use(state)
        while state.pending.kind in ("choose_mode", "archive_tool"):
            apply(state, state.pending.options[0])
        self.assertIn(kaela, numbers(state, state.players[1].archive))
        self.assertEqual(len(state.players[1].life), 4)

    def bank(self, hand=1, deck=4, **kw):
        state = board({"oshi": OSHI, "center": g(D21, GREEN), "hand": [BANK] + [LIZ_D] * hand, "deck": [SD, D73, F22, F76][:deck]}, **kw)
        go(state, "main", A("support", BANK))
        return state

    def test_bank_draws_four_and_archives_two_at_the_performance_step(self):
        state = self.bank()
        self.assertEqual((len(state.players[0].hand), state.pending.kind), (5, "main"))
        go(state, "main", A("end_main"))
        go(state, "archive_hand", A("choose_card", LIZ_D))
        go(state, "archive_hand", A("choose_card", SD))
        self.assertEqual((state.pending.kind, len(state.players[0].hand), state.turn_effects), ("performance", 3, []))
        self.assertEqual(sorted(numbers(state, state.players[0].archive)), sorted([BANK, LIZ_D, SD]))

    def test_bank_with_too_few_cards_in_hand(self):
        state = self.bank(hand=0, deck=1)
        go(state, "main", A("end_main"))
        while state.pending.kind == "archive_hand":
            apply(state, state.pending.options[0])
        self.assertEqual((state.pending.kind, state.players[0].hand), ("performance", []))

    def test_bank_cannot_be_dodged_q811(self):
        """主要步驟只能結束到表演步驟，沒有直接結束回合的選項。"""
        self.assertEqual({a.kind for a in legal_actions(self.bank(hand=0, deck=4)) if a.kind.startswith("end")}, {"end_main"})

    def test_bank_needs_the_oshi(self):
        state = board({"oshi": OSHI_LIZ, "center": D21, "hand": [BANK]})
        self.assertFalse(self.can(state, BANK))


if __name__ == "__main__":
    unittest.main()
