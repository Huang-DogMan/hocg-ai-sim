"""猜牌（holotcg/determinize.py）：重點是「AI 不能偷看」。"""

import random
import unittest
from collections import Counter
from unittest import mock

from helpers import make_state

from holotcg.ai import RuleAI
from holotcg.determinize import _lists, determinize
from holotcg.effects.core import OPS
from holotcg.engine import apply, archive_holopower, deck_to_holopower, legal_actions, new_game
from holotcg.outcome import wilson
from holotcg.play import deck
from holotcg.policy import _g_cards, encode
from holotcg.state import Action, Frame
from holotcg.training_decks import HALF_LIFE
from holotcg.validate import check_invariants
from holotcg.view import observe


META = ("moona", "watame", "azki", "kronii")


def states(n_games=3, every=5, seed0=0, meta=False):
    """對局途中的各種場面（每 every 步取一個）。開局用規則式 AI，之後一半隨機、一半規則式。
    meta=True 時用 4 副主流牌組輪流對打。"""
    rule = RuleAI()
    for g in range(n_games):
        if meta:
            state = new_game(deck(META[g % 4]), deck(META[(g + 1 + g // 4) % 4]), seed0 + g)
        else:
            state = new_game(deck("justice", g % 2), deck("advent", (g // 2) % 2), seed0 + g)
        r = random.Random(g)
        i = 0
        while not state.over:
            if i % every == 0 and state.step != "setup":
                yield state
            p = state.pending.player
            if state.step == "setup" or r.random() < 0.5:
                a = Action.from_json(rule.choose(observe(state, p)))
            else:
                a = r.choice(legal_actions(state))
            apply(state, a)
            i += 1


def zones(state, p):
    player_state = state.players[p]
    num = state.card_number
    return {k: [num[c] for c in getattr(player_state, k)] for k in ("hand", "deck", "life", "cheer_deck", "holopower")}


def scramble_hidden(state, p, rng):
    """把 p 看不到的牌真的換位置：對手的手牌和牌組互換、生命和吶喊牌組互換。看得到的場面不變。"""
    s = state.copy()
    opp = s.players[1 - p]
    for a, b in (("hand", "deck"), ("life", "cheer_deck")):
        za, zb = getattr(opp, a), getattr(opp, b)
        for _ in range(5):
            if za and zb:
                i, j = rng.randrange(len(za)), rng.randrange(len(zb))
                za[i], zb[j] = zb[j], za[i]
    rng.shuffle(opp.holopower)
    return s


class TestDeterminize(unittest.TestCase):
    def test_sample_looks_the_same_to_the_player(self):
        """猜出來的場面，對該玩家來說和真正的場面完全一樣，而且卡片沒有多也沒有少。"""
        for state in states():
            p = state.pending.player
            for k in range(3):
                s = determinize(state, p, random.Random(k))
                self.assertEqual(observe(s, p), observe(state, p))
                check_invariants(s)

    def test_hidden_cards_are_really_reshuffled(self):
        changed = 0
        for state in states(n_games=2, every=20):
            p = state.pending.player
            s = determinize(state, p, random.Random(1))
            changed += zones(s, 1 - p)["hand"] != zones(state, 1 - p)["hand"]
        self.assertGreater(changed, 0)

    def test_independent_of_true_hidden_order(self):
        """真正的隱藏牌換了排列，只要看得到的一樣，猜出來的場面就一模一樣：猜牌沒用到隱藏資訊。"""
        for state in states(n_games=2, every=7):
            p = state.pending.player
            other = scramble_hidden(state, p, random.Random(9))
            self.assertEqual(observe(other, p), observe(state, p))
            a = determinize(state, p, random.Random(3))
            b = determinize(other, p, random.Random(3))
            for q in (0, 1):
                self.assertEqual(zones(a, q), zones(b, q))

    def test_every_option_still_works_in_samples(self):
        """猜出來的場面裡，眼前的每個選項都能執行（例如正在從牌組找卡時，牌組要照實保留）。"""
        for state in states(n_games=3, every=1, seed0=40):
            p = state.pending.player
            s = determinize(state, p, random.Random(0))
            for a in legal_actions(state):
                t = s.copy()
                apply(t, a)

    def test_meta_decks_options_still_work_in_samples(self):
        """主流牌組：正在看ホロパワー、從吶喊牌組或牌組找卡時，那些牌要照實保留。"""
        for state in states(n_games=8, every=1, seed0=70, meta=True):
            p = state.pending.player
            s = determinize(state, p, random.Random(0))
            self.assertEqual(observe(s, p), observe(state, p))
            for a in legal_actions(state):
                t = s.copy()
                apply(t, a)


class TestUnknownOshi(unittest.TestCase):
    def test_guess_for_an_oshi_without_tournament_decks(self):
        """匯入的對局可能有沒有入賞牌組的推し：用那副的內容猜，卡和張數不變。"""
        state = new_game(deck("moona"), deck("kronii"), 3)
        with mock.patch("holotcg.determinize._lists", return_value=()):  # 測試的固定牌組裡有這種推し，實際沒有
            out = determinize(state, 0, random.Random(1), guess_deck=True)
        count = lambda s: [len(z) for z in (s.players[1].hand, s.players[1].deck, s.players[1].life)]  # noqa: E731
        self.assertEqual(count(out), count(state))
        self.assertEqual(sorted(out.card_number), sorted(state.card_number))
        self.assertTrue(legal_actions(out))


class TestRecentDecks(unittest.TestCase):
    """猜對手的牌組：相符張數最多的才是候選，同分時越近期入賞的越常抽到。牌組和日期都是假的。"""

    SEEN, OTHER = "hSD21-002", "hSD21-006"  # 對手中央露出 SEEN
    OLD, NEW = "hBP10-070", "hBP10-071"  # 用來認出抽到哪一副

    def guesses(self, *lists, n=400):
        """每副是 (主牌組, 最近入賞日)。回傳抽 n 次，對手的牌組裡是哪種卡。"""
        state = make_state({"center": self.SEEN}, {"center": self.SEEN, "deck": [self.OTHER] * 5})
        lists = tuple((Counter(main), Counter({"hY03-001": 20}), day) for main, day in lists)
        with mock.patch("holotcg.determinize._lists", return_value=lists):
            return [zones(determinize(state, 0, random.Random(k), guess_deck=True), 1)["deck"][0] for k in range(n)]

    def test_newer_deck_is_guessed_more_often_when_tied(self):
        """差一個半衰期，機會是 2 比 1；舊的仍抽得到。"""
        got = Counter(self.guesses(({self.SEEN: 1, self.OLD: 49}, 1000), ({self.SEEN: 1, self.NEW: 49}, 1000 + HALF_LIFE), n=3000))
        self.assertAlmostEqual(got[self.NEW] / 3000, 2 / 3, delta=0.04)
        self.assertEqual(got[self.NEW] + got[self.OLD], 3000)

    def test_better_fit_beats_newer(self):
        got = self.guesses(({self.SEEN: 1, self.OLD: 49}, 1000), ({self.NEW: 50}, 2000))
        self.assertEqual(set(got), {self.OLD})

    def test_same_seed_same_guess(self):
        lists = ({self.SEEN: 1, self.OLD: 49}, 1000), ({self.SEEN: 1, self.NEW: 49}, 1010)
        self.assertEqual(self.guesses(*lists, n=50), self.guesses(*lists, n=50))

    def test_deck_without_a_date_counts_as_new(self):
        for day in (None, 1000):
            got = Counter(self.guesses(({self.SEEN: 1, self.OLD: 49}, None), ({self.SEEN: 1, self.NEW: 49}, day), n=3000))
            self.assertAlmostEqual(got[self.NEW] / 3000, 1 / 2, delta=0.04)

    def test_day_comes_from_last_then_date(self):
        """沒有 last 用 date；沒有名次紀錄的牌組（測試的固定牌組）是 None。"""
        info = lambda code: {"oshi_choices": ["假推し"], "main": {}, "cheer": {}, **({"decklog": f"https://decklog/view/{code}"} if code else {})}  # noqa: E731
        results = {"A": {"date": "2026/12/01", "last": "2026/12/31"}, "B": {"date": "2026/12/01"}}
        with (mock.patch("holotcg.determinize.training_decks", return_value={"a": info("A"), "b": info("B"), "c": info("C"), "d": info("")}),
              mock.patch("holotcg.training_decks.results", return_value=results)):
            a, b, c, d = (x[2] for x in _lists.__wrapped__("假推し"))  # 不進快取
        self.assertEqual((a - b, c, d), (30, None, None))


class TestKnownHolopower(unittest.TestCase):
    """從牌組找卡時看過整個牌組（10.7.2.3.5），牌組減掉看得到的牌，就知道ホロパワー裡是什麼。"""

    def setUp(self):
        self.st = make_state({"center": "hSD21-006", "hand": ["hBP10-070"], "back": ["hSD21-002"], "deck": ["hSD21-002"] * 6,
                              "holopower": ["hBP10-071", "hSD21-007"]}, {"center": "hSD21-002"})

    def search(self):
        state = self.st
        apply(state, Action("bloom", ("hBP10-070", state.players[0].back[0].uid)))
        self.assertEqual(state.pending.kind, "search_deck")
        apply(state, Action("skip"))

    def second_in_deck(self, state, p):
        return sum(any(n in ("hBP10-071", "hSD21-007") for n in zones(determinize(state, p, random.Random(k)), 0)["deck"])
                   for k in range(40))

    def test_searched_deck_is_remembered(self):
        """實際對局遇過：找過牌組，知道 2nd 都在ホロパワー裡，之後就不會猜成還抽得到。"""
        self.assertGreater(self.second_in_deck(self.st, 0), 0)
        self.search()
        for p in (0, None):
            self.assertEqual(self.second_in_deck(self.st, p), 0)
        self.assertEqual(observe(self.st, 0)["you"]["known_holopower"], ["hBP10-071", "hSD21-007"])

    def test_full_stage_still_sees_the_deck(self):
        """Q492：舞台已經 6 人，找成員上舞台的效果照樣看牌組，只是放不下。"""
        state = make_state({"center": "hSD21-006", "back": ["hSD21-002"] * 5, "deck": ["hSD21-002"] * 6, "holopower": ["hBP10-071"]},
                           {"center": "hSD21-002"})
        frame = Frame("effect", data={"player": 0, "v": {}, "ops": [], "pc": 0})
        OPS["search_deck"](state, frame, {"filter": {"type": "holomem"}, "to": "stage"})
        self.assertEqual(state.players[0].known_holopower, state.players[0].holopower)

    def test_order_inside_stays_unknown(self):
        self.search()
        tops = {zones(determinize(self.st, 0, random.Random(k)), 0)["holopower"][0] for k in range(20)}
        self.assertEqual(tops, {"hBP10-071", "hSD21-007"})

    def test_opponent_does_not_know(self):
        self.search()
        self.assertGreater(self.second_in_deck(self.st, 1), 0)
        self.assertNotIn("known_holopower", observe(self.st, 1)["opponent"])

    def test_later_cards_stay_unknown_and_paid_cards_are_forgotten(self):
        self.search()
        state, player_state = self.st, self.st.players[0]
        deck_to_holopower(player_state)  # 聯動放的在最上面，沒看過
        self.assertEqual(len(player_state.known_holopower), 2)
        archive_holopower(state, 0, 2)  # 付掉沒看過的和 1 張看過的
        self.assertEqual(player_state.known_holopower, player_state.holopower)

    def test_network_knows_it_cannot_draw_them(self):
        """網路輸入的「牌組還剩什麼」扣掉已知在ホロパワー裡的牌。"""
        self.search()
        obs = observe(self.st, 0)
        if obs["decision"] is None:
            self.fail("應該輪到自己")
        left = lambda o: dict(zip(*encode(o)[:2])).get(_g_cards["left"]["hBP10-071"], 0)  # noqa: E731
        self.assertEqual(left(obs), 0)
        obs["you"]["known_holopower"] = []
        self.assertGreater(left(obs), 0)


class TestWilson(unittest.TestCase):
    def test_wilson(self):
        lo, hi = wilson(50, 100)
        self.assertAlmostEqual(lo, 0.404, places=2)
        self.assertAlmostEqual(hi, 0.596, places=2)
        self.assertEqual(wilson(0, 0), (0.0, 1.0))


if __name__ == "__main__":
    unittest.main()
