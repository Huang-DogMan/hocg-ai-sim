"""對打網頁（holotcg/play_template.html）：用 node 執行追分析進度的函式，不開瀏覽器。"""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

PAGE = Path(__file__).resolve().parents[1] / "holotcg" / "play_template.html"
NODE = shutil.which("node")

# replies：伺服器每次的回應，"fail" 是連線失敗。計時器馬上執行，不用真的等。
HARNESS = """
const replies = %s, seen = [];
let STATE = { game: { record: "a", result: ["win", 0] }, analysis: { status: "running" } }, LOBBY = false, busy = false, PLAY = null;
const askHistory = () => {}, document = { querySelectorAll: () => [] }, $ = () => null, percentDone = () => 0;
const render = () => seen.push(STATE.analysis.status);
const setTimeout = (f) => { setImmediate(f); return 1; }, clearTimeout = () => {};
const fetch = async () => {
  const r = replies.shift();
  if (r === "new game") STATE = { game: { record: "b" }, analysis: { status: null } };
  if (r === "fail") throw new Error("斷線");
  return { json: async () => ({ game: { record: "a" }, analysis: { status: r === "new game" ? "running" : r } }) };
};
%s
pollState();
process.on("exit", () => console.log(JSON.stringify({ seen, left: replies.length, record: STATE.game.record })));
"""


