"""出牌網路當 AI（holotcg/coach.py）：估每個選項的勝率，猜對手的牌只用實戰看得到的資訊。"""

import json
import random
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from helpers import LIZ_1, RED, SHIORI_D, make_state, small_net, use_tiny_model

from holotcg import advice, coach
from holotcg.advice import HIDDEN_KIND
from holotcg.ai import RuleAI
from holotcg.analysis import analyze_frame, own_line, recheck, state_at, win_known
from holotcg.training_decks import groups, typical
from holotcg.determinize import determinize
from holotcg.engine import apply, new_game
from holotcg.human import HumanGame
from holotcg.cards import training_decks
from holotcg.play import deck
from holotcg.state import Action
from holotcg.policy import PolicyAI
from holotcg.validate import check_invariants
from holotcg.view import observe

ROOT = Path(__file__).resolve().parent.parent


def position(a="kaela", b="ZUA9A", seed=3, turn=5):
    state, ai = new_game(deck(a), deck(b), seed), RuleAI()
    while not (state.turn >= turn and state.pending.kind == "main"):
        apply(state, state.pending.options[ai.choose_index(observe(state, state.pending.player))])
    return state


class GuessDeck(unittest.TestCase):
    def test_guess_ignores_the_opponents_hidden_cards(self):
        """把對手看不到的牌全換成別的卡，猜出來的場面要完全一樣：真正的牌組沒有被用到。"""
        state = position()
        p = state.pending.player
        q = 1 - p
        other = state.copy()
        other.card_number = list(state.card_number)
        player_state = other.players[q]
        for c in (*player_state.hand, *player_state.deck, *player_state.holopower):
            other.card_number[c] = "hBP01-104"
        for c in (*player_state.life, *player_state.cheer_deck):
            other.card_number[c] = "hY06-001"
        for k in range(5):
            a, b = (determinize(s, p, random.Random(k), guess_deck=True) for s in (state, other))
            for x, y in zip(a.players, b.players):
                for zone in ("hand", "deck", "life", "cheer_deck", "holopower"):
                    self.assertEqual([a.card_number[c] for c in getattr(x, zone)], [b.card_number[c] for c in getattr(y, zone)])

    def test_guess_replaces_the_deck_list_too(self):
        """對手的牌組內容有暫存（GameState.deck_list，observe() 會用到）：猜牌之後要照猜的算，不能留著真正的那副。"""
        a, b = [k for k in training_decks() if training_decks()[k]["group"] == "mela"][:2]
        state = new_game(deck(a), deck(b), 3)
        observe(state, 0), observe(state, 1)
        real = state.deck_list(1)
        for k in range(8):
            s = determinize(state, 0, random.Random(k), guess_deck=True)
            held = sorted(s.card_number[c] for c, o in enumerate(s.owner) if o == 1 and c != s.players[1].oshi and s.card(c).card_type != "cheer")
            self.assertEqual(s.deck_list(1), held)
        self.assertEqual(state.deck_list(1), real)  # 真正的場面不變

    def test_guess_keeps_what_is_visible(self):
        for b in map(typical, groups()):
            state = position("kaela", b)
            p = state.pending.player
            before = list(state.card_number)
            s = determinize(state, p, random.Random(1), guess_deck=True)
            check_invariants(s)
            self.assertEqual(state.card_number, before)  # 原本的場面不能被改到
            self.assertEqual(observe(s, p, log=False)["opponent"], observe(state, p, log=False)["opponent"])
            me = [c for c in range(len(before)) if state.owner[c] == p]
            self.assertEqual(Counter(s.card_number[c] for c in me), Counter(before[c] for c in me))
            apply(s, s.pending.options[0])


