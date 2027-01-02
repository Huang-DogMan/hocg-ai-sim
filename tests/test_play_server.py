"""對打伺服器（holotcg/app.py）：事後補分析、收錄卡片的資料。"""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401

from holotcg import app

NAME = "human_20261225_000000_seed1.json"


class AnalyzeLaterTest(unittest.TestCase):
    """打完沒分析的對局，之後在大廳也能補。"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        for m in (mock.patch.object(app, "REPLAYS", self.dir), mock.patch.object(app, "has_model", lambda: True)):
            m.start()
            self.addCleanup(m.stop)

    def save(self, name=NAME, result=("win", 0)):
        (self.dir / name).write_text(json.dumps({"result": result, "human_seat": 0, "players": ["我方（甲）", "敵方 教練（乙）"], "actions": [], "decks": [{"oshi": "a"}, {"oshi": "b"}]}), encoding="utf-8")
        (self.dir / name).with_suffix(".html").write_text("x", encoding="utf-8")

    def run_analysis(self, name):
        s = app.Server()
        with mock.patch.object(app, "analyze_record", return_value={"ok": 1}) as work, mock.patch.object(app, "write_html") as html, \
                mock.patch.object(app.threading, "Thread", lambda target, daemon: mock.Mock(start=target)):
            s.analyze(name)
        return s, work, html

    def test_an_old_game_can_be_analysed_without_playing_it_again(self):
        self.save()
        s, work, html = self.run_analysis(NAME)
        self.assertEqual(work.call_args.kwargs["players"], (0,))
        self.assertEqual((s.analysis["status"], s.analysis["record"]), ("done", NAME))
        self.assertEqual(html.call_args.args[1], self.dir / "human_20261225_000000_seed1.analysis.html")

    def test_delete_a_game_with_its_replay_and_review(self):
        other = "human_20261225_000002_seed3.json"
        for name in (NAME, other):
            self.save(name)
            for suffix in (".analysis.json", ".analysis.html"):
                (self.dir / name).with_suffix(suffix).write_text("{}", encoding="utf-8")
        s = app.Server()
        s.game = mock.Mock(path=self.dir / NAME)
        s.analysis = {"status": "running", "file": None, "progress": "", "record": NAME}
        self.assertRaises(ValueError, s.delete, NAME)  # 正在分析
        s.analysis["status"] = "done"
        s.delete(NAME)
        self.assertEqual({f.name.split(".")[0] for f in self.dir.iterdir()}, {other.split(".")[0]})
        self.assertEqual(len(list(self.dir.iterdir())), 4)
        self.assertEqual((s.game, s.analysis["record"]), (None, None))
        self.assertRaises(ValueError, s.delete, NAME)

    def test_delete_all_keeps_the_unfinished_game_and_other_files(self):
        """全部刪除：打完的連重播、覆盤都刪，清單沒列出來的也算；沒打完的那場和不是對局的檔案留著。"""
        unfinished = "human_20261226_000000_seed9.json"
        for i in range(15):
            self.save(f"human_20261225_0000{i:02}_seed{i}.json")
        (self.dir / "human_20261225_000003_seed3.analysis.json").write_text("{}", encoding="utf-8")
        (self.dir / "human_20261225_000003_seed3.analysis.html").write_text("x", encoding="utf-8")
        (self.dir / "human_20261225_000050_seed50.json").write_text(json.dumps({"result": ["win", 0]}), encoding="utf-8")  # 太舊、清單列不出來的
        self.save(unfinished, None)
        for other in ("note.json", "watch.html", "human_20261225_000051_seed51.json"):  # 最後一個讀不懂
            (self.dir / other).write_text("{", encoding="utf-8")
        s = app.Server()
        s.game = game = mock.Mock(path=self.dir / unfinished)
        self.assertEqual((len(app.history()), app.finished_count()), (12, 16))
        s.analysis = {"status": "running", "file": None, "progress": "", "record": "human_20261225_000003_seed3.json"}
        self.assertRaises(ValueError, s.delete_all)  # 正在分析
        self.assertEqual(app.finished_count(), 16)
        s.analysis["status"] = "done"
        s.delete_all()
        self.assertEqual({f.name for f in self.dir.iterdir()}, {unfinished, unfinished.replace(".json", ".html"), "note.json", "watch.html", "human_20261225_000051_seed51.json"})
        self.assertIs(s.game, game)
        self.assertEqual((s.analysis["record"], app.history(), app.finished_count()), (None, [], 0))

    def test_delete_all_closes_the_finished_game_on_the_table(self):
        self.save()
        s = app.Server()
        s.game = mock.Mock(path=self.dir / NAME)
        s.delete_all()
        self.assertIsNone(s.game)
        s.delete_all()  # 沒有紀錄也不會出錯

    def test_only_finished_games_can_be_deleted(self):
        self.save("human_20261225_000001_seed2.json", None)
        (self.dir / "note.json").write_text("{}", encoding="utf-8")
        for bad in ("human_20261225_000001_seed2.json", "note.json", "../CLAUDE.md", "", "human_20261225_000001_seed2.html"):
            self.assertRaises(ValueError, app.Server().delete, bad)
        self.assertEqual(len(list(self.dir.iterdir())), 3)

    def test_only_finished_games_in_the_folder(self):
        self.save("human_20261225_000001_seed2.json", None)
        for bad in ("human_20261225_000001_seed2.json", "../CLAUDE.md", "human_nothing.json", ""):
            with self.assertRaises(ValueError):
                self.run_analysis(bad)

    def test_new_game_keeps_the_running_analysis(self):
        s = app.Server()
        s.analysis = {"status": "running", "file": None, "progress": "3/9 步", "record": NAME}
        with mock.patch.object(app, "HumanGame"):
            s.new({"deck": "kaela", "ai_deck": "kaela"})
        self.assertEqual(s.analysis["status"], "running")

    def test_the_default_is_the_newest_winner(self):
        """大廳每種推し預設放最新的冠軍牌組，考試用的不算。"""
        from holotcg.training_decks import code_of, group_of, groups, results, training_decks
        for k, deck_info in app.Server().options()["decks"].items():
            wins = [r["date"] for r in (results()[code_of(training_decks()[x])] for x in groups()[group_of(k)]) if r["rank"] == 1]
            self.assertEqual((deck_info["rank"], deck_info["date"]), (1, max(wins)), k)

    def test_every_oshi_can_be_chosen(self):
        """每種推し放最新的冠軍牌組，近期常入賞的在前。"""
        decks = app.Server().options()["decks"]
        codes = {app.group_of(k): d["code"] for k, d in decks.items()}
        self.assertEqual((next(iter(codes)), codes["azki"]), ("mela", "2C49KN"))
        self.assertEqual({app.group_of(k) for k in decks}, set(app.groups()))
        for k, d in decks.items():
            self.assertEqual(sum(d["main"].values()), 50, k)
            self.assertEqual(d["rank"], 1, k)  # 預設都用冠軍牌組

    def test_other_lists_of_the_same_oshi(self):
        """同推し的其他入賞牌組也能選：只列 AI 練過的，不列考試用的；選了真的用那副打。"""
        v = app.variants()
        self.assertEqual(set(v), set(app.Server().options()["decks"]))
        lists = app.training_decks()
        for base, rows in v.items():
            self.assertTrue(rows, base)
            for k, d in rows.items():
                self.assertFalse(lists[k]["exam"], k)
                self.assertGreater(d["diff"], 0)
                self.assertRegex(d["date"], r"^2026/\d+/\d+$")
                self.assertGreaterEqual(d["rank"], 1)  # 只收有入賞的
                self.assertIn(d["code"], k)
                self.assertTrue(d["title"] and d["code"] not in d["title"], k)
        self.assertEqual(app.same_cheers({"hY05-008": 12, "hY05-001": 8}), {"hY05-001": 20})  # 同內容的吶喊不算差別
        base = app.newest("kaela")
        s, (k, d) = app.Server(), next(iter(v[base].items()))
        s.new({"deck": k, "ai_deck": base, "ai": "random"})
        self.assertEqual(dict(s.game.decks[0].main), d["main"])

    def test_watching_two_ais_is_not_a_game_of_mine(self):
        """看 AI 對打：做成重播，不算對局紀錄。"""
        s = app.Server()
        keys = list(s.options()["decks"])
        with mock.patch.object(app, "has_model", lambda: False):
            f = s.watch({"deck": keys[0], "ai_deck": keys[-1]})
        self.assertIn("自動播放", (self.dir / f).read_text(encoding="utf-8"))
        self.assertIsNone(s.game)
        self.assertEqual([x.name for x in self.dir.iterdir()], [f])
        self.assertEqual(app.history(), [])

    def test_history_names_the_record(self):
        self.save()
        self.assertEqual([(r["record"], r["review"]) for r in app.history()], [(NAME, None)])


class ListOrder(unittest.TestCase):
    def test_page_sorts_lists_by_rank(self):
        """名次好的在前。代碼全是數字的（わため的 100228），JavaScript 會自動排到最前面，所以網頁要自己排。"""
        node = shutil.which("node")
        if not node:
            self.skipTest("沒有 Node.js")
        page, v = app.TEMPLATE.read_text(encoding="utf-8"), app.variants()
        base = next(b for b, rows in v.items() if "100228" in rows)
        order = page[page.index("function familyOf("):page.index("// 同一種推し的入賞牌組")]
        rows = {k: {"rank": d["rank"], "diff": d["diff"]} for k, d in v[base].items()}
        js = f"const VARIANTS = {json.dumps({base: rows})}; {order}; console.log(JSON.stringify(familyOf({json.dumps(base)})));"
        out = json.loads(subprocess.run([node, "-e", js], capture_output=True, encoding="utf-8", timeout=30, check=True).stdout)
        self.assertEqual(out[0], base)
        got = [(rows[k]["rank"], rows[k]["diff"]) for k in out[1:]]
        self.assertEqual(got, sorted(got))
        self.assertEqual(len(got), len(rows))


class BookTest(unittest.TestCase):
    def test_every_card_of_every_list_is_on_the_page(self):
        """牌組頁要查得到每張卡，合併後的吶喊卡號也要（大神ミオ的牌組少了 hY02-001，「換牌組」按了沒反應）。"""
        have = set(app.all_cards())
        lists = dict(app.Server().options()["decks"])
        for v in app.variants().values():
            lists.update(v)
        for k, d in lists.items():
            self.assertLessEqual({*d["oshi"], *d["main"], *d["cheer"]}, have, k)

    def test_every_card_of_every_family_is_on_the_page(self):
        cards = app.all_cards()
        fs = app.families()
        self.assertEqual(len(fs), 13)
        for f in fs:
            self.assertLessEqual(set(f["cards"]) | {f["oshi"]}, set(cards))
            self.assertLessEqual(max(f["cards"].values()), f["lists"])

    def test_family_counts_only_the_lists_you_can_pick(self):
        """「幾副裡幾副有放」的副數，要和選牌組、複製時列出的副數一樣。"""
        lists = {f["key"]: f["lists"] for f in app.families()}
        for base, rows in app.variants().items():
            self.assertEqual(lists[app.group_of(base)], 1 + len(rows), base)


if __name__ == "__main__":
    unittest.main()