@unittest.skipUnless(NODE, "沒有安裝 node")
class HintOffTest(unittest.TestCase):
    """關掉提示：正在算的要停。馬上又打開時重新問，不能等到已經停掉的那一次（不然這一步都沒有提示）。"""

    def test_turning_hints_off_stops_the_running_one(self):
        s = PAGE.read_text(encoding="utf-8")
        ask, switch = s[s.index("function askAnswer()"):s.index("async function askHint()")], s[s.index("function setHint(mode)"):s.index("function showLobby(on)")]
        js = """const sent = [], fetch = async (path, { body }) => { const b = JSON.parse(body); sent.push(b.stop ? "stop" : "ask"); return b.stop ? {} : new Promise(() => {}); };
          const STATE = { game: { log: [1] } }, hintKey = () => "k", render = () => {}, localStorage = { setItem() {} }, el = {}, $ = () => el;
          let ANSWER = { key: "", wait: null }, HELPERS = null, hintMode = "show", hint = null, PLAY = null, busy = false;
          """ + ask + switch + """
          askAnswer(); setHint("think"); askAnswer();
          setHint("off"); setHint("show"); askAnswer();
          console.log(sent.join(" "));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ask stop ask"), out.stderr)


@unittest.skipUnless(NODE, "沒有安裝 node")
class PollTest(unittest.TestCase):
    def run_poll(self, replies):
        s = PAGE.read_text(encoding="utf-8")
        code = s[s.index("let polling = 0;"):s.index("__MOUSE_JS__")]
        out = subprocess.run([NODE, "-e", HARNESS % (json.dumps(replies), code)], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_keeps_asking_after_a_failed_request(self):
        r = self.run_poll(["running", "fail", "fail", "done"])
        self.assertEqual(r["seen"], ["done"])  # 進度只改數字，不重畫整頁
        self.assertEqual(r["left"], 0)

    def test_stops_when_done_and_never_overwrites_a_new_game(self):
        self.assertEqual(self.run_poll(["done", "running"])["left"], 1)
        r = self.run_poll(["new game", "running"])
        self.assertEqual((r["record"], r["seen"], r["left"]), ("b", [], 1))

    def test_follows_an_analysis_started_from_the_lobby(self):
        """剛開網頁、沒有對局，在大廳補分析以前的那場：進度也要更新到完成。"""
        with mock.patch(f"{__name__}.HARNESS", HARNESS.replace('{ game: { record: "a", result: ["win", 0] }, analysis', "{ analysis").replace("LOBBY = false", "LOBBY = true").replace("record: STATE.game.record", "record: null")):
            r = self.run_poll(["running", "done"])
        self.assertEqual((r["seen"], r["left"]), (["done"], 0))

    def test_resumes_after_reload(self):
        """分析到一半重新整理頁面：載入後要接著追進度。"""
        last = [l for l in PAGE.read_text(encoding="utf-8").splitlines() if l.startswith('fetch("/api/state")')]
        self.assertEqual(len(last), 1)
        self.assertIn("pollState();", last[0])


OPENING = """
const localStorage = { getItem: () => null }, box = {}, $ = () => box, render = () => {}, post = () => {}, openDeck = () => {}, animSpeedSelect = () => "";
const HINT_MODES = [["off", "關閉"]], VARIANTS = {};
let hintMode = "off", busy = false, PLAY = null, INSPECT = "", PICK = null, PAGE = "play", hint = null, HISTORY = [], MATCHES = null;
const STATE = { game: %s, setup: { decks: { a: { name: "甲" }, b: { name: "乙" } }, ais: ["policy"], model: true } };
%s
initLobby();
console.log(JSON.stringify(LOBBY));
"""


@unittest.skipUnless(NODE, "沒有安裝 node")
class OpeningTest(unittest.TestCase):
    def test_opens_in_the_lobby_even_with_an_unfinished_game(self):
        """打開網頁先看到大廳；沒打完的那場按「繼續打」才進去。"""
        s = PAGE.read_text(encoding="utf-8")
        code = s[s.index("let LOBBY = "):s.index("let HISTORY = []")]
        for game in ("null", '{ record: "a", result: null }', '{ record: "a", result: null, match: true }'):
            with self.subTest(game=game):
                out = subprocess.run([NODE, "-e", OPENING % (game, code)], capture_output=True, encoding="utf-8", timeout=30)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertTrue(json.loads(out.stdout))


@unittest.skipUnless(NODE, "沒有安裝 node")
class ReplaySettingsTest(unittest.TestCase):
    PAGE = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")

    def test_settings_start_open(self):
        """重播右上角的動畫、音效：一開始就展開。"""
        self.assertRegex(self.PAGE, r'<details class="more" open><summary id="setname">')

    def test_no_viewpoint_choice_when_both_sides_are_ai(self):
        """AI 對打一律看得到雙方的牌，沒有視角可選；自己打過的那場（DATA.me 是座位）才有。"""
        line = [x for x in self.PAGE.splitlines() if x.startswith("if (DATA.me == null)") and "view" in x]
        self.assertEqual(len(line), 1)
        js = """const run = (me) => { const DATA = { me }, label = { style: {} }, name = { textContent: "視角、動畫、音效" };
          const $ = (id) => (id === "view" ? { closest: () => label } : name);
          %s
          return [label.style.display === "none", name.textContent]; };
        console.log(JSON.stringify([undefined, null, 0, 1].map(run)));""" % line[0]
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [[True, "動畫、音效"]] * 2 + [[False, "視角、動畫、音效"]] * 2)


THINK = """
const store = {}, localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => (store[k] = v) };
const posts = [], $ = () => null, showHint = () => {}, render = () => {}, escapeHtml = (x) => x, actionHtml = (pic, p, t) => t;
let busy = false, PLAY = null, hint = null, RATE = { game: "", v: null };
let STATE = { game: { record: "a", log: [1], decision: { options: [0, 1, 2].map((i) => ({ i, text: "選項" + i })) } } };
const post = async (path, body) => { posts.push(body); STATE.game.log.push(1); hint = null; };
const fetch = async () => ({ json: async () => ({ hint: %s }) });
%s
(async () => { %s console.log(JSON.stringify(out)); })();
"""
ANSWER = {"rates": [0.40, 0.58, 0.55], "best": 1, "close": [False, True, True]}


@unittest.skipUnless(NODE, "沒有安裝 node")
class ThinkFirstTest(unittest.TestCase):
    """先想再看：先選，再公布 AI 的答案和勝率差多少。"""

    def run_js(self, steps, answer=ANSWER):
        s = PAGE.read_text(encoding="utf-8")
        code = s[s.index("// ---- 先想再看"):s.index("// ---- 先想再看結束")]
        out = subprocess.run([NODE, "-e", THINK % (json.dumps(answer), code, steps)], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_nothing_is_shown_before_choosing(self):
        self.assertEqual(self.run_js("await askHint(); const out = [hintMode, hint, posts];"), ["think", None, []])

    def test_a_worse_pick_stops_and_shows_the_answer(self):
        out = self.run_js("await play({ i: 0, hand: 2 }); const h = hint && hint.best, n = posts.length, t = lastHtml(); await play({ i: 1 }); const out = [h, n, t, posts];")
        self.assertEqual(out[:2], [1, 0])
        for x in ("選項0", "40%", "選項1", "58%", "18%", "玩家選擇", "AI選擇"):
            self.assertIn(x, out[2])
        self.assertEqual(out[3], [{"i": 1, "first": 0}])  # 最後改選推薦的，另外記下原本選的

    def test_a_close_pick_goes_on(self):
        self.assertEqual(self.run_js("await play({ i: 2 }); const out = [posts, lastHtml().includes('55%')];"), [[{"i": 2, "first": 2}], True])

    def test_seen_answers_are_not_first_picks(self):
        """直接顯示、關閉，或看過答案才切回來：都不算先想的。"""
        self.assertEqual(self.run_js("hintMode = 'show'; await askHint(); const seen = hint.best; hintMode = 'think'; await play({ i: 0 }); hintMode = 'off'; await play({ i: 0 }); const out = [seen, posts];"),
                         [1, [{"i": 0}, {"i": 0}]])

    def test_no_answer_does_not_block_the_game(self):
        self.assertEqual(self.run_js("await play({ i: 0 }); const out = posts;", None), [{"i": 0}])

    def test_hints_come_back_when_the_helper_has_loaded(self):
        """瀏覽器版算提示的還在再試：同一個選擇過一下再問，載入好了就有勝率。不會有了就不再問，畫面也不再說「估算勝率中」。"""
        steps = """const timers = [], replies = [{ hint: null, helpers: "later" }, { hint: null, helpers: "later" }, REPLY]; let asked = 0;
          setTimeout = (go) => timers.push(go); fetch = async () => { asked++; return { json: async () => replies.shift() }; };
          hintMode = "show"; await askHint(); while (timers.length) { timers.shift()(); await new Promise((done) => setImmediate(done)); }
          const out = [asked, hint && hint.best, HELPERS];"""
        with mock.patch(f"{__name__}.THINK", THINK.replace("const fetch", "let setTimeout, fetch")):
            self.assertEqual(self.run_js(steps.replace("REPLY", json.dumps({"hint": ANSWER}))), [3, 1, None])
            self.assertEqual(self.run_js(steps.replace("REPLY", '{ hint: null, helpers: "gone" }')), [3, None, "gone"])

    def test_the_note_stops_waiting_when_no_hint_will_come(self):
        s = PAGE.read_text(encoding="utf-8")
        code = s[s.index("function showHint()"):s.index("// ---- 看牌組：")]
        for mode, helpers, want in (("show", "null", "估算勝率中"), ("show", '"later"', "估算勝率中"), ("show", '"gone"', "現在沒有勝率提示"), ("think", '"gone"', "現在沒有勝率提示"), ("off", '"gone"', "")):
            js = f"""const note = {{}}, $ = () => note, THINK = null, hint = null, HELPERS = {helpers}, hintNow = () => "{mode}", drawMeter = () => {{}}, paintHints = drawMeter, paintPhone = drawMeter;
              {code} showHint(); console.log(JSON.stringify(note.textContent));"""
            out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(json.loads(out.stdout).startswith(want) if want else json.loads(out.stdout) == "", (mode, helpers, out.stdout))


@unittest.skipUnless(NODE, "沒有安裝 node")
class MeterTest(unittest.TestCase):
    """AI 欄的勝率：這個選擇還在算的時候，不能把上一個選擇的數字當成現在的。"""

    def meter(self, setup):
        s = PAGE.read_text(encoding="utf-8")
        code = s[s.index("let RATE ="):s.index("function render() {")]
        js = f"""const el = {{ dataset: {{}} }}, $ = () => el, hintKey = () => "k";
          let PLAY = null, busy = false, THINK = null, HELPERS = null, mode = "show", hint = null, STATE = {{ game: {{ record: "a", decision: {{ options: [1, 2] }} }} }};
          const hintNow = () => mode, revealed = () => (THINK && !THINK.wait ? THINK : null);
          {code} RATE = {{ game: "a", v: 0.78 }}; {setup}; drawMeter();
          console.log(JSON.stringify(el.hidden ? null : [el.dataset.rate, el.innerHTML]));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_old_rate_is_not_shown_while_calculating(self):
        for setup in ("", "RATE.v = null", "hint = { only: true }", 'HELPERS = "later"', 'mode = "think"; THINK = { wait: true }'):
            state, html = self.meter(setup)
            self.assertEqual(state, "wait", setup)
            self.assertIn("估算中", html)
            self.assertNotIn("78", html)

    def test_the_new_rate_replaces_it(self):
        state, html = self.meter("hint = { rates: [0.4, 0.58], best: 1 }")
        self.assertEqual(state, "now")
        self.assertIn("58%", html)

    def test_an_old_rate_says_so(self):
        """先想再看（還沒選）、不會有答案：留著上一個，但寫清楚是上一個。"""
        for setup in ('mode = "think"', 'HELPERS = "gone"', 'RATE.none = "k"'):
            state, html = self.meter(setup)
            self.assertEqual(state, "old", setup)
            self.assertIn("上一個選擇", html)

    def test_the_last_rate_stays_while_the_opponent_plays(self):
        for setup in ("PLAY = {}", "busy = true", "STATE.game.decision = null"):
            self.assertEqual(self.meter(setup)[0], "now", setup)

    def test_hidden_when_there_is_nothing_to_say(self):
        for setup in ('mode = "off"', 'STATE.game.result = ["draw"]', 'mode = "think"; RATE.v = null'):
            self.assertIsNone(self.meter(setup), setup)


