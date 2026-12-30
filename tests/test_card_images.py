"""卡圖：有下載就放進本機畫面，沒有就照舊用文字；可以關掉。"""

import unittest

import helpers  # noqa: F401

from holotcg import card_images
from holotcg.replay_view import card_table


class TestCardImages(unittest.TestCase):
    def test_missing_image_is_none(self):
        self.assertIsNone(card_images.data_uri("不存在的卡號"))

    def test_images_can_be_turned_off(self):
        table = card_table(["hSD13-007", "hY03-001"], images=False)
        self.assertTrue(all(c["img"] is None for c in table.values()))

    @unittest.skipUnless(card_images.source("hSD13-007"), "沒有下載卡圖（tools/fetch_card_images.py）")
    def test_image_is_small_webp(self):
        uri = card_images.data_uri("hSD13-007")
        self.assertTrue(uri.startswith("data:image/webp;base64,"))
        self.assertLess(len(uri), 120_000)  # 縮小後每張約 30～60 KB


if __name__ == "__main__":
    unittest.main()


class TestMetaDeckTable(unittest.TestCase):
    def test_card_table_covers_new_decks(self):
        """入賞牌組的卡（推しステージスキル沒有ホロパワー費用）也能放進畫面的卡片表。"""
        from holotcg.cards import deck_lists
        for key in ("moona", "watame", "azki", "kronii"):
            d = deck_lists()[key]
            numbers = list(d["oshi_choices"]) + list(d["main"]) + list(d["cheer"])
            table = card_table(numbers, images=False)
            self.assertEqual(set(table), set(numbers))
