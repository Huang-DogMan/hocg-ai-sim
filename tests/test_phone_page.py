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
    """選起一張卡之後，畫面最下面的按鈕：只有一個放法的直接做，要選成員的只寫「點藍框」。"""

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


class PickerTest(unittest.TestCase):
    """選牌的視窗：同一張卡只擺一張、寫張數；一直有一張選著。"""

    def run_js(self, code):
        out = subprocess.run([NODE, "-e", code], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_same_card_is_shown_once(self):
        """選項和卡圖都一樣才合併：同卡號不同版本要能各自選。"""
        js = part(read(WEB / "phone.js"), "function groupSame(", "\n}") + "\n}"
        keys = ["o1 A"] * 3 + ["o2 B", "o2 B-alt", "o2 B"] + ["o3 A"]
        self.assertEqual(self.run_js(f"{js} console.log(JSON.stringify(groupSame({json.dumps(keys)})));"), [[0, 3], [3, 2], [4, 1], [6, 1]])

    def test_looked_at_cards_keep_their_places(self):
        self.assertIn('.matches(".look")', part(read(WEB / "phone.js"), "function mergeSame(", "\n}"))

    def test_nothing_is_picked_for_the_player(self):
        """打開選牌的視窗時不先幫玩家選一張。"""
        self.assertNotIn("pick(", part(read(WEB / "phone.js"), "function paintPhone()", "\n}"))

    def test_cards_are_put_back_with_one_tap(self):
        """照順序放回牌組：和電腦一樣一直點下去（選錯可以重選）；拿牌不能重來，手機要再按一次「選這張」。"""
        js = part(read(WEB / "mouse.js"), "const oneTap =", "\n")
        js += """
          let phone = true, kind = ""; const PHONE = { get matches() { return phone; } }, PUT_ASKS = ["to_deck_bottom"], STATE = { game: { decision: { get kind() { return kind; } } } };
          const ask = (p, k, src) => { phone = p; kind = k; return oneTap({ src, tap: true }); };
          console.log(JSON.stringify([ask(true, "to_deck_bottom", "o:1"), ask(true, "to_deck_bottom", "h:A"), ask(true, "choose_card", "o:1"), ask(false, "choose_card", "o:1")]));"""
        self.assertEqual(self.run_js(js), [True, False, False, True])

    def test_scrolling_keeps_the_picked_card(self):
        """視窗裡上下捲動時，瀏覽器會送出 pointercancel：選著的卡不能因此放下。"""
        line = part(read(WEB / "mouse.js"), 'document.addEventListener("pointercancel"', "\n")
        js = """
          let on = null, picks = 0; const document = { addEventListener: (_, f) => { on = f; } }, PHONE = { matches: true }, MOUSE = { drag: {} };
          const dropGhost = () => { MOUSE.drag = null; }, mouseOn = () => true, pick = () => { picks++; };
          %s
          const seen = []; on(); seen.push(picks); MOUSE.drag = { ghost: {} }; on(); seen.push(picks); PHONE.matches = false; MOUSE.drag = {}; on(); seen.push(picks);
          console.log(JSON.stringify(seen));""" % line
        self.assertEqual(self.run_js(js), [0, 1, 2])

    def test_looked_at_cards_keep_their_size(self):
        """看牌組上面幾張：動畫時沒有效果原文，選的時候才有。卡片的大小和位置都不能因此改變。"""
        js = part(read(WEB / "phone.js"), "// 托盤：", "\nfunction trayCard(") + part(read(WEB / "phone.js"), "function trayCard(", "\n}") + """}
          const innerWidth = 375, getComputedStyle = () => ({ paddingBottom: "12" }), mergeSame = () => {}, mouseOn = () => true, MOUSE = { moves: [] };
          const open = (top, buttons) => {
            const size = {}, cards = { style: {}, offsetTop: top }, btns = { offsetHeight: buttons };
            placePhoneTray({ style: { setProperty: (k, v) => { size[k] = v; } }, clientHeight: 700, matches: (s) => s === ".look", classList: { toggle() {}, contains: () => true },
              querySelector: (s) => ({ ":scope > .tcards": cards, ".tbtns": btns })[s] || null, querySelectorAll: () => [1, 2, 3] });
            return [size["--tch"], top + parseFloat(cards.style.paddingTop), top + parseFloat(cards.style.maxHeight)];
          };
          console.log(JSON.stringify([open(52, 0), open(120, 0), open(130, 50)]));"""
        first, *rest = self.run_js(js)
        self.assertEqual(rest, [first, first])


@unittest.skipUnless(NODE, "沒有安裝 node")
class TrayPlaceTest(unittest.TestCase):
    """要點的東西不能被視窗蓋住：能選的卡在視窗裡才占滿畫面，在手牌或場上時只留一小條。"""

    def tray(self, kind, actions, hand=(), done=0):
        """actions：目前的選項；done：已經選好、列在視窗上面的張數。回傳視窗的樣子。"""
        js = read(WEB / "gesture.js") + part(read(WEB / "phone.js"), "// 托盤：", "\nfunction trayCard(") + """
          const [kind, actions, hand, done] = %s, names = new Set(), inside = [];
          function table() { return { me: 0, side: "mine", snap: { players: [{ hand }] } }; }
          const baseNo = (n) => n, trayCard = () => 100, mergeSame = () => {}, mouseOn = () => true, innerWidth = 390;
          const getComputedStyle = () => ({ paddingBottom: "0" }), decision = { kind, options: actions.map((action) => ({ action })) }, MOUSE = { moves: [] };
          globalThis.document = { querySelectorAll: () => [{ getBoundingClientRect: () => ({ bottom: 300 }) }] };
          actions.forEach((a, i) => {
            const move = gesture(a, decision);
            if (move) MOUSE.moves.push(move);
            if (!move || (move.src && move.src.startsWith("t:"))) inside.push(i);
          });
          const kid = () => ({ style: {}, offsetTop: 0, offsetHeight: 0, querySelectorAll: () => inside });
          const el = { style: { setProperty() {} }, clientHeight: 500, insertAdjacentHTML() {}, matches: (c) => names.has(c.slice(1)),
            classList: { toggle: (c, on) => (on ? names.add(c) : names.delete(c)), contains: (c) => names.has(c), add: (c) => names.add(c) },
            querySelector: (s) => (s === ":scope > .tcards" ? (inside.length ? kid() : null) : s === ".tfold" ? {} : null),
            querySelectorAll: (s) => (s.startsWith(":scope") ? inside : [...inside, ...Array(done)]) };
          placePhoneTray(el);
          console.log(JSON.stringify([...names]));""" % json.dumps([kind, actions, list(hand), done])
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_cards_in_the_hand_stay_in_reach(self):
        """hBP09-098：手牌 4 張放回牌組底。選了第一張之後，視窗上只有已經選好的卡，要選的還在手牌。"""
        hand = ["A", "B", "C"]
        for kind in ("to_deck_bottom", "to_deck_top"):
            for done in (1, 2, 3):
                with self.subTest(kind=kind, done=done):
                    self.assertEqual(self.tray(kind, [[kind, n] for n in hand], hand, done), ["small"])
        self.assertEqual(self.tray("archive_hand", [["choose_card", n] for n in hand], hand, 1), ["small"])

    def test_members_stay_in_reach(self):
        self.assertEqual(self.tray("pay", [["pay", 3], ["pay", 4]], done=1), ["small"])
        self.assertEqual(self.tray("send", [["cheer_to", "X", 3], ["cheer_to", "X", 4]]), ["half"])
        self.assertEqual(self.tray("mixed", [["choose_card", "X"], ["choose_holomem", 3]]), ["half"])  # 視窗裡和場上都有得選

    def test_cards_in_the_window_get_the_whole_screen(self):
        for kind in ("to_deck_bottom", "to_deck_top", "to_cheer_deck_bottom"):
            for done in (0, 2):
                with self.subTest(kind=kind, done=done):
                    self.assertEqual(self.tray(kind, [[kind, "X"], [kind, "Y"]], ["A", "B"], done), ["cards"])


class PhoneStyleTest(unittest.TestCase):
    def test_only_a_phone_held_upright_and_only_the_game(self):
        """手機樣式不能影響桌機和重播：全部包在直向的條件裡，對戰的規則都排除重播。"""
        css = re.sub(r"/\*.*?\*/", "", read(WEB / "phone.css"), flags=re.S)
        start = "@media (max-width: 700px) and (orientation: portrait) {"
        outside, inside = css.split(start)
        self.assertEqual(re.sub(r"\s+", " ", outside).strip(), "#menubtn, #phonemenu, .zoom, .zoombar, .verbs, .skillbtn, .hintwhy, #tipbtn, .tray .other { display: none; }")
        self.assertTrue(inside.rstrip().endswith("}"))
        for rule in re.findall(r"(?:^|})\s*([^{}@]+)\{", inside):
            if "body.wide" in rule:
                self.assertRegex(rule, r"body\.wide[.\w]*:not\(\.replay\)")
        self.assertNotIn("phone", read(HOLOTCG / "replay_template.html").lower())

    def test_the_script_uses_the_same_condition_as_the_styles(self):
        self.assertIn('matchMedia("(max-width: 700px) and (orientation: portrait)")', read(WEB / "phone.js"))

    def test_the_bottom_bar_never_moves(self):
        """最下面一條的高度固定，選起卡片、看提示、比較選擇時桌子都不動：--R 只有一個值，桌子的下緣照它。"""
        css = read(WEB / "phone.css")
        self.assertEqual(re.findall(r"--R: [^;]*;", css), ["--R: 58px;"])
        self.assertRegex(css, r"\.table \{[^}]*inset: 0 0 var\(--R\)")
        self.assertRegex(css, r"#tipbtn \{[^}]*inset: auto 0 0; height: var\(--R\)")
        self.assertRegex(css, r"\.verbs\) \{[^}]*height: var\(--R\)")

    def test_comparing_does_not_cover_the_hand(self):
        self.assertRegex(read(WEB / "phone.css"), r":has\(#takebest\):not\(:has\(\.tray:not\(\.folded\)\)\) #mid \{ inset: 44px 0 auto;")

    def test_piles_are_drawn_as_small_cards(self):
        """牌組、應援牌組、Holo 能量、生命、存檔區都看得到卡，張數標在卡上。"""
        piles = part(read(WEB / "phone.css"), "/* 牌堆：小卡", "/* 對手的手牌張數")
        self.assertNotIn("opacity: 0", piles)
        self.assertRegex(piles, r"\.n \{ position: absolute;")
        self.assertNotIn('<span class="count">', read(WEB / "animate.js"))  # 動畫重畫牌堆時用同一個 countHtml

    def test_cards_use_the_height_left_over(self):
        """每一排的高度加起來就是桌子的高度：畫面越高卡越大，不留大片空白，也不會超出去。"""
        css = read(WEB / "phone.css")
        share = {name: float(re.search(rf"--{name}: min\(var\(--k\) \* ([\d.]+)", css)[1]) for name in "fbh"}
        self.assertLessEqual((share["f"] + share["b"]) * 2 + share["h"], float(re.search(r"--k: calc\(\(100svh - 238px\) / ([\d.]+)\)", css)[1]) + 1e-9)

    def test_the_two_boards_mirror_each_other(self):
        """對手和自己的場地上下對稱，卡一樣大。"""
        css = read(WEB / "phone.css")
        self.assertRegex(css, r'\.mat \{[^}]*"front front" auto "back back" auto "left right" auto')  # 自己的牌堆在場地和手牌中間
        self.assertRegex(css, r'\.mat\.theirs \{[^}]*"right left" auto "back back" auto "front front" auto')
        self.assertNotRegex(css, r"\.(mine|theirs) \.a-(front|back) \{[^}]*--ch")

    def test_the_full_screen_text_is_not_hidden(self):
        """平常說明區是藏起來的，全螢幕看效果（sheet）時不能一起藏。"""
        hide = [rule for rule in re.findall(r"([^{}]*)\{ visibility: hidden; \}", read(WEB / "phone.css")) if "main > .inspect" in rule]
        self.assertTrue(hide)
        for part_ in ",".join(hide).split("body.wide:not(.replay)")[1:]:
            if "main > .inspect" in part_:
                self.assertIn(".sheet", part_)

    def test_the_bar_is_dark_with_the_buttons_on_the_right(self):
        """左邊寫現在要做什麼，按鈕在最右邊；完整的提示要點了才出現。"""
        css, html = read(WEB / "phone.css"), read(HOLOTCG / "play_template.html")
        self.assertRegex(css, r":is\(\.dock, \.verbs\) \{[^}]*justify-content: flex-end")
        self.assertRegex(css, r"#tipbtn \{[^}]*background: var\(--bar\)")
        self.assertIn('id="tipbtn" aria-controls="mid" aria-expanded="false"', html)
        self.assertRegex(css, r":not\(\.tipopen, :has\(#takebest\)\) #mid[^{]*\{ visibility: hidden; \}")

    def test_the_picker_gives_the_space_to_the_cards(self):
        """選牌時不常駐卡片說明：上面是這次的選擇，其餘都是能選的卡。說明按「看效果」或長按，占滿畫面看。"""
        css, js = read(WEB / "phone.css"), read(WEB / "phone.js")
        for name in ("tbig", "--P", "--big"):
            self.assertNotIn(name, css + js)
        self.assertRegex(css, r"body\.wide:not\(\.replay\):not\(\.sheet\) main > \.inspect \{ visibility: hidden; \}")
        self.assertRegex(css, r"\.tray\.cards \.tabout:not\(\.all\) \{[^}]*-webkit-line-clamp: 3")

    def test_the_bar_names_the_picked_card(self):
        self.assertIn("<small>${escapeHtml(name)}</small>看效果", read(WEB / "phone.js"))
        self.assertRegex(read(WEB / "phone.css"), r"\.verbs \.named small \{[^}]*text-overflow: ellipsis")

    def test_the_name_of_an_effect_fits_the_screen(self):
        """效果發動時的名牌：「舞台技能「…」：條件不符，沒有作用」比手機寬，要能換行。"""
        self.assertRegex(read(WEB / "phone.css"), r"\.fly-fxname \{[^}]*max-width: calc\(100vw - 16px\);[^}]*white-space: normal")

    def test_the_rate_is_under_the_card(self):
        self.assertRegex(read(WEB / "phone.css"), r"\.tcards > \.titem \.pct \{ position: static;")

    def test_the_result_has_no_leftovers(self):
        css = read(WEB / "phone.css")
        self.assertRegex(css, r":has\(\.outcome\) \.flags \{ display: none; \}")
        self.assertRegex(css, r"\.tray\.result \.acts \{ display: grid; grid-template-columns: 1fr 1fr;")

    @unittest.skipUnless(NODE, "沒有安裝 node")
    def test_tray_cards_are_as_big_as_fits(self):
        js = part(read(WEB / "phone.js"), "function trayCard(", "\n}") + "\n}\nconsole.log(JSON.stringify([trayCard(2, 355, 400), trayCard(11, 355, 200), trayCard(40, 355, 200)]))"
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        few, many, lots = json.loads(out.stdout)
        self.assertGreater(few, many)
        self.assertLessEqual(2 * (many + 20), 200)  # 11 張排兩排，不用捲
        self.assertEqual(lots, 56)  # 太多就捲，寬度還有 44px

    def test_deck_window_is_one_page(self):
        """牌組視窗占滿畫面，只有一個地方能捲；分頁和「關閉」一直留在最上面。桌機的左右兩塊不變。"""
        css = read(WEB / "phone.css")
        self.assertRegex(css, r"#deckpop \{[^}]*padding: 0;")
        self.assertRegex(css, r"#deckpop > \.inspect:not\(\.zoomed\)[^{]*\{ display: none; \}")
        self.assertRegex(css, r"#deckpop \.tabs \{[^}]*position: sticky; top: 0;")
        level = lambda text, rule: int(re.search(re.escape(rule) + r" \{[^}]*?z-index: (\d+)", text)[1])
        self.assertGreater(level(css, ".inspect.zoomed"), level(read(HOLOTCG / "play_template.html"), "#deckpop"))

    def test_deck_links_show_only_the_code(self):
        """和電腦一樣只寫代碼。DECK LOG 的條款不接受看不出來的連結，所以底線要留著，也要夠大才點得到。"""
        rule = part(read(WEB / "phone.css"), "@media (hover: none), (max-width: 700px) and (orientation: portrait)", "\n}")
        self.assertNotIn("content:", rule)
        self.assertRegex(rule, r"\.dlog \{[^}]*min-height: 44px")
        self.assertNotIn("text-decoration", rule)  # 底線留著

    def test_zoomed_card_covers_the_archive_window(self):
        level = lambda css, rule: int(re.search(re.escape(rule) + r" \{[^}]*?z-index: (\d+)", css)[1])
        self.assertGreater(level(read(WEB / "phone.css"), "body.wide.sheet:not(.replay) main > .inspect"), level(read(WEB / "board.css"), "#zonepop"))


if __name__ == "__main__":
    unittest.main()