# 假的卡桌：m: 是成員、h: 是手牌、t: 是托盤的卡、o: 是按鈕。輸出每個位置有哪些標示
MARKS = """
class El {
  constructor(name = "", slot = null) {
    this.name = name; this.slot = slot; this.kids = []; this.style = {}; this.textContent = ""; this.names = new Set(); this.pct = null; this.offsetWidth = this.offsetHeight = 50;
    this.classList = { add: (...c) => c.forEach((x) => this.names.add(x)), remove: (...c) => c.forEach((x) => this.names.delete(x)), toggle: (c, on) => (on ? this.names.add(c) : this.names.delete(c)) };
  }
  get className() { return [...this.names].join(" "); }
  set className(c) { this.names = new Set(c.split(" ").filter(Boolean)); }
  get firstChild() { return null; }
  getBoundingClientRect() { return { left: 0, top: 0, width: 50, height: 50 }; }
  closest() { return this.slot; }
  querySelector() { return (this.pct ||= new El()); }
  querySelectorAll() { return []; }
  appendChild(el) { this.kids.push(el); el.parent = this; }
  remove() { if (this.parent) this.parent.kids = this.parent.kids.filter((x) => x !== this); }
}
const board = new El("board"), body = new El("body"), document = { createElement: () => new El(), body }, $ = (id) => (id === "board" ? board : null);
const places = {}, place = (key) => (places[key] ||= [new El(key, key.startsWith("h:") ? new El() : null)]);
const srcEls = place, dstEls = place, isSrc = (key) => key.startsWith("h:"), mouseReady = () => true;
const all = () => Object.values(places).flat();
const boardAll = (css) => css.startsWith(".hintlayer") ? [...board.kids, ...all().flatMap((el) => (el.slot ? el.slot.kids : []))] : css.startsWith(".tray") ? all().filter((el) => css.split(", ").some((x) => el.names.has(x.split(" ")[1].slice(1)))) : [];
const PHONE = { matches: false }, innerWidth = 999, innerHeight = 999, closeMenu = () => {}, whyOf = () => "", bold = (x) => x, escapeHtml = (x) => x;
const MOUSE = { picked: null, moves: %s };
let hint = %s, first = null;
const revealed = () => (first === null ? null : { body: { i: first } });
%s
const marks = () => {  // 每個位置一個框：手牌的貼在卡上，托盤和按鈕直接標，其他在最上面那層，依 MOUSE.moves 的順序
  const layer = board.kids.flatMap((x) => x.kids), out = {};
  for (const key of Object.keys(places)) {
    const el = places[key][0], box = el.slot ? el.slot.kids[0] : /^[ot]:/.test(key) ? el : layer.shift();
    out[key] = box ? ["best", "near", "mine"].filter((x) => box.names.has(x)).join(" ") : null;
  }
  return out;
};
%s
console.log(JSON.stringify(out));
"""
SPOTS = ["m:1", "h:a", "h:b", "t:c", "o:end"]


@unittest.skipUnless(NODE, "沒有安裝 node")
class CloseOptionTest(unittest.TestCase):
    """對打提示標出和推薦差不多的選項：細黃框（near）。差不多是 advise_steps() 算的 close，這裡不重算。"""

    HINT = {"rates": [0.55, 0.552, 0.30, 0.54, 0.53], "best": 1, "close": [True, True, False, True, True]}

    def run_js(self, steps, hint=HINT, spots=SPOTS):
        s = (PAGE.parent / "web" / "mouse.js").read_text(encoding="utf-8")
        code = s[s.index("function paintHints() {"):s.index("const mouseReady =")] + s[s.index("function openMenu("):s.index("function closeMenu(")]
        near = [line for line in s.splitlines() if line.startswith("const nearBest =")]
        moves = [{"i": i, "src": key if key[0] in "ht" else None, "dst": key, "text": f"做法{i}"} for i, key in enumerate(spots)]
        js = MARKS % (json.dumps(moves), json.dumps(hint), "\n".join(near) + "\n" + code, steps)
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_close_options_get_a_thin_frame(self):
        self.assertEqual(self.run_js("paintHints(); const out = marks();"), {"m:1": "near", "h:a": "best", "h:b": "", "t:c": "near", "o:end": "near"})

    def test_every_copy_of_a_close_card_is_marked(self):
        """同一種卡有好幾張：推薦的第一張粗框，其餘細框；差不多的每張都細框，差很多的都不框。"""
        steps = "for (const key of ['h:a', 'h:b', 't:c']) place(key).push(new El(key, key[0] === 'h' ? new El() : null)); paintHints(); const out = {}; "\
                "for (const key of ['h:a', 'h:b', 't:c']) out[key] = places[key].map((el) => { const box = el.slot ? el.slot.kids[0] : el; return ['best', 'near'].filter((x) => box.names.has(x)).join(' '); });"
        self.assertEqual(self.run_js(steps), {"h:a": ["best", "near"], "h:b": ["", ""], "t:c": ["near", "near"]})
        self.assertEqual(self.run_js(steps, {"only": True, "rates": {}, "best": 1, "close": {}})["h:a"], ["best", ""])  # 勝率還沒算好

    def test_the_players_choice_keeps_its_blue_frame(self):
        for i, key in ((0, "m:1"), (3, "t:c"), (4, "o:end")):
            with self.subTest(key=key):
                self.assertEqual(self.run_js(f"first = {i}; paintHints(); const out = marks();")[key], "mine")

    def test_only_one_option_without_answers(self):
        for extra in ({}, {"close": {}}):
            self.assertEqual(self.run_js("paintHints(); const out = marks();", {"only": True, "rates": {}, "best": 0, **extra}, ["o:end"]), {"o:end": "best"})

    def test_old_marks_are_cleared(self):
        got = self.run_js("paintHints(); hint = { ...hint, close: [false, true, false, false, false] }; paintHints(); const again = marks(); hint = null; paintHints(); const out = [again, marks()];")
        self.assertEqual(got, [{"m:1": "", "h:a": "best", "h:b": "", "t:c": "", "o:end": ""}, {"m:1": None, "h:a": None, "h:b": None, "t:c": "", "o:end": ""}])

    def test_close_is_compared_with_the_overall_best(self):
        """拿起一張卡時，粗框是這張卡最好的放法；其他位置照 close，不另外比。"""
        steps = "MOUSE.picked = 'h:x'; MOUSE.moves = [0, 2, 3].map((i, k) => ({ i, src: 'h:x', dst: 'm:' + k })); paintHints(); const out = marks();"
        self.assertEqual(self.run_js(steps), {"m:0": "best", "m:1": "", "m:2": "near"})

    def test_menu_says_which_ones_are_close(self):
        html = self.run_js("openMenu(MOUSE.moves, 0, 0); const out = body.kids[0].innerHTML;")
        said = {int(i): "差不多" in text for i, text in re.findall(r'<button data-i="(\d)"(.*?)</button>', html)}
        self.assertEqual(said, {0: True, 1: False, 2: False, 3: True, 4: True})
        self.assertIn("55%</b>", html)  # 勝率照樣是整數，前面不加 ≈
        self.assertNotIn("≈", html)

    def test_the_menu_title_explains_the_thin_frame(self):
        self.assertRegex(PAGE.read_text(encoding="utf-8"), r'id="hintbox" title="[^"]*細黃框：和最推薦的差不多')


