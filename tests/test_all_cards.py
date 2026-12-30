"""全卡資料（data/all_cards.json、all_qna.json）的完整性。引擎讀 all_cards.json。"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


DATA = Path(__file__).resolve().parent.parent / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def blank_jp(value, path=""):
    """找出有 jp 欄位卻是空白的位置。"""
    if isinstance(value, dict):
        if "jp" in value and value["jp"] in (None, ""):
            yield path
        for k, v in value.items():
            yield from blank_jp(v, f"{path}/{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from blank_jp(v, f"{path}/{i}")


def english(value, path=""):
    """找出有 en 欄位的位置。"""
    if isinstance(value, dict):
        if "en" in value:
            yield path
        for k, v in value.items():
            yield from english(v, f"{path}/{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from english(v, f"{path}/{i}")


class TestAllCards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards, cls.qna = load("all_cards.json"), load("all_qna.json")

    def test_fields(self):
        for n, c in self.cards.items():
            with self.subTest(n):
                self.assertEqual(c["card_number"], n)
                self.assertNotIn("illustrations", c)
                self.assertEqual(list(blank_jp(c)), [])
                if c["card_type"] == "holomem":
                    self.assertTrue(c["hp"] and c["bloom_level"])
                if "oshi" in c["card_type"]:
                    self.assertTrue(c["life"] and c["oshi_skills"])

    def test_no_english(self):
        """英文有一部分是別人的翻譯，來源沒有寫授權，不收。"""
        self.assertEqual(list(english(self.cards)) + list(english(self.qna)), [])

    def test_qna_refers_to_known_cards(self):
        for k, q in self.qna.items():
            self.assertLessEqual(set(q.get("referenced_cards") or ()), set(self.cards), k)


if __name__ == "__main__":
    unittest.main()
