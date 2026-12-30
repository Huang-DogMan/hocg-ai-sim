"""玩家攻略裡的打法，A/B 測試勝率有變高才寫進規則式 AI。
出處：ミオ単 https://note.com/satarou1219/n/ndb9ece17633e"""

import unittest

from effect_helpers import make_state
from helpers import SHIORI_D
from test_meta_effects import KRONII_D50, OSHI_KRONII

from holotcg.ai import RuleAI
from holotcg.view import observe

OSHI_MIO = "hBP07-003"
MIO_D23, MIO_D24, MIO_D32, MIO_EX = "hBP07-023", "hBP07-024", "hBP09-032", "hBP02-024"
MIO_1, MIO_2, HAT, PC, GREEN = "hBP09-033", "hBP09-035", "hBP07-106", "hBP01-104", "hY02-006"


def ask(state, kind, options, p=0, **info):
    """拿真的場面，換成指定的選擇來問規則式 AI。"""
    obs = observe(state, p, log=False)
    obs["decision"] = {"kind": kind, "options": options, "info": info}
    return RuleAI().choose(obs)


class TestOpening(unittest.TestCase):
    def test_goes_first(self):  # 6.2.1.5
        state = make_state({"oshi": OSHI_MIO, "center": MIO_D24}, {"center": SHIORI_D})
        self.assertEqual(ask(state, "choose_first", [["go_first", True], ["go_first", False]]), ["go_first", True])

    def redraw(self, oshi, hand):  # 6.2.1.7
        state = make_state({"oshi": oshi, "center": KRONII_D50, "hand": hand}, {"center": SHIORI_D})
        return ask(state, "mulligan", [["mulligan", False], ["mulligan", True]])[1]

    def test_mio_redraws_below_three_debuts(self):
        self.assertTrue(self.redraw(OSHI_MIO, [MIO_D23, MIO_D24, MIO_2, MIO_2]))
        self.assertFalse(self.redraw(OSHI_MIO, [MIO_D23, MIO_D24, MIO_D32, MIO_2]))
        self.assertFalse(self.redraw(OSHI_MIO, [MIO_D23, MIO_D24, PC, MIO_2]))  # ふつうのパソコン也算一張

    def test_other_decks_redraw_below_two_debuts(self):
        self.assertTrue(self.redraw(OSHI_KRONII, [KRONII_D50, "hSD14-010"]))
        self.assertFalse(self.redraw(OSHI_KRONII, [KRONII_D50, KRONII_D50]))


class TestMio(unittest.TestCase):
    def pc(self, first, hand=(), opp=None):
        state = make_state({"oshi": OSHI_MIO, "center": MIO_D24, "hand": list(hand)}, {"center": SHIORI_D, **(opp or {})})
        state.first_player = 0 if first else 1
        state.turn = 1 if first else 2
        return ask(state, "search_deck", [["pick", n] for n in (MIO_EX, MIO_D24, MIO_D32, MIO_D23)],
                   effect="hBP01-104:support")[1]

    def test_which_debut_to_fetch(self):
        self.assertEqual(self.pc(True), MIO_D23)
        self.assertEqual(self.pc(True, [HAT]), MIO_D32)
        self.assertEqual(self.pc(False, [HAT]), MIO_D23)  # 後攻第一回合：hBP07-023 的コラボ效果
        self.assertEqual(self.pc(True, [HAT], {"oshi": "hBP07-001"}), MIO_D24)  # 對わため先攻：要耐打的

    def test_saves_holopower_for_sp_skill(self):
        def skill(holopower, options):
            state = make_state({"oshi": OSHI_MIO, "center": MIO_D24, "hand": [MIO_2], "deck": [MIO_D23] * 20,
                                "holopower": [MIO_D23] * holopower}, {"center": SHIORI_D})
            return ask(state, "main", options + [["end_main"]])
        self.assertEqual(skill(1, [["oshi_skill", "oshi"]]), ["end_main"])
        self.assertEqual(skill(2, [["oshi_skill", "oshi"], ["oshi_skill", "sp"]]), ["oshi_skill", "sp"])
        self.assertEqual(skill(3, [["oshi_skill", "oshi"]]), ["oshi_skill", "oshi"])  # 用完還剩 2 張給 SP

    def test_builds_up_a_back_member(self):
        """中心加 1 張也打不出藝能：養後台的 1st，湊滿 4 張給 hBP09-035；能馬上出手就給中心。"""
        def target(center):
            state = make_state({"oshi": OSHI_MIO, "center": center, "back": [{"stack": [MIO_D23, MIO_1], "cheers": [GREEN]}]},
                               {"center": SHIORI_D})
            me = state.players[0]
            got = ask(state, "send_cheer", [["send_cheer", me.center.uid], ["send_cheer", me.back[0].uid]], card=GREEN)[1]
            return "center" if got == me.center.uid else "back"
        queen = {"stack": [MIO_D24, "hBP07-027"]}  # 藝能要 2 張吶喊
        self.assertEqual(target(queen), "back")
        self.assertEqual(target({**queen, "cheers": [GREEN]}), "center")


KAELA_D, KAELA_1, SUIKA, SORAZ = "hBP04-039", "hBP09-042", "hBP09-098", "hBP05-080"
SWORD, SHIELD, RED = "hBP09-107", "hBP09-106", "hY03-001"


class TestLater(unittest.TestCase):
    """現在不急著用的，也要留到最後再用一次：不然模擬時 AI 整回合都不用，覆盤會高估「現在馬上用」。"""
    def board(self, hand, deck=20, archive=(SUIKA,)):
        return make_state({"oshi": "hBP09-004", "center": KAELA_D, "hand": hand, "deck": [KAELA_D] * deck,
                           "archive": list(archive)}, {"center": SHIORI_D})

    def test_redraws_after_everything_else(self):
        """hBP09-098：抽 4 放回 4。先上場，沒事做了再換手牌；牌組快沒了就不用。"""
        state, use, end = self.board([SUIKA] + [KAELA_1] * 7), ["support", SUIKA], ["end_main"]
        self.assertEqual(ask(state, "main", [use, ["place", KAELA_D], end]), ["place", KAELA_D])
        self.assertEqual(ask(state, "main", [end, use]), use)
        self.assertEqual(ask(self.board([SUIKA] + [KAELA_1] * 7, deck=9), "main", [end, use]), end)

    def test_draws_with_a_full_hand_before_ending(self):
        """hBP05-080：手牌多時先出牌，最後還是抽；牌組不多就不抽。"""
        state, use, end = self.board([SORAZ] + [KAELA_1] * 8), ["support", SORAZ], ["end_main"]
        self.assertEqual(ask(state, "main", [use, ["place", KAELA_D], end]), ["place", KAELA_D])
        self.assertEqual(ask(state, "main", [end, use]), use)
        self.assertEqual(ask(self.board([SORAZ] + [KAELA_1] * 8, deck=11), "main", [end, use]), end)

    def test_oshi_skill_sets_up_a_knock_out(self):
        """hBP09-004：100 傷害加上接下來的藝能才打得倒，也值得用；藝能自己就打得倒、加起來還不夠，就不用。"""
        skill, end = ["oshi_skill", "oshi"], ["end_main"]
        for damage, want in ((0, end), (40, skill), (130, end)):
            state = make_state({"oshi": "hBP09-004", "center": {"card": KAELA_1, "cheers": [RED] * 2 + [SWORD, SHIELD]}},
                               {"center": {"card": KAELA_1, "damage": damage}})
            self.assertEqual(ask(state, "main", [end, skill]), want, damage)


if __name__ == "__main__":
    unittest.main()
