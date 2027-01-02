"""動畫（holotcg/web/animate.js）：用 node 執行推算移動和播放順序的函式，不開瀏覽器。場面都由引擎產生。"""

import json
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import PURPLE, RED, SHIORI_D, A, make_state, uid

from holotcg.cards import card_db
from holotcg.deckbuild import random_any_deck
from holotcg.engine import apply, new_game, remember_bottom
from holotcg.human import redact
from holotcg.effects import PLAYABLE_CARDS
from holotcg.replay_view import card_table, snapshot

JS = Path(__file__).resolve().parent.parent / "holotcg" / "web" / "animate.js"
NODE = shutil.which("node")
LOW = "hBP10-073"
DRAW3, AZKI_D, AZKI_2 = "hSD14-010", "hBP07-064", "hBP07-069"

OPP = {"center": AZKI_D, "back": [SHIORI_D], "deck": [AZKI_D] * 5}

# 瀏覽器的東西換成空殼；播放用的函式換成只記下順序
PRELUDE = """
const fs = require("fs"), vm = require("vm");
const el = () => ({ getBoundingClientRect: () => ({ left: 0, top: 0, width: 10, height: 10 }), style: { setProperty() {} }, remove() {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, animate: () => ({ finished: Promise.resolve() }), getAnimations: () => [], querySelectorAll: () => [], querySelector: () => null, setAttribute() {}, removeAttribute() {} });
const ctx = vm.createContext({ console, setTimeout, Promise, Map, Set, Math, JSON, Number, Array,
  localStorage: { getItem: () => "1", setItem() {} }, matchMedia: () => ({ matches: false }), innerHeight: 900,
  document: { createElement: () => el(), body: { appendChild() {} }, addEventListener() {}, querySelectorAll: () => [], querySelector: () => el() },
  $: () => el(), cardFace: () => "", backCard: () => "", emptySlot: () => "", countHtml: () => "", STEPS: ["reset", "hand", "cheer", "main", "performance", "end"] });
const data = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
ctx.CARDS = data.cards; ctx.baseNo = (n) => String(n).split("__")[0];
Object.assign(ctx, { SIDES: ["我方", "敵方"], escapeHtml: (x) => x, colorVar: (c) => c, cardColor: () => "red", COLOR_ZH: {}, innerWidth: 1600, canSee: () => true, withSign: (n) => `+${n}`, artsTotal: (m) => (m.arts_plus || 0) + Math.max(0, ...(m.text_plus || [])) });
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
"""
PLAN = PRELUDE + """
console.log(JSON.stringify(ctx.planMoves(data.prev, data.next, data.step)));
"""
SHOWN = PRELUDE + """
console.log(JSON.stringify(ctx.joinShown(ctx.planMoves(data.prev, data.next, data.step), data.next.shown, data.next)));
"""
ORDER = PRELUDE + """
const out = []; let at = "舊位置";
Object.assign(ctx, {
  artsEffect: async (prev, args) => { out.push("藝能"); vm.runInContext("(a) => { ANIM.attack = a; }", ctx)({ args, turn: prev.turn, tally: null }); return true; },
  artsStrike: async () => { out.push("命中"); return true; }, artsTally: () => null, showArtsPanel: () => {},
  oshiCutin: async (n, sp) => { out.push(sp ? "SP 推し技能" : "推し技能"); return true; }, ribbon: async (t) => { out.push(`布條 ${t}`); return true; },
  showcase: async () => { out.push("展示"); return true; },
  hitEffect: async (e, g, n) => { out.push(`扣血 ${n} ${at}`); },
  downEffect: async () => { out.push(`擊倒 ${at}`); },
  showDamage: () => {},
  walkSteps: async (s) => { if (s.length) out.push(`燈號 ${s.join(",")}`); return true; },
  fireEffect: async (e) => { out.push(`發動 ${e.card} ${at}${e.idle ? " 沒作用" : ""}`); return true; },
  runShuffle: async (p, z) => { out.push(`洗牌 ${z}-${p}`); },
  runFly: async (m) => { out.push(`飛 ${m.phase}`); }, floatText: async (g, t) => { if (t.startsWith("藝能")) out.push(`飄 ${t}`); },
  showPlus: (e, n) => { out.push(`數字 ${n}`); },
  centerOf: () => ({ x: 0, y: 0, w: 10, h: 10 }), uidEl: () => el(), placeEl: () => el(), placeGeo: () => ({ x: 0, y: 0, w: 10, h: 10 }),
});
ctx.animateStep(data.prev, data.next, () => { at = "新位置"; out.push("重畫"); }, data.step).then(() => console.log(JSON.stringify(out)));
"""


