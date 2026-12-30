"""沒有模型檔時：對打網頁只有規則式 AI 和亂打，不給提示、不能分析。"""

import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401

from holotcg import advice
from holotcg.agents import make_ai

from holotcg import app


class NoModel(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(advice, "HINT_MODEL", Path("no_such_model.npz"))
        p.start()
        self.addCleanup(p.stop)

    def test_server_offers_no_net_ai(self):
        o = app.Server().options()
        self.assertFalse(o["model"])
        self.assertEqual(o["ais"], ["rule", "random"])

    def test_net_ai_explains_missing_model(self):
        with self.assertRaisesRegex(ValueError, "沒有出牌網路"):
            make_ai("policy@no_such_model")

    def test_analyze_does_nothing(self):
        s = app.Server()
        s.game = mock.Mock()
        s.game.st.over = True
        s.analyze()
        self.assertIsNone(s.analysis["status"])


if __name__ == "__main__":
    unittest.main()