class ScrollTest(unittest.TestCase):
    def test_browser_never_scrolls_the_page_by_itself(self):
        css = (PAGE.parent / "web" / "board.css").read_text(encoding="utf-8")
        self.assertIn("html { overflow-anchor: none; }", css)

    def test_reveal_buttons_have_room_in_the_center_line(self):
        """「照我選的／改用AI選擇」出現時，中線讓出位置，按鈕不會被右欄蓋住或超出手機畫面。"""
        css = (Path(__file__).resolve().parents[1] / "holotcg/web/theme.css").read_text(encoding="utf-8")
        wide = css.split("@media (min-width: 1101px) and (max-width: 1850px) and (min-aspect-ratio: 4/3) {")[1].split("\n}")[0]
        self.assertIn(".centerline:has(#takebest) .st { display: none; }", wide)
        self.assertIn(".centerline:has(#takebest) .dock { position: static; transform: none; }", wide)
        phone = (PAGE.parent / "web" / "phone.css").read_text(encoding="utf-8")
        self.assertIn(":is(.dock, .verbs) { position: fixed; z-index: 12; inset: auto 0 0;", phone)  # 手機的按鈕在最下面一條，和回合、步驟分開

    def test_windows_cover_the_effects_on_the_table(self):
        """看存檔區、牌組或長按的說明時，桌上的動畫特效不能畫在視窗上面。"""
        web = PAGE.parent / "web"
        board, theme, page, anim = (f.read_text(encoding="utf-8") for f in (web / "board.css", web / "theme.css", PAGE, web / "animate.js"))
        effects = [int(z) for z in re.findall(r"\.fly[^{}]*\{[^}]*?z-index: (\d+)", re.sub(r"/\*.*?\*/", "", board, flags=re.S)) + re.findall(r"\bz: (\d+)", anim)]
        level = lambda css, rule: int(re.search(re.escape(rule) + r" \{[^}]*?z-index: (\d+)", css)[1])
        archive, deck = level(board, "#zonepop"), level(page, "#deckpop")
        sheet, turn = level(theme, "body.wide.sheet main > .inspect"), level(theme, "body.wide:not(.replay) #turnphone")
        self.assertGreater(min(archive, deck), max(effects))
        self.assertGreater(sheet, max(effects))
        self.assertGreater(turn, max(archive, deck, sheet))  # 手機橫放時，轉直的提示蓋住全部

    def test_replay_table_is_the_same_size_as_the_game(self):
        """重播的卡桌不另外限制寬度，不然大螢幕上卡片會超出桌子（不然格子沒對準）。"""
        page = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        self.assertNotRegex(page.split("__THEME_CSS__")[0], r"--mid:|\.table\s*\{")

    def test_replay_puts_cards_back_together(self):
        """重播裡照順序放回牌組：還沒選完的只標順序，最後一步才一起放。"""
        page = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        anim = (PAGE.parent / "web" / "animate.js").read_text(encoding="utf-8")
        code = page[page.index("const cardOf ="):page.index("// 勝率模型說 i")]
        join = anim[anim.index("function joinSnaps"):anim.index("// 播一格")]
        js = """const S = (n) => ({ n, placed: [{ at: "bottom" }], pending: n });
          const FRAMES = [{ snap: S(0), raw: null, actor: null }, ...["x", "a", "b", "c"].map((c, i) => ({ snap: S(i + 1), raw: [i ? "to_deck_bottom" : "choose_card", c], actor: 0 })), { snap: S(5), raw: ["place", "d"], actor: 0 }];
          """ + join + code + """
          console.log(JSON.stringify([FRAMES.map((_, i) => { const s = shownSnap(i); return [s.n, s.pending, s.picked ? s.picked.cards : null]; }), PUTTING[4].start, PUTTING[4].f.snap.placed.map((q) => q.card)]));"""
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [[[0, 0, None], [1, 1, None], [1, 2, ["a"]], [1, 3, ["a", "b"]], [4, 4, None], [5, 5, None]], 1, ["a", "b", "c"]])

    def test_replay_scrolls_only_its_own_log(self):
        """覆盤每走一步只捲紀錄那一格；scrollIntoView 會連整頁一起捲。"""
        self.assertNotIn(".scrollIntoView(", (PAGE.parent / "replay_template.html").read_text(encoding="utf-8"))


@unittest.skipUnless(NODE, "沒有安裝 node")
class LookWindowTest(unittest.TestCase):
    """看牌組上面幾張的視窗：同一批格子用到底，每張選過的都標號碼（不然最後兩張沒標、視窗突然縮小）。"""

    def test_numbers_and_empty_slots(self):
        mouse = (PAGE.parent / "web" / "mouse.js").read_text(encoding="utf-8")
        page = PAGE.read_text(encoding="utf-8")
        js = """
          const CARDS = Object.fromEntries([..."abcd"].map((n) => [n, { name: n }])), escapeHtml = (x) => x, baseNo = (n) => String(n).split("__")[0], cardFace = (n) => `[${n}]`, table = () => ({ me: 0, snap: STATE.game.snap });
          const gesture = () => null, PUT_KINDS = ["to_deck_bottom"], MOUSE = { el: null }, ANIM = { speed: 1, token: 0 }, shown = [];
          let PLAY = null, STATE;
          const render = () => shown.push(PLAY ? items(PLAY.snap) : null), holdNumbers = async () => true, joinPuts = () => [], joinPulls = (l) => l;
          const items = (s, d) => lookItems(lookNow(s), d).map((h) => (h.includes("gone") ? "空" : (h.match(/class="no">(\\d)/) || [0, "-"])[1] + h.match(/\\[(.)\\]/)[1]).toString() + (h.includes("data-opt") ? "*" : ""));
          %s
          %s
          const L = (cards, slots) => ({ looking: { player: 0, zone: "deck", cards, slots } });
          const D = (...ns) => ({ kind: "to_deck_bottom", options: ns.map((n, i) => ({ i, action: ["to_deck_bottom", n] })) });
          const F = (card) => ({ kind: "to_deck_bottom", card, snap: { placed: [{}] } });
          const pick = async (i, k, next, d) => {
            MOUSE.el = { dataset: { k: String(k) } }; notePick(i);
            const mid = items(STATE.game.snap), card = STATE.game.decision.options[i].action[1];
            STATE = { game: { record: "r", me: 0, snap: next, start: STATE.game.snap, decision: d, frames: [F(card)], log: [{ actor: 0 }] } };
            await playFrames(); PLAY = PICKING = null;
            return [mid, d.kind === "main" ? null : items(next, d)];
          };
          (async () => {
            STATE = { game: { record: "r", snap: L(["a", "c", "a"], ["a", null, "c", "a"]), decision: D("a", "c") } };
            const out = [items(STATE.game.snap, STATE.game.decision)];
            out.push(await pick(0, 2, L(["c", "a"], [null, null, "c", "a"]), D("c", "a")));
            out.push(await pick(0, 1, L(["a"], [null, null, null, "a"]), D("a")));
            out.push(await pick(0, 0, { looking: null }, { kind: "main", options: [] }));
            console.log(JSON.stringify([out, shown]));
          })();""".replace("\\\\", "\\") % (mouse[mouse.index("const cardLabelHtml"):mouse.index("// 照順序放回牌組：已經選好的列在托盤最上面")],
                    page[page.index("let PUTS = null;"):page.index("// ---- 大廳：選牌組、對手")])
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out, shown = json.loads(r.stdout)
        self.assertEqual(out[0], ["-a*", "空", "-c*", "-a*"])
        self.assertEqual(out[1], [["-a", "空", "-c", "1a"], ["-a*", "空", "-c*", "1a"]])  # 點的是右邊那張 a
        self.assertEqual(out[2], [["-a", "空", "2c", "1a"], ["-a*", "空", "2c", "1a"]])
        self.assertEqual(out[3][0], ["3a", "空", "2c", "1a"])  # 最後一張也標
        self.assertEqual(shown, [["3a", "空", "2c", "1a"]])  # 放之前全部標著號碼