def run_js(code, prev, nxt, step):
    cards = {n: {"type": c.card_type, "name": c.name} for n, c in card_db().items()}
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "run.js").write_text(code, encoding="utf-8")
        (Path(d) / "data.json").write_text(json.dumps({"cards": cards, "prev": prev, "next": nxt, "step": step}), encoding="utf-8")
        r = subprocess.run([NODE, str(Path(d) / "run.js"), str(JS), str(Path(d) / "data.json")], capture_output=True, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def step_of(state, me, a):
    """做一步，回傳 me 看到的（前場面, 後場面, 給動畫的資料）。"""
    state.fired = [] if state.fired is None else state.fired
    p, prev = state.pending.player, redact(snapshot(state), me)
    apply(state, a)
    return prev, redact(snapshot(state), me), {"kind": a.kind, "card": a.args[0] if a.args and isinstance(a.args[0], str) else None, "args": list(a.args), "actor": p}


@unittest.skipUnless(NODE, "沒有安裝 node")
class TestPlanMoves(unittest.TestCase):
    def moves(self, state, me, a):
        return run_js(PLAN, *step_of(state, me, a))

    def test_hand_shuffled_back_then_drawn(self):
        """hBP07-094：手牌全部洗回牌組再抽 4 張。抽到和原本同名的卡也要播：全部飛回牌組，再抽。"""
        state = make_state({"center": AZKI_D, "hand": ["hBP07-094", SHIORI_D, AZKI_D], "deck": [SHIORI_D] * 6}, OPP)
        moves = self.moves(state, 0, A("support", "hBP07-094"))
        self.assertEqual(sorted(m["from"][2] for m in moves if m["to"] == "deck-0"), [1, 2])
        self.assertEqual(sorted(m["to"][2] for m in moves if m["from"] == "deck-0"), [0, 1, 2, 3])
        self.assertEqual([m["card"] for m in moves if m["to"] == "archive-0"], ["hBP07-094"])
        back, drawn = [m["phase"] for m in moves if m["to"] == "deck-0"], [m["phase"] for m in moves if m["from"] == "deck-0"]
        self.assertLess(max(back), min(drawn))

    def test_drawing_the_same_support_card(self):
        """8.6：抽 3 張抽到同一種支援卡：打出去的那張進存檔區，抽到的 3 張都從牌組進手牌。"""
        state = make_state({"center": AZKI_D, "hand": [AZKI_D, DRAW3], "deck": [DRAW3, AZKI_D, AZKI_2] + [AZKI_D] * 5}, OPP)
        for me in (0, 1):  # 自己看和對手看（手牌是 "?"）都一樣
            ms = self.moves(state.copy(), me, A("support", DRAW3))
            self.assertEqual([m["from"] for m in ms if m["to"] == "archive-0"], ["used-0"])
            self.assertEqual(ms[-1]["to"], "archive-0")  # 效果處理完，最後才進存檔區
            into = [m for m in ms if m["to"][0] == "hand"]
            self.assertEqual([m["from"] for m in into], ["deck-0"] * 3)

    def test_tool_comes_back_when_its_member_goes_down(self):
        """hBP10-099：付著的成員被擊倒時丟 1 張手牌，這張工具回手牌。丟的先飛進存檔區，工具再從成員身上飛回手牌。
        對手的手牌只看得到張數（丟 1 張、回 1 張，張數沒變），丟的剛好也是同一種工具，都一樣要演。"""
        pad, botan, spare = "hBP10-099", "hBP10-041", "hBP01-104"
        for thrown in (spare, pad):
            for me in (0, 1):
                state = make_state({"center": {"card": botan, "damage": 500, "cheers": [pad, RED]}, "back": [SHIORI_D], "hand": [SHIORI_D, thrown], "deck": [SHIORI_D] * 5},
                                   {"center": {"card": "hSD13-004", "cheers": [RED]}, "back": [SHIORI_D], "deck": [SHIORI_D] * 5}, turn_player=1, at="performance", manual=(0, 1))
                apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
                while state.pending.kind != "archive_hand":
                    apply(state, state.pending.options[0])
                center = uid(state, 0, "center")
                ms = self.moves(state, me, A("choose_card", thrown))
                with self.subTest(thrown=thrown, me=me):
                    out = [m for m in ms if m["from"][:2] == ["hand", 0]]
                    self.assertEqual([(m["to"], m["card"]) for m in out], [("archive-0", thrown)])
                    back = [m for m in ms if m["to"][0] == "hand"]
                    self.assertEqual([(m["from"], m["to"], m["card"]) for m in back], [(["uid", center], ["hand", 0, 1], pad)])
                    self.assertLess(ms.index(out[0]), ms.index(back[0]))
                    self.assertEqual(sorted(m["card"] for m in ms if m["to"] == "archive-0" and m["from"] == ["uid", center]), sorted([botan, RED]))

    def test_tool_with_its_own_art_comes_back(self):
        """網站上自己的手牌寫成「卡號__版本」（card_art.Faces）：hBP10-099 一樣要從成員身上飛回來。"""
        from holotcg.card_art import Faces
        pad, botan = "hBP10-099", "hBP10-041"
        state = make_state({"center": {"card": botan, "damage": 500, "cheers": [pad, RED]}, "back": [SHIORI_D], "hand": [SHIORI_D, SHIORI_D], "deck": [SHIORI_D] * 5},
                           {"center": {"card": "hSD13-004", "cheers": [RED]}, "back": [SHIORI_D], "deck": [SHIORI_D] * 5}, turn_player=1, at="performance", manual=(0, 1))
        faces = Faces(state)
        faces.of = [f"{n}__{n}_C" for n in faces.of]
        apply(state, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
        while state.pending.kind != "archive_hand":
            apply(state, state.pending.options[0])
        state.fired, center = [], uid(state, 0, "center")
        for me in (0, 1):
            s = state.copy()
            s.fired = []
            prev = redact(snapshot(s, faces), me)
            apply(s, A("choose_card", SHIORI_D))
            code = PLAN.replace("console.log", 'ctx.CARDS = new Proxy(data.cards, { get: (o, k) => o[String(k).split("__")[0]] });\nconsole.log')
            ms = run_js(code, prev, redact(snapshot(s, faces), me), {"kind": "archive_hand", "card": f"{SHIORI_D}__{SHIORI_D}_C", "args": [SHIORI_D], "actor": 0})
            self.assertEqual([(m["from"], m["to"], m["card"].split("__")[0]) for m in ms if m["to"][0] == "hand"], [(["uid", center], ["hand", 0, 1], pad)])
            self.assertEqual(len([m for m in ms if m["from"][:2] == ["hand", 0]]), 1)

    def test_the_clicked_copy_flies_out(self):
        """8.2：手上有兩張一樣的，拿起右邊那張，就從右邊飛出去。"""
        state = make_state({"center": AZKI_D, "hand": [SHIORI_D, AZKI_D, SHIORI_D], "deck": [AZKI_D] * 5}, OPP)
        prev, nxt, step = step_of(state, 0, A("place", SHIORI_D))
        nxt["players"][0]["hand"] = [SHIORI_D, AZKI_D]
        ms = run_js(PLAN, prev, nxt, {**step, "hand": 2})
        self.assertEqual([m["from"] for m in ms], [["hand", 0, 2]])

    def test_cheers_taken_off_a_member_are_pulled_out(self):
        """hBP09-014 的贈禮拆掉對手中心的吶喊：每張從成員身上抽出來，排在視窗裡，再放回應援牌組底。
        只剩一種吶喊也由人一張一張放。"""
        s14, sd, k44, y = "hBP09-014", "hBP04-050", "hBP09-044", "hY03-001"
        state = make_state({"center": {"card": k44, "cheers": [y, y]}, "back": [sd], "deck": [sd] * 6, "cheer_deck": [y] * 3},
                           {"center": s14, "back": [sd], "deck": [sd] * 6, "cheer_deck": [y] * 3}, at="performance", manual=(0,))
        from holotcg.engine import push, run
        me = uid(state, 0, "center")
        push(state, "effect", player=1, uid=uid(state, 1, "center"), eid=f"{s14}:gift", ops=[("opp_center_cheers_to_bottom", {})])
        state.pending, state.fired = None, []
        prev = redact(snapshot(state), 0)
        run(state)
        self.assertEqual(state.players[0].center.attached, [])  # 同時離開，之後才排順序
        got = [(m["from"], m["to"], m["card"], m.get("lift")) for m in run_js(PLAN, prev, redact(snapshot(state), 0), {})]
        self.assertEqual(got, [(["uid", me], ["look", 0, i], y, True) for i in range(2)])
        self.assertEqual((snapshot(state)["looking"]["player"], snapshot(state)["looking"]["stage"]), (0, True))
        self.assertEqual(redact(snapshot(state), 1)["looking"]["cards"], ["?"] * 2)  # 順序只有自己知道（4.1.5.1）
        for _ in range(2):
            self.assertEqual((state.pending.player, state.pending.kind, len(state.pending.options)), (0, "to_cheer_deck_bottom", 1))
            prev, nxt, step = step_of(state, 0, state.pending.options[0])
            got = [(m["from"], m["to"], m.get("at")) for m in run_js(PLAN, prev, nxt, step)]
            self.assertEqual(got, [(["look", 0, 0], "cheer-0", "bottom")])

    def test_cheer_given_to_the_opponent_flies_before_the_draw(self):
        """hBP10-006：先把對手應援牌組的 2 張送到對手的成員，再抽 2 張。"""
        td = "hBP10-072"
        state = make_state({"oshi": "hBP10-006", "center": td, "back": [td], "deck": [td] * 8, "holopower": [td] * 3},
                           {"center": AZKI_D, "back": [AZKI_D], "deck": [AZKI_D] * 8, "cheer_deck": [RED] * 5}, manual=(0, 1))
        them = uid(state, 1, "center")
        apply(state, A("oshi_skill", "oshi"))
        prev = redact(snapshot(state), 0)
        apply(state, A("choose_holomem", them))
        moves = run_js(PLAN, prev, redact(snapshot(state), 0), {"kind": "choose_holomem", "actor": 0, "args": [them]})
        got = [(m["from"], m["to"] if m["to"][0] == "uid" else "hand") for m in sorted(moves, key=lambda m: m["phase"])]
        self.assertEqual(got, [("cheer-1", ["uid", them])] * 2 + [("deck-0", "hand")] * 2)

    def test_opponent_cheers_go_straight_back(self):
        """hBP09-014：對手自己排順序時，和拿下來合成一格，從成員身上直接放回應援牌組，不繞到桌子中央。"""
        from holotcg.engine import push, run
        s14, sd, y = "hBP09-014", "hBP04-050", "hY03-001"
        state = make_state({"center": s14, "deck": [sd] * 6}, {"center": {"card": "hBP09-044", "cheers": [y, RED, y]}, "deck": [sd] * 6, "cheer_deck": [y] * 3}, at="performance", manual=(0, 1))
        them = uid(state, 1, "center")
        push(state, "effect", player=0, uid=uid(state, 0, "center"), eid=f"{s14}:gift", ops=[("opp_center_cheers_to_bottom", {})])
        state.pending, state.fired = None, []
        prev = redact(snapshot(state), 0)
        run(state)
        frames = [{"kind": "arts", "actor": 1, "card": None, "snap": redact(snapshot(state), 0)}]
        while state.pending.kind == "to_cheer_deck_bottom":
            apply(state, state.pending.options[0])
            frames.append({"kind": "cheer_to_bottom", "actor": 1, "card": None, "snap": redact(snapshot(state), 0)})
        code = PRELUDE + """const l = ctx.joinPulls(ctx.joinPuts(data.next), data.step);
          console.log(JSON.stringify([l.map((x) => [x.first, x.last]), ctx.planMoves(data.prev, l[0].f.snap, {})]));"""
        spans, moves = run_js(code, prev, frames, 0)
        self.assertEqual(spans, [[0, 3]])
        self.assertEqual([(m["from"], m["to"], m["at"], m["lift"]) for m in moves], [(["uid", them], "cheer-1", "bottom", True)] * 3)
        self.assertEqual(run_js(code, prev, frames, 1)[0], [[0, 0], [1, 3]])  # 自己排的不合，要停下來問

    def test_bloom_that_takes_the_same_card(self):
        """8.3：Bloom 打出的那張從手牌原本的位置飛到成員身上，不會被之後拿到的同一張卡抵銷。"""
        n = "hBP07-011"  # Bloom 效果：從牌組拿 1 張 1st わため
        state = make_state({"center": "hBP07-009", "hand": ["hBP07-009", n], "deck": [n] + ["hBP07-009"] * 5}, OPP)
        prev, mid, step = step_of(state, 0, A("bloom", n, uid(state, 0, "center")))
        while state.pending.kind != "main":
            apply(state, state.pending.options[0])
        ms = run_js(PLAN, prev, redact(snapshot(state), 0), step)
        self.assertIn(["hand", 0, prev["players"][0]["hand"].index(n)], [m["from"] for m in ms if m["to"][0] == "uid"])
        self.assertEqual([m["from"] for m in ms if m["to"][0] == "hand"], ["deck-0"])

    def test_support_archived_after_a_later_choice(self):
        """10.7.2.5.1.1：中間要選卡的支援卡，選完才進存檔區：從桌面中央進去，不會看成從牌組翻掉。"""
        n = "hSD01-018"  # 看 5 張拿 1 張，剩下放回牌組底
        state = make_state({"center": AZKI_D, "hand": [AZKI_D, n], "deck": [DRAW3] + [AZKI_D] * 4 + [AZKI_2] * 3}, OPP, manual=(0,))
        prev, nxt, step = step_of(state, 0, A("support", n))
        self.assertEqual(nxt["resolving"], [{"player": 0, "card": n}])
        self.assertFalse([m for m in run_js(PLAN, prev, nxt, step) if m["to"] == "archive-0"])
        last = None
        while state.pending.kind != "main":
            last = step_of(state, 0, state.pending.options[0])
        self.assertEqual([m["from"] for m in run_js(PLAN, *last) if m["to"] == "archive-0"], ["used-0"])

    def test_cards_put_under_the_deck(self):
        """放到牌組底要看得出來：看牌組頂之後放回去的牌，不在手牌也不在存檔區，也要有動畫。"""
        state = make_state({"center": SHIORI_D, "deck": [AZKI_D] * 4}, OPP)
        state.fired = []
        before = snapshot(state)
        card_id = state.players[0].deck.pop(0)
        looked = snapshot(state)
        state.players[0].deck.append(card_id)
        remember_bottom(state, 0, card_id)
        moves = run_js(PLAN, looked, snapshot(state), {"kind": "to_deck_bottom", "card": AZKI_D, "actor": 0})
        self.assertEqual([(m["from"], m["to"], m["at"], m["card"]) for m in moves], [("play-0", "deck-0", "bottom", AZKI_D)])
        self.assertEqual(before["placed"], [])

    def test_hand_card_put_under_the_deck(self):
        state = make_state({"center": SHIORI_D, "hand": [AZKI_2, AZKI_D], "deck": [AZKI_D] * 4}, OPP)
        state.fired = []
        before = snapshot(state)
        card_id = state.players[0].hand.pop(0)
        state.players[0].deck.append(card_id)
        remember_bottom(state, 0, card_id)
        moves = run_js(PLAN, before, snapshot(state), {"kind": "to_deck_bottom", "card": AZKI_2, "actor": 0})
        self.assertEqual([(m["from"], m["to"], m["at"], m["card"]) for m in moves], [(["hand", 0, 0], "deck-0", "bottom", AZKI_2)])

    def test_attached_support_does_not_fly_from_the_hand_again(self):
        """打出去的支援卡已經在桌子中央放大過：從中央付到成員身上，不是又從手牌出發。"""
        n = "hBP04-098"
        state = make_state({"center": "hBP09-038", "hand": [n], "deck": [AZKI_D] * 5}, OPP)
        a = next(x for x in state.pending.options if x.kind == "support")
        ms = self.moves(state, 0, a)
        self.assertEqual([m["from"] for m in ms if m["card"] == n], ["play-0"])

    def test_my_equipment_goes_straight_under_the_member(self):
        """自己付的裝備從手牌直接塞到成員底下，不先停在桌子中央；對手付的照樣先放大給人看。"""
        n = "hBP04-098"
        state = make_state({"center": "hBP09-038", "hand": [n], "deck": [AZKI_D] * 5}, OPP)
        prev, nxt, step = step_of(state, 0, next(x for x in state.pending.options if x.kind == "support"))
        for side, shown in (("我方", False), ("敵方", True)):
            out = run_js(ORDER.replace("Object.assign(ctx, {\n  artsEffect", f'ctx.SIDES = ["{side}", ""];\nObject.assign(ctx, {{\n  artsEffect'), prev, nxt, step)
            self.assertEqual("展示" in out, shown, side)
            self.assertIn("飛 0", out)
        self.assertTrue(run_js(PRELUDE + "console.log(JSON.stringify(vm.runInContext('isTuck', ctx)(ctx.planMoves(data.prev, data.next, data.step).find((m) => m.phase === 0))));", prev, nxt, step))

    def test_cards_put_back_together(self):
        """照順序放回去的卡選完才一起放：三張合成一步，每張各有自己的移動，先選的在前。"""
        state = make_state({"center": SHIORI_D, "hand": [AZKI_2], "deck": [AZKI_D] * 4}, OPP)
        state.fired = []
        before = snapshot(state)
        state.players[0].hand.pop()
        after = {**snapshot(state), "placed": [{"player": 0, "zone": "deck", "at": "bottom", "card": c} for c in (AZKI_D, SHIORI_D, AZKI_2)]}
        after["players"][0]["deck"] += 3
        moves = run_js(PLAN, before, after, {"kind": "to_deck_bottom", "card": None, "actor": 0})
        self.assertEqual(sorted((str(m["from"]), m["at"], m["card"]) for m in moves),
                         sorted([("play-0", "bottom", AZKI_D), ("play-0", "bottom", SHIORI_D), (str(["hand", 0, 0]), "bottom", AZKI_2)]))

    def test_cheer_from_the_archive_waits_on_the_archive(self):
        """從存檔區拿回來的吶喊停在存檔區上面，直接送給成員，不繞到應援牌組。"""
        from holotcg.engine import push, run
        y = "hY03-001"
        state = make_state({"center": SHIORI_D, "back": [SHIORI_D], "archive": [y], "deck": [AZKI_D] * 4}, OPP, manual=(0,))
        push(state, "effect", player=0, uid=uid(state, 0, "center"), eid=f"{SHIORI_D}:x", ops=[("send_cheer", {"source": "archive", "to": {"side": "self"}})])
        state.pending = None
        run(state)
        apply(state, A("choose_card", y)) if state.pending.kind == "choose_cheer" else None
        self.assertEqual(snapshot(state)["held"], {"player": 0, "card": y, "source": "archive"})

    def test_consecutive_puts_become_one_step(self):
        """同一位玩家連續放回牌組的合成一格；換人、換動作或中間有效果發動就分開。"""
        f = lambda kind, actor, card=None, fired=(): {"kind": kind, "actor": actor, "card": card, "snap": {"placed": [{"at": "bottom"}], "fired": list(fired)}}  # noqa: E731
        frames = [f("support", 1), f("to_deck_bottom", 1), f("to_deck_bottom", 1), f("to_deck_bottom", 0, "a"), f("to_deck_bottom", 0, "b", [1]), f("to_deck_bottom", 0, "c")]
        out = run_js(PRELUDE + "console.log(JSON.stringify(ctx.joinPuts(data.prev).map((x) => [x.first, x.last, x.f.snap.placed.map((p) => p.card || null)])));", frames, None, None)
        self.assertEqual(out, [[0, 0, [None]], [1, 2, [None, None]], [3, 4, ["a", "b"]], [5, 5, [None]]])


@unittest.skipUnless(NODE, "沒有安裝 node")
class TestOrder(unittest.TestCase):
    def test_arts_bonus_changes_after_the_animation(self):
        """聯動效果加藝能傷害：先演效果和往上飄的「藝能 +20」，成員身上的數字才變。"""
        state = make_state({"center": AZKI_2, "back": [AZKI_D]}, OPP)
        before = snapshot(state)
        after = json.loads(json.dumps(before))
        after["players"][0]["center"]["arts_plus"] = 20
        after["fired"] = [{"player": 0, "uid": after["players"][0]["back"][0]["uid"], "turn": after["turn"], "idle": False, "card": AZKI_D, "label": "聯動效果", "name": "", "dice": [], "before": []}]
        out = run_js(ORDER, before, after, {"kind": "collab", "actor": 0, "args": []})
        fx = next(i for i, x in enumerate(out) if x.startswith("發動"))
        self.assertLess(out.index("數字 0"), fx)
        self.assertLess(fx, out.index("飄 藝能 +20"))
        self.assertLess(out.index("飄 藝能 +20"), out.index("數字 20"))

    def test_damage_is_shown_before_moving_back(self):
        """9.4 → 7.2.3：藝能打到對手的聯動成員，接著就換對手的回合：先在聯動位置扣血，燈號走完才回後台。"""
        state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9},
                           {"center": AZKI_D, "collab": AZKI_2, "back": [SHIORI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3},
                           at="performance")
        target = uid(state, 1, "collab")
        prev, _, step = step_of(state, 1, A("arts", uid(state, 0, "center"), 0, target))
        while state.turn_player == 0:
            apply(state, next(a for a in state.pending.options if a.kind.startswith("end_") or a.kind == "skip"))
        nxt = redact(snapshot(state), 1)
        self.assertIn(target, [m["uid"] for m in nxt["players"][1]["back"]])
        out = run_js(ORDER, prev, nxt, step)
        hit = next(x for x in out if x.startswith("扣血"))
        self.assertTrue(hit.endswith("舊位置"), out)
        self.assertEqual(sum(x.startswith("扣血") for x in out), 1)
        self.assertLess(out.index("藝能"), out.index(hit))
        self.assertLess(out.index(hit), next(i for i, x in enumerate(out) if x.startswith("燈號")))
        self.assertLess(out.index(hit), out.index("重畫"))

    def test_down_is_shown_before_the_next_turn(self):
        """11.3：被擊倒的成員也先在原位顯示擊倒，再換場面。"""
        state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9},
                           {"center": AZKI_D, "collab": {"card": AZKI_2, "damage": 210}, "back": [SHIORI_D], "deck": [AZKI_D] * 9,
                            "cheer_deck": [RED] * 3}, at="performance")
        out = run_js(ORDER, *step_of(state, 1, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "collab"))))
        self.assertIn("擊倒 舊位置", out)
        self.assertLess(out.index("擊倒 舊位置"), out.index("重畫"))

    def test_bloom_then_its_effect_then_the_result(self):
        """13.3.2：先疊上去，再標出發動的卡，最後才抽牌。"""
        n = "hSD12-011"  # 抽 1 張
        state = make_state({"center": "hSD12-010", "hand": [n], "deck": [AZKI_D] * 5}, OPP)
        out = run_js(ORDER, *step_of(state, 0, A("bloom", n, uid(state, 0, "center"))))
        fx = next(i for i, x in enumerate(out) if x.startswith(f"發動 {n} 新位置"))
        self.assertLess(out.index("飛 0"), fx)
        self.assertLess(fx, out.index("飛 3"))

    def test_played_support_is_not_shown_twice(self):
        """支援卡打出時已經放大展示，不再另外標一次。"""
        state = make_state({"center": AZKI_D, "hand": [DRAW3], "deck": [AZKI_D] * 6}, OPP)
        out = run_js(ORDER, *step_of(state, 0, A("support", DRAW3)))
        self.assertIn("展示", out)
        self.assertFalse([x for x in out if x.startswith("發動")])

    def test_dice_of_a_played_support_card(self):
        """hBP02-084「デッキを2枚引き、サイコロを1回振る」：打出時已經展示過，還是要看得到骰子；先抽 2 張再擲，3、5、6 接著選牌，2、4 再抽 1 張。"""
        js = ORDER.replace('out.push(`發動 ${e.card}', 'out.push(`${e.die ? "骰子 " + e.dice.join() : "發動"} ${e.card}')
        seen = set()
        for seed in range(40):
            state = make_state({"center": AZKI_D, "hand": ["hBP02-084"], "deck": [AZKI_D] * 9}, OPP)
            state.rng = random.Random(seed)
            prev, nxt, step = step_of(state, 0, A("support", "hBP02-084"))
            roll = state.dice[-1]
            if roll in seen:
                continue
            seen.add(roll)
            with self.subTest(roll=roll):
                out = run_js(PRELUDE + js.split(PRELUDE)[1].replace("ctx.animateStep(data.prev, data.next, () => { at = \"新位置\"; out.push(\"重畫\"); }, data.step)",
                             "ctx.playFrame(data.prev, { snap: data.next }, data.step, () => out.push(\"重畫\"))"), prev, nxt, step)
                die = [i for i, x in enumerate(out) if x.startswith("骰子")]
                self.assertEqual([out[i].split()[1] for i in die], [str(roll)], out)
                self.assertFalse([x for x in out if x.startswith("發動")], out)
                drawn = [i for i, x in enumerate(out) if x == "飛 3"]
                self.assertEqual([i < die[0] for i in drawn], [True, True] + ([False] if roll in (2, 4) else []), out)
        self.assertEqual(seen, {1, 2, 3, 4, 5, 6})

    def test_gift_before_the_knock_down(self):
        """10.8.7：擊倒時觸發的贈禮要等送完生命吶喊才處理，但動畫先在成員還在的時候標出來，再擊倒、進存檔區；
        下一步真的處理時不再標一次。"""
        from helpers import LIZ_1
        s8, sd = "hBP09-008", "hBP04-050"
        state = make_state({"oshi": "hBP09-001", "center": s8, "back": [sd, sd], "deck": [sd] * 6, "cheer_deck": [RED] * 3},
                           {"center": {"card": LIZ_1, "cheers": [RED] * 4}, "deck": [sd] * 6, "cheer_deck": [RED] * 3},
                           turn_player=1, at="performance", manual=(0,))
        prev, nxt, step = step_of(state, 0, A("arts", uid(state, 1, "center"), 1, uid(state, 0, "center")))
        self.assertEqual(state.pending.kind, "send_cheer")  # 先送生命吶喊，贈禮還在等
        out = run_js(ORDER, prev, nxt, step)
        gift = out.index(f"發動 {s8} 舊位置")
        self.assertLess(gift, out.index("擊倒 舊位置"))
        self.assertLess(out.index("擊倒 舊位置"), out.index("重畫"))
        out2 = run_js(ORDER, *step_of(state, 0, state.pending.options[0]))
        self.assertFalse([x for x in out2 if x.startswith(f"發動 {s8}")], out2)

    def test_gift_effect_plays_before_its_own_damage(self):
        """贈禮先演特效，再演它造成的傷害：hBP09-008 被打 40 以上時反打對手中心 30。
        順序是被打的傷害、贈禮特效、反打的傷害。"""
        s8, sd = "hBP09-008", "hBP04-050"
        state = make_state({"oshi": "hBP09-001", "center": s8, "back": [sd, sd], "deck": [sd] * 6, "cheer_deck": [RED] * 3},
                           {"center": {"card": "hBP03-067", "cheers": [RED] * 4}, "back": [sd], "deck": [sd] * 6, "cheer_deck": [RED] * 3},
                           turn_player=1, at="performance", manual=(0, 1))
        from unittest import mock
        target, me = uid(state, 0, "center"), uid(state, 1, "center")
        with mock.patch("holotcg.effects.arts_text_bonus", return_value=20):  # 30 傷害加到 50
            prev, nxt, step = step_of(state, 0, A("arts", me, 0, target))
        out = run_js(ORDER, prev, nxt, step)
        gift, back = out.index(f"發動 {s8} 舊位置"), out.index("扣血 30 舊位置")
        self.assertLess(next(i for i, x in enumerate(out) if x.startswith("扣血")), gift, out)
        self.assertLess(gift, back, out)
        self.assertLess(back, out.index("重畫"))

    def test_effect_colours(self):
        """Bloom 藍、聯動紅、贈禮綠：畫面的對照用的是伺服器給的名稱。"""
        from holotcg.replay_view import ABILITY_LABELS
        js = (JS.parent / "board.js").read_text(encoding="utf-8")
        for key, cls in (("bloom", "fx-bloom"), ("collab", "fx-collab"), ("gift", "fx-gift")):
            self.assertRegex(js, f'"{ABILITY_LABELS[key]}": "{cls}"')

    def test_revealed_card_is_shown(self):
        """「公開し、手札に加える」：效果發動後，把公開的卡拿到桌子中央給對手看。"""
        s80, s12, duck = "hBP06-080", "hBP09-012", "hBP06-104"
        state = make_state({"oshi": "hBP09-001", "center": s12, "hand": [s80], "deck": [duck, AZKI_D, AZKI_D]}, OPP)
        prev, nxt, step = step_of(state, 0, A("bloom", s80, uid(state, 0, "center")))
        if state.pending and state.pending.kind == "search_deck":
            prev2, nxt, step = step_of(state, 0, A("choose_card", duck))
            prev = prev2
        self.assertEqual([x["cards"] for x in nxt["shown"]], [[duck]])
        self.assertEqual(nxt["shown"], redact(json.loads(json.dumps(nxt)), 1)["shown"])  # 雙方都看得到
        out = run_js(ORDER, prev, nxt, step)
        self.assertIn("展示", out)
        self.assertLess(out.index("重畫"), out.index("展示"))
        # 展示完從桌子中央接著飛進手牌，不再從牌組飛一次。對手的落到手牌才翻成卡背
        for view, flip in ((nxt, False), (redact(json.loads(json.dumps(nxt)), 1), True)):
            took = [m for m in run_js(SHOWN, prev, view, step) if m["to"][0] == "hand"]
            self.assertEqual([(m["card"], m.get("open"), m["flip"]) for m in took], [(duck, [], flip)])
        self.assertLess(out.index("展示"), out.index("飛 3"))

    def test_look_at_the_top_then_take_one(self):
        """hSD01-018「デッキの上から5枚を見る」：先把 5 張攤出來，再從裡面拿 1 張，剩下的從那裡放回牌組底。"""
        look, limited = "hSD01-018", "hBP01-105"
        state = make_state({"center": SHIORI_D, "hand": [look], "deck": [AZKI_D, limited, SHIORI_D, AZKI_2, RED, AZKI_D, AZKI_D]}, OPP)
        prev, nxt, step = step_of(state, 0, A("support", look))
        self.assertEqual(nxt["looking"]["cards"], [AZKI_D, limited, SHIORI_D, AZKI_2, RED])
        ms = [m for m in run_js(PLAN, prev, nxt, step) if m["to"][0] == "look"]
        self.assertEqual([(m["from"], m["to"]) for m in ms], [("deck-0", ["look", 0, i]) for i in range(5)])
        self.assertEqual(redact(json.loads(json.dumps(nxt)), 1)["looking"]["cards"], ["?"] * 5)  # 對手只知道看了幾張
        prev, nxt, step = step_of(state, 0, A("choose_card", limited))
        took = [m for m in run_js(SHOWN, prev, nxt, step) if m["to"][0] == "hand"]
        self.assertEqual([(m["from"], m["card"], m.get("open")) for m in took], [(["look", 0, 1], limited, [])])
        prev, nxt, step = step_of(state, 0, A("to_deck_bottom", SHIORI_D))
        ms = [m for m in run_js(PLAN, prev, nxt, step) if m["to"] == "deck-0"]
        self.assertEqual([(m["from"], m["card"], m["at"]) for m in ms], [(["look", 0, 1], SHIORI_D, "bottom")])

    def test_my_pick_flies_from_where_i_clicked(self):
        """自己在視窗裡點的卡直接飛到目的地，不先跑到桌子中央；沒點的（對手看的時候）照樣展示，從原本那一格出發。"""
        look, limited = "hSD01-018", "hBP01-105"
        state = make_state({"center": SHIORI_D, "hand": [look], "deck": [AZKI_D, limited, SHIORI_D, AZKI_2, RED, AZKI_D, AZKI_D]}, OPP)
        step_of(state, 0, A("support", look))
        prev, nxt, step = step_of(state, 0, A("choose_card", limited))
        where = ORDER.replace('out.push("展示")', "out.push(`展示 ${from.x}`)").replace("showcase: async ()", "showcase: async (n, from)") \
            .replace("placeGeo: () => ({ x: 0,", 'placeGeo: () => ({ x: at === "舊位置" ? 7 : 0,').replace("runFly: async (m) => { out.push(`飛 ${m.phase}`); }", "runFly: async (m, g) => { out.push(`飛 ${m.phase} ${g.x} ${m.card}`); }")
        self.assertIn("展示 7", run_js(where, prev, nxt, step))
        out = run_js(where, prev, nxt, {**step, "taken": [{"n": limited, "look": True, "g": None}]})
        self.assertFalse([x for x in out if x.startswith("展示")])
        self.assertIn(f"飛 3 7 {limited}", out)
        # 從牌組找的：從牌組出發，不是從視窗飛出來；自己拖過去的，從放開的位置（x=5）接著飛
        s80, s12, duck = "hBP06-080", "hBP09-012", "hBP06-104"
        state = make_state({"oshi": "hBP09-001", "center": s12, "hand": [s80], "deck": [duck, AZKI_D, AZKI_D]}, OPP)
        prev, nxt, step = step_of(state, 0, A("bloom", s80, uid(state, 0, "center")))
        if state.pending and state.pending.kind == "search_deck":
            prev, nxt, step = step_of(state, 0, A("choose_card", duck))
        out = run_js(where, prev, nxt, {**step, "taken": [{"n": duck, "look": False, "g": {"x": 5, "y": 5, "w": 10, "h": 14}}]})
        self.assertFalse([x for x in out if x.startswith("展示")])
        self.assertIn(f"飛 3 5 {duck}", out)
        out = run_js(where, prev, nxt, {**step, "taken": [{"n": duck, "look": False, "g": None}]})
        self.assertFalse([x for x in out if x.startswith("展示")])
        self.assertIn(f"飛 3 7 {duck}", out)

    def test_look_window_keeps_its_size(self):
        """看牌組上面幾張：拿走的那格留空，視窗不縮小；對手看的（"?"）也一樣（不然突然縮小）。"""
        code = PRELUDE + """
          const src = fs.readFileSync(process.argv[2].replace("animate.js", "board.js"), "utf8");
          vm.runInContext(src.slice(src.indexOf("function linkLooks"), src.indexOf("function lookHtml")), ctx);
          const L = (cards, more) => ({ looking: cards && { player: 0, zone: "deck", cards, ...more } });
          const run = (...snaps) => { ctx.linkLooks(snaps); return snaps.map((s) => s.looking && s.looking.slots); };
          console.log(JSON.stringify([run(L(["a", "b", "a", "c"]), L(["a", "a", "c"]), L(["a", "c"]), L(null)), run(L(["?", "?", "?"]), L(["?", "?"])),
            run(L(["a", "b", "a"], { order: [2] }), L(["b", "a"])), run(L(["a", "b"]), L(["x"]))]));"""
        self.assertEqual(run_js(code, None, None, None), [
            [["a", "b", "a", "c"], ["a", None, "a", "c"], [None, None, "a", "c"], None], [["?"] * 3, [None, "?", "?"]],
            [["a", "b", "a"], ["a", "b", None]], [["a", "b"], ["x"]]])

    def test_look_window_opens_after_the_effect(self):
        """聯動、Bloom 效果看牌組上面幾張：特效演完視窗才打開（不然視窗先跑出來）。"""
        state = make_state({"center": AZKI_2, "back": [AZKI_D], "deck": [AZKI_D] * 6}, OPP)
        before = snapshot(state)
        after = json.loads(json.dumps(before))
        after["players"][0]["deck"] -= 2
        after["looking"] = {"player": 0, "zone": "deck", "open": False, "cards": [AZKI_D, AZKI_D]}
        after["fired"] = [{"player": 0, "uid": after["players"][0]["back"][0]["uid"], "turn": after["turn"], "idle": False, "card": AZKI_D, "label": "聯動效果", "name": "", "dice": [], "before": []}]
        code = ORDER.replace("ctx.animateStep(", """ctx.document.querySelector = (s) => (s.includes(".looking") ? { win: true } : el());
          ctx.conceal = (e) => { if (e.win) out.push("視窗關"); }; ctx.reveal = (e) => { if (e.win) out.push("視窗開"); };
          ctx.animateStep(""")
        out = run_js(code, before, after, {"kind": "collab", "actor": 0, "args": []})
        self.assertLess(out.index("視窗關"), next(i for i, x in enumerate(out) if x.startswith("發動")))
        self.assertLess(next(i for i, x in enumerate(out) if x.startswith("發動")), out.index("視窗開"))

    def test_members_move_back_before_the_cheer(self):
        """7.2 → 7.4：換回合時聯動成員先退到後台，才翻開吶喊（不然兩個動畫疊在一起）。"""
        state = make_state({"center": AZKI_D, "collab": AZKI_2, "back": [SHIORI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3},
                           {"center": AZKI_D, "back": [SHIORI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, turn_player=1, at="performance", manual=(0, 1))
        prev = redact(snapshot(state), 0)
        while state.turn_player == 1:
            a = next(x for x in state.pending.options if x.kind.startswith("end_") or x.kind == "skip")
            prev, nxt, step = step_of(state, 0, a)
        self.assertIsNotNone(nxt["held"])
        code = ORDER.replace("ctx.animateStep(", """ctx.document.querySelector = () => ({ ...el(), animate: () => ({ finished: new Promise((r) => setTimeout(() => { out.push("到位"); r(); }, 30)) }) });
          ctx.animateStep(""")
        out = run_js(code, prev, nxt, step)
        self.assertIn("飛 5", out)
        self.assertLess(max(i for i, x in enumerate(out) if x == "到位"), next(i for i, x in enumerate(out) if x.startswith("飛")), out)

    def test_hand_cards_go_back_in_the_chosen_order(self):
        """從手牌照順序放回牌組：照選的順序疊，不是照手牌的位置。先選的最後畫，疊在上面。"""
        state = make_state({"center": SHIORI_D, "hand": [AZKI_2, AZKI_D, SHIORI_D], "deck": [AZKI_D] * 4}, OPP)
        state.fired = []
        before = snapshot(state)
        after = {**json.loads(json.dumps(before)), "placed": [{"player": 0, "zone": "deck", "at": "bottom", "card": c} for c in (SHIORI_D, AZKI_2)]}
        after["players"][0].update(hand=[AZKI_D], deck=6)
        moves = run_js(PLAN, before, after, {"kind": "to_deck_bottom", "card": None, "actor": 0})
        self.assertEqual([m["card"] for m in moves if m["to"] == "deck-0"], [AZKI_2, SHIORI_D])

    def test_the_first_chosen_card_ends_on_top(self):
        """照順序放回牌組，先選的都比較上面、先抽到。放頂、放底都一樣：1 號最後畫，疊在其他張上面。號碼是選的順序。"""
        from holotcg.effects.ops import _put_top
        state = make_state({"center": SHIORI_D, "deck": [AZKI_D] * 4}, OPP)
        ids = [state.players[0].deck.pop() for _ in range(3)]
        for i, c in enumerate(ids):
            _put_top(state, 0, c, i)
        self.assertEqual(state.players[0].deck[:3], ids)  # 引擎：先選的在上面
        chosen = [SHIORI_D, AZKI_2, AZKI_D]
        for at in ("top", "bottom"):
            state = make_state({"center": SHIORI_D, "deck": [AZKI_D] * 4}, OPP)
            state.fired = []
            before = {**snapshot(state), "looking": {"player": 0, "zone": "deck", "open": False, "cards": chosen}}
            after = {**snapshot(state), "placed": [{"player": 0, "zone": "deck", "at": at, "card": c} for c in chosen]}
            moves = run_js(PRELUDE + "const moves = ctx.planMoves(data.prev, data.next, data.step); ctx.numberPuts(moves); console.log(JSON.stringify(moves));",
                           before, after, {"kind": f"to_deck_{at}", "card": None, "actor": 0})
            self.assertEqual([[m["card"], m["no"]] for m in moves if m["to"] == "deck-0"], [[AZKI_D, 3], [AZKI_2, 2], [SHIORI_D, 1]], at)

    def test_bloom_keeps_the_old_face_and_cheer_goes_under(self):
        """Bloom 的卡到了才換卡面；吶喊塞到成員底下，圓點最後才出現。"""
        code = PRELUDE + """
          const out = [], node = (name) => ({ ...el(), name, dataset: {}, isConnected: true, offsetWidth: 70, offsetHeight: 98, innerHTML: "",
            classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, closest: () => null, appendChild(x) { out.push(`${name}加上${x.name}`); }, remove() { out.push(`拿掉${name}`); },
            setAttribute(k, v) { this.dataset.hidden = v; }, removeAttribute() { delete this.dataset.hidden; }, cloneNode: () => node("舊卡面") });
          const dot = node("圓點"), member = { ...node("成員"), parentElement: node("格子"), querySelectorAll: (s) => (s === ".ch .dot" ? [dot] : []) };
          const g = { x: 0, y: 0, w: 70, h: 98 }, mark = (f) => (x) => { if (x.name === "成員" || x.name === "圓點") out.push(`${f}${x.name}`); };
          Object.assign(ctx, { centerOf: () => g, placeGeo: () => g, fireEffect: async () => true, walkSteps: async () => true, showcase: async () => true,
            conceal: mark("藏"), reveal: mark("現"), flyCard: () => node("飛卡"), });
          ctx.document.querySelector = (q) => (q.includes("data-uid") ? member : null);
          ctx.animateStep(data.prev, data.next, () => out.push("重畫"), data.step).then(() => console.log(JSON.stringify(out)));"""
        n = "hSD12-011"
        state = make_state({"center": "hSD12-010", "hand": [n], "deck": [AZKI_D] * 5}, OPP)
        out = run_js(code, *step_of(state, 0, A("bloom", n, uid(state, 0, "center"))))
        order = [out.index(x) for x in ("重畫", "藏成員", "格子加上舊卡面", "拿掉飛卡", "拿掉舊卡面", "現成員")]
        self.assertEqual(order, sorted(order), out)
        prev = snapshot(make_state({"center": AZKI_D, "deck": [AZKI_D] * 5}, OPP))
        nxt = json.loads(json.dumps(prev))
        nxt["players"][0]["center"]["attached"] = [RED]
        prev["held"] = {"player": 0, "card": RED, "source": None}
        out = run_js(code, prev, nxt, {"kind": "send_cheer", "actor": 0, "args": []})
        order = [out.index(x) for x in ("重畫", "藏圓點", "飛卡加上舊卡面", "拿掉飛卡", "現圓點")]
        self.assertEqual(order, sorted(order), out)

    def test_holo_power_from_an_effect_waits_for_the_effect(self):
        """hBP09-012：先標出 Bloom 效果，牌組頂的卡才放進 Holo 能量。聯動本身放的那張照舊先放（8.4）。"""
        n = "hBP09-012"
        state = make_state({"oshi": "hBP09-001", "center": "hBP09-009", "hand": [n], "deck": [AZKI_D] * 5}, {**OPP, "holopower": [AZKI_D] * 2}, manual=(0, 1))
        prev, nxt, step = step_of(state, 0, A("bloom", n, uid(state, 0, "center")))
        self.assertEqual(nxt["players"][0]["holopower"], prev["players"][0]["holopower"] + 1)
        out = run_js(ORDER, prev, nxt, step)
        fx = next(i for i, x in enumerate(out) if x.startswith("發動"))
        self.assertLess(out.index("飛 0"), fx)
        self.assertLess(fx, out.index("飛 1"))
        state = make_state({"center": AZKI_D, "back": ["hSD13-008"], "deck": [AZKI_D] * 9, "archive": [RED]}, OPP)
        out = run_js(ORDER, *step_of(state, 0, A("collab", uid(state, 0, "back"))))
        self.assertLess(out.index("飛 1"), next(i for i, x in enumerate(out) if x.startswith("發動")))

    def test_two_searches_shuffle_once(self):
        """hBP09-048「1枚ずつを公開し…そしてデッキをシャッフルする」：兩張都拿完才播一次洗牌。"""
        n, sub1, bae1 = "hBP09-048", "hBP09-012", "hBP09-048"
        state = make_state({"oshi": "hBP09-001", "center": "hBP09-047", "hand": [n], "deck": [AZKI_D, sub1, bae1, AZKI_D]}, OPP, manual=(0,))
        got = [step_of(state, 0, A("bloom", n, uid(state, 0, "center")))[1]["shuffled"]]
        for want in (sub1, bae1):
            got.append(step_of(state, 0, A("choose_card", want))[1]["shuffled"])
        self.assertEqual(got, [[], [], [{"player": 0, "zone": "deck"}]])

    def test_advantage_is_shown_exactly_when_it_counts(self):
        """12.3.4.3 特攻：畫面標出來的剋屬，加上基本傷害和原有的加成，要等於引擎真的打出的傷害；顏色不對就不標。"""
        db, seen = card_db(), set()
        plain = [n for n, c in db.items() if n in PLAYABLE_CARDS and c.is_holomem and c.arts and c.arts[0].advantage and not c.arts[0].text][:6]
        self.assertTrue(plain)
        foes = {c.colors[0]: n for n, c in db.items() if n in PLAYABLE_CARDS and c.is_holomem and len(c.colors) == 1 and not c.raw.get("keywords") and not c.text and not c.extra}
        for n in plain:
            art = db[n].arts[0]
            for color, foe in foes.items():
                cheers = [next(k for k, c in db.items() if c.card_type == "cheer" and c.colors[0] == (x if x != "colorless" else "red")) for x in art.cheers]
                state = make_state({"center": {"card": n, "cheers": cheers}, "deck": [AZKI_D] * 9}, {"center": {"card": foe}, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 5}, at="performance")
                prev = snapshot(state)
                target = state.find_holomem(uid(state, 1, "center"))[2]
                apply(state, A("arts", uid(state, 0, "center"), 0, target.uid))
                code = PRELUDE + "console.log(JSON.stringify(ctx.advantageOn(data.step.art, data.prev.players[1].center)));".replace("ctx.adv", "Object.assign(ctx.CARDS, data.step.cards) && ctx.adv")
                table = card_table([n, foe], images=False)
                got = run_js(code, prev, None, {"art": next(x for x in table[n]["abilities"] if x["type"] == "arts"), "cards": table})
                me = prev["players"][0]["center"]
                self.assertEqual(target.damage, art.power + me["arts_plus"] + me["text_plus"][0] + (got[1] if got else 0), (n, foe))
                seen.add(bool(got))
        self.assertEqual(seen, {True, False})

    def test_arts_sum_equals_the_real_damage(self):
        """12.3.4：畫面寫的算式（基本值＋加成＋剋屬＋效果＝合計）要和引擎真的打出的傷害一樣；算不準時不寫合計。"""
        rng, cases, cards = random.Random(5), [], set()
        for seed in range(30):
            a, b = (random_any_deck(rng) for _ in range(2))
            state = new_game(a, b, seed)
            while not state.over and len(state.history) < 900:
                o = rng.choice([x for x in state.pending.options if x.kind == "arts"] or state.pending.options)
                if o.kind != "arts":
                    apply(state, o)
                    continue
                prev, _, step = step_of(state, state.pending.player, o)
                nxt = snapshot(state)
                cards |= {c for q in prev["players"] for m in [q["center"], q["collab"], *q["back"]] if m and m.get("stack") for c in m["stack"]}
                cases.append([prev, step["args"], nxt])
        self.assertGreater(len(cases), 100)
        code = PRELUDE + """Object.assign(ctx.CARDS, data.step);
          const find = (s, u) => s.players.flatMap((p) => [p.center, p.collab, ...p.back]).find((m) => m && m.uid === u);
          console.log(JSON.stringify(data.next.map(([a, args, b]) => { const k = ctx.artsTally(a, args, b), t = find(b, args[2]); return k && { ...k, only: b.strikes.length === 1 && b.strikes[0].target === args[2], alone: !!t && b.strikes.length === 1 && b.strikes[0].target === args[2] && a.turn === b.turn, was: find(a, args[2]).damage, now: t ? t.damage : null, hp: find(a, args[2]).hp }; })));"""
        got, exact = run_js(code, None, cases, card_table(sorted(cards), images=False)), 0
        downs = 0
        for k in got:
            if k["total"] is None:
                continue
            self.assertEqual(k["total"], max(0, k["base"] + k["bonus"] + (k["adv"][1] if k["adv"] else 0)) + k["extra"])
            if k["alone"]:  # 這一步目標只受這一擊、沒換回合
                self.assertEqual(k["now"], k["was"] + k["total"], k)
                exact += 1
            elif k["now"] is None and k["only"]:
                self.assertGreaterEqual(k["was"] + k["total"], k["hp"], k)
                downs += 1
        self.assertGreater(exact, 40)
        self.assertGreater(downs, 3)

    def test_arts_text_before_the_blow(self):
        """12.3.4：宣告 → 藝能文字 → 才造成傷害。文字還在等人選擇時先不打，選完那一步才打中。"""
        state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9}, {"center": AZKI_2, "back": [SHIORI_D], "deck": [AZKI_D] * 9}, at="performance")
        prev, nxt, step = step_of(state, 0, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        nxt["fired"] = [{"player": 0, "uid": uid(state, 0, "center"), "turn": prev["turn"], "idle": False, "card": AZKI_D, "label": "藝能", "name": "", "dice": [], "before": []}]
        out = run_js(ORDER, prev, nxt, step)
        order = [out.index("藝能"), next(i for i, x in enumerate(out) if x.startswith("發動")), out.index("命中"), next(i for i, x in enumerate(out) if x.startswith("扣血"))]
        self.assertEqual(order, sorted(order), out)
        asking = json.loads(json.dumps(prev))
        asking["pending"] = {"player": 0, "kind": "choose_card"}
        self.assertNotIn("命中", run_js(ORDER, prev, asking, step))
        two = ORDER.replace("ctx.animateStep(data.prev, data.next, ", "ctx.animateStep(data.prev, data.step.asking, () => {}, data.step).then(() => ctx.animateStep(data.step.asking, data.next, ").replace("data.step).then(() => console", '{ kind: "choose_card", actor: 0 })).then(() => console')
        out = run_js(two, prev, {**nxt, "fired": []}, {**step, "asking": asking})
        self.assertEqual(out.count("命中"), 1)
        self.assertLess(out.index("命中"), next(i for i, x in enumerate(out) if x.startswith("扣血")))

    def test_costs_are_paid_first(self):
        """8.7.2 → 8.7.3：交棒先付吶喊再交換。12.1.3：推し技能先付 Holo 能量，效果才開始。"""
        state = make_state({"center": {"card": AZKI_D, "cheers": [RED, RED]}, "back": [SHIORI_D], "deck": [AZKI_D] * 9}, OPP)
        prev, nxt, step = step_of(state, 0, next(a for a in state.pending.options if a.kind == "baton"))
        paid = [m for m in run_js(PLAN, prev, nxt, step) if m["to"] == "archive-0"]
        self.assertTrue(paid)
        self.assertEqual({m["phase"] for m in paid}, {-1})
        state = make_state({"oshi": "hBP09-001", "center": "hBP09-009", "holopower": [AZKI_D] * 3, "deck": [AZKI_D] * 3 + ["hBP09-009"]}, OPP, manual=(0,))
        a = next(a for a in state.pending.options if a.kind == "oshi_skill")
        prev, nxt, step = step_of(state, 0, a)
        paid = [m for m in run_js(PLAN, prev, nxt, step) if m["to"] == "archive-0"]
        self.assertEqual([(m["phase"], m["from"]) for m in paid], [(-1, "holo-0")] * 2)
        self.assertEqual(run_js(ORDER, prev, nxt, step)[0], "推し技能")

    def test_new_turn_and_result_are_announced(self):
        """換回合時先走完燈號、寫出輪到誰，才換場面；分出勝負時最後才寫結果。"""
        state = make_state({"center": AZKI_D, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, {"center": AZKI_D, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, at="performance", manual=(0, 1))
        prev = snapshot(state)
        while state.turn_player == 0:
            apply(state, next(a for a in state.pending.options if a.kind.startswith("end_") or a.kind == "skip"))
        nxt = snapshot(state)
        out = run_js(ORDER, prev, nxt, {"kind": "end_performance", "actor": 0, "args": []})
        self.assertIn("布條 敵方的回合", out)
        self.assertLess(out.index("布條 敵方的回合"), out.index("重畫"))
        out = run_js(ORDER, prev, {**prev, "result": ["win", 1]}, {"kind": "arts", "actor": 1})
        self.assertEqual(out[-1], "布條 敗北")

    def test_the_last_hit_plays_to_the_end(self):
        """分出勝負的那一擊也照常演完：擊倒之後，成員和吶喊飛進存檔區。"""
        state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "deck": [AZKI_D] * 9},
                           {"center": {"card": AZKI_2, "damage": 210}, "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, at="performance")
        prev, nxt, step = step_of(state, 0, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
        self.assertTrue(nxt["result"])
        out = run_js(ORDER, prev, nxt, step)
        self.assertTrue(any(x.startswith("飛") for x in out[out.index("擊倒 舊位置"):]), out)

    def test_shuffle_after_the_search(self):
        """「デッキをシャッフルする」：找到的卡進手牌之後才播洗牌。重抽是洗完才抽。"""
        s80, s12, duck = "hBP06-080", "hBP09-012", "hBP06-104"
        state = make_state({"oshi": "hBP09-001", "center": s12, "hand": [s80], "deck": [duck, AZKI_D, AZKI_D]}, OPP)
        prev, nxt, step = step_of(state, 0, A("bloom", s80, uid(state, 0, "center")))
        if state.pending and state.pending.kind == "search_deck":
            prev, nxt, step = step_of(state, 0, A("choose_card", duck))
        self.assertEqual(nxt["shuffled"], [{"player": 0, "zone": "deck"}])
        out = run_js(ORDER, prev, nxt, step)
        self.assertLess(out.index("飛 3"), out.index("洗牌 deck-0"))
        nxt["players"][0]["hand_resets"] += 1
        out = run_js(ORDER, prev, nxt, step)
        self.assertLess(out.index("洗牌 deck-0"), out.index("飛 3"))


class TestFired(unittest.TestCase):
    """哪張卡發動了效果（engine.log_effect_fired → snapshot 的 fired）。"""

    def fired(self, state, a):
        return step_of(state, 0, a)[1]["fired"]

    def test_collab_effect_names_the_member(self):
        """13.2.2：聯動效果標出聯動的成員；條件不符、什麼都沒發生時註明沒有作用。"""
        n = "hSD13-008"  # 從存檔區送 1 張吶喊給 #Justice 的成員
        state = make_state({"center": AZKI_D, "back": [n], "deck": [AZKI_D] * 9, "archive": [RED]}, OPP)
        u = uid(state, 0, "back")
        e = self.fired(state, A("collab", u))[0]
        self.assertEqual((e["card"], e["uid"], e["player"], e["label"], e["idle"]), (n, u, 0, "聯動效果", False))
        self.assertTrue(e["name"])

    def test_effect_whose_condition_fails(self):
        """10.7.2：條件不成立，效果沒有作用：標成 idle。"""
        from holotcg.effects import EFFECTS
        found = 0
        for e in EFFECTS.values():
            if e["ability"] == "collab" and e["ops"] and e["ops"][0][0] == "require":
                state = make_state({"center": AZKI_D, "back": [e["card"]], "deck": [AZKI_D] * 9}, {"center": AZKI_D, "deck": [AZKI_D] * 9})
                found += any(x["idle"] and x["card"] == e["card"] for x in self.fired(state, A("collab", uid(state, 0, "back"))))
        self.assertGreater(found, 0)

    def test_choice_that_cannot_do_anything(self):
        """hBP09-022「相手のステージのホロメン1人を選ぶ。自分のホロパワーが10枚以上あるなら…」：不到 10 張時選誰都沒有作用，標成條件不符。"""
        for holo, idle in ((9, True), (10, False)):
            state = make_state({"center": "hBP07-012", "hand": ["hBP09-022"], "deck": [AZKI_D] * 9, "holopower": [AZKI_D] * holo}, OPP)
            first = self.fired(state, A("bloom", "hBP09-022", uid(state, 0, "center")))
            self.assertEqual(state.pending.kind, "choose_holomem")
            self.assertEqual([x["idle"] for x in first], [] if idle else [False])
            self.assertEqual([x["idle"] for x in self.fired(state, state.pending.options[0])], [True] if idle else [])

    def test_declined_effect_is_not_shown_and_source_is_marked(self):
        """可以不用的效果：等選擇時標出是哪張卡在問；選了不用，就不算發動。對手看不到正在問什麼。"""
        from holotcg.effects import EFFECTS
        found = 0
        for e in EFFECTS.values():
            if e["ability"] != "collab" or not e["ops"]:
                continue
            state = make_state({"center": AZKI_D, "back": [e["card"], AZKI_D], "hand": [AZKI_D] * 2, "deck": [AZKI_D] * 9}, OPP, manual=(0,))
            u = uid(state, 0, "back")
            _, nxt, _ = step_of(state, 0, A("collab", u))
            skip = next((a for a in state.pending.options if a.kind in ("skip", "no")), None)
            if state.pending.kind == "main" or not skip or nxt["fired"]:
                continue
            found += 1
            self.assertEqual((nxt["acting"]["card"], nxt["acting"]["uid"]), (e["card"], u))
            self.assertIsNone(redact(snapshot(state), 1)["acting"])
            self.assertEqual(self.fired(state, skip), [])
        self.assertGreater(found, 0)

    def test_simulations_do_not_record(self):
        """模擬用的複製不記，不會拖慢 AI。"""
        state = make_state({"center": AZKI_D, "deck": [AZKI_D] * 9}, OPP)
        state.fired = []
        self.assertIsNone(state.copy().fired)



@unittest.skipUnless(NODE, "沒有安裝 node")
class JankenTest(unittest.TestCase):
    """猜拳動畫：輸贏要和引擎一致。"""
    JS = (ORDER.replace("ctx.animateStep(data.prev, data.next, () => {", "ctx.playFrame(data.prev, { snap: data.next }, data.step, (snap) => {")
          .replace('; out.push("重畫"); }, data.step)', '; out.push(`重畫 手牌${snap.players[0].hand.length} 牌組${snap.players[0].deck}`); })')
          .replace("showcase: async ()", 'janken: async (s, w, t) => { out.push(`猜拳 ${w} ${t}`); return true; },\n  showcase: async ()'))

    def test_start_of_the_game(self):
        """6.2.1.5：猜拳贏的人選先攻或後攻，其他動畫之前先演。"""
        for seed in range(6):
            for first in (True, False):
                state = new_game(random_any_deck(random.Random(1)), random_any_deck(random.Random(2)), seed)
                w = state.pending.player
                prev, nxt, step = step_of(state, 0, A("go_first", first))
                self.assertEqual(run_js(self.JS, prev, nxt, step)[0], f"猜拳 {w} {['我方', '敵方'][w]}贏了，選擇{'先攻' if first else '後攻'}")
                self.assertFalse([x for x in run_js(self.JS, prev, nxt, {**step, "seen": True}) if x.startswith("猜拳")])

    def test_card_effect(self):
        """hSD20-013：對調之後猜拳，贏了才抽 3 張。打出的那一步還在選對象，不演。"""
        guru, mela, got = "hSD20-013", "hSD21-002", set()
        for seed in range(12):
            state = make_state({"center": mela, "hand": [guru, SHIORI_D], "deck": [SHIORI_D] * 6}, {"center": AZKI_D, "back": [AZKI_D, SHIORI_D]}, seed=seed)
            self.assertFalse([x for x in run_js(self.JS, *step_of(state, 0, A("support", guru))) if x.startswith("猜拳")])
            n = len(state.players[0].hand)
            out = run_js(self.JS, *step_of(state, 0, A("choose_holomem", uid(state, 1, "back", 1))))
            won = len(state.players[0].hand) > n
            got.add(won)
            at = out.index("猜拳 0 我方贏了，抽 3 張" if won else "猜拳 1 我方輸了，不能抽牌")
            self.assertFalse([x for x in out[:at] if x.startswith("飛")], out)  # 抽牌、支援卡進存檔區都在猜拳之後
            self.assertEqual(sum(x.startswith("猜拳") for x in out), 1)
            self.assertIn(f"重畫 手牌{n} 牌組6", out[:at], out)  # 猜完之前，手牌和牌組張數都還沒變，看不出輸贏
            self.assertFalse([x for x in out[:at] if x.startswith("重畫") and x != f"重畫 手牌{n} 牌組6"], out)
            if len(got) == 2:
                break
        self.assertEqual(got, {True, False})

    def test_every_drawn_card_leaves_the_deck(self):
        """hSD20-013：卡號帶著版本（真的牌組都有）時，用完的支援卡也要從使用中的位置進存檔區，不能占掉一張抽牌；3 張都從牌組飛出來。"""
        guru, mela, art = "hSD20-013", "hSD21-002", "hSD20-013__hSD20-hSD20-013_U"
        code = PRELUDE + """
ctx.CARDS = new Proxy(data.cards, { get: (t, k) => t[String(k).split("__")[0]] });
const [mid] = ctx.beforeJanken(data.prev, data.next, data.step);
console.log(JSON.stringify(ctx.planMoves(mid, { ...data.next, fired: [], shown: [], placed: [] }, { kind: "janken", actor: 0 }).map((m) => [m.from, m.to])));
"""
        for back in ([AZKI_D, SHIORI_D], []):  # 對手沒有後台時，打出的那一步就猜拳
            for seed in range(30):
                state = make_state({"center": mela, "hand": [SHIORI_D, guru], "deck": [SHIORI_D] * 6}, {"center": AZKI_D, "back": back}, seed=seed)
                prev, nxt, step = step_of(state, 0, A("support", guru))
                if back:
                    prev, nxt, step = step_of(state, 0, A("choose_holomem", uid(state, 1, "back", 1)))
                if len(state.players[0].hand) > 1:
                    break
            self.assertEqual(len(state.players[0].hand), 4)
            prev, nxt, step = json.loads(json.dumps([prev, nxt, step]).replace(f'"{guru}"', f'"{art}"'))
            moves = run_js(code, prev, nxt, step)
            self.assertEqual([m for m in moves if m[1] == "archive-0"], [["used-0", "archive-0"]])
            self.assertEqual([m for m in moves if m[1][0] == "hand"], [["deck-0", ["hand", 0, i]] for i in (1, 2, 3)])

    def test_my_choice_keeps_the_result(self):
        """自己選出什麼都行，輸贏仍照引擎。"""
        out = run_js(PRELUDE + 'console.log(JSON.stringify(vm.runInContext("[0,1].flatMap((me) => [0,1].flatMap((w) => [0,1,2].map((h) => [me, w, h, handsOf(me, h, w)])))", ctx)));', {}, {}, {})
        self.assertEqual(len(out), 12)
        for me, winner, mine, hands in out:
            self.assertEqual(hands[me], mine)
            self.assertEqual((hands[winner] + 1) % 3, hands[1 - winner])  # 石頭贏剪刀、剪刀贏布、布贏石頭

    def test_tie_asks_again(self):
        """平手就再猜一次：每次都重新問要出什麼，最後的輸贏仍照引擎。"""
        code = PRELUDE + """
vm.runInContext(`(async () => {
  const log = [], fist = () => ({ animate: () => ({ finished: Promise.resolve() }), set textContent(x) { log.push(x); }, get textContent() { return ""; } });
  const jr = { style: {}, set textContent(x) { log.push(x); } }, fists = [fist(), fist()];
  const side = () => ({ classList: { add: (c) => log.push(c) } }), sides = [side(), side()];
  document.createElement = () => ({ style: {}, setAttribute() {}, remove() {}, animate: () => ({ finished: Promise.resolve() }),
    querySelectorAll: (q) => q === ".js" ? sides : fists, querySelector: () => jr });
  let asked = 0; const rolls = [0.1, 0.2, 0.9];
  askHand = async () => { asked++; return 1; };
  Math.random = () => rolls.shift(); playSound = () => {};
  ANIM.pickHand = true; ANIM.speed = 50;
  await janken({ players: [{ oshi: "" }, { oshi: "" }] }, 1, "敵方贏了");
  return { asked, ties: log.filter((x) => x === "平手，再猜一次").length, end: log.slice(-4) };
})()`, ctx).then((x) => console.log(JSON.stringify(x)));
"""
        out = run_js(code, {}, {}, {})
        self.assertEqual((out["asked"], out["ties"]), (3, 2))
        self.assertEqual(out["end"], ["✌️", "✊", "lost", "won"])  # 我出剪刀、敵方石頭贏


@unittest.skipUnless(NODE, "沒有安裝 node")
class LastLifeCheerTest(unittest.TestCase):
    """11.5.1：生命的吶喊在表演步驟送完，才換回合（不然畫面演成下一個回合才送）。"""
    JS = ORDER.replace("ctx.animateStep(data.prev, data.next, () => {", "ctx.playFrame(data.prev, { snap: data.next }, data.step, () => {").replace('; out.push("重畫"); }, data.step)', '; out.push("重畫"); })')

    def test_cheer_lands_before_the_next_turn(self):
        for me in (0, 1):  # 我方擊倒對手、對手擊倒我方都要對
            state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3},
                               {"center": {"card": AZKI_2, "damage": 210}, "back": [AZKI_D, AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3, "life": [RED] * 3}, at="performance")
            apply(state, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
            self.assertEqual((state.pending.kind, state.pending.player), ("send_cheer", 1))
            prev, nxt, step = step_of(state, me, A("send_cheer", uid(state, 1, "back", 0)))
            self.assertNotEqual(prev["turn"], nxt["turn"])
            out = run_js(self.JS, prev, nxt, step)
            turn = next(i for i, x in enumerate(out) if x.startswith("布條") and "回合" in x)
            self.assertEqual([x for x in out[:turn] if x.startswith("飛")], ["飛 4"], out)  # 送吶喊在換回合之前
            self.assertNotIn("飛 4", out[turn:turn + 1])
            self.assertEqual(out.count("重畫"), 2)

    def discard_that_ends_the_turn(self):
        """hSD21-001：聯動時抽 1 張、丟 1 張手牌。丟完沒有別的事能做，引擎同一步就換到對手的回合。"""
        mela = "hSD21-002"
        state = make_state({"oshi": "hSD21-001", "center": mela, "back": [mela], "hand": [AZKI_2, AZKI_2], "deck": ["hSD13-007"] * 9, "cheer_deck": [RED] * 3},
                           {"center": AZKI_D, "back": [AZKI_D], "hand": [SHIORI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3})
        apply(state, A("collab", uid(state, 0, "back")))
        while state.pending.kind != "archive_hand":
            apply(state, state.pending.options[0])
        return state

    def test_discard_is_shown_before_the_next_turn(self):
        """hSD21-001 丟的手牌要在換回合之前飛進存檔區，不是輪到對手才丟。"""
        for me in (0, 1):
            state = self.discard_that_ends_the_turn()
            prev, nxt, step = step_of(state, me, A("choose_card", AZKI_2))
            self.assertNotEqual(prev["turn"], nxt["turn"])
            out = run_js(self.JS, prev, nxt, step)
            turn = next(i for i, x in enumerate(out) if x.startswith("布條") and "回合" in x)
            self.assertEqual([x for x in out[:turn] if x.startswith("飛")], ["飛 2"], out)
            self.assertNotIn("飛 2", out[turn:], out)

    def test_gift_draw_is_shown_before_the_next_turn(self):
        """hBP10-069：對手回合受到藝能傷害時抽 1 張。對手打完就沒事做、換回合時，也要先抽，再換回合（下一回合自己的抽牌另外演）。"""
        mela = "hBP10-069"
        for me in (0, 1):
            state = make_state({"center": {"card": mela}, "back": [SHIORI_D], "deck": [SHIORI_D] * 9, "cheer_deck": [RED] * 3},
                               {"center": {"card": "hBP04-050", "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, turn_player=1, at="performance")
            prev, nxt, step = step_of(state, me, A("arts", uid(state, 1, "center"), 0, uid(state, 0, "center")))
            self.assertNotEqual(prev["turn"], nxt["turn"])
            self.assertEqual([len(x["players"][0]["hand"]) for x in (prev, nxt["cut"], nxt)], [0, 1, 2])
            out = run_js(self.JS, prev, nxt, step)
            turn = next(i for i, x in enumerate(out) if x.startswith("布條") and "回合" in x)
            fired = next(i for i, x in enumerate(out) if x.startswith(f"發動 {mela}"))
            self.assertEqual(out[fired:turn].count("飛 3"), 1, out)
            self.assertEqual(out[turn:].count("飛 3"), 1, out)
            self.assertEqual(sum(x.startswith(f"發動 {mela}") for x in out), 1, out)

    def test_joined_steps_that_end_the_turn(self):
        """hBP09-014：對手把吶喊一張一張放回應援牌組，放完就換回合。合成一格後，全部要在換回合之前演完，之後不再飛一次。"""
        from holotcg.engine import push, run
        s14, sd, y = "hBP09-014", "hBP04-050", "hY03-001"
        state = make_state({"center": s14, "deck": [sd] * 6, "cheer_deck": [y] * 3}, {"center": {"card": "hBP09-044", "cheers": [y, RED, y]}, "deck": [sd] * 6, "cheer_deck": [y] * 3},
                           turn_player=1, at="performance", manual=(0, 1))
        push(state, "effect", player=0, uid=uid(state, 0, "center"), eid=f"{s14}:gift", ops=[("opp_center_cheers_to_bottom", {})])
        state.pending, state.fired = None, []
        prev = redact(snapshot(state), 0)
        run(state)
        first = redact(snapshot(state), 0)
        first["fired"] = [{"card": s14, "player": 0, "uid": uid(state, 0, "center"), "idle": False, "dice": []}]
        first["strikes"] = [{"kind": "arts", "src": 1, "amount": 200}]
        frames = [{"kind": "arts", "actor": 1, "card": None, "snap": first}]
        state.manual_steps = ()  # 只剩「結束表演步驟」時自動換回合，和對手是 AI 時一樣
        while state.pending.kind == "to_cheer_deck_bottom":
            apply(state, state.pending.options[0])
            frames.append({"kind": "cheer_to_bottom", "actor": 1, "card": None, "snap": redact(snapshot(state), 0)})
        self.assertNotEqual(prev["turn"], frames[-1]["snap"]["turn"])
        code = PRELUDE + """const l = ctx.joinPulls(ctx.joinPuts(data.next), 0), snap = l[0].f.snap, cut = ctx.beforeTurn(data.prev, snap, { kind: "arts", actor: 1 });
          const count = (s) => [s.fired.length, s.placed.length, s.strikes.length];
          console.log(JSON.stringify([l.length, count(cut[0]), count(cut[1]), ctx.planMoves(data.prev, cut[0], {}).map((m) => m.to), ctx.planMoves(cut[0], cut[1], {}).filter((m) => m.to === "cheer-1").length]));"""
        self.assertEqual(run_js(code, prev, frames, None), [1, [1, 3, 1], [0, 0, 0], ["cheer-1"] * 3, 0])

    def test_effect_at_the_start_of_the_performance_step(self):
        """hBP10-095 的後半在對手的表演步驟開始時發動。對手按「結束主要步驟」後沒有藝能能用，同一步就換回合：也要先演完。"""
        state = make_state({"center": AZKI_D, "collab": SHIORI_D, "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3},
                           {"center": AZKI_D, "hand": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, turn_player=1)
        chosen = uid(state, 0, "center")
        state.turn_effects.append({"kind": "rest_center_later", "until": "next_opp_turn", "player": 0, "uid": chosen, "card": "hBP10-095"})
        prev, nxt, step = step_of(state, 0, A("end_main"))
        self.assertNotEqual(prev["turn"], nxt["turn"])
        self.assertEqual([m["uid"] for m in nxt["cut"]["players"][0]["back"]], [chosen])
        out = run_js(self.JS, prev, nxt, step)
        turn = next(i for i, x in enumerate(out) if x.startswith("布條") and "回合" in x)
        self.assertIn("重畫", out[:turn], out)
        state = make_state({"center": AZKI_D, "deck": [AZKI_D] * 9}, {"center": AZKI_D, "hand": [AZKI_D], "deck": [AZKI_D] * 9}, turn_player=1)
        self.assertIsNone(step_of(state, 0, A("end_main"))[1]["cut"])  # 什麼都沒發生：不用分段

    def test_the_scene_before_the_next_turn_keeps_secrets(self):
        """換回合之前的場面也要遮：對手的手牌、牌組頂和生命看不到；自己的手牌照畫面上的順序。"""
        for me in (0, 1):
            state = self.discard_that_ends_the_turn()
            _, nxt, _ = step_of(state, me, A("choose_card", AZKI_2))
            cut = nxt["cut"]
            self.assertEqual(cut["turn"], nxt["turn"] - 1)
            self.assertEqual(set(cut["players"][1 - me]["hand"]), {"?"})
            self.assertNotIn("?", cut["players"][me]["hand"])
            for q in cut["players"]:
                self.assertEqual((q["deck_top"], set(q["life"])), ([], {"?"}))
            self.assertIsNone(cut["cut"])
            state.fired = None  # 模擬時不記
            self.assertIsNone(state.copy().cut)

    def test_losing_the_last_life_goes_straight_to_the_result(self):
        """11.5.1、1.2.1：最後一張生命已經翻開，送出去就分出勝負。不演送吶喊，直接宣布結果。"""
        for me in (0, 1):
            for life in (1, 2):
                state = make_state({"center": {"card": AZKI_D, "cheers": [RED]}, "back": [AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3},
                                   {"center": {"card": AZKI_2, "damage": 210}, "back": [AZKI_D, AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3, "life": [RED] * life}, at="performance")
                apply(state, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
                prev, nxt, step = step_of(state, me, A("send_cheer", uid(state, 1, "back", 0)))
                out = run_js(self.JS, prev, nxt, step)
                self.assertEqual(bool(nxt["result"]), life == 1)
                if life == 1:
                    self.assertEqual((out[0], len(out)), ("重畫", 2), out)
                    self.assertTrue(out[1].startswith("布條"), out)
                else:
                    self.assertIn("飛 4", out)


@unittest.skipUnless(NODE, "沒有安裝 node")
class ArtsTextMovesCardsTest(unittest.TestCase):
    """12.3.4：藝能文字（抽牌、丟牌）處理完才造成傷害，動畫也要照這個順序。"""
    JS = LastLifeCheerTest.JS

    def test_discard_before_the_blow(self):
        """hSD21-004「自分のデッキを1枚引き、手札1枚をアーカイブする。」：抽牌、丟牌都在打中之前。打完會不會換回合都一樣。"""
        mela = "hSD21-004"
        for more in (False, True):  # 聯動成員還能攻擊：不會換回合
            for me in (0, 1):
                front = {"collab": {"card": AZKI_D, "cheers": [RED]}} if more else {}
                state = make_state({"center": {"card": mela, "cheers": [PURPLE]}, "back": [AZKI_D], "hand": [SHIORI_D], "deck": [AZKI_2] * 9, "cheer_deck": [RED] * 3, **front},
                                   {"center": AZKI_2, "back": [AZKI_D], "hand": [SHIORI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, at="performance")
                args = [uid(state, 0, "center"), 0, uid(state, 1, "center")]
                prev, nxt, step = step_of(state, me, A("arts", *args))
                self.assertEqual(nxt["pending"] and nxt["pending"]["kind"], "archive_hand" if me == 0 else None)
                out = run_js(self.JS, prev, nxt, step)
                self.assertEqual((out.count("飛 3"), out.count("命中")), (1, 0), out)
                prev, nxt, step = step_of(state, me, A("choose_card", SHIORI_D))
                self.assertEqual(prev["turn"] == nxt["turn"], more)
                js = self.JS.replace("ctx.playFrame(", 'vm.runInContext("(a) => { ANIM.attack = a; }", ctx)({ args: %s, turn: data.prev.turn, tally: null }); ctx.playFrame(' % json.dumps(args))
                out = run_js(js, prev, nxt, step)
                self.assertEqual((out.count("飛 2"), out.count("命中")), (1, 1), out)
                self.assertLess(out.index("飛 2"), out.index("命中"), out)
                self.assertLess(out.index("命中"), next(i for i, x in enumerate(out) if x.startswith("扣血")), out)


@unittest.skipUnless(NODE, "沒有安裝 node")
class ReturnTwentyTest(unittest.TestCase):
    """hBP10-071「自分のアーカイブのギフトを持つホロメン20枚をデッキに戻してシャッフルできる:相手のライフ-1。」
    先看到 20 張從存檔區飛回牌組、洗牌，才打出傷害（不然沒有動畫）。"""
    MELA, GIFT = "hBP10-071", "hSD21-007"

    def test_cards_fly_back_and_shuffle_before_the_hit(self):
        for extra in (0, 1):  # 剛好 20 張、多一張要選留下哪張（Q815）
            for me in (0, 1):
                state = make_state({"center": {"card": self.MELA, "cheers": [PURPLE] * 3}, "deck": [AZKI_D] * 5, "archive": [self.GIFT] * 20 + [self.MELA] * extra},
                                   {"center": AZKI_2, "back": [AZKI_D], "deck": [AZKI_D] * 9, "life": [RED] * 3}, at="performance")
                apply(state, A("arts", uid(state, 0, "center"), 0, uid(state, 1, "center")))
                if extra:
                    apply(state, A("yes"))
                prev, nxt, step = step_of(state, me, A("choose_card", self.MELA) if extra else A("yes"))
                self.assertEqual(nxt["players"][0]["deck"] - prev["players"][0]["deck"], 20)
                moves = [m for m in run_js(PLAN, prev, nxt, step) if m["to"] == "deck-0"]
                self.assertEqual([(m["from"], m["card"]) for m in moves], [("archive-0", self.GIFT)] * 20)
                js = LastLifeCheerTest.JS.replace("ctx.playFrame(", 'vm.runInContext("(a) => { ANIM.attack = a; }", ctx)({ args: data.attack, turn: data.prev.turn, tally: null }); ctx.playFrame(')
                js = js.replace("data.attack", json.dumps([uid(state, 0, "center"), 0, uid(state, 1, "center")]))
                out = run_js(js, prev, nxt, step)
                self.assertEqual(out.count("飛 2"), 20, out)
                self.assertEqual(out.count("洗牌 deck-0"), 1, out)
                mix = out.index("洗牌 deck-0")
                self.assertEqual({x for x in out[:mix] if not x.startswith("發動")}, {"重畫", "飛 2"}, out)
                self.assertIn("命中", out[mix:])


@unittest.skipUnless(NODE, "沒有安裝 node")
class SpecialDamageTest(unittest.TestCase):
    """5.22：主要步驟的特殊傷害。前面的動作（送吶喊）先演完，再扣血；剛好擊倒的也要看得到扣血和擊倒。"""

    def test_cheer_then_damage_hbp10_075(self):
        for damage in (0, 110):  # HP 130：受了 110 的那位會被擊倒
            for me in (0, 1):
                state = make_state({"center": "hBP10-072", "hand": ["hBP10-075"], "deck": [AZKI_D] * 5},
                                   {"center": {"card": LOW, "damage": damage}, "back": [AZKI_D], "deck": [AZKI_D] * 5, "cheer_deck": [RED] * 3, "life": [RED] * 3}, at="main")
                target = uid(state, 1, "center")
                apply(state, next(a for a in state.pending.options if a.kind == "bloom"))
                prev, nxt, step = step_of(state, me, A("choose_holomem", target))
                self.assertEqual([x["amount"] for x in nxt["strikes"]], [30])
                out = run_js(LastLifeCheerTest.JS, prev, nxt, step)
                hit = next(i for i, x in enumerate(out) if x.startswith("扣血 30"))
                self.assertIn(next(x for x in out if x.startswith("飛")), ("飛 2.5", "飛 4"))
                self.assertLess(next(i for i, x in enumerate(out) if x.startswith("飛")), hit, out)  # 吶喊先送到
                self.assertEqual(sum(x.startswith("擊倒") for x in out), 1 if damage else 0, out)
                if damage:
                    down = next(i for i, x in enumerate(out) if x.startswith("擊倒"))
                    self.assertTrue(hit < down < out.index("飛 2"), out)  # 扣血 → 擊倒 → 進存檔區

    def test_buff_before_the_blow_hbp10_077(self):
        """12.3.4：藝能文字先加 30，才造成傷害。"""
        for me in (0, 1):
            state = make_state({"center": {"card": "hBP10-077", "cheers": ["hY06-001"]}, "back": [AZKI_D], "deck": [AZKI_D] * 5},
                               {"center": {"card": AZKI_2, "cheers": [RED] * 3}, "back": [AZKI_D], "deck": [AZKI_D] * 5, "cheer_deck": [RED] * 3}, at="performance")
            who = uid(state, 0, "center")
            args = [who, 0, uid(state, 1, "center")]
            apply(state, A("arts", *args))
            prev, nxt, step = step_of(state, me, A("choose_holomem", who))
            js = LastLifeCheerTest.JS.replace("ctx.playFrame(", 'vm.runInContext("(a) => { ANIM.attack = a; }", ctx)({ args: %s, turn: data.prev.turn, tally: null }); ctx.playFrame(' % json.dumps(args))
            out = run_js(js, prev, nxt, step)
            self.assertLess(out.index("飄 藝能 +30"), out.index("命中"), out)


@unittest.skipUnless(NODE, "沒有安裝 node")
class PutBackPileTest(unittest.TestCase):
    """照順序放回牌組：攤開時各自翻面，1 號一直在最上面，背面也看得到號碼（整疊一起翻的話，1 號看起來會跑到最底下）。"""

    def test_each_card_turns_in_its_own_place(self):
        code = PRELUDE + """
const made = [];
ctx.clearTimeout = clearTimeout;
ctx.document.createElement = () => { const e = { ...el(), html: "", set innerHTML(x) { this.html = x; }, animate(f) { this.frames = f; return { finished: new Promise((r) => setTimeout(r, 300)) }; } }; made.push(e); return e; };
ctx.cardFace = (n) => `正面${n}`; ctx.backCard = () => "卡背";
const to = { x: 1000, y: 500, w: 100, h: 140 }, moves = data.prev.map((card, k) => ({ card, to: "deck-0", at: data.next, k })).reverse();
ctx.numberPuts(moves);
Promise.all(moves.map((m) => ctx.runPlace(m, { x: 500, y: 500, w: 100, h: 140 }, to, 0, 60))).then(() => {
  const y = (f) => Number(/, (-?[\\d.]+)px\\)/.exec(f.transform)[1]);
  console.log(JSON.stringify(made.filter((e) => /class="no"/.test(e.html)).map((e) => ({ html: e.html, turn: y(e.frames.find((f) => /scaleX\\(0\\)/.test(f.transform)))}))));
});"""
        for at in ("bottom", "top"):
            out = run_js(code, ["A", "B", "C"], at, None)
            self.assertEqual([x["html"].count("卡背") for x in out], [1, 1, 1], out)
            self.assertEqual([x["html"].split('class="no">')[1][0] for x in out], ["3", "2", "1"])  # 1 號最後畫，疊在最上面
            self.assertTrue(out[2]["turn"] < out[1]["turn"] < out[0]["turn"], out)  # 翻面時還攤開著


@unittest.skipUnless(NODE, "沒有安裝 node")
class RefillCenterTest(unittest.TestCase):
    """中心空著要補人：重置步驟補好才抽牌（7.2.6 → 7.3），結束步驟補好才換回合（7.7.5、Q126）。動畫也要照這個順序。"""
    MEMBER = """const mem = (u) => ({ ...el(), uid: u, parentElement: null, animate: (f, o) => {
      if (!o || !o.easing) return { finished: Promise.resolve() };
      out.push(`出發 ${u}`); return { finished: new Promise((r) => setTimeout(() => { out.push(`到位 ${u}`); r(); }, 60)) }; } });
    """
    JS = LastLifeCheerTest.JS.replace("const ctx =", MEMBER + "const ctx =", 1).replace(
        "querySelector: () => el() },", 'querySelector: (q) => { const m = /data-uid="(\\d+)"/.exec(q); return m ? mem(Number(m[1])) : el(); } },', 1).replace(
        "centerOf: () => ({ x: 0, y: 0, w: 10, h: 10 })",  # 畫面上的位置：在中心或不在中心
        "centerOf: (e) => ({ x: e && scene.players.some((p) => p.center && p.center.uid === e.uid) ? 500 : 0, y: 0, w: 10, h: 10 })", 1).replace(
        "ctx.playFrame(", "let scene = data.prev; ctx.playFrame(", 1).replace("data.step, () => {", "data.step, (snap) => { scene = snap;", 1)

    def test_member_arrives_before_the_draw(self):
        for me in (0, 1):
            state = make_state({"back": [SHIORI_D, AZKI_D], "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, {"center": AZKI_D}, at="start")
            self.assertEqual((state.pending.kind, state.step), ("refill_center", "reset"))
            who = uid(state, 0, "back")
            out = run_js(self.JS, *step_of(state, me, A("to_center", who)))
            self.assertLess(out.index(f"到位 {who}"), out.index("飛 3"), out)
            self.assertLess(out.index(f"到位 {who}"), next(i for i, x in enumerate(out) if x.startswith("燈號 hand")), out)

    def test_end_step_refill_before_the_next_turn(self):
        for back in ([SHIORI_D], [SHIORI_D, AZKI_D]):  # 自動補、自己選
            for me in (0, 1):
                state = make_state({"back": back, "deck": [AZKI_D] * 9}, {"center": AZKI_D, "deck": [AZKI_D] * 9, "cheer_deck": [RED] * 3}, at="main")
                who = uid(state, 0, "back")
                frame = step_of(state, me, A("end_main"))
                if len(back) > 1:
                    self.assertEqual((state.pending.kind, state.step), ("refill_center", "end"))
                    frame = step_of(state, me, A("to_center", who))
                self.assertNotEqual(frame[0]["turn"], frame[1]["turn"])
                out = run_js(self.JS, *frame)
                self.assertEqual(out.count(f"出發 {who}"), 1, out)
                turn = next(i for i, x in enumerate(out) if x.startswith("布條"))
                self.assertLess(out.index(f"到位 {who}"), turn, out)
                self.assertLess(turn, out.index("飛 3"), out)


if __name__ == "__main__":
    unittest.main()
