"""規則式 AI 的 Bloom 判斷。"""

import unittest

from effect_helpers import make_state
from helpers import BLUE, SHIORI_D, A, uid
from test_meta_effects import KRONII_1_53, KRONII_1_94, KRONII_2_55, KRONII_2_56, KRONII_2_95, KRONII_D50, OSHI_KRONII

from holotcg.ai import RuleAI, card, worth
from holotcg.view import observe


def choice(state):
    return RuleAI().choose(observe(state, state.pending.player, log=False))


class TestBloom(unittest.TestCase):
    def test_stronger_second_is_preferred(self):
        self.assertGreater(worth(card(KRONII_2_56), OSHI_KRONII), worth(card(KRONII_2_95), OSHI_KRONII))

    def test_does_not_stack_a_weaker_card_of_the_same_level(self):
        state = make_state({"oshi": OSHI_KRONII, "center": {"stack": [KRONII_D50, KRONII_1_53, KRONII_2_56], "cheers": [BLUE] * 4},
                            "hand": [KRONII_2_95]}, {"center": SHIORI_D})
        self.assertNotEqual(choice(state)[0], "bloom")

    def test_center_keeps_its_attack(self):
        """中心有 1 張吶喊：1st 打得出來，Bloom 成要 4 張吶喊的 2nd 就打不出來，所以先不 Bloom。"""
        spec = {"stack": [KRONII_D50, KRONII_1_94], "cheers": [BLUE]}
        state = make_state({"oshi": OSHI_KRONII, "center": spec, "hand": [KRONII_2_56]}, {"center": SHIORI_D})
        self.assertNotEqual(choice(state)[0], "bloom")
        # 吶喊夠就照樣 Bloom
        state = make_state({"oshi": OSHI_KRONII, "center": {**spec, "cheers": [BLUE] * 4}, "hand": [KRONII_2_56]},
                           {"center": SHIORI_D})
        self.assertEqual(choice(state), A("bloom", KRONII_2_56, uid(state, 0, "center")).to_json())
        state = make_state({"oshi": OSHI_KRONII, "center": {**spec, "cheers": [BLUE] * 2}, "hand": [KRONII_2_55]},
                           {"center": SHIORI_D})
        self.assertEqual(choice(state)[0], "bloom")


class TestHandRefill(unittest.TestCase):
    """マネちゃん（hSD01-017）、ギリわるロボ（hBP07-094）：先出完能出的牌，剩下的不多於抽的張數就用。"""

    def state(self, refill, rest):
        # 舞台已滿 6 人，手上多的 2nd 都接不上去
        return make_state({"oshi": OSHI_KRONII, "center": KRONII_D50, "back": [{"stack": [KRONII_D50], "rested": True}] * 5,
                           "hand": [refill] + [KRONII_2_56] * rest, "deck": [KRONII_D50] * 20}, {"center": SHIORI_D})

    def test_used_when_the_rest_of_the_hand_is_stuck(self):
        for refill, draw in (("hSD01-017", 5), ("hBP07-094", 4)):
            self.assertEqual(choice(self.state(refill, draw))[:2], ["support", refill])
            self.assertNotEqual(choice(self.state(refill, draw + 1))[0], "support")

    def test_plays_other_cards_first(self):
        state = make_state({"oshi": OSHI_KRONII, "center": KRONII_D50, "hand": ["hSD01-017", KRONII_D50], "deck": [KRONII_D50] * 20},
                           {"center": SHIORI_D})
        self.assertEqual(choice(state)[0], "place")


if __name__ == "__main__":
    unittest.main()