class WordingTest(unittest.TestCase):
    def test_words_the_user_asked_not_to_show(self):
        """畫面上不寫「教練」「圖鑑」「牌表」「牌庫」（AI 不一定打得好；沒有收錄全部的卡）。註解不算。"""
        web = PAGE.parent / "web"
        for f in [PAGE, PAGE.parent / "replay_template.html", *web.glob("*.js"), *web.glob("site/*.*js")]:
            text = re.sub(r"/\*[\s\S]*?\*/|(?m:(?:^|\s)//.*)", "", f.read_text(encoding="utf-8"))
            for word in ("教練", "圖鑑", "牌表", "牌庫"):
                self.assertNotIn(word, text, f.name)

    def test_old_records_are_shown_with_the_new_name(self):
        from holotcg.human import AI_NAMES, PROMPTS, SECRET_TEXT, shown_names
        from holotcg.replay_view import CARD_DO
        self.assertNotIn("教練", "".join(AI_NAMES.values()))
        self.assertNotIn("牌庫", "".join([*PROMPTS.values(), *SECRET_TEXT.values(), *CARD_DO.values()]))
        self.assertEqual(shown_names({"players": ["我方（甲）", "敵方 教練（乙）"]}), ["我方（甲）", "敵方 AI（乙）"])


@unittest.skipUnless(NODE, "沒有安裝 node")
class ListOrderTest(unittest.TestCase):
    def test_last_week_goes_by_the_latest_prize(self):
        """最近一週看最近入賞日，不是最好名次那天；兩天不同時，列上兩個日期都寫。"""
        page = PAGE.read_text(encoding="utf-8")
        deck = lambda rank, date, last: {"rank": rank, "date": date, "last": last, "diff": 1, "title": "", "code": "", "main": {}}  # noqa: E731
        data = [{"a": deck(1, "2026/12/20", "2026/12/20")}, {"a": {"b": deck(1, "2026/12/10", "2026/12/28"), "c": deck(3, "2026/12/22", "2026/12/22"), "d": deck(2, "2026/12/21", "2026/12/21")}}]
        js = "const [DECKS, VARIANTS] = JSON.parse(require('fs').readFileSync(0, 'utf8')), STATE = { setup: { decks: DECKS } }, SEL = { deck: 'a' }, CARDS = {}, escapeHtml = (x) => x, plain = (x) => x;" + \
            page[page.index("const baseOf = "):page.index("const deckName = ")] + page[page.index("const placeOf ="):page.index("// 模擬賽的戰績")] + r"""
          FIND.only = "week"; const html = listsHtml("deck");
          console.log(JSON.stringify([foundLists("deck"), html.includes("2026/12/10<br>最近 12/28<"), html.includes("2026/12/22<br>")]));"""
        r = subprocess.run([NODE, "-e", js], input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [["b", "c"], True, False])

    def test_lists_keep_their_order_and_book_goes_by_number(self):
        """選牌組：每副剛好一次、依名次排，一頁最多 10 副，打開就在選到的那副所在的頁；10 副以下沒有頁碼。收錄卡片照卡號排。"""
        import helpers  # noqa: F401
        from holotcg import app

        cards, page = app.all_cards(), PAGE.read_text(encoding="utf-8")
        keep = ("name", "type", "level", "colors", "abilities")
        data = [{n: {k: c.get(k) for k in keep} for n, c in cards.items()}, app.Server().options()["decks"], app.variants(), app.families()]
        js = "const [CARDS, DECKS, VARIANTS, FAMILIES] = JSON.parse(require('fs').readFileSync(0, 'utf8')), STATE = { setup: { decks: DECKS } }, SEL = {}, escapeHtml = (x) => x, faceOf = (d, n) => n, cardFace = () => '';" + \
            page[page.index("const BOOK = "):page.index("const metaOf = ")] + page[page.index("const baseOf = "):page.index("const deckName = ")] + \
            page[page.index("const placeOf ="):page.index("// 模擬賽的戰績")] + r"""
          const keys = (h) => [...h.matchAll(/data-k="([^"]+)"/g)].map((m) => m[1]), bad = [];
          for (const b of Object.keys(DECKS)) for (const k of [b, ...Object.keys(VARIANTS[b])]) {
            SEL.deck = k; Object.assign(FIND, { only: "", q: "", page: null });
            const first = listPick("deck"), few = keys(first), n = familyOf(b).length, pages = Math.ceil(n / FEW);
            if ((first.match(/data-turn=/g) || []).length !== (n > FEW ? pages : 0)) bad.push(`頁碼 ${k}`);
            const each = Array.from({ length: pages }, (_, i) => { FIND.page = i; return keys(listPick("deck")); }), all = each.flat(), ranks = all.map((x) => deckOf(x).rank);
            if (!few.includes(k) || !each.some((x) => x.join() === few.join()) || each.some((x) => !x.length || x.length > FEW) || all.length !== n || new Set(all).size !== n || ranks.some((x, i) => i && x < ranks[i - 1])) bad.push(k);
            Object.assign(FIND, { q: deckOf(k).code, page: 0 }); if (!keys(listPick("deck")).includes(k)) bad.push(`找不到 ${k}`); }
          const books = ["", ...FAMILIES.map((f) => `f:${f.key}`)].map((from) => { BOOK.from = from; return bookList(); });
          console.log(JSON.stringify([bad, books]));"""
        r = subprocess.run([NODE, "-e", js], input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        bad, books = json.loads(r.stdout)
        self.assertEqual(bad, [])
        self.assertEqual(len(books[0]), len(cards))
        for l in books:
            self.assertEqual(l, sorted(l))


@unittest.skipUnless(NODE, "沒有安裝 node")
class AltArtTest(unittest.TestCase):
    def test_one_entry_per_card_and_arrows_go_round(self):
        """異圖：一種卡一格，按 › 依序換完所有的圖再回到第一張，換了要記住。"""
        page = PAGE.read_text(encoding="utf-8")
        js = """const FACES = { a: [["a", "C・hBP01"], ["a__x", "SR・hBP01"], ["a__y", "P・hPR"]] }, CARDS = {}, inspect = () => {}, escapeHtml = (x) => x;
          const faceOf = (d, n) => (d ? "a__y" : n), cardFace = (n) => `[${n}]`;""" + page[page.index("const ALT_ON = {}"):page.index("function switchArt(")] + """
          const at = (h) => [h.split("[")[1].split("]")[0], h.match(/(\\d+／\\d+)/)[1], h.match(/<small>([^<]*・[^<]*)</)[1]], out = [at(artChoicesHtml({}, "a"))];
          for (let i = 0; i < 4; i++) { out.push(at(artChoicesHtml(null, "a"))); ALT_ON.a = FACES.a[Number([...artChoicesHtml(null, "a").matchAll(/data-to="(\\d)"/g)][1][1])][0]; }
          console.log(JSON.stringify([out, artChoicesHtml(null, "b")]));""".replace("\\\\", "\\")
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out, single = json.loads(r.stdout)
        self.assertEqual(out[0], ["a__y", "3／3", "P・hPR"])  # 從某副牌看：先放那副用的圖
        self.assertEqual([x[0] for x in out[1:]], ["a", "a__x", "a__y", "a"])
        self.assertEqual(single, "[b]")  # 只有一種圖的不放按鈕


@unittest.skipUnless(NODE, "沒有安裝 node")
class SyntaxTest(unittest.TestCase):
    def test_whole_page_parses(self):
        """整頁的程式語法要對：同一個名字宣告兩次，整頁會打不開。"""
        import helpers  # noqa: F401
        from holotcg import app

        for code in re.findall(r"<script>(.*?)</script>", app.index_html({}, False, {}), re.S):
            r = subprocess.run([NODE, "--check", "-"], input=code, capture_output=True, encoding="utf-8", timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr[:500])


class TermTest(unittest.TestCase):
    @unittest.skipUnless(NODE, "沒有安裝 node")
    def test_terms_are_bold_but_tags_and_names_are_not(self):
        board = (PAGE.parent / "web" / "board.js").read_text(encoding="utf-8")
        js = board[board.index("const TERMS ="):board.index("const colorVar")] + """console.log(JSON.stringify([bold('應援牌組<i title="エール">アーツ</i>'), bold('用「エールの導き」')]));"""
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(json.loads(r.stdout), ['<strong class="tm">應援牌組</strong><i title="エール"><strong class="tm">アーツ</strong></i>', "用「エールの導き」"])


class GalleryTest(unittest.TestCase):
    def test_versions_are_real_and_labelled(self):
        import helpers  # noqa: F401
        from holotcg import app, card_art

        self.assertEqual([card_art.label(x) for x in ("hBP01/hBP01-104_C.png", "hPR/hBP01-104_P_02.png", "hEB01/hBP02-026_SR_02.png", "hSD08/hSD01-016_02_C.png")],
                         ["C・hBP01", "P・hPR", "SR・hEB01", "C・hSD08"])
        have = card_art.files()
        for n, l in card_art.gallery().items():
            self.assertGreater(len(l), 1, n)
            self.assertEqual(len({k for k, _ in l}), len(l), n)
            for k, name in l:
                self.assertEqual(card_art.base(k), n)
                self.assertTrue(k == n or k in have, k)
                self.assertRegex(name, "^[A-Z]+・")
        page = app.index_html({}, False)  # 不含卡圖的版本不能有切換按鈕
        self.assertIn("const FACES = {};", page)


class DeckViewTest(unittest.TestCase):
    def test_no_card_or_skill_is_left_out(self):
        """牌組分組後張數要和整副一樣；推し的技能說明拆行後一個字都不能少。"""
        import helpers  # noqa: F401
        from holotcg import app

        cards, page = app.all_cards(), PAGE.read_text(encoding="utf-8")
        decks = [d for v in ({"": app.Server().options()["decks"]}, app.variants()) for x in v.values() for d in x.values()]
        data = {"cards": {n: {k: c.get(k) for k in ("type", "level", "abilities")} for n, c in cards.items()}, "decks": [{"main": d["main"], "oshi": d["oshi"]} for d in decks]}
        js = "const { cards: CARDS, decks } = JSON.parse(require('fs').readFileSync(0, 'utf8')), escapeHtml = (x) => x, bold = escapeHtml; const kindOf = (c) => (c.type === 'holomem' ? c.level : c.type);" + page[page.index("function skillRows("):page.index("function deckBody(")] + r"""
          const bad = decks.filter((d) => deckGroups(d).reduce((t, g) => t + countOf(g.l), 0) !== countOf(Object.entries(d.main))).length;
          const flat = (t) => t.replace(/<[^>]*>|[：。]/g, ""), cut = decks.flatMap((d) => d.oshi).filter((n) => flat(skillRows(n)) !== flat(CARDS[n].abilities.map((a) => a.label + a.text).join("")));
          console.log(JSON.stringify([bad, cut]));"""
        r = subprocess.run([NODE, "-e", js], input=json.dumps(data), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [0, []])


class LobbyTabsTest(unittest.TestCase):
    def test_no_ai_stats_and_one_wording(self):
        """AI 的統計先不給玩家看（沒把握對不對）。畫面上叫「AI選擇、玩家選擇」。"""
        page = PAGE.read_text(encoding="utf-8")
        self.assertNotRegex(page, "AI 統計|出牌習慣|對戰勝率")
        self.assertIn('["play", "指定對戰"]', page)
        for f in (PAGE, PAGE.parent / "web" / "board.js", PAGE.parent / "web" / "mouse.js"):
            self.assertNotRegex(f.read_text(encoding="utf-8"), "你選的|AI ?推薦|改選推薦", f.name)


class HintLegendTest(unittest.TestCase):
    """指定對戰頁說明 AI 提示的畫面：只列這個提示方式真的會看到的框。"""

    def test_each_mode_explains_only_what_it_shows(self):
        page = PAGE.read_text(encoding="utf-8")
        js = page[page.index("const HINT_LEGEND ="):page.index("function playPage()")] + """
          console.log(JSON.stringify(["think", "show", "off"].map((mode) => hintLegend(mode))));"""
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        think, show, off = json.loads(r.stdout)
        for html in (think, show):
            self.assertIn("粗黃框", html)
            self.assertIn("細黃框", html)
            self.assertIn("5%", html)  # advice.py 的 compared()
        self.assertIn("藍框", think)
        self.assertNotIn("藍框", show)  # 直接顯示時不會標玩家選擇
        self.assertEqual(off, "")

    def test_the_two_deck_buttons_do_not_look_alike(self):
        """「換牌組」和「看牌組」只差一個字，容易按錯：字和樣子都要不同。"""
        page = PAGE.read_text(encoding="utf-8")
        seat = page[page.index("function seatHtml"):page.index("// 換牌組：左邊選推し")]
        self.assertRegex(seat, r'class="btn swap" data-do="pick"[^>]*>換牌組<')
        self.assertRegex(seat, r'class="btn" data-do="\$\{mine \? "deck" : "foe"\}">牌組內容<')


class TurnHelpTest(unittest.TestCase):
    """右欄「還能做」只列合法選項的種類；模擬賽不列。"""

    def test_lists_only_legal_kinds(self):
        page = PAGE.read_text(encoding="utf-8")
        js = "const icon = () => '';" + page[page.index("const CAN ="):page.index('$("mid").addEventListener("mouseover"')] + r"""
          const o = (...k) => k.map((x) => ({ action: [x] })), kinds = (g) => [...canHtml(g).matchAll(/data-can="(\w+)"/g)].map((m) => m[1]);
          console.log(JSON.stringify([kinds({ decision: { kind: "main", options: o("collab", "support", "support", "end_main") } }),
            kinds({ match: true, decision: { kind: "main", options: o("collab") } }), kinds({ decision: { kind: "search_deck", options: o("choose_card") } })]));"""
        r = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [["collab", "support"], [], []])