class Coach(unittest.TestCase):
    def setUp(self):
        self.addCleanup(use_tiny_model())

    def test_advise_and_review(self):
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(0, ("kaela", 0), ("1ZGTRJ", 0), "rule", 5, d)
            ai = PolicyAI(small_net(1))
            while not (g.st.turn >= 3 and len(g.st.pending.options) > 3):
                i = ai.choose_index(observe(g.st, 0))
                g.act(0 if g.st.pending.options[i].kind == HIDDEN_KIND else i)  # 亂選的網路會選到畫面上沒有的選項
            before = observe(g.st, 0)
            h = g.advise(64)
            self.assertEqual(len(h["rates"]), len(g.st.pending.options))
            self.assertTrue(all(0 <= r <= 1 for r in h["rates"]))
            self.assertEqual(h, g.advise(64))  # 同一個選擇再問一次，答案相同
            self.assertEqual(observe(g.st, 0), before)
            i = len(g.log)
            g.act(0)
            out = analyze_frame(g.record(), i, 2, 2, players=(0,))
            self.assertEqual({o["n"] for o in out["options"]}, {2})
            self.assertEqual(len(out["advice"]["line"]), len(out["options"]))
            self.assertTrue(0 <= out["value"]["lo"] <= out["value"]["rate"] <= out["value"]["hi"] <= 1)  # 多看兩回合，不等於選項表的勝率

    def test_every_option_gets_the_same_guesses(self):
        state = position()
        o = state.pending.options[-1]
        v = coach.evaluate(small_net(), lambda r: determinize(state, state.pending.player, r, True), state.pending.player, [o, o], 6, 0)
        self.assertEqual(v[0], v[1])

    def test_simulation_follows_the_plan(self):
        """照計畫走：選了之後先做計畫裡做得到的步驟，做不到的跳過，再由網路接手。"""
        state = position("ZUA9A", "kaela", turn=5)
        p, options = state.pending.player, state.pending.options
        first, then = [o for o in options if o.kind in ("bloom", "place", "collab", "support")][:2]
        gone = Action("bloom", ("hBP01-001", 999))
        paths = []
        coach.evaluate(small_net(), lambda r: determinize(state, p, r, True), p, [first], 4, 0,
                       plans=[[("main", gone), ("main", then)]], paths=paths)
        for _, path in paths:
            main = [a for k, a in path if k == "main"]
            self.assertEqual(main[0], first)
            self.assertNotIn(gone, main)
            t = state.copy()
            apply(t, first)
            if t.pending.kind == "main" and then in t.pending.options:
                self.assertEqual(main[1], then)

    def test_common_path_is_shared_by_most_simulations(self):
        self.assertEqual(coach.common_path([["a", "b", "c"], ["a", "b"], ["a", "d"], ["e"]]), ["a", "b"])
        self.assertEqual(coach.common_path([[], []]), [])

    def test_only_the_order_differs(self):
        """實際對局遇過：先聯動、再做推薦的步驟，結果一樣，不能因為網路忘了做就算比較差。"""
        state = position("ZUA9A", "kaela", turn=5)
        p, options = state.pending.player, state.pending.options
        a, b = [i for i, o in enumerate(options) if o.kind in ("bloom", "place", "collab", "support")][:2]
        calls = []

        def fake(net, sampler, p, opts, per, seed, plans=None, paths=None, **kw):
            calls.append(plans)
            if paths is not None:  # 第一次：只有選 a 的記得做 b
                paths += [(i, [("main", o), ("main", options[b])] if i == a else [("main", o)]) for i, o in enumerate(opts)]
                return [[0.9 if i == a else 0.4] * per for i in range(len(opts))]
            return [[0.9 if o == options[b] else 0.3] * per for o in opts]

        with mock.patch.object(coach, "evaluate", fake):
            h = advice.advise(state, p, 0, 64)
        self.assertAlmostEqual(h["rates"][b], 0.9)
        self.assertTrue(h["close"][b])
        self.assertEqual(h["plan"][b], [["main", options[a].to_json()]])
        other = next(i for i, o in enumerate(options) if i not in (a, b) and o.kind != HIDDEN_KIND)
        self.assertAlmostEqual(h["rates"][other], 0.4)  # 照推薦走反而更差：留原本的
        self.assertFalse(h["close"][other])
        self.assertIsNone(h["plan"][other])
        self.assertEqual(advice.plans_of(h, len(options))[b], [("main", options[a])])
        self.assertEqual(len(calls), 2)

    def test_review_follows_what_the_player_really_did(self):
        """實際對局遇過（石の斧＋応援するホロリス，一回合打倒兩位）：網路想不到後面的組合，
        自己選的要照實際的打法再估一次；比較高才採用，而且只動自己選的那個。"""
        state = position("ZUA9A", "kaela", turn=5)
        p, options = state.pending.player, state.pending.options
        a, b, c = [i for i, o in enumerate(options) if o.kind in ("bloom", "place", "collab", "support")][:3]
        own = [("main", options[b]), ("main", options[c])]
        for real, used in ((0.95, True), (0.1, False)):
            def fake(net, sampler, p, opts, per, seed, plans=None, paths=None, **kw):
                if paths is not None:
                    paths += [(i, [("main", o)]) for i, o in enumerate(opts)]
                    return [[0.8 if i == a else 0.4] * per for i in range(len(opts))]
                self.assertEqual((opts, plans), ([options[b]], [own[1:]]))
                return [[real] * per]

            with mock.patch.object(coach, "evaluate", fake), mock.patch.object(coach, "near_end", return_value=False):
                plain, h = advice.advise(state, p, 0, 64), advice.advise(state, p, 0, 64, own=own)
            self.assertNotIn("own", plain)
            self.assertEqual("own" in h, used)
            self.assertEqual(h["best"], b if used else a)
            self.assertAlmostEqual(h["rates"][b], real if used else 0.4)
            self.assertEqual([r for i, r in enumerate(h["rates"]) if i != b], [r for i, r in enumerate(plain["rates"]) if i != b])

    def test_recheck_needs_a_clear_gap(self):
        """複查：差距超過 5 個百分點和誤差才算差；自己選的有一種打法不比較差就不算。"""
        state = position("ZUA9A", "kaela", turn=5)
        o, plans = state.pending.options, [None] * len(state.pending.options)
        own = [("main", o[1]), ("main", o[2])]

        def check(own, *wins):
            def fake(net, sampler, p, opts, n, seed, to_end=False, plans=None):
                self.assertTrue(to_end)
                self.assertEqual(plans, [None, None] + ([own[1:]] if own else []))
                return [[1.0] * w + [0.0] * (n - w) for w in wins]
            with mock.patch.object(coach, "evaluate", fake):
                return recheck(state, state.pending.player, 0, 1, 100, 0, plans, own)
        self.assertEqual(check(None, 60, 30), {"i": 1, "n": 100, "worse": True})
        self.assertFalse(check(None, 60, 57)["worse"])
        self.assertFalse(check(own, 60, 30, 70)["worse"])
        self.assertTrue(check(own, 60, 30, 30)["worse"])

    def test_own_line_is_the_rest_of_this_turn(self):
        with tempfile.TemporaryDirectory() as d:
            g = HumanGame(0, ("kaela", 0), ("1ZGTRJ", 0), "rule", 5, d)
            while not (g.st.turn >= 3 and g.st.pending.kind == "main"):
                g.act(0)
            i, turn = len(g.log), g.st.turn
            while g.st.turn == turn and not g.st.over:
                g.act(0)
            rec = json.loads(json.dumps(g.record()))
        state = state_at(rec, i)
        before = observe(state, 0)
        want = [a for j, (p, a) in enumerate(rec["actions"]) if j >= i and p == 0 and state_at(rec, j).turn == turn]
        line = own_line(rec, i, state)
        self.assertEqual([a.to_json() for _, a in line], want)
        self.assertEqual(line[0][0], "main")
        self.assertEqual(observe(state, 0), before)

    def test_finds_the_win_of_this_turn(self):
        """對手剩 1 命、中心打一下就倒（1.2.2.1）：找得到「結束主要步驟 → 出招」，照著走每次都贏；沒得贏就是 None。"""
        me = {"center": {"card": LIZ_1, "cheers": [RED]}, "back": [SHIORI_D], "deck": [SHIORI_D] * 9, "cheer_deck": [RED] * 5}
        foe = {"center": {"card": SHIORI_D, "damage": 100}, "back": [SHIORI_D], "life": 1, "deck": [SHIORI_D] * 9, "cheer_deck": [RED] * 5}
        state = make_state(me, foe)
        before = observe(state, 0)
        sampler = lambda r: determinize(state, 0, r)  # noqa: E731
        path = coach.find_win(small_net(), state, sampler, 0, 0)
        self.assertEqual(path, coach.find_win(small_net(), state, sampler, 0, 0))  # 同一個種子，答案相同
        self.assertEqual(observe(state, 0), before)
        self.assertEqual(path[-1][1].kind, "arts")
        self.assertIn(path[0][1], state.pending.options)
        got = coach.evaluate(small_net(), sampler, 0, [path[0][1]], 8, 3, plans=[path[1:]])
        self.assertEqual(got, [[1.0] * 8])
        safe = make_state(me, {**foe, "life": 3})
        self.assertIsNone(coach.find_win(small_net(), safe, lambda r: determinize(safe, 0, r), 0, 0))

    def test_only_looks_for_a_win_when_the_end_is_near(self):
        me = {"center": LIZ_1, "hand": [SHIORI_D], "deck": [SHIORI_D] * 9}  # 手上有事可做，才不會自動結束回合
        back = {"center": SHIORI_D, "back": [SHIORI_D, SHIORI_D]}
        self.assertFalse(coach.near_end(make_state(me, {**back, "life": 4}), 0))
        self.assertTrue(coach.near_end(make_state(me, {**back, "life": 3}), 0))
        self.assertTrue(coach.near_end(make_state(me, {"center": SHIORI_D, "life": 5}), 0))  # 舞台沒有成員就輸
        self.assertFalse(coach.near_end(make_state(me, {**back, "life": 1}), 1))  # 不是自己的回合

    def test_advice_recommends_the_win_it_found(self):
        """網路沒看到的致勝走法，提示要推薦它的第一步；同樣走得到的選項也用那套步驟估。"""
        state = position("ZUA9A", "kaela", turn=5)
        p, options = state.pending.player, state.pending.options
        a, b = [i for i, o in enumerate(options) if o.kind in ("bloom", "place", "collab", "support")][:2]
        win = [("main", options[a]), ("main", options[b]), ("main", options[b])]
        later = []

        def fake(net, sampler, p, opts, per, seed, plans=None, paths=None, **kw):
            if paths is not None:
                paths += [(i, [("main", o)]) for i, o in enumerate(opts)]
                return [[0.4] * per for _ in opts]
            later.append(plans)
            if len(later) > 1:  # 比較差的選項，再照推薦的那套試一次
                return [[0.6] * per for _ in opts]
            return [[1.0 if o in (options[a], options[b]) else 0.2] * per for o in opts]

        with mock.patch.object(coach, "evaluate", fake), mock.patch.object(coach, "find_win", return_value=win) as found:
            with mock.patch.object(coach, "near_end", return_value=False):
                self.assertNotIn("plan", advice.advise(state, p, 0, 64))
            later.clear()
            found.assert_not_called()
            with mock.patch.object(coach, "near_end", return_value=True):
                h = advice.advise(state, p, 0, 64)
        self.assertEqual(h["rates"][a], 1.0)
        self.assertEqual(h["plan"][a], [["main", options[b].to_json()]] * 2)
        self.assertEqual(h["plan"][b], [["main", options[a].to_json()], ["main", options[b].to_json()]])  # 只扣做掉的那一次
        self.assertEqual(len(later), 2)
        self.assertEqual(h["rates"].count(0.6), len(later[1]))
        self.assertTrue(all(plan == win[1:] or plan == win for plan in later[1]))

    def test_a_phone_searches_again_only_after_a_new_card(self):
        """手機：同一回合手上多了新牌才重新找致勝走法，第 1 回合不找。同一步再問一次，答案要相同。電腦版每次都找。"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(coach, "find_win", return_value=None) as search:
            g = HumanGame(0, ("kaela", 0), ("1ZGTRJ", 0), "rule", 5, d)
            ai = PolicyAI(small_net(1))
            near = lambda s, p: s.turn_player == p  # noqa: E731

            def searches(**how):
                search.reset_mock()
                g.advise(16, **how)
                return search.call_count
            while not (g.st.turn >= 3 and g.st.pending.kind == "main" and len(g.st.pending.options) > 3):
                i = ai.choose_index(observe(g.st, 0))
                g.act(0 if g.st.pending.options[i].kind == HIDDEN_KIND else i)
            with mock.patch("holotcg.human.near_end", near), mock.patch.object(coach, "near_end", near), \
                    mock.patch.object(advice, "SURE", 2):
                phone = {"search_again": False}
                self.assertEqual([searches(**phone), searches(**phone)], [1, 1])  # 同一步
                hand, turn = g.st.players[0].hand, g.st.turn
                g.log.append(g.log[-1])  # 往下走了一步，手牌沒有變多
                self.assertEqual([searches(**phone), searches(**phone), searches()], [0, 0, 1])
                g.log.append(g.log[-1])
                played = hand.pop()
                self.assertEqual(searches(**phone), 0)  # 打出一張
                new = g.st.players[0].deck[0]
                hand.append(new)
                self.assertEqual(searches(**phone), 1)  # 抽到新牌
                hand.remove(new)
                hand.append(played)
                g.log.append(g.log[-1])
                g.st.turn = turn + 2
                self.assertEqual(searches(**phone), 1)  # 下一個自己的回合
                g.log.append(g.log[-1])
                g.st.turn = 1
                self.assertEqual([searches(**phone), searches()], [0, 1])

    def test_a_search_that_was_cut_short_does_not_count(self):
        """算到一半人已經往下走了：那次不算找過，下一步還是要找。"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(coach, "find_win", return_value=None) as search:
            g = HumanGame(0, ("kaela", 0), ("1ZGTRJ", 0), "rule", 5, d)
            g.st.turn = 3
            near = lambda s, p: True  # noqa: E731
            with mock.patch("holotcg.human.near_end", near), mock.patch.object(coach, "near_end", near), \
                    mock.patch.object(advice, "SURE", 2):
                steps = g.advise_steps(16, search_again=False)
                job = next(steps)
                while job.kind != "find_win":
                    job = steps.send(job.run())
                steps.close()
                g.log.append({})
                g.advise(16, search_again=False)
                search.assert_called_once()

    def test_the_win_is_remembered_until_it_is_done(self):
        """找到致勝走法後，下一步沒有重新找到也不能忘記；覆盤拿到的和對打時一樣。"""
        win = [("main", Action("a")), ("main", Action("b")), ("main", Action("b"))]
        self.assertEqual(advice.step_done(win, "main", Action("b")), win[:2])
        self.assertEqual(advice.step_done(win, "performance", Action("b")), win)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(coach, "find_win", return_value=None):
            g = HumanGame(0, ("kaela", 0), ("1ZGTRJ", 0), "rule", 5, d)
            ai = PolicyAI(small_net(1))
            near = lambda s, p: s.turn_player == p  # noqa: E731
            while not (g.st.turn >= 3 and g.st.pending.kind == "main" and len(g.st.pending.options) > 3):
                i = ai.choose_index(observe(g.st, 0))
                g.act(0 if g.st.pending.options[i].kind == HIDDEN_KIND else i)
            with mock.patch("holotcg.human.near_end", near), mock.patch.object(coach, "near_end", near), \
                    mock.patch("holotcg.analysis.near_end", near):
                o = g.st.pending.options
                g.win = (g.st.turn, [("main", o[0]), ("main", o[1]), ("main", Action("end_main"))])
                n, h = len(g.log), g.advise(16)
                self.assertEqual(h, g.advise(16))
                before = g.st.copy()
                g.win = (g.st.turn, [("main", o[0]), ("main", o[1])])
                g.act(0)
                self.assertEqual(g.win[1], [("main", o[1])])
                rec = json.loads(json.dumps(g.record()))
                self.assertEqual(rec["wins"][str(n)][0], ["main", o[0].to_json()])
                known = win_known(rec, n, before, 0)
                self.assertEqual(known[1], ("main", o[1]))
                self.assertEqual(advice.advise(before, 0, g.seed * 1000 + n, 16, win=known), h)  # 覆盤的數字和對打時一樣
                self.assertEqual(HumanGame.resume(g.path).wins, g.wins)

    def test_compare_counts_two_turns(self):
        """同一個選項和自己比沒有差別；拿到的命不會是負的。"""
        state = position()
        p, o = state.pending.player, state.pending.options
        d = coach.compare(small_net(), lambda r: determinize(state, p, r, True), p, o[0], o[0], 4, 0)
        self.assertEqual(set(d), {*coach.TALLY, "events"})
        self.assertEqual(d.pop("events"), [])
        for a, b, sure in d.values():
            self.assertEqual(a, b)
            self.assertFalse(sure)
        self.assertGreaterEqual(min(d["took"][0], d["lost"][0]), 0)

    def test_events_list_what_happened_in_the_simulations(self):
        """說明差在哪：只列比例差很多的事，分出勝負在最前；差不多的、這一步本身不列。"""
        state = position()
        p = state.pending.player
        mine = state.players[p].center.uid
        stage = coach._stage_names(state, p)
        a, b = [(None, state.copy()) for _ in range(40)], [(None, state.copy()) for _ in range(40)]
        seen = {id(s): {(1, "這回合使用甲"), (1, "選的那一步")} for _, s in a + b}
        for k, (_, s) in enumerate(b):
            s.players[p].center = None  # 選 b：中心都被打倒
            seen[id(s)].discard((1, "這回合使用甲"))
            if k % 10 == 0:  # 只差 10%：不列
                seen[id(s)].add((0, "這回合用乙出招"))
        for _, s in a[:20]:
            s.result = ("win", p)
        got = coach._events((a, b), seen, stage, {(1, "選的那一步")}, p)
        self.assertTrue(stage[mine].startswith("你中心的"))
        self.assertEqual(got, [["你贏了", 0.5, 0.0], [f"{stage[mine]}離場", 0.0, 1.0], ["這回合使用甲", 1.0, 0.0]])

    def test_to_end_gives_wins_and_losses(self):
        state = position()
        p = state.pending.player
        v = coach.evaluate(small_net(), lambda r: determinize(state, p, r, True), p, state.pending.options[:2], 3, 0, to_end=True)
        self.assertLessEqual({x for vs in v for x in vs}, {0.0, 0.5, 1.0})


if __name__ == "__main__":
    unittest.main()
