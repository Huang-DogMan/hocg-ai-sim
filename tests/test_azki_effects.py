"""AZKi 的卡片效果。Q 編號指 data/all_qna.json，條號指總合規則 ver. 1.10.1。"""

import unittest

from effect_helpers import FixedDie, acts, go, hm, make_state
from helpers import BLUE, LIZ_D, RED, A, numbers, uid

from holotcg.engine import legal_actions

SD, GREEN, AZKI_1_46, AZKI_D09 = "hBP04-050", "hY02-006", "hBP01-046", "hSD01-009"
LIFE = {"cheer_deck": [BLUE] * 5, "deck": [SD] * 10}


class Azki(unittest.TestCase):
    def collab(self, die, **p0):
        state = make_state({**LIFE, "center": LIZ_D, "back": [AZKI_D09, SD, SD], **p0})
        state.rng = FixedDie(die)
        u = uid(state, 0, "back")
        go(state, "main", A("collab", u))
        go(state, "roll_die", A("yes"))
        return state, u

    def test_map_sends_cheer_to_a_back_member_on_4_or_less(self):
        state, u = self.collab(4)
        backs = [h.uid for h in state.players[0].back]
        self.assertEqual({a.args[0] for a in legal_actions(state)}, set(backs))
        go(state, "send_cheer", A("send_cheer", backs[1]))
        self.assertEqual(numbers(state, hm(state, backs[1]).attached), [BLUE])
        self.assertEqual(state.pending.kind, "main")  # 2～4 不能移動
        self.assertEqual(state.players[0].collab.uid, u)

    def test_map_does_nothing_on_5_or_more(self):
        state, u = self.collab(5)
        self.assertEqual((state.pending.kind, len(state.players[0].cheer_deck)), ("main", 5))

    def test_map_on_1_may_move_back_without_resting(self):
        """Q8：移動後不會變成休息；Q9：這回合不能再聯動。"""
        state, u = self.collab(1)
        go(state, "send_cheer", A("send_cheer", state.players[0].back[0].uid))
        go(state, "move_to_back", A("yes"))
        player_state = state.players[0]
        self.assertIsNone(player_state.collab)
        self.assertFalse(next(h for h in player_state.back if h.uid == u).rested)
        self.assertEqual(acts(state, "collab"), [])
        state, u = self.collab(1)
        go(state, "send_cheer", A("send_cheer", state.players[0].back[0].uid))
        go(state, "move_to_back", A("no"))
        self.assertEqual(state.players[0].collab.uid, u)

    def test_map_can_be_used_with_an_empty_cheer_deck(self):
        """Q7：吶喊牌組 0 張也能用，擲到 1 還是可以移動。"""
        state, u = self.collab(1, cheer_deck=[])
        go(state, "move_to_back", A("yes"))
        self.assertIsNone(state.players[0].collab)

    def test_map_roll_is_optional(self):
        state = make_state({**LIFE, "center": LIZ_D, "back": [AZKI_D09, SD]})
        go(state, "main", A("collab", uid(state, 0, "back")))
        go(state, "roll_die", A("no"))
        self.assertEqual((state.pending.kind, state.dice), ("main", []))

    def bloom(self):
        state = make_state({**LIFE, "center": {"card": AZKI_D09, "cheers": [RED]},
                            "back": [{"card": SD, "cheers": [BLUE, BLUE, GREEN]}, SD], "hand": [AZKI_1_46, SD]})
        go(state, "main", A("bloom", AZKI_1_46, uid(state, 0, "center")))
        return state, uid(state, 0, "center"), uid(state, 0, "back", 0), uid(state, 0, "back", 1)

    def test_bloom_moves_1_to_3_cheers_to_different_members(self):
        state, c, b0, b1 = self.bloom()
        go(state, "move_cheer", A("move_cheer", b0, BLUE, c))
        go(state, "move_cheer", A("move_cheer", b0, GREEN, b1))
        go(state, "move_cheer", A("move_cheer", c, RED, b1))
        self.assertEqual(state.pending.kind, "main")  # 最多 3 張
        self.assertEqual([sorted(numbers(state, hm(state, u).attached)) for u in (c, b0, b1)], [[BLUE], [BLUE], [GREEN, RED]])

    def test_bloom_can_stop_after_any_number(self):
        state, c, b0, b1 = self.bloom()
        go(state, "move_cheer", A("move_cheer", b0, BLUE, c))
        go(state, "move_cheer", A("skip"))
        self.assertEqual(len(hm(state, b0).attached), 2)
        state, c, b0, b1 = self.bloom()
        go(state, "move_cheer", A("skip"))
        self.assertEqual(len(hm(state, b0).attached), 3)

    def test_bloom_never_offers_the_same_member(self):
        """Q73、5.17.4.1：付け替え的對象不能是原本的成員。"""
        state, *_ = self.bloom()
        self.assertFalse([a for a in legal_actions(state) if a.kind == "move_cheer" and a.args[0] == a.args[2]])


if __name__ == "__main__":
    unittest.main()