class FoldTest(unittest.TestCase):
    def test_battle_has_no_log_and_replay_folds_it(self):
        """對戰畫面沒有對戰紀錄；覆盤要點紀錄跳步驟，所以留著、預設收合。"""
        replay = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        self.assertNotIn('id="log"', PAGE.read_text(encoding="utf-8"))
        self.assertIn('data-fold="log">', replay)
        self.assertIn('data-fold="curve" data-open', replay)

    def test_review_shows_the_ai_and_your_choice_first(self):
        """覆盤右欄：平常只列 AI選擇和玩家選擇，其他選項、比例和接下來的順序點開才看。畫面上叫「AI選擇、玩家選擇」，不寫「推薦、你選的」。"""
        replay = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        shown = "\n".join(re.sub(r"//.*|/\*.*?\*/", "", x) for x in replay.split("\n"))
        for word, want in (("推薦", False), ("你選的", False), ("AI選擇", True), ("玩家選擇", True)):
            self.assertEqual(word in shown, want, word)
        self.assertIn('mark(marks.best, "best", "AI選擇")', re.sub(r"if \(.*?\) mark\(marks.best.*", "", shown))  # 兩個一樣時桌上也標 AI選擇
        self.assertEqual(re.findall(r'more\("(\w+)"', shown), ["events", "rest", "steps"])
        self.assertIn('data-fold="now" data-open', replay)

    def test_every_sound_has_a_file(self):
        js = (PAGE.parent / "web" / "animate.js").read_text(encoding="utf-8")
        table = js[js.index("const SFX = {"):js.index("const SOUND =")]
        names = {n for l in re.findall(r"\[\[(.*?)\]", table) for n in re.findall(r'"(\w+)"', l)}
        self.assertEqual(names, {f.stem for f in (PAGE.parent / "web" / "sounds").glob("*.ogg")})
        self.assertLessEqual(set(re.findall(r'sfx\("(\w+)"', js)), set(re.findall(r"(\w+): \[\[", table)))

    def test_animations_share_one_beat(self):
        """速度一致：動畫長短都是拍子的倍數，不另外寫毫秒。"""
        js = (PAGE.parent / "web" / "animate.js").read_text(encoding="utf-8")
        for f in ("showcase", "artsEffect", "artsStrike", "hitEffect", "downEffect", "lifeEffect", "ribbon", "turnRibbon", "bloomEffect", "collabEffect", "runShuffle"):
            for call in re.findall(rf"(?:await|=>|push\(|:) ?{f}\(.*", js):
                self.assertNotRegex(call, r"ms\(\d{3}", call[:80])


