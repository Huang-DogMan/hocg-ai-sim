"""玩家看得到的場面、公開紀錄、場面合法性檢查。"""

import random
import unittest

from helpers import LIZ_1, LIZ_D, SHIORI_D, SUPPORT, A, make_state

from holotcg.cards import deck_lists
from holotcg.engine import GameDeck, apply, legal_actions, new_game
from holotcg.validate import check_invariants
from holotcg.view import observe


def deck(key, i=0):
    d = deck_lists()[key]
    return GameDeck(d["oshi_choices"][i], d["main"], d["cheer"])


def mid_game(seed, steps):
    state = new_game(deck("justice"), deck("advent"), seed=seed)
    r = random.Random(seed)
    for _ in range(steps):
        if state.over:
            break
        apply(state, r.choice(legal_actions(state)))
    return state


class HiddenInformation(unittest.TestCase):
    def test_opponent_hidden_cards_do_not_change_observation(self):
        """把對手的手牌、牌組、生命卡互換，自己看到的場面必須一模一樣。"""
        for seed in range(20):
            state = mid_game(seed, 80)
            if state.over:
                continue
            p = state.turn_player

            other = state.copy()
            oq = other.players[1 - p]
            hidden = oq.hand + oq.deck
            if len(hidden) < 2:
                continue
            r = random.Random(seed)
            nums = [other.card_number[c] for c in hidden]
            r.shuffle(nums)
            for c, n in zip(hidden, nums):
                other.card_number[c] = n
            r.shuffle(oq.life)
            self.assertEqual(observe(state, p), observe(other, p), f"seed {seed}")


    def test_own_deck_order_is_hidden(self):
        state = mid_game(3, 60)
        p = state.turn_player
        other = state.copy()
        random.Random(0).shuffle(other.players[p].deck)
        other.players[p].known_deck_bottom.clear()
        state.players[p].known_deck_bottom.clear()
        self.assertEqual(observe(state, p), observe(other, p))

    def test_decision_only_for_acting_player(self):
        state = next(s for s in (mid_game(seed, 30) for seed in range(50)) if not s.over)
        p = state.pending.player
        self.assertIsNotNone(observe(state, p)["decision"])
        self.assertIsNone(observe(state, 1 - p)["decision"])

    def test_setup_face_down_hidden(self):
        # 6.2.1.10：開局裏向き配置，翻開（6.2.1.13）前對手看不到
        state = new_game(deck("justice"), deck("advent"), seed=2)
        while state.pending.kind != "setup_back":
            apply(state, next((a for a in legal_actions(state) if a.kind in ("setup_center", "go_first")),
                              legal_actions(state)[0]))
        p = state.pending.player
        center = observe(state, 1 - p)["opponent"]["stage"]["center"]
        self.assertEqual(set(center), {"uid", "face_down"})
        self.assertIn("stack", observe(state, p)["you"]["stage"]["center"])  # 自己看得到

    def test_secret_choices_redacted_in_log(self):
        state = make_state({"center": SHIORI_D, "hand": ["hBP04-096"], "deck": [LIZ_D, SUPPORT, LIZ_1, SHIORI_D]},
                           {"center": LIZ_D})
        apply(state, A("support", "hBP04-096"))
        apply(state, A("choose_card", SHIORI_D))
        apply(state, A("to_deck_bottom", LIZ_1))
        mine = observe(state, 0)["log"]
        theirs = observe(state, 1)["log"]
        self.assertIn([0, ["to_deck_bottom", LIZ_1]], mine)
        self.assertIn([0, ["to_deck_bottom", "?"]], theirs)
        self.assertIn([0, ["choose_card", SHIORI_D]], theirs)  # 公開加入手牌的卡對手看得到

    def test_every_secret_choice_has_a_masked_text(self):
        """對打畫面：對手的祕密選擇都有遮掉內容的說明。"""
        from holotcg.human import SECRET_TEXT
        from holotcg.view import SECRET_KINDS
        self.assertEqual(set(SECRET_TEXT), SECRET_KINDS)

    def test_known_deck_positions(self):
        # 自己放回牌組底的牌，自己知道位置（シオリ放回牌組底的牌）
        state = make_state({"center": SHIORI_D, "hand": ["hBP04-096"], "deck": [LIZ_D, SUPPORT, LIZ_1, LIZ_1, LIZ_D]},
                           {"center": LIZ_D})
        apply(state, A("support", "hBP04-096"))
        apply(state, A("to_deck_bottom", LIZ_D))
        apply(state, A("to_deck_bottom", SUPPORT))
        known = observe(state, 0)["you"]["known_deck_positions"]
        self.assertEqual(known, [[0, LIZ_1], [1, LIZ_1], [2, SUPPORT], [3, LIZ_D]])


class Invariants(unittest.TestCase):
    def test_random_games_stay_legal(self):
        for g in range(30):
            state = new_game(deck("justice", g % 2), deck("advent", g // 2 % 2), seed=100 + g)
            r = random.Random(g)
            check_invariants(state)
            while not state.over:
                apply(state, r.choice(legal_actions(state)))
                check_invariants(state)

    def test_validator_catches_lost_card(self):
        state = mid_game(4, 40)
        state.players[0].hand.pop() if state.players[0].hand else state.players[0].deck.pop()
        with self.assertRaises(AssertionError):
            check_invariants(state)


class TestDeckList(unittest.TestCase):
    def test_deck_list_is_right_for_the_whole_game(self):
        """牌組只算一次：整場、複製的場面都和開局的牌組相同，拿到的人改了也不影響場面。"""
        for seed in range(2):
            decks = [deck("justice"), deck("advent")]
            state = new_game(*decks, seed)
            want = [sorted(n for n, k in d.main.items() for _ in range(k)) if isinstance(d.main, dict)
                    else sorted(d.main) for d in decks]
            r = random.Random(seed)
            while not state.over:
                for s in (state, state.copy()):
                    for p in (0, 1):
                        got = observe(s, p)["you"]["deck_list"]
                        self.assertEqual(got, want[p])
                        got.clear()
                apply(state, r.choice(legal_actions(state)))


if __name__ == "__main__":
    unittest.main()
