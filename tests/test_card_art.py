"""每副牌的卡圖版本（decks/training/art.json）要和牌組檔的卡號、張數一致。"""

import json
import sys
import unittest

import helpers  # noqa: F401

from holotcg.cards import DECKS, training_decks
from holotcg.training_decks import code_of

sys.path.insert(0, str(DECKS.parent / "tools"))

from fetch_card_art import images_of  # noqa: E402


class TestCardArt(unittest.TestCase):
    def test_versions_match_deck_counts(self):
        art = json.loads((DECKS / "training" / "art.json").read_text(encoding="utf-8"))
        for d in training_decks().values():
            with self.subTest(code_of(d)):
                counts = {n: sum(k for _, k in v) for n, v in art[code_of(d)].items()}
                self.assertEqual(counts, {d["oshi_choices"][0]: 1, **d["main"], **d["cheer"]})

    def test_images_are_listed_once(self):
        art = {"X": {"hBP01-104": [["hBP01/hBP01-104_C.png", 1], ["hPR/hBP01-104_P.png", 3]]}, "Y": {"hBP01-104": [["hBP01/hBP01-104_C.png", 4]]}}
        self.assertEqual(images_of(art), ["hBP01/hBP01-104_C.png", "hPR/hBP01-104_P.png"])

    def test_rejects_odd_path(self):
        with self.assertRaises(ValueError):
            images_of({"X": {"hBP01-104": [["../x.png", 1]]}})


if __name__ == "__main__":
    unittest.main()
