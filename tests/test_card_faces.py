"""畫面照牌組顯示卡圖的版本（異圖）：引擎只看卡號，版本只在送給畫面的場面裡（holotcg/card_art.py）。"""

import json
import random
import shutil
import subprocess
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401

from holotcg import card_art
from holotcg.cards import card_db, training_decks
from holotcg.engine import GameDeck
from holotcg.human import SECRET_TEXT, HumanGame
from holotcg.play import deck
from holotcg.replay_view import CARD_DO, GIVE_DO, MEMBER_DO, build_replay, snapshot
from holotcg.view import SECRET_KINDS

DO_TEXT = [*CARD_DO.values(), *MEMBER_DO.values(), *GIVE_DO.values(), *(v for k, v in SECRET_TEXT.items()), "Bloom", "使用", "攻擊", "送吶喊", "推し技能", "結束主要步驟", "結束表演步驟"]
WEB = Path(__file__).resolve().parents[1] / "holotcg" / "web"
NODE = shutil.which("node")
MIXED = "ZUA9A"  # 選單的スバル；測試把版本換成下面的


def fake(key=MIXED, other="CZC2G"):
    """每種卡混放兩個版本 A、B（張數各半），不看有沒有下載。"""
    lists = {}
    for k in (key, other):
        d, out = training_decks()[k], {}
        for n, c in {d["oshi_choices"][0]: 1, **d["main"], **d["cheer"]}.items():
            out[n] = [(f"{n}__{k[-5:]}-A", c - c // 2)] + ([(f"{n}__{k[-5:]}-B", c // 2)] if c > 1 else [])
        lists[k] = out
    return mock.patch.object(card_art, "_data", lambda: (lists, {}))


def strip(x):
    """去掉版本，應該和沒有版本的場面完全一樣。"""
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if k != "face"}
    if isinstance(x, list):
        return [strip(v) for v in x]
    return card_art.base(x) if isinstance(x, str) else x


class TestFaces(unittest.TestCase):
    def game(self, seed=5, match=False):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        return HumanGame(0, (MIXED, 0), ("CZC2G", 0), ai="random", seed=seed, save_dir=self.dir.name, match=match)

    def test_choosing_which_effect_goes_first_uses_my_cards(self):
        """同時發動時選先處理哪個（10.6.3.2）：推し（hBP07-001）和付在成員身上的道具（hBP07-102）都用自己牌組的版本。"""
        from helpers import A, make_state
        with fake():
            g = self.game()
        oshi, tool, member = "hBP07-001", "hBP07-102", "hBP09-022"
        g.st = state = make_state({"oshi": oshi, "center": member, "deck": [member] * 3}, {"center": member, "deck": [member] * 3})
        center = state.players[0].center
        state.card_number.append(tool); state.owner.append(0)  # noqa: E702
        center.attached.append(len(state.card_number) - 1)
        g.faces = card_art.Faces(state)
        g.faces.of[state.players[0].oshi], g.faces.of[center.attached[-1]] = f"{oshi}__mine", f"{tool}__mine"
        options = [A("trigger", f"{oshi}:stage", -1), A("trigger", f"{tool}:arts_used", center.uid)]
        self.assertEqual([g._option_faces(None, option) for option in options], [[f"{oshi}__mine"], [f"{tool}__mine"]])

    def test_versions_split_by_deck_counts(self):
        with fake():
            f = self.game().faces
            d = training_decks()[MIXED]
            for n, c in d["main"].items():
                got = Counter(x for x in f.of if x.startswith(f"{n}__ZUA9A"))
                self.assertEqual(sorted(got.values()), sorted(v for v in (c - c // 2, c // 2) if v))

    def test_real_data_finds_every_deck(self):
        """牌組用內容認，紀錄不用另外記版本；每副牌都找得到。"""
        for k, d in training_decks().items():
            v = card_art.versions(deck(k))
            self.assertEqual({n: sum(c for _, c in l) for n, l in v.items()}, {d["oshi_choices"][0]: 1, **d["main"], **d["cheer"]})
        self.assertEqual(card_art.versions(GameDeck("hBP07-006", {}, {})), {})

    def test_whole_games_only_add_the_version(self):
        """打完整場：場面去掉版本後不變、每個人的版本張數不變、看不到的卡不會多給。"""
        with fake():
            for seed in range(3):
                g, rng = self.game(seed, match=True), random.Random(seed)
                total = Counter(g.faces.of)
                for _ in range(400):
                    if g.st.over:
                        break
                    v = g.view()
                    self.assertEqual(strip(snapshot(g.st, g.faces)), snapshot(g.st))
                    self.assertEqual([len(o["faces"]) for o in v["decision"]["options"] if o["faces"]], [o["copies"] for o in v["decision"]["options"] if o["faces"]])
                    self.assertEqual(set(v["snap"]["players"][1]["hand"]) - {"?"}, set())
                    self.assertIsNone(v["decks"][1])
                    o = rng.choice(v["decision"]["options"])
                    g.act(o["i"], face=rng.choice(o["faces"]) if o["faces"] else None)
                    self.assertEqual(Counter(g.faces.of), total)
                self.assertTrue(g.st.over or len(g.log) > 100)

    def test_the_clicked_copy_is_the_one_played(self):
        """同卡號有兩個版本時，點哪張就打出哪張（引擎永遠拿第一張）。"""
        with fake():
            tried = 0
            for seed in range(40):
                g = self.game(seed)
                while not g.st.over and g.st.pending.kind != "setup_center":
                    g.act(0)
                hand = g.view()["snap"]["players"][0]["hand"]
                for o in g.view()["decision"]["options"]:
                    n = o["action"][1] if len(o["action"]) > 1 else None
                    spots = [i for i, x in enumerate(hand) if card_art.base(x) == n]
                    if len({hand[i] for i in spots}) < 2:
                        continue
                    want = hand[spots[-1]]
                    g.act(o["i"], spots[-1])
                    self.assertEqual(g.view()["snap"]["players"][0]["center"]["stack"], [want])
                    left = Counter(hand)
                    left[want] -= 1
                    self.assertEqual(Counter(g.frames[0]["snap"]["players"][0]["hand"]), +left)
                    tried += 1
                    break
            self.assertGreater(tried, 0)

    def test_replay_embeds_only_what_the_game_uses(self):
        with fake():
            g = self.game()
            rng = random.Random(1)
            for _ in range(60):
                if g.st.over:
                    break
                g.act(rng.choice(g.view()["decision"]["options"])["i"])
            rec = g.record()
            with mock.patch("holotcg.card_images.art_uri", lambda k: "data:," + k):
                r = build_replay(rec)
            self.assertEqual(set(r["art"]), {f for f in g.faces.of if "__" in f})
            self.assertTrue(all(c["img"] is None and c["face"] in r["art"] for c in r["cards"].values()))
            plain = build_replay(rec, images=False)
            self.assertEqual(plain["art"], {})
            self.assertEqual(strip([f["snap"] for f in r["frames"]]), strip([f["snap"] for f in plain["frames"]]))
            self.assertEqual([f["changes"] for f in r["frames"]], [f["changes"] for f in plain["frames"]])


class TestPictures(unittest.TestCase):
    """對戰紀錄和選項用卡圖表示（比文字好讀）。"""

    def test_log_and_options_name_the_same_cards_as_the_text(self):
        """卡圖和整句文字講的是同一張卡；對手不公開的動作不放卡。"""
        drawn = Counter()
        with fake():
            for seed in range(4):
                g, rng = TestFaces.game(self, seed), random.Random(seed)
                for _ in range(300):
                    if g.st.over:
                        break
                    v = g.view()
                    for o in v["decision"]["options"]:
                        self.check(o["pic"], o["text"])
                    g.act(rng.choice(v["decision"]["options"])["i"])
                for l, (p, a) in zip(g.log, g.st.history):
                    self.check(l["pic"], l["text"])
                    drawn[a.kind] += bool(l["pic"]["from"])
                    self.assertEqual(l["changes"], [m["say"] for m in l["marks"]])
                    if p == 1 and a.kind in SECRET_KINDS:
                        self.assertEqual((l["pic"]["from"], l["pic"]["to"]), ([], None))
        for k in ("place", "bloom", "support", "arts", "send_cheer", "collab"):
            self.assertGreater(drawn[k], 0, k)

    def check(self, pic, text):
        for c in (*pic["from"], pic["to"]):
            if c and card_db()[card_art.base(c["n"])].is_holomem:
                self.assertIn(card_art.base(c["n"]), text)
        if not pic["from"]:
            self.assertTrue(text.startswith(pic["do"]) or pic["do"] in text)

    def test_replay_pictures_every_analysed_option(self):
        with fake():
            g, rng = TestFaces.game(self), random.Random(2)
            seen = {}
            for _ in range(80):
                if g.st.over:
                    break
                seen[str(len(g.log))] = {"player": 0, "options": [{"action": o["action"]} for o in g.view()["decision"]["options"]]}
                want = {**locals().get("want", {}), str(len(g.log)): [o["pic"]["do"] for o in g.view()["decision"]["options"]]}
                g.act(rng.choice(g.view()["decision"]["options"])["i"])
            r = build_replay(g.record(), analysis={"decisions": seen})
        self.assertEqual({str(i): [x["do"] for x in l] for i, l in r["pics"].items()}, want)
        self.assertEqual([f["pic"]["do"] for f, l in zip(r["frames"][1:], g.log) if l["actor"] == 0], [l["pic"]["do"] for l in g.log if l["actor"] == 0])


@unittest.skipUnless(NODE, "沒有安裝 node")
class TestPage(unittest.TestCase):
    def test_versions_are_looked_up_like_the_plain_number(self):
        n = "hBP01-104"
        code = """
const css = [], CARDS = { "%s": { name: "卡", type: "support", colors: [], abilities: [], img: "base.png" } }, ART = { "%s__X-1": "/art/1", "%s__X-2": "/art/2" };
const document = { createElement: () => ({ set textContent(t) { css.push(t); } }), head: { appendChild() {} }, addEventListener() {}, querySelectorAll: () => [] };
const table = () => ({ me: 0, snap: { players: [{ hand: ["%s__X-1", "%s__X-2"] }] } }), viewer = () => 0, NAMES = [], currentSnap = () => null;
""" % ((n,) * 5) + (WEB / "board.js").read_text(encoding="utf-8") + (WEB / "gesture.js").read_text(encoding="utf-8") + """
CARDS["hBP01-001"] = { name: "甲", type: "holomem", level: "debut", colors: [], hasImg: true };
const hit = [{ kind: "hit", p: 1, uid: 5, n: "hBP01-001", t: "−50", left: 60, say: "" }, { kind: "life", p: 1, t: "生命 −1（剩 4）", say: "" }];
const act = actionHtml({ do: "攻擊", from: [{ n: "hBP01-001", uid: 2, p: 0, at: "中心" }], to: { n: "hBP01-001", uid: 5, p: 1, at: "中心" }, note: "" }, 0, "整句", hit);
const lines = ["後台第 2 位的「Debut 甲（hBP01-001）」 Bloom 成「Debut 甲（hBP01-001）」", "把「卡」付給「Debut 甲（hBP01-001）」", "用 SP 推し技能", "讓「不認得」上場"].map(lineHtml).map((h) => [h.includes('class="ico'), h.split('class="ac"').length - 1, (/<small>(.*?)<.small>/.exec(h) || ["", ""])[1]]);
console.log(JSON.stringify({ lines, known: Object.keys(DO_ICON), act, old: actionHtml(undefined, 0, "舊的"), words: cardText("中心的「Debut 甲（hBP01-001）」用「卡」，再「不認得」"), keys: Object.keys(CARDS), css, face: cardFace("%s__X-2"), label: cardLabel("%s__X-2"), plain: cardFace("%s"),
  put: gesture(["to_deck_bottom", "%s"], { options: [{ action: ["to_deck_bottom", "%s"] }] }) }));
""" % ((n,) * 5)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.js"
            f.write_text(code, encoding="utf-8")
            r = subprocess.run([NODE, str(f)], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["keys"], [n, "hBP01-001"])  # 收錄卡片一種卡只列一次
        target = out["act"].split("→")[1]
        self.assertIn("<em>−50</em>", target)
        self.assertIn("P2中心<br>剩 60", target)
        self.assertNotIn("<em>", out["act"].split("→")[0])
        self.assertRegex(out["act"], r'aria-label="生命".*−1（剩 4）')
        self.assertIn('aria-label="攻擊"', out["act"])
        self.assertEqual(out["lines"], [[True, 2, "後台 2"], [True, 2, ""], [True, 0, ""], [False, 0, ""]])
        self.assertEqual(set(DO_TEXT) - set(out["known"]), set())
        self.assertEqual(out["old"], "舊的")
        self.assertEqual(out["words"].count('class="ac"'), 2)
        self.assertIn("「不認得」", out["words"])
        self.assertIn(f".ci-{n}__X-2{{background-image:url(/art/2)}}", out["css"][0])
        self.assertIn(f"ci-{n}__X-2", out["face"])
        self.assertIn(f'ci-{n} "', out["plain"])
        self.assertNotIn("__", out["label"])
        self.assertEqual(out["put"], {"src": f"h:{n}", "dst": "deck", "tap": True})


if __name__ == "__main__":
    unittest.main()