GESTURES = """
const baseNo = (n) => String(n).split("__")[0];
const els = { '#board [data-uid="7"]': ["成員"], '#board [data-z="oshi-1"] .card': ["推し"], '#board .mat.theirs [data-slot="collab"]': ["聯動位置"] };
const document = { querySelectorAll: (q) => els[q] || [] };
const table = () => ({ me: 1, snap: { players: [{ hand: [] }, { hand: [] }] }, side: "theirs" });
%s
const at = (a) => { const g = gesture(a, { kind: "main", options: [] }); return g && [g.src ? srcEls(g.src) : null, g.dst ? dstEls(g.dst) : null]; };
console.log(JSON.stringify([["collab", 7], ["oshi_skill", 0], ["end_main"]].map(at)));
"""


@unittest.skipUnless(NODE, "沒有安裝 node")
class GestureTest(unittest.TestCase):
    def test_finds_cards_of_the_player_on_the_far_side(self):
        """覆盤也要能標對面那位玩家的選擇。"""
        code = (PAGE.parent / "web" / "gesture.js").read_text(encoding="utf-8")
        out = subprocess.run([NODE, "-e", GESTURES % code], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [[["成員"], ["聯動位置"]], [["推し"], None], None])


@unittest.skipUnless(NODE, "沒有安裝 node")
class LossTest(unittest.TestCase):
    def test_losing_a_card_is_told_apart(self):
        """會失去卡的選擇要標出來再確認（不然容易點錯）；放回牌組的費用不能說成丟掉。"""
        code = (PAGE.parent / "web" / "gesture.js").read_text(encoding="utf-8") + """
          const baseNo = (n) => n, table = () => ({ me: 0, snap: { players: [{ hand: ["A", "B"] }] } });
          const d = (kind, what, ...options) => ({ kind, what, options: options.map((action) => ({ action })) });
          const at = (a, x) => [lossOf(a, x), (gesture(a, x) || {}).dst || null];
          console.log(JSON.stringify([at(["choose_card", "A"], d("archive_hand", null)), at(["pay", "A"], d("pay_cost", "hand_support")), at(["pay", "A"], d("pay_cost", "reveal_hand")),
            at(["pay", 7, "Y"], d("pay_cost", "stage_cheer")), at(["to_deck_bottom", "A"], d("to_deck_bottom", null, ["x", "A"], ["x", "B"])), at(["to_deck_bottom", "A"], d("to_deck_bottom", null, ["x", "A"])),
            at(["skip"], d("archive_hand", null)), at(["choose_card", "A"], d("search_deck", null)), at(["support", "A"], d("main", null))]));"""
        r = subprocess.run([NODE, "-e", code], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [["丟掉", "archive"], ["丟掉", "archive"], ["放回牌組底", "deck"], ["丟掉", "m:7"], ["放回牌組底", "deck"], [None, None],
                                                [None, None], [None, None], [None, "mat"]])


class DeclineTest(unittest.TestCase):
    def test_declining_is_next_to_the_red_bar(self):
        """可以不付的費用：「不選」要在「選 1 張手牌」旁邊（hBP06-083），不然會以為一定要選。"""
        js = (PAGE.parent / "web" / "mouse.js").read_text(encoding="utf-8")
        bar = js[js.index("function lossBar("):js.index("const askLoss")]
        self.assertIn('o.action[0] === "skip"', bar)
        self.assertIn('dock.className = "dock"', bar)  # 提示的外框和勝率照樣標得到


