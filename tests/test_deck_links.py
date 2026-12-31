"""牌組旁的 DECK LOG 連結。畫面上只寫代碼；DECK LOG 的條款不接受看不出來的連結，所以提示和螢幕閱讀器要說是 DECK LOG。"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

import helpers  # noqa: F401

from holotcg import app, human

PAGE = Path(__file__).resolve().parents[1] / "holotcg" / "play_template.html"
BOARD = PAGE.parent / "web" / "board.js"
NODE = shutil.which("node")
VIEW = "https://decklog.bushiroad.com/view/"
PLACES = ("seat", "foe", "list", "window", "after")


class DataTest(unittest.TestCase):
    def test_every_deck_in_the_lobby_has_its_link(self):
        decks = {**app.Server().options()["decks"], **{key: deck for rows in app.variants().values() for key, deck in rows.items()}}
        for key, deck in decks.items():
            self.assertEqual(deck["decklog"], VIEW + deck["code"], key)

    def test_links_stay_out_of_records_and_the_opponent_stays_secret(self):
        """模擬賽打完前，對手的牌組不送到畫面；對局紀錄裡沒有連結。"""
        mine, foe = list(app.Server().options()["decks"])[:2]
        with tempfile.TemporaryDirectory() as folder:
            game = human.HumanGame(0, (mine, 0), (foe, 0), "random", 3, folder, match=True)
            view = game.view()
            self.assertIsNone(view["decks"][1])
            game.resign()
            saved = "".join(path.read_text(encoding="utf-8") for path in Path(folder).glob("*.json"))
        self.assertTrue(saved)
        self.assertNotIn("decklog", json.dumps(view) + saved)


class Tags(HTMLParser):
    """記下連結，並檢查按鈕裡面沒有別的可以按的東西。"""

    def __init__(self, html: str):
        super().__init__()
        self.links, self.nested, self.names, self.in_button, self.in_link = [], [], [], False, False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.names.append(tag)
        if self.in_button and tag in ("a", "button", "input", "select"):
            self.nested.append(tag)
        if tag == "button":
            self.in_button = True
        if tag == "a":
            self.in_link = True
            self.links.append([dict(attrs), ""])

    def handle_endtag(self, tag):
        if tag == "button":
            self.in_button = False
        if tag == "a":
            self.in_link = False

    def handle_data(self, data):
        if self.in_link:
            self.links[-1][1] += data


@unittest.skipUnless(NODE, "沒有安裝 node")
class ShownTest(unittest.TestCase):
    def render(self, url: str = VIEW + "ABC12") -> dict[str, str]:
        page, board = PAGE.read_text(encoding="utf-8"), BOARD.read_text(encoding="utf-8")
        card = {"name": "推し", "life": 5, "colors": [], "abilities": [], "type": "oshi_holomem"}
        deck = {"name": "推し", "title": "牌組", "oshi": ["O"], "main": {"M": 50}, "cheer": {"C": 20}, "rank": 1, "date": "2026/12/20", "last": "2026/12/20", "diff": 1,
                "code": "ABC12", "decklog": url, "share": 1}
        data = {"cards": {"O": card, "M": {**card, "type": "support"}, "C": {**card, "type": "cheer"}}, "deck": deck}
        js = """const { cards: CARDS, deck } = JSON.parse(require("fs").readFileSync(0, "utf8")), localStorage = { getItem: () => null }, VARIANTS = {}, BOOK = {}, SITE = 1;
          const STATE = { setup: { decks: { a: deck, b: { ...deck, main: { M: 49 } } } }, game: null };
          let LOBBY = true, deckTab = 0;
          const plain = (x) => x, bold = plain, faceOf = (d, n) => n, facesHtml = () => "", cardFace = () => "", cardColor = () => "", effects = () => "", kindOf = (c) => c.type;
          """ + "\n".join([
            re.search(r"^const escapeHtml = .*$", board, re.M)[0],
            page[page.index("function deckHtml("):page.index("// 牌組內容裡的按鈕")],
            page[page.index("const SEL = "):page.index("const niceName = ")],
            page[page.index("const oshiOf = "):page.index("// 模擬賽的戰績")],
            page[page.index("let PAGE = "):page.index("// 一排選項")],
          ]) + """
          Object.assign(SEL, { deck: "a", ai_deck: "b" });
          const out = { seat: seatHtml("deck"), foe: seatHtml("ai_deck"), list: listsHtml("deck"), window: deckHtml() };
          LOBBY = false; deckTab = 1;
          const game = STATE.game = { me: 0, match: true, decks: [{ oshi: "O", main: { M: 50 }, cheer: {} }, null] };
          out.secret = deckHtml();
          game.decks[1] = { oshi: "O", main: { M: 49 }, cheer: {} };
          out.after = deckHtml();
          console.log(JSON.stringify(out));"""
        r = subprocess.run([NODE, "-e", js], input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_each_place_links_to_deck_log(self):
        got = self.render()
        for place in PLACES:
            with self.subTest(place=place):
                tags = Tags(got[place])
                self.assertEqual(tags.nested, [])  # 按鈕裡不能再放連結
                (attrs, text), = tags.links
                self.assertEqual((attrs["href"], attrs["target"], attrs["rel"]), (VIEW + "ABC12", "_blank", "noopener noreferrer"))
                self.assertEqual(text, "ABC12")
                self.assertIn("DECK LOG", attrs["title"])
                self.assertRegex(attrs["aria-label"], "DECK LOG.*ABC12")

    def test_the_address_is_escaped(self):
        got = self.render(VIEW + '"><img src=x>')
        for place in PLACES:
            self.assertNotIn("img", Tags(got[place]).names)

    def test_a_mock_tournament_does_not_give_the_opponent_away(self):
        got = self.render()["secret"]
        self.assertIn("模擬賽打完才看得到", got)
        for clue in ("DECK LOG", "decklog", "ABC12"):
            self.assertNotIn(clue, got)


if __name__ == "__main__":
    unittest.main()
