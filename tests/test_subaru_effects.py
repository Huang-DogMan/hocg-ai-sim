"""大空スバル的卡片效果，和同一副牌的ハコス・ベールズ、支援卡。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import acts, arts, board, go, hm, make_state, perform
from helpers import LIZ_1, LIZ_2, RED, YELLOW, A, numbers, uid

from holotcg import effects as F
from holotcg.engine import apply, legal_actions
from holotcg.view import observe

WHITE, SD, OSHI, S9, S8, S67 = "hY01-001", "hBP04-050", "hBP09-001", "hBP09-009", "hBP09-008", "hBP04-067"
S11, S12, S19, S80, S14, B48 = "hBP09-011", "hBP09-012", "hSD19-007", "hBP06-080", "hBP09-014", "hBP09-048"
B47, B72, B50, STAFF, SUBATOMO = "hBP09-047", "hBP01-072", "hBP09-050", "hBP07-091", "hBP06-104"
LAMBDUCK, S04, S10, S13, S70, S78 = "hBP06-083", "hSD19-004", "hBP09-010", "hBP09-013", "hBP04-070", "hBP06-078"
POLICE, SPEED, TORI, HAMMER, SWORD = "hBP09-094", "hBP09-099", "hBP08-099", "hBP04-098", "hBP09-107"
KAELA_D = "hBP04-039"


def hand(state, p=0):
    return sorted(numbers(state, state.players[p].hand))


def hit(me, attacker=None, boost=0, target="center", art=0, **p0):
    """對手回合，對手的中心對我方 target 用藝能；boost 是攻擊方這回合的藝能加成。"""
    att = attacker or {"card": LIZ_1, "cheers": [RED] * 4}
    state = make_state({"oshi": OSHI, "deck": [SD] * 6, "cheer_deck": [WHITE] * 3, **p0, target: me,
                        **({"center": SD} if target != "center" else {})},
                       {"center": att, "deck": [SD] * 6, "cheer_deck": [RED] * 3},
                       turn_player=1, at="performance")
    if boost:
        state.turn_effects.append({"kind": "arts_plus", "uid": uid(state, 1, "center"), "amount": boost, "player": 1})
    apply(state, A("arts", uid(state, 1, "center"), art, uid(state, 0, target)))
    return state


def bloom(number, under, pos="center", **p0):
    state = board({"oshi": OSHI, **({"center": under} if pos == "center" else {"center": S8, "back": [under]}), **p0,
                   "hand": [number, *p0.get("hand", [SD])]})
    go(state, "main", A("bloom", number, uid(state, 0, pos)))
    return state


def attached(state, u):
    return sorted(numbers(state, hm(state, u).attached))


class Oshi(unittest.TestCase):
    def test_stage_skill_lowers_white_for_subaru(self):
        """「秩序を守る署長」：自分の〈大空スバル〉全員のアーツに必要な白-1。"""
        for oshi, ok in ((OSHI, True), ("hSD13-001", False)):
            with self.subTest(oshi=oshi):
                state = perform({"oshi": oshi, "center": {"card": S14, "cheers": [WHITE, WHITE]}})
                self.assertEqual(bool(acts(state, "arts")), ok)

    def test_stage_skill_needs_white_in_the_cost_and_the_name(self):
        state = perform({"oshi": OSHI, "center": {"card": S12, "cheers": [WHITE, RED]},
                         "collab": {"card": B48, "cheers": []}})
        self.assertEqual({a.args[0] for a in acts(state, "arts")}, {uid(state, 0, "center")})  # 白白無 → 白無

    def police(self, opp, deck=(S9, S12, S14, S11), back=()):
        state = board({"oshi": OSHI, "center": S9, "back": list(back), "holopower": [SD] * 2, "deck": list(deck)},
                      {"center": opp, "back": [SD]})
        go(state, "main", A("oshi_skill", "oshi"))
        go(state, "choose_holomem", A("choose_holomem", uid(state, 1, "center")))
        return state

    def test_oshi_puts_a_same_level_subaru_on_the_stage(self):
        for opp, want in ((LIZ_1, {S12, S11}), (SD, {S9}), (LIZ_2, {S14})):
            with self.subTest(opp=opp):
                state = self.police(opp)
                self.assertEqual({a.args[0] for a in state.pending.options if a.kind == "choose_card"}, want)
                n = sorted(want)[0]
                go(state, "search_deck", A("choose_card", n))
                self.assertEqual(numbers(state, [state.players[0].back[-1].top]), [n])
                self.assertEqual(len(state.players[0].holopower), 0)

    def test_oshi_is_not_a_bloom(self):
        """Q765：直接放上舞台，原本的スバル不變。"""
        state = self.police(LIZ_1, back=[S9])
        go(state, "search_deck", A("choose_card", S12))
        self.assertEqual([len(h.stack) for h in state.players[0].back], [1, 1])

    def test_oshi_counts_lambduck_as_subaru(self):
        """Q704。"""
        state = self.police(LIZ_1, deck=[LAMBDUCK, SD])
        self.assertIn(A("choose_card", LAMBDUCK), state.pending.options)

    def test_oshi_target_that_is_also_second(self):
        """Q705、Q706：hBP09-022 讓對手的 1st 也算 2nd，兩種等級都能出。"""
        state = board({"oshi": OSHI, "center": S9, "holopower": [SD] * 2, "deck": [S12, S14]}, {"center": LIZ_1})
        state.turn_effects.append({"kind": "also_second", "uid": uid(state, 1, "center")})
        go(state, "main", A("oshi_skill", "oshi"))  # 對手只有 1 人，自動選
        self.assertEqual({a.args[0] for a in state.pending.options if a.kind == "choose_card"}, {S12, S14})

    def test_oshi_unusable_with_a_full_stage(self):
        state = board({"oshi": OSHI, "center": S9, "back": [SD] * 5, "holopower": [SD] * 2, "deck": [S9]})
        self.assertEqual(acts(state, "oshi_skill"), [])


class Gifts(unittest.TestCase):
    def test_s8_hits_back_after_40_or_more(self):
        for cheers, art, dealt in (([RED], 0, 30), ([RED] * 4, 1, 30)):
            with self.subTest(art=art):
                state = hit({"card": S8, "cheers": [WHITE]}, {"card": LIZ_1, "cheers": cheers}, art=art, back=[SD])
                self.assertEqual(state.players[1].center.damage, dealt)

    def test_s8_needs_40_in_one_hit(self):
        """Q714：合計不算。"""
        state = hit({"card": S8}, {"card": LIZ_1, "cheers": [RED]}, boost=-10)
        self.assertEqual(state.players[1].center.damage, 0)

    def test_s8_still_hits_back_when_downed(self):
        """10.8.7：被擊倒離開舞台，待機中的ギフト照樣發動。"""
        state = hit({"card": S8}, art=1, back=[SD])
        self.assertEqual(state.players[1].center.damage, 30)
        self.assertIn(S8, numbers(state, state.players[0].archive))

    def test_s8_only_in_the_opponents_turn(self):
        state = perform({"center": {"card": S8, "cheers": [WHITE]}}, {"center": {"card": LIZ_1, "cheers": [RED] * 4}})
        apply(state, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertEqual(state.players[0].center.damage, 0)

    def test_s11_draws_2_after_100(self):
        for art, drawn in ((0, 0), (1, 2)):
            with self.subTest(art=art):
                state = hit({"card": S11}, art=art)
                self.assertEqual(len(state.players[0].hand), drawn + 1)  # 自己回合開始再抽 1

    def test_s14_sends_the_attackers_cheers_back_after_200(self):
        state = hit({"card": S14}, {"card": LIZ_1, "cheers": [RED, WHITE, RED, RED]}, boost=60, art=1, back=[SD])
        if state.pending and state.pending.kind == "to_cheer_deck_bottom":
            self.assertEqual(state.pending.player, 1)  # 順序由對手選
            while state.pending and state.pending.kind == "to_cheer_deck_bottom":
                apply(state, state.pending.options[0])
        self.assertEqual(state.players[1].center.attached, [])
        self.assertEqual(sorted(numbers(state, state.players[1].cheer_deck[-4:])), sorted([RED, WHITE, RED, RED]))

    def test_s14_order_is_hidden_from_the_other_side(self):
        """4.1.5.1：公開區域同時放回非公開區域，排順序的人以外不知道順序；自己記得。"""
        state = hit({"card": S14}, {"card": LIZ_1, "cheers": [RED, WHITE, RED, RED]}, boost=60, art=1, back=[SD])
        self.assertEqual((state.pending.kind, state.players[1].center.attached), ("to_cheer_deck_bottom", []))
        order = []
        while state.pending.kind == "to_cheer_deck_bottom":
            order.append(state.pending.options[-1].args[0])
            apply(state, state.pending.options[-1])
        logs = [[a[1] for _, a in observe(state, p)["log"] if a[0] == "cheer_to_bottom"] for p in (0, 1)]
        self.assertEqual(set(logs[0]), {"?"})
        self.assertEqual(logs[1][:len(order)], order)
        self.assertEqual(len(observe(state, 1)["you"]["known_cheer_positions"]), 4)

    def test_s14_old_records_use_the_old_action_name(self):
        state = hit({"card": S14}, {"card": LIZ_1, "cheers": [RED, WHITE, RED, RED]}, boost=60, art=1, back=[SD])
        with self.assertRaises(ValueError):
            apply(state.copy(), A("choose_card", RED))
        state.old_record = True
        apply(state, A("choose_card", RED))
        self.assertEqual(state.history[-1][1], A("cheer_to_bottom", RED))

    def test_s14_not_under_200(self):
        state = hit({"card": S14}, art=1, boost=50)
        self.assertEqual(len(state.players[1].center.attached), 4)


class Debuts(unittest.TestCase):
    def guarded(self):
        """後攻第一回合，hBP09-009 聯動。"""
        state = make_state({"oshi": OSHI, "center": S8, "back": [S9, S11], "deck": [SD] * 6, "hand": [SD]},
                           {"center": LIZ_1, "deck": [SD] * 6}, first_player=1, turns_taken=(1, 1))
        go(state, "main", A("collab", uid(state, 0, "back")))
        return state

    def test_s9_collab_guards_subaru_next_turn(self):
        state = self.guarded()
        e = [e for e in state.turn_effects if e["kind"] == "arts_minus_from_first"]
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]["amount"], e[0]["until"], len(e[0]["uids"])), (100, "next_opp_turn", 3))

    def test_s9_collab_only_on_the_second_players_first_turn(self):
        state = board({"oshi": OSHI, "center": S8, "back": [S9], "hand": [SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertFalse([e for e in state.turn_effects if e["kind"] == "arts_minus_from_first"])

    def test_s9_guard_only_against_1st(self):
        for att, art, cheers, dmg in ((LIZ_1, 1, [RED] * 4, 40), (LIZ_2, 0, [RED] * 3, 160)):
            with self.subTest(att=att):
                state = make_state({"oshi": OSHI, "center": S11, "back": [SD], "deck": [SD] * 6},
                                   {"center": {"card": att, "cheers": cheers}, "deck": [SD] * 6},
                                   turn_player=1, at="performance")
                state.turn_effects.append({"kind": "arts_minus_from_first", "player": 0, "amount": 100,
                                           "uids": [uid(state, 0, "center")], "until": "next_opp_turn", "eid": f"{S9}:collab"})
                apply(state, A("arts", uid(state, 1, "center"), art, uid(state, 0, "center")))
                self.assertEqual(state.players[0].center.damage, dmg)

    def test_b72_rolls_only_with_a_red_cheer(self):
        state = perform({"center": {"card": B72, "cheers": [WHITE]}}, {"center": LIZ_1, "collab": SD})
        arts(state)
        self.assertIsNone(state.pending if state.pending and state.pending.kind == "roll_die" else None)
        state = perform({"center": {"card": B72, "cheers": [RED]}}, {"center": LIZ_1, "collab": SD})
        arts(state)
        self.assertEqual(state.pending.kind, "roll_die")

    def test_b72_odd_hits_the_collab(self):
        for die, dmg in ((3, 20), (4, 0)):
            with self.subTest(die=die):
                state = perform({"center": {"card": B72, "cheers": [RED]}}, {"center": LIZ_1, "collab": SD})
                c = uid(state, 1, "collab")
                state.rng.randint = lambda a, b, v=die: v
                arts(state)
                go(state, "roll_die", A("yes"))
                self.assertEqual(hm(state, c).damage, dmg)

    def test_b47_collab_draws_with_subaru_in_the_center(self):
        for center, n in ((S8, 1), (SD, 0)):
            with self.subTest(center=center):
                state = board({"oshi": OSHI, "center": center, "back": [B47], "hand": [], "deck": [SD] * 6})
                go(state, "main", A("collab", uid(state, 0, "back")))
                self.assertEqual(len(state.players[0].hand), n)

    def test_b47_arts_plus_20_with_subaru(self):
        for back, dmg in (([S8], 40), ([SD], 20)):
            with self.subTest(back=back):
                state = perform({"center": {"card": B47, "cheers": [WHITE]}, "back": back})
                arts(state)
                self.assertEqual(state.players[1].center.damage, dmg)


class RuleAI(unittest.TestCase):
    """規則式 AI 和スバル的減費。"""
    def test_pays_live_staff_with_a_spare_cheer(self):
        """ライブスタッフ要丟 1 張舞台上的吶喊：丟多出來的，不要讓剛好夠打的中心打不出來。"""
        from holotcg.ai import RuleAI as AI
        from holotcg.view import observe
        state = board({"oshi": OSHI, "center": {"card": S12, "cheers": [WHITE, WHITE]}, "collab": {"card": B48, "cheers": [WHITE, WHITE]},
                       "hand": [STAFF], "archive": [SUBATOMO, SD]})
        go(state, "main", A("support", STAFF))
        self.assertEqual(state.pending.kind, "pay_cost")
        self.assertEqual(AI().choose(observe(state, 0))[1], uid(state, 0, "collab"))

    def test_bloom_check_uses_the_reduced_cost(self):
        """推し是スバル：1st hBP09-012 有 2 張白時 Bloom 成 2nd hBP09-014（白白白，減費後白白）還是打得出來，要 Bloom。"""
        from holotcg.ai import RuleAI as AI
        from holotcg.view import observe
        state = board({"oshi": OSHI, "center": {"card": S12, "cheers": [WHITE, WHITE]}, "hand": [S14]}, {"center": LIZ_1})
        self.assertEqual(AI().choose(observe(state, 0)), ["bloom", S14, uid(state, 0, "center")])


class Screen(unittest.TestCase):
    """畫面：擲骰子要看得到點數，藝能文字的加成要標在卡上（不然看不到）。"""
    def test_b48_die_shows_on_the_effect_and_in_the_log(self):
        from holotcg.replay_view import changes, snapshot
        state = perform({"center": {"card": B48, "cheers": [WHITE]}}, {"center": LIZ_1, "collab": SD})
        state.fired = []
        before = snapshot(state)
        state.rng.randint = lambda a, b: 3
        arts(state)
        after = snapshot(state)
        self.assertEqual([e["dice"] for e in after["fired"] if e["card"] == B48], [[3]])
        self.assertIn("擲骰子：3", changes(before, after))

    def test_s14_text_bonus_is_on_the_snapshot(self):
        """「沈まない太陽」：前の相手のターンにダウンしていた自分のホロメン1人につき +40。"""
        from holotcg.replay_view import snapshot
        state = perform({"oshi": OSHI, "center": {"card": S14, "cheers": [WHITE] * 3}})
        opp = max(t for t in range(1, state.turn) if state.turn_owners[t] == 1)
        self.assertEqual(snapshot(state)["players"][0]["center"]["text_plus"], [0])
        state.players[0].down_turns.append(opp)
        state.players[0].down_cards.append((opp, SD))
        self.assertEqual(snapshot(state)["players"][0]["center"]["text_plus"], [40])


class Firsts(unittest.TestCase):
    def test_s11_arts_draws_1(self):
        state = perform({"center": {"card": S11, "cheers": [WHITE, WHITE]}, "hand": []})
        arts(state)
        self.assertEqual((len(state.players[0].hand), state.players[1].center.damage), (1, 40))

    def test_s12_bloom_adds_holopower_once(self):
        for opp_hp, n in ((2, 1), (1, 0)):
            with self.subTest(opp_hp=opp_hp):
                state = board({"oshi": OSHI, "center": S8, "back": [S9], "hand": [S12, S12, SD], "deck": [SD] * 6},
                              {"center": LIZ_1, "holopower": [SD] * opp_hp})
                go(state, "main", A("bloom", S12, uid(state, 0, "center")))
                go(state, "main", A("bloom", S12, uid(state, 0, "back")))
                self.assertEqual(len(state.players[0].holopower), n)  # 第二次不再發動

    def test_s12_bloom_needs_subaru_oshi(self):
        state = board({"center": S8, "hand": [S12, SD], "deck": [SD] * 6}, {"center": LIZ_1, "holopower": [SD] * 2})
        go(state, "main", A("bloom", S12, uid(state, 0, "center")))
        self.assertEqual(len(state.players[0].holopower), 0)

    def test_s12_arts_plus_50_after_a_down(self):
        for downed, dmg in ((True, 130), (False, 80)):
            with self.subTest(downed=downed):
                state = perform({"oshi": OSHI, "center": {"card": S12, "cheers": [WHITE, WHITE]}},
                                {"center": {"card": LIZ_1}, "back": [SD]})
                if downed:
                    prev = max(t for t in range(1, state.turn) if state.turn_owners[t] == 1)
                    state.players[0].down_cards.append((prev, S8))
                    state.players[0].down_turns.append(prev)
                arts(state)
                self.assertEqual(state.players[1].center.damage, dmg)

    def test_s80_bloom_fetches_subatomo_and_arts_counts_them(self):
        state = bloom(S80, S8, deck=[SUBATOMO, SD, SD])
        go(state, "search_deck", A("choose_card", SUBATOMO))
        self.assertIn(SUBATOMO, hand(state))
        state = perform({"center": {"card": S80, "cheers": ["hY06-001", "hY06-001", SUBATOMO, SUBATOMO]}},
                        {"center": "hSD13-010"})
        arts(state)
        self.assertEqual(state.players[1].center.damage, 100)

    def test_s19_bloom_takes_an_archive_cheer(self):
        state = bloom(S19, S8, archive=[WHITE, SD])
        if state.pending and state.pending.kind == "choose_cheer":
            go(state, "choose_cheer", A("choose_card", WHITE))
        self.assertEqual(numbers(state, state.players[0].center.attached), [WHITE])

    def test_s19_arts_plus_20_with_2_cheers(self):
        for cheers, dmg in (([WHITE], 30), ([WHITE, WHITE], 50)):
            with self.subTest(n=len(cheers)):
                state = perform({"center": {"card": S19, "cheers": cheers}})
                arts(state)
                self.assertEqual(state.players[1].center.damage, dmg)

    def test_b48_bloom_fetches_a_1st_subaru_and_a_1st_bae(self):
        state = bloom(B48, B47, deck=[S11, B48, S9, SD])
        go(state, "search_deck", A("choose_card", S11))
        go(state, "search_deck", A("choose_card", B48))
        self.assertEqual(hand(state), sorted([SD, S11, B48]))

    def test_b48_bloom_needs_subaru_oshi(self):
        state = board({"center": B47, "hand": [B48, SD], "deck": [S11, B48]})
        go(state, "main", A("bloom", B48, uid(state, 0, "center")))
        self.assertIsNone(state.pending if state.pending.kind == "search_deck" else None)

    def test_b48_arts_odd_hits_the_collab(self):
        for die, dmg in ((5, 20), (2, 0)):
            with self.subTest(die=die):
                state = perform({"center": {"card": B48, "cheers": [RED]}}, {"center": LIZ_1, "collab": SD})
                c = uid(state, 1, "collab")
                state.rng.randint = lambda a, b, v=die: v
                arts(state)
                self.assertEqual(hm(state, c).damage, dmg)


class Seconds(unittest.TestCase):
    def test_s14_arts_plus_40_per_down(self):
        for downs, bonus in ((0, 0), (1, 40), (2, 80)):
            with self.subTest(downs=downs):
                state = perform({"oshi": OSHI, "center": {"card": S14, "cheers": [WHITE] * 2}})
                prev = max(t for t in range(1, state.turn) if state.turn_owners[t] == 1)
                state.players[0].down_cards.extend([(prev, S8)] * downs)
                self.assertEqual(F.arts_text_bonus(state, state.players[0].center, 0), bonus)

    def test_b50_collab_swaps_the_opponents_back_and_collab(self):
        state = board({"oshi": OSHI, "center": S8, "back": [B50], "hand": [SD]},
                      {"center": LIZ_1, "collab": SD, "back": [LIZ_2]})
        go(state, "main", A("collab", uid(state, 0, "back")))  # 對手後台只有 1 人，自動選
        self.assertEqual(numbers(state, [state.players[1].collab.top, state.players[1].back[0].top]), [LIZ_2, SD])

    def test_b50_collab_moves_a_back_member_when_no_collab(self):
        state = board({"oshi": OSHI, "center": S8, "back": [B50], "hand": [SD]}, {"center": LIZ_1, "back": [LIZ_2]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual((numbers(state, [state.players[1].collab.top]), state.players[1].back), ([LIZ_2], []))

    def test_b50_collab_needs_subaru_oshi(self):
        state = board({"center": S8, "back": [B50], "hand": [SD]}, {"center": LIZ_1, "back": [LIZ_2]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertIsNone(state.players[1].collab)

    def test_b50_arts_plus_20_per_subaru(self):
        state = perform({"center": {"card": B50, "cheers": [RED] * 3}, "back": [S8, S9, SD]}, {"center": "hSD13-010"})
        arts(state)
        self.assertEqual(state.players[1].center.damage, 140)


class Supports(unittest.TestCase):
    def test_subatomo_attaches_only_to_subaru_any_number(self):
        state = board({"center": {"card": S8, "cheers": [SUBATOMO]}, "back": [SD, LAMBDUCK], "hand": [SUBATOMO]})
        targets = {a.args[1] for a in legal_actions(state) if a.kind == "support" and a.args[0] == SUBATOMO}
        self.assertEqual(targets, {uid(state, 0, "center"), uid(state, 0, "back", 1)})

    def test_subatomo_sends_a_cheer_when_downed_in_the_opponents_turn(self):
        """Q537：被擊倒的那位也可以收。後台 2 人，接著的生命吶喊會停下來問，在那之前檢查。"""
        state = hit({"card": S8, "cheers": [SUBATOMO]}, art=1, back=[S9, S67], cheer_deck=[WHITE, WHITE])
        s9 = uid(state, 0, "back")
        go(state, "confirm", A("yes"))
        go(state, "send_cheer", A("send_cheer", s9))
        self.assertEqual(numbers(state, hm(state, s9).attached), [WHITE])
        self.assertEqual(len(state.players[0].cheer_deck), 1)

    def test_subatomo_can_decline(self):
        state = hit({"card": S8, "cheers": [SUBATOMO]}, art=1, back=[S9, S67], cheer_deck=[WHITE, WHITE])
        go(state, "confirm", A("no"))
        self.assertEqual(len(state.players[0].cheer_deck), 2)

    def test_live_staff(self):
        state = board({"center": {"card": S8, "cheers": [WHITE]}, "hand": [STAFF], "archive": [SUBATOMO, S14]})
        go(state, "main", A("support", STAFF))  # 費用、付給誰、拿回哪張都只有一種，自動選
        self.assertEqual((hand(state), numbers(state, state.players[0].center.attached)), ([S14], [SUBATOMO]))
        self.assertIn(WHITE, numbers(state, state.players[0].archive))

    def test_live_staff_without_a_fan_only_pays(self):
        state = board({"center": {"card": S8, "cheers": [WHITE]}, "hand": [STAFF, SD], "archive": [S14]})
        go(state, "main", A("support", STAFF))
        if state.pending.kind == "pay_cost":
            go(state, "pay_cost", state.pending.options[0])
        self.assertEqual((sorted(hand(state)), state.players[0].center.attached), ([SD], []))

    def test_live_staff_needs_a_stage_cheer(self):
        state = board({"center": S8, "hand": [STAFF, SD], "archive": [SUBATOMO, S14]})
        self.assertFalse([a for a in legal_actions(state) if a.kind == "support" and a.args[0] == STAFF])


class Collabs(unittest.TestCase):
    def test_s10_collab_draws_2_and_puts_2_back_in_order(self):
        state = board({"center": SD, "back": [S10], "hand": [LIZ_1], "deck": [SD, S9, S12, S67]})
        go(state, "main", A("collab", uid(state, 0, "back")))  # 牌組頂 1 張先變成ホロパワー（8.4）
        self.assertEqual(hand(state), sorted([LIZ_1, S9, S12]))
        go(state, "to_deck_bottom", A("to_deck_bottom", LIZ_1))
        go(state, "to_deck_bottom", A("to_deck_bottom", S12))
        self.assertEqual(hand(state), [S9])
        self.assertEqual(numbers(state, state.players[0].deck), [S67, LIZ_1, S12])

    def test_s10_arts_archives_one_tool_of_the_opponent(self):
        state = perform({"center": {"card": S10, "cheers": [WHITE] * 2}},
                        {"center": {"card": LIZ_1, "cheers": [HAMMER]}, "back": [{"card": KAELA_D, "cheers": [SWORD, RED]}]})
        arts(state)
        self.assertEqual(state.pending.player, 0)
        self.assertEqual(len(state.pending.options), 2)  # 一定要選；吶喊不是工具
        go(state, "opp_tool", A("choose_cheer_on", uid(state, 1, "back"), SWORD))
        self.assertEqual(attached(state, uid(state, 1, "back")), [RED])
        self.assertIn(SWORD, numbers(state, state.players[1].archive))
        self.assertEqual(attached(state, uid(state, 1, "center")), [HAMMER])
        self.assertEqual(state.players[1].center.damage, 30)

    def test_s10_arts_without_tools_only_deals_damage(self):
        state = perform({"center": {"card": S10, "cheers": [WHITE] * 2, }},
                        {"center": LIZ_1})
        arts(state)
        self.assertEqual(state.players[1].center.damage, 30)

    def test_s70_collab_counts_cheers_at_that_moment_up_to_3(self):
        """最多算 3 張；Q417：只算使用能力時的張數，之後再付的不算。"""
        for n, plus in ((0, 0), (2, 20), (3, 30), (5, 30)):
            with self.subTest(n=n):
                state = board({"center": {"card": LIZ_1, "cheers": [RED] * n}, "back": [S70]})
                u = uid(state, 0, "center")
                go(state, "main", A("collab", uid(state, 0, "back")))
                go(state, "choose_holomem", A("choose_holomem", u))
                self.assertEqual(F.arts_other_bonus(state, hm(state, u)), plus)
                hm(state, u).attached.extend(state.players[0].cheer_deck[:1])
                self.assertEqual(F.arts_other_bonus(state, hm(state, u)), plus)

    def test_s13_collab_fetches_police_or_speeding(self):
        state = board({"center": SD, "back": [S13], "hand": [SD], "deck": [SD, SPEED, POLICE, TORI, S12]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {SPEED, POLICE})
        go(state, "search_deck", A("choose_card", POLICE))
        self.assertEqual(hand(state), sorted([SD, POLICE]))

    def test_s78_collab_pays_a_cheer_for_a_debut_named_like_the_oshi(self):
        deck = [SD, S9, S12, S67, KAELA_D]
        state = board({"oshi": OSHI, "center": SD, "back": [{"card": S78, "cheers": [YELLOW]}], "hand": [SD], "deck": deck})
        u = uid(state, 0, "back")
        go(state, "main", A("collab", u))
        self.assertIn(A("skip"), state.pending.options)  # 「できる」
        go(state, "pay_cost", A("pay_cheers", (YELLOW,)))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {S9, S67})  # 1st 和別人不行
        go(state, "search_deck", A("choose_card", S9))
        self.assertEqual((attached(state, u), hand(state)), ([], sorted([SD, S9])))
        self.assertIn(YELLOW, numbers(state, state.players[0].archive))

    def test_s78_collab_other_oshi_name_and_no_cheer(self):
        state = board({"oshi": "hBP09-004", "center": SD, "back": [{"card": S78, "cheers": [YELLOW]}], "hand": [SD],
                       "deck": [SD, S9, KAELA_D]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "pay_cost", A("pay_cheers", (YELLOW,)))
        self.assertEqual({a.args[0] for a in state.pending.options if a.args}, {KAELA_D})
        state = board({"oshi": OSHI, "center": SD, "back": [S78], "hand": [SD], "deck": [SD, S9]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        self.assertEqual(state.pending.kind, "main")

    def s04(self, first_player, turns, **kw):
        state = board({"center": SD, "back": [S04], "hand": [SD], "deck": [SD, S12, KAELA_D], **kw},
                      first_player=first_player, turns_taken=turns)
        go(state, "main", A("collab", uid(state, 0, "back")))
        return state

    def test_s04_collab_puts_a_debut_on_stage_on_the_second_players_first_turn(self):
        state = self.s04(1, (1, 1))
        go(state, "search_deck", A("choose_card", KAELA_D))
        self.assertEqual(numbers(state, [state.players[0].back[-1].top]), [KAELA_D])

    def test_s04_collab_does_nothing_on_other_turns(self):
        for first, turns in ((0, (1, 0)), (1, (2, 2))):
            with self.subTest(first=first, turns=turns):
                self.assertEqual(self.s04(first, turns).pending.kind, "main")

    def test_s04_full_stage(self):
        self.assertEqual(self.s04(1, (1, 1), back=[S04, SD, SD, SD, SD]).pending.kind, "main")


if __name__ == "__main__":
    unittest.main()
