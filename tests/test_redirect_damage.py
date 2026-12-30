"""hSD13-001「そのダメージを、選んだホロメンがかわりに受ける」碰到其他效果（沒有官方 Q&A，採用的解釋）。"""

import unittest
from unittest import mock

from helpers import *
from holotcg.cards import card_db
from holotcg.effects import passive
from holotcg.engine import apply

LIZ, BOTAN, RISU, MEMBER = "hSD13-001", "hBP10-010", "hBP10-026", "hSD21-007"
RED_2 = next(n for n, c in card_db().items() if c.is_holomem and c.bloom_level == "second" and "red" in c.colors)
GREEN = "hY02-001"


def attack(state, target):
    """用中心的藝能打對手的 target，對手選擇由別人代替承受。"""
    apply(state, next(a for a in state.pending.options if a.kind == "arts" and a.args[2] == target.uid))
    while state.pending.kind != "damage_response":
        apply(state, state.pending.options[0])
    apply(state, next(a for a in state.pending.options if a.kind == "redirect"))


class Redirect(unittest.TestCase):
    def test_substitute_is_hurt_and_the_target_goes_back(self):
        """hBP10-010：代替的人受傷，休息退到後台的是「このアーツの対象」。"""
        state = make_state({"center": {"card": BOTAN, "cheers": ["hY01-001"] * 4}, "deck": [MEMBER] * 5},
                           {"oshi": LIZ, "center": MEMBER, "back": [RED_2], "holopower": [MEMBER] * 3, "deck": [MEMBER] * 5}, at="performance")
        opp = state.players[1]
        target, sub = opp.center, opp.back[0]
        with mock.patch.object(passive, "prev_opp_turn_down", lambda *a: True):
            attack(state, target)
        self.assertEqual((target.damage, sub.damage), (0, 20))
        self.assertIn(target, opp.back)
        self.assertTrue(target.rested)

    def test_unreducible_damage_stays_unreducible(self):
        """hBP10-026（5.22.3.1）：可以由別人代替承受，但換人後一樣不能減少。"""
        for empty, minus in ((True, 0), (False, 200)):
            state = make_state({"center": {"card": RISU, "cheers": [GREEN, GREEN, BLUE, BLUE, YELLOW, YELLOW]}, "back": [MEMBER], "deck": [MEMBER] * 9,
                                "cheer_deck": [] if empty else [GREEN] * 3},
                               {"oshi": LIZ, "center": RED_2, "collab": MEMBER, "back": [MEMBER], "holopower": [MEMBER] * 3, "deck": [MEMBER] * 9}, at="performance")
            opp = state.players[1]
            state.turn_effects.append({"kind": "first_arts_minus", "player": 1, "uid": opp.center.uid, "amount": 200, "eid": "hBP08-094:support"})
            hits = []
            attack_target = opp.collab
            with mock.patch("holotcg.engine.effects.reduce_damage", side_effect=self.spy(hits)):
                attack(state, attack_target)
            before, after, uid = hits[0]
            self.assertEqual((before - after, attack_target.damage), (minus, 0))
            self.assertNotEqual(uid, attack_target.uid)

    @staticmethod
    def spy(hits):
        from holotcg.effects import core
        real = core.reduce_damage

        def run(state, owner, d):
            before = d["amount"]
            real(state, owner, d)
            hits.append((before, d["amount"], d["target"]))
        return run


if __name__ == "__main__":
    unittest.main()
