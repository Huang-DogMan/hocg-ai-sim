"""匯出、匯入對局紀錄（holotcg/backup.py）。匯入的檔案可能是別人給的，不能相信內容。"""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers  # noqa: F401

from holotcg import app, backup, human
from holotcg.analysis import analyze_record
from holotcg.cards import training_decks

NAME = "human_20260101_120000_seed1.json"


def finished() -> dict:
    a, b = list(training_decks())[:2]
    with tempfile.TemporaryDirectory() as d, mock.patch.object(human, "write_html"):
        g = human.HumanGame(0, (a, 0), (b, 0), "random", 1, d)
        while not g.st.over:
            g.act(next(i for i, o in enumerate(g.st.pending.options) if o.kind != human.HIDDEN_KIND))
        return json.loads(json.dumps(g.record()))


class BackupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rec = finished()
        n = len(cls.rec["actions"]) + 1
        cls.an = {**analyze_record({**cls.rec, "actions": []}, 0, 0), "curve": [[i, 0.5, 0.4, 0.6] for i in range(n)]}

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.a, self.b = Path(d.name) / "a", Path(d.name) / "b"
        self.a.mkdir()

    def put(self, name=NAME, rec=None, an=None):
        (self.a / name).write_text(json.dumps(rec or self.rec), encoding="utf-8")
        if an:
            (self.a / name).with_suffix(".analysis.json").write_text(json.dumps(an), encoding="utf-8")

    def pack(self, rec=..., name=NAME, **kw):
        return {"kind": backup.KIND, "version": 1, "games": {name: {"record": self.rec if rec is ... else rec, **kw}}}

    def test_everything_comes_back(self):
        self.put(an=self.an)
        self.put("human_20260102_120000_seed2.json")
        self.put("human_20260103_120000_seed3.json", {**self.rec, "result": None})  # 沒打完的不匯出
        data = json.loads(json.dumps(backup.export(self.a)))
        self.assertEqual(len(data["games"]), 2)
        got = backup.load(self.b, data)
        self.assertEqual((len(got["added"]), got["reviews"], got["skipped"], got["bad"]), (2, [NAME], 0, 0))
        self.assertEqual(backup.export(self.b), data)
        again = backup.load(self.b, data)  # 再匯入一次：都有了
        self.assertEqual((again["added"], again["reviews"], again["skipped"]), ([], [], 2))

    def test_one_game_with_its_review(self):
        """只匯出一場：格式和全部匯出相同，分析過的連分析一起，匯入後和原本一樣。"""
        other = "human_20260102_120000_seed2.json"
        self.put(an=self.an)
        self.put(other)
        data = json.loads(json.dumps(backup.export(self.a, NAME)))
        self.assertEqual(data, self.pack(analysis=self.an))
        self.assertEqual(backup.export(self.a, other), self.pack(name=other))  # 沒分析過的
        got = backup.load(self.b, data)
        self.assertEqual((got["added"], got["reviews"], got["bad"]), ([NAME], [NAME], 0))
        self.assertEqual(backup.export(self.b), data)

    def test_one_game_refuses_other_names(self):
        """沒有這場、沒打完、不是紀錄的檔名、想跑出紀錄資料夾：都不給，也不會變成匯出全部。"""
        unfinished = "human_20260103_120000_seed3.json"
        self.put(an=self.an)
        self.put(unfinished, {**self.rec, "result": None})
        self.b.mkdir()
        (self.b / NAME).write_text(json.dumps(self.rec), encoding="utf-8")
        bad = ("human_20260109_120000_seed9.json", unfinished, f"../b/{NAME}", f"..\\b\\{NAME}", str(self.b / NAME), f"./{NAME}", NAME + "\n",
               NAME.replace(".json", ".analysis.json"), NAME.replace(".json", ""), "", None, 1, [NAME])
        with mock.patch.object(app, "REPLAYS", self.a):
            for name in bad:
                with self.assertRaises(ValueError, msg=repr(name)):
                    app.Server().post("/api/export", {"record": name})
            self.assertEqual(list(app.Server().post("/api/export", {"record": NAME})["games"]), [NAME])
            self.assertEqual(list(app.Server().post("/api/export", {})["games"]), [NAME])
        with mock.patch.object(backup, "_read") as read:  # 檔名不對的連讀都不讀
            for name in bad[2:]:
                with self.assertRaises(ValueError):
                    backup.export(self.a, name if isinstance(name, str) else str(name))
            read.assert_not_called()

    def test_existing_games_are_never_overwritten(self):
        self.put()
        other = {**copy.deepcopy(self.rec), "players": ["我方（別場）", "敵方（別場）"]}
        got = backup.load(self.a, self.pack(other, analysis=self.an))
        self.assertEqual((got["added"], got["reviews"], got["skipped"]), ([], [], 1))  # 不同場的分析也不能補上去
        self.assertEqual(json.loads((self.a / NAME).read_text(encoding="utf-8")), self.rec)
        self.assertEqual(backup.load(self.a, self.pack(analysis=self.an))["reviews"], [NAME])  # 同一場：補分析

    def test_bad_files_are_refused(self):
        r = self.rec
        for rec in ({}, [], "x", {**r, "players": ["<img src=x onerror=alert(1)>", "b"]}, {**r, "players": ["a"]}, {**r, "human_seat": "0"}, {**r, "result": ["win", 1 - r["result"][1]]},
                    {**r, "result": None}, {**r, "actions": r["actions"][:-3]}, {**r, "actions": [[0, ["nothing"]]]}, {**r, "decks": [{"oshi": "x"}] * 2}, {**r, "extra": {"a\"b": 1}}):
            got = backup.load(self.b, self.pack(rec))
            self.assertEqual((got["added"], got["bad"]), ([], 1), rec if len(str(rec)) < 200 else "")
        for name in ("../x.json", "human_20260101_120000_seed1.analysis.json", "human_20260101_120000_seed1.json.html", "C:\\x.json", NAME + "\n"):
            self.assertEqual(backup.load(self.b, self.pack(name=name))["bad"], 1)
        self.assertEqual(list(self.b.iterdir()), [])
        for data in ([], {}, {"kind": "x", "games": {}}, {"kind": backup.KIND, "version": 2, "games": {}}, {"kind": backup.KIND, "version": 1, "games": []}):
            with self.assertRaises(ValueError):
                backup.load(self.b, data)

    def test_bad_review_does_not_lose_the_game(self):
        for an in ({"curve": []}, {**self.an, "decisions": {"0": "<b>"}}, {**self.an, "decisions": {"0": {}}}, [1]):
            got = backup.load(self.b, self.pack(analysis=an))
            self.assertEqual((got["added"], got["reviews"]), ([NAME], []))
            (self.b / NAME).unlink()

    def test_page_lists_imported_games(self):
        with mock.patch.object(app, "REPLAYS", self.b):
            got = app.Server().post("/api/import", self.pack(analysis=self.an))
            self.assertEqual(got, {"added": 1, "reviews": 1, "skipped": 0, "bad": 0})
            row = app.history()[0]
            self.assertEqual((row["record"], bool(row["review"]), bool(row["replay"])), (NAME, True, True))
            self.assertEqual(len(app.Server().post("/api/export", {})["games"]), 1)


if __name__ == "__main__":
    unittest.main()
