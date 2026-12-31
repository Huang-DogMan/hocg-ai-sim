"""手機直向的對戰畫面（holotcg/web/phone.js、phone.css）：用 node 執行函式，不開瀏覽器。"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

HOLOTCG = Path(__file__).resolve().parents[1] / "holotcg"
WEB = HOLOTCG / "web"
NODE = shutil.which("node")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def part(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end, text.index(start))]


@unittest.skipUnless(NODE, "沒有安裝 node")
class VerbTest(unittest.TestCase):
    """選起一張卡之後，讀卡區下面的按鈕：只有一個放法的直接做，要選成員的只寫「點藍框」。"""

    def verbs(self, picked, moves):
        """moves：[(動作, src, dst), …]。回傳 [(字, 要不要選目標, 有幾種做法), …]。"""
        rows = [{"i": i, "kind": kind, "src": src, "dst": dst} for i, (kind, src, dst) in enumerate(moves)]
        js = part(read(WEB / "phone.js"), "const VERBS =", "// ---- 按鈕") + f"""
          const kinds = {json.dumps([kind for kind, _, _ in moves])};
          console.log(JSON.stringify(phoneVerbs({json.dumps(picked)}, {json.dumps(rows)}, (i) => kinds[i]).map((v) => [v.label, v.aim, v.moves.length])));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return [tuple(row) for row in json.loads(out.stdout)]

    def test_one_place_is_a_button_and_members_are_aimed_at(self):
        moves = [("bloom", "h:a", "m:1"), ("bloom", "h:a", "m:2"), ("place", "h:a", "back"), ("place", "h:b", "back")]
        self.assertEqual(self.verbs("h:a", moves), [("Bloom", True, 2), ("上場", False, 1)])
        self.assertEqual(self.verbs("h:b", moves), [("上場", False, 1)])

    def test_two_things_to_do_with_a_member(self):
        moves = [("collab", "m:1", "collab"), ("baton", "m:1", "center"), ("baton", "m:1", "center")]  # 交棒有兩種付法：按了再跳選單
        self.assertEqual(self.verbs("m:1", moves), [("聯動", False, 1), ("交棒", False, 2)])

    def test_a_card_in_the_window_and_nothing_picked(self):
        moves = [("choose_card", "o:3", "mine"), ("skip", None, "o:4")]
        self.assertEqual(self.verbs("o:3", moves), [("選這張", False, 1)])
        self.assertEqual(self.verbs(None, moves), [])

    def test_unknown_actions_still_get_a_button(self):
        self.assertEqual(self.verbs("o:0", [("something_new", "o:0", "mine")]), [("選這張", False, 1)])


@unittest.skipUnless(NODE, "沒有安裝 node")
class TurnPageTest(unittest.TestCase):
    def test_a_card_opens_over_the_window_it_is_in(self):
        """牌組視窗、換牌組、對戰的桌子各有自己的說明區：放大要開在同一層，不能開到視窗後面。"""
        js = part(read(WEB / "phone.js"), "const zoomBox =", "\n") + """
          const inside = (...names) => ({ closest: (want) => (names.includes(want) ? {} : null) });
          console.log(JSON.stringify([zoomBox(inside("#deckpop", "#board")), zoomBox(inside("#lobby")), zoomBox(inside("#board")), zoomBox(null)]));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["deckinspect", "pickinspect", "inspect", "inspect"])

    def test_pages_go_round_and_find_the_right_copy(self):
        """放大的卡可以左右翻：同名的卡用第幾張分，翻到最後一張接回第一張。"""
        js = part(read(WEB / "phone.js"), "const nextOf =", "\n") + """
          console.log(JSON.stringify([nextOf(3, 2, 1), nextOf(3, 0, -1), nextOf(1, 0, 1), nextOf(3, 0, 1)]));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [0, 2, 0, 1])


class PhoneStyleTest(unittest.TestCase):
    def test_only_a_phone_held_upright_and_only_the_game(self):
        """手機樣式不能影響桌機和回放：全部包在直向的條件裡，對戰的規則都排除回放。"""
        css = re.sub(r"/\*.*?\*/", "", read(WEB / "phone.css"), flags=re.S)
        start = "@media (max-width: 700px) and (orientation: portrait) {"
        outside, inside = css.split(start)
        self.assertEqual(re.sub(r"\s+", " ", outside).strip(), "#menubtn, #phonemenu, .zoom, .zoombar, .verbs, .skillbtn, .hintwhy { display: none; }")
        self.assertTrue(inside.rstrip().endswith("}"))
        for rule in re.findall(r"(?:^|})\s*([^{}@]+)\{", inside):
            if "body.wide" in rule:
                self.assertRegex(rule, r"body\.wide[.\w]*:not\(\.replay\)")
        self.assertNotIn("phone", read(HOLOTCG / "replay_template.html").lower())

    def test_the_script_uses_the_same_condition_as_the_styles(self):
        self.assertIn('matchMedia("(max-width: 700px) and (orientation: portrait)")', read(WEB / "phone.js"))

    def test_deck_window_is_one_page(self):
        """牌組視窗占滿畫面，只有一個地方能捲；分頁和「關閉」一直留在最上面。桌機的左右兩塊不變。"""
        css = read(WEB / "phone.css")
        self.assertRegex(css, r"#deckpop \{[^}]*padding: 0;")
        self.assertRegex(css, r"#deckpop > \.inspect:not\(\.zoomed\)[^{]*\{ display: none; \}")
        self.assertRegex(css, r"#deckpop \.tabs \{[^}]*position: sticky; top: 0;")
        level = lambda text, rule: int(re.search(re.escape(rule) + r" \{[^}]*?z-index: (\d+)", text)[1])
        self.assertGreater(level(css, ".inspect.zoomed"), level(read(HOLOTCG / "play_template.html"), "#deckpop"))

    def test_deck_links_say_where_they_go(self):
        """手機沒有滑鼠提示；DECK LOG 的條款不接受看不出來的連結，所以網站的名字要寫在畫面上，也要夠大才點得到。"""
        rule = part(read(WEB / "phone.css"), "@media (hover: none), (max-width: 700px) and (orientation: portrait)", "\n}")
        self.assertRegex(rule, r'\.dlog::before \{ content: "DECK LOG')
        self.assertRegex(rule, r"\.dlog \{[^}]*min-height: 44px")
        self.assertNotIn("text-decoration", rule)  # 底線留著

    def test_zoomed_card_covers_the_archive_window(self):
        level = lambda css, rule: int(re.search(re.escape(rule) + r" \{[^}]*?z-index: (\d+)", css)[1])
        self.assertGreater(level(read(WEB / "phone.css"), "body.wide.sheet:not(.replay) main > .inspect"), level(read(WEB / "board.css"), "#zonepop"))


if __name__ == "__main__":
    unittest.main()