@unittest.skipUnless(NODE, "沒有安裝 node")
class UnsureTest(unittest.TestCase):
    def test_unsure_when_the_model_and_the_simulation_disagree(self):
        """勝率模型說比推薦的低 5% 以上，實際模擬卻沒有比較低：標「?」，不算選錯。"""
        s = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        code = s[s.index("const unsureAt"):s.index("// 圍棋 AI 的形式")]
        js = code + """
const d = (sims) => ({ advice: { close: [true, false, false, true] }, options: sims.map((rate) => ({ rate })) });
console.log(JSON.stringify([unsureAt(d([0.72, 0.81, 0.6, 0.7]), 1, 0), unsureAt(d([0.72, 0.81, 0.6, 0.7]), 2, 0),
  unsureAt(d([0.72, 0.81, 0.6, 0.9]), 3, 0), unsureAt(d([0.72, 0.81, 0.6, 0.7]), 0, 0), unsureAt({ options: [] }, 1, 0),
  ...[true, false].map((worse) => unsureAt({ ...d([0.72, 0.81, 0.6, 0.7]), check: { i: 1, worse } }, 1, 0)), unsureAt({ ...d([0.72, 0.81, 0.6, 0.7]), check: { i: 2, worse: false } }, 1, 0)]));"""
        out = subprocess.run([NODE, "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [True, False, False, False, False, False, True, True])  # 後三個：有複查的選項以複查為準

ORDER = """
const opt = (a, r) => ({ action: a, rate: r });
const frame = (turn, raw) => ({ snap: { turn, pending: { player: 0 } }, actor: 0, raw });
// 第 0 個選擇先上場，第 1 個才用推し技能；第 2 個開始是下一回合
const FRAMES = [frame(3), frame(3, ["place", "A"]), frame(5, ["oshi_skill", "oshi"]), frame(5, ["place", "B"])];
const at = (late) => ({ decisions: { 0: { options: [opt(["place", "A"], 0.16), opt(["oshi_skill", "oshi"], 0.3)] }, 1: { options: [opt(["oshi_skill", "oshi"], late)] }, 2: { options: [opt(["place", "B"], 0.9)] } } });
let AN;
%s
const ask = (late, action) => { AN = at(late); return onlyOrder(0, { action }, 0.3, true); };
console.log(JSON.stringify([ask(0.32, ["oshi_skill", "oshi"]), ask(0.1, ["oshi_skill", "oshi"]), ask(0.32, ["place", "B"])]));
"""


@unittest.skipUnless(NODE, "沒有安裝 node")
class OrderTest(unittest.TestCase):
    def run_js(self, code):
        out = subprocess.run([NODE, "-e", code], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_doing_it_later_in_the_same_turn_is_not_a_mistake(self):
        """後面做了、勝率沒掉：先後沒差。勝率掉了，或下個回合才做：不算。"""
        s = (PAGE.parent / "replay_template.html").read_text(encoding="utf-8")
        code = s[s.index("function laterAt("):s.index("// 實際選擇的勝率比最好的選項低很多")]
        self.assertEqual(self.run_js(ORDER % code), [True, False, False])

    def test_no_written_opinions(self):
        """畫面不寫評語，只有主角的數字、照場面算的事實和卡片效果。"""
        root = PAGE.parent
        for f in (PAGE, root / "replay_template.html", root / "advice.py", *(root / "web").glob("*.js")):
            text = "\n".join(re.sub(r"(//|#) .*", "", x) for x in f.read_text(encoding="utf-8").split("\n"))
            for word in ("差不多好", "差不多。", "別急著", "建議先打", "可以結束", "好選擇", "最好的選擇", "先做比較好", "勝負大致已定", "大幅領先"):
                self.assertNotIn(word, text, f.name)


EXPORT = """
const sent = [], saved = [], alerts = [];
const escapeHtml = (s) => String(s), cardFace = (n) => n, CARDS = {}, PAGE = "games";
const STATE = { analysis: { status: null, record: null }, setup: { decks: { subaru: { name: "大空スバル（代碼）", oshi: ["x"] } }, analyze: true } };
const deckOf = (key) => STATE.setup.decks[key], baseOf = (key) => key, faceOf = () => "", oshiOf = () => "";
const levelName = (a) => a, deckName = (key) => (deckOf(key) ? deckOf(key).name.replace(/（[^）]*）$/, "") : key);
const niceName = (t) => t.replace(/（([\\w-]+)）$/, (_, key) => `（${deckName(key)}）`);
const ask = async (path, body) => { sent.push([path, body]); if (FAIL) throw new Error("找不到"); return { games: { a: 1, b: 2 } }; };
const alert = (t) => alerts.push(t), FAIL = %s;
const game = (record, names) => ({ record, names, time: "20260102_030405_seed7", won: true, review: null, replay: "x.html" });
const TOTAL = 2;
const HISTORY = [game("human_20260102_030405_seed7.json", ["敵方 policy（兎田ぺこら）", "我方（subaru）"]), game("human_20260103_030405_seed8.json", ["我方（a/b:c）", "敵方"])];
%s
const download = (data, name) => saved.push(name);
(async () => {
  const html = gamesPage();
  for (const g of HISTORY) await exportGame(g.record);
  await exportGames();
  console.log(JSON.stringify({ html, sent, saved, alerts }));
})();
"""


@unittest.skipUnless(NODE, "沒有安裝 node")
class DeleteAllTest(unittest.TestCase):
    """對局紀錄頁的「全部刪除」：先問過才刪，講清楚幾場、不能復原。"""

    def click(self, total, yes):
        page = PAGE.read_text(encoding="utf-8")
        code = page[page.index("async function deleteAllGames()"):page.index("// 看 AI 對打：雙方都是 AI")]
        out = subprocess.run([NODE, "-e", f"""
let busy = false, STATE = {{}}; const TOTAL = {total}, asked = [], sent = [];
const confirm = (t) => {{ asked.push(t); return {json.dumps(yes)}; }}, alert = () => {{}}, askHistory = async () => sent.push("history"), ask = async (path) => {{ sent.push(path); return {{}}; }};
{code}
deleteAllGames().then(() => console.log(JSON.stringify({{ asked, sent }})));"""], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_asks_before_deleting(self):
        got = self.click(15, False)
        self.assertEqual((len(got["asked"]), got["sent"]), (1, []))
        for words in ("全部 15 場", "模擬賽", "不能復原", "匯出全部"):
            self.assertIn(words, got["asked"][0])
        self.assertEqual(self.click(15, True)["sent"], ["/api/delete-all", "history"])
        self.assertEqual(self.click(0, True), {"asked": [], "sent": []})
        self.assertIn('if (act === "delete-all") deleteAllGames();', PAGE.read_text(encoding="utf-8"))


@unittest.skipUnless(NODE, "沒有安裝 node")
class ExportTest(unittest.TestCase):
    """對局紀錄頁：每一場有自己的匯出，和匯出全部分得出來。"""

    def run_js(self, fail=False):
        page = PAGE.read_text(encoding="utf-8")
        code = page[page.index("function gamesPage()"):page.index("function drawLobby()")] + page[page.index("function gameLinks("):page.index("const percentDone")] \
            + page[page.index("// 匯出、匯入對局紀錄"):page.index("function importGames()")]
        out = subprocess.run([NODE, "-e", EXPORT % (json.dumps(fail), code)], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_each_row_exports_its_own_game(self):
        got = self.run_js()
        names = ["human_20260102_030405_seed7.json", "human_20260103_030405_seed8.json"]
        self.assertEqual(re.findall(r'data-do="export-one" data-rec="([^"]+)"[^>]*>匯出<', got["html"]), names)
        self.assertRegex(got["html"], r'data-do="export"[^>]*>匯出全部<')
        self.assertEqual(got["sent"][:2], [["/api/export", {"record": name}] for name in names])
        self.assertEqual(got["sent"][2][0], "/api/export")
        self.assertEqual(len(got["sent"][2]), 2)
        self.assertIsNone(got["sent"][2][1])  # 全部：不帶檔名
        self.assertIn('if (act === "export-one") exportGame(d.dataset.rec);', PAGE.read_text(encoding="utf-8"))

    def test_the_filename_tells_which_game(self):
        """時間加雙方推し，自己在前；不能當檔名的字換掉。"""
        saved = self.run_js()["saved"]
        self.assertEqual(saved[:2], ["hololive對局_20260102_030405_大空スバル對兎田ぺこら.json", "hololive對局_20260102_030405_a_b_c對敵方.json"])
        self.assertRegex(saved[2], r"^hololive對局_\d{8}_全部2場\.json$")

    def test_a_refused_export_saves_nothing(self):
        got = self.run_js(True)
        self.assertEqual((got["saved"], len(got["alerts"])), ([], 3))


if __name__ == "__main__":
    unittest.main()
