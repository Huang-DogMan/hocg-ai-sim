"""瀏覽器版（tools/build_site.py、holotcg/web_worker.py、parallel.py）：和本機版同一份邏輯，提示分開算答案也一樣。"""

import gzip
import http.client
import threading
import asyncio
import json
import pickle
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import LIZ_1, RED, SHIORI_D, make_state, small_net

from holotcg import advice, app, card_art, card_images, parallel, web_worker
from holotcg.agents import make_ai
from holotcg.cards import training_decks
from holotcg.determinize import determinize
from holotcg.engine import apply, new_game
from holotcg.play import deck
from holotcg.state import Action
from holotcg.view import observe

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_site  # noqa: E402


async def here(data: bytes) -> bytes:
    """代替別的 Worker：一樣只收送 bytes。"""
    await asyncio.sleep(0)
    return parallel.work(data)


def _frame(rec, i, decisions, curve, players, quick):
    return {"i": i, "value": {"rate": 0.5, "lo": 0.4, "hi": 0.6}}


class QuickReviewTest(unittest.TestCase):
    @unittest.skipUnless(advice.has_model(), "沒有模型")
    def test_only_the_other_options_lose_their_question_mark(self):
        """瀏覽器版省略的只有「每個選項打到分出勝負」；推薦、複查、差在哪、曲線都和本機版相同。"""
        from holotcg.analysis import analyze_frame, recheck_steps, state_at, worth_analyzing
        from holotcg.human import HumanGame
        with tempfile.TemporaryDirectory() as d:
            a, b = list(training_decks())[:2]
            g = HumanGame(0, (a, 0), (b, 0), "policy", 3, d)
            while not g.st.over and g.st.turn < 6:
                g.act(next(i for i, o in enumerate(g.st.pending.options) if o.kind != advice.HIDDEN_KIND))
            rec = g.record()
        at = [i for i, (p, _) in enumerate(rec["actions"]) if p == 0 and worth_analyzing(state_at(rec, i)) and state_at(rec, i).pending.kind == "main"]
        checked = 0
        for n, i in enumerate(reversed(at)):  # 至少 6 步，而且要碰到需要複查的（哪一步會有，看模型）
            if n >= 6 and checked:
                break
            x, y = analyze_frame(rec, i, 1, 2, (0,)), analyze_frame(rec, i, 1, 2, (0,), quick=True)
            if "todo" in y:
                checked += 1
                y["check"] = asyncio.run(parallel.finish(recheck_steps(*y.pop("todo")), here, 1))
            strip = lambda r: {**r, "options": [(o["action"], o["text"]) for o in r["options"]]}  # noqa: E731
            self.assertEqual(strip(x), strip(y))
            self.assertEqual([o["rate"] for o in y["options"]], y["advice"]["rates"])
        self.assertGreater(checked, 0)


@unittest.skipUnless(advice.has_model(), "沒有模型")
class ParallelTest(unittest.TestCase):
    def test_merge_keeps_the_order(self):
        """第 j 個模擬是第 j % 選項數 個選項；分給 j % 份數 的那一份。"""
        for options, per, n in ((3, 5, 1), (3, 5, 4), (4, 6, 2), (2, 4, 7)):
            parts = []
            for k in range(n):
                mine = [j for j in range(options * per) if j % n == k]
                parts.append(([[j for j in mine if j % options == i] for i in range(options)], mine))
            out, paths = parallel.merge(parts, options, per)
            self.assertEqual(out, [list(range(i, options * per, options)) for i in range(options)])
            self.assertEqual(paths, list(range(options * per)))

    def test_split_hints_give_the_same_answer(self):
        """每批模擬分開算再合起來，和一次算完相同；也走過「快贏了，另外找致勝走法」那一段。
        分好幾份時會有小數最後幾位的誤差，兩位一樣的成員同分時可能換成另一位，模擬的結果就不同。
        這裡先把分數四捨五入，讓同分的一律選同一個，才看得出分開算本身對不對。"""
        from holotcg import coach
        real = coach.pick
        patch = mock.patch.object(coach, "pick", lambda scores, n: real(scores.astype("float64").round(4), n))
        patch.start()
        self.addCleanup(patch.stop)
        a, b = list(training_decks())[:2]
        state, ai, seen, near = new_game(deck(a), deck(b), 5), make_ai("policy", 1), 0, 0
        from holotcg.coach import near_end
        while not state.over:
            p = state.pending.player
            end = near_end(state, p)
            if state.pending.kind == "main" and len(state.pending.options) > 2 and (near < 2 if end else seen < 3):
                seen, near = seen + 1, near + end
                want = advice.advise(state, p, seen, 48)
                for n in (1, 3, 7):
                    got = asyncio.run(parallel.finish(advice.advise_steps(state, p, seen, 48), here, n))
                    if n == 1:
                        self.assertEqual(got, want)
                    self.assertLess(want["rates"][want["best"]] - want["rates"][got["best"]], 1e-4)
                    for x, y in zip(got["rates"], want["rates"], strict=True):
                        self.assertAlmostEqual(x, y, delta=1e-4)
            apply(state, Action.from_json(ai.choose(observe(state, p))))
        self.assertGreater(near, 0)


class SplitSearchTest(unittest.TestCase):
    """找這回合就能贏的走法（coach.find_win）也分給每個 Worker，不然快分出勝負時提示最慢。"""

    def setUp(self):
        me = {"center": {"card": LIZ_1, "cheers": [RED]}, "back": [SHIORI_D], "deck": [SHIORI_D] * 9, "cheer_deck": [RED] * 5}
        foe = {"center": {"card": SHIORI_D, "damage": 100}, "back": [SHIORI_D], "life": 1, "deck": [SHIORI_D] * 9, "cheer_deck": [RED] * 5}
        self.win, self.safe = make_state(me, foe), make_state(me, {**foe, "life": 3})
        for patch in (mock.patch.object(advice, "coach", small_net),
                      mock.patch.object(advice, "determinize", lambda state, player, rng, guess_deck: determinize(state, player, rng))):
            patch.start()
            self.addCleanup(patch.stop)

    def search(self, state, share_count, share_size=None, stop_after=None):
        sent, most = [], [0, 0]

        async def run(data):
            most[0] += 1
            most[1] = max(most)
            sent.append(pickle.loads(data).args)
            out = await here(data)
            most[0] -= 1
            return out

        def steps():
            return (yield advice.Job("find_win", state, 0, 4))
        got = asyncio.run(parallel.finish(steps(), run, share_count, share_size, stop_after and (lambda: len(sent) >= stop_after)))
        return got, [(job.kind, share) for job, share in sent], most[1]

    def test_every_worker_gets_a_share_and_the_answer_is_the_same(self):
        want = advice.Job("find_win", self.win, 0, 4).run()
        self.assertEqual(want[-1][1].kind, "arts")
        for n in (1, 3, 6):
            got, sent, most = self.search(self.win, n)
            self.assertEqual(got, want)
            self.assertEqual(sent, [(kind, (k, n)) for kind in ("winning_paths", "evaluate") for k in range(n)])
            self.assertEqual(most, n)

    def test_no_win_is_none(self):
        self.assertIsNone(advice.Job("find_win", self.safe, 0, 4).run())
        got, sent, _ = self.search(self.safe, 3)
        self.assertIsNone(got)
        self.assertEqual({kind for kind, _ in sent}, {"winning_paths"})

    def test_phone_can_stop_in_the_middle(self):
        """手機切成小份，人往下走了就不再送。"""
        self.assertEqual(self.search(self.win, 1, 32)[0], self.search(self.win, 1)[0])
        got, sent, most = self.search(self.win, 1, 32, stop_after=2)
        self.assertEqual((got, sent, most), (None, [("winning_paths", (0, 3)), ("winning_paths", (1, 3))], 1))


class StopHintTest(unittest.TestCase):
    """手機只有一個 Worker：提示切成小份一份一份送，人已經往下走就不再送，下一個提示才不用等。"""

    def run_steps(self, share_count, share_size, stop_after=None, rounds=2, options=3, samples=40):
        sent, busy, most = [], [0], [0]

        async def run(data):
            busy[0] += 1
            most[0] = max(most[0], busy[0])
            k, n = pickle.loads(data).args[1]
            sent.append((k, n))
            await asyncio.sleep(0)
            busy[0] -= 1
            return pickle.dumps(([[float(j) for j in range(options * samples) if j % n == k and j % options == i] for i in range(options)], None))
        done = []

        def steps():
            for _ in range(rounds):
                done.append((yield advice.Job("evaluate", None, 0, 1, list(range(options)), samples)))
            return "ok"
        got = asyncio.run(parallel.finish(steps(), run, share_count, share_size, stop_after and (lambda: len(sent) >= stop_after)))
        return got, sent, most[0], done

    def test_small_shares_go_one_at_a_time_and_give_the_same_rates(self):
        got, sent, most, done = self.run_steps(1, 32)
        self.assertEqual((got, sent, most), ("ok", [(k, 4) for k in range(4)] * 2, 1))
        self.assertEqual(done[0], [[float(j) for j in range(i, 120, 3)] for i in range(3)])

    def test_desktop_shares_are_as_before(self):
        """桌機：每個 Worker 一份，一次全部送出。"""
        self.assertEqual(self.run_steps(6, None)[1:3], ([(k, 6) for k in range(6)] * 2, 6))

    def test_nothing_more_is_sent_once_the_player_moved_on(self):
        for count, size, stop, sent in ((1, 32, 1, 1), (1, 32, 4, 4), (6, None, 6, 6), (2, 10, 3, 4)):
            got = self.run_steps(count, size, stop)
            self.assertIsNone(got[0])
            self.assertLessEqual(len(got[1]), sent)


@unittest.skipUnless(shutil.which("node"), "沒有安裝 node")
class LoadRetryTest(unittest.TestCase):
    """site.js：檔案沒抓到就換一個新的 Worker 重新載入，幾次都不行才顯示「打不開」。"""

    def run_page(self, script: str) -> dict:
        src = (Path(app.__file__).parent / "web" / "site" / "site.js").read_text(encoding="utf-8")
        js = """
          const workers = [], waits = [], timers = [];
          class Worker { constructor() { workers.push(this); this.sent = []; this.ended = false; } postMessage(m) { this.sent.push(m.path); this.ids = [...(this.ids || []), m.id]; } terminate() { this.ended = true; } }
          const node = () => ({ style: {}, isConnected: true, shown: "ring", setAttribute() {}, animate() {}, append() {}, replaceChildren(...x) { this.kids = x; this.shown = x[0] === made[1] ? "ring" : x.map((e) => e.textContent).join(" "); }, focus() { this.focused = true; }, remove() { this.isConnected = false; this.shown = ""; } });
          const made = [], document = { createElement: () => { const n = node(); made.push(n); return n; }, documentElement: node(), addEventListener() {} };
          const location = { href: "http://x/" }, window = { fetch() {} };
          const setTimeout = (go, ms) => { waits.push(ms); timers.push(go); }, tick = () => timers.shift()();
          const last = () => workers[workers.length - 1], button = () => made[0].kids.find((e) => e.onclick);
          """ + src + """
          (async () => { const out = {}; """ + script + """
            console.log(JSON.stringify({ ...out, workers: workers.length, open: workers.filter((w) => !w.ended).length, waits, shown: made[0].shown })); })();"""
        got = subprocess.run(["node", "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_a_failed_download_is_tried_again_and_the_request_is_not_lost(self):
        got = self.run_page("""const asked = window.fetch("/api/state");
          last().onmessage({ data: { failed: "Failed to fetch" } });
          out.meanwhile = made[0].shown; tick();
          last().onmessage({ data: { ready: true } });
          out.sent = last().sent;
          last().onmessage({ data: { id: last().ids[0], text: "ok" } });
          out.answer = await (await asked).text();""")
        self.assertEqual((got["meanwhile"], got["sent"], got["answer"]), ("ring", ["/api/state"], "ok"))
        self.assertEqual((got["workers"], got["open"], got["shown"]), (2, 1, ""))

    def test_it_gives_up_after_two_more_tries(self):
        got = self.run_page("""last().onerror({ message: "" }); tick();
          last().onmessage({ data: { failed: "b" } }); tick();
          last().onmessage({ data: { failed: "Failed to fetch" } });""")
        self.assertEqual((got["workers"], got["open"], len(got["waits"])), (3, 0, 2))
        self.assertLess(got["waits"][0], got["waits"][1])
        self.assertIn("打不開", got["shown"])

    def test_the_button_starts_over_without_reloading_the_page(self):
        """「再試一次」：重試的次數重新算，網頁問到一半的事也還在，打開後照樣有答案。連按兩下只算一次。"""
        got = self.run_page("""const asked = window.fetch("/api/state"), stop = () => last().onmessage({ data: { failed: "Failed to fetch" } });
          stop(); tick(); stop(); tick(); stop();
          const b = button(); out.text = b.textContent; out.focused = b.focused;
          const later = window.fetch("/api/history");
          b.onclick(); if (b.onclick) b.onclick(); out.again = made[0].shown; out.after = workers.length;
          stop(); tick(); stop(); tick(); out.more = made[0].shown;
          last().onmessage({ data: { ready: true } });
          out.sent = last().sent;
          for (const id of last().ids) last().onmessage({ data: { id, text: `ok${id}` } });
          out.answers = [await (await asked).text(), await (await later).text()];""")
        self.assertEqual((got["text"], got["focused"], got["again"], got["after"], got["more"]), ("再試一次", True, "ring", 4, "ring"))
        self.assertEqual((got["sent"], got["answers"]), (["/api/state", "/api/history"], ["ok1", "ok2"]))
        self.assertEqual((got["workers"], got["open"], got["shown"]), (6, 1, ""))

    def test_an_unsupported_browser_is_told_at_once(self):
        """瀏覽器看不懂程式：再試也一樣，不重試，也不給按鈕。"""
        for how in ('last().onerror({ message: "Uncaught SyntaxError: Unexpected token" })', 'last().onmessage({ data: { failed: "bad wasm", final: true } })'):
            got = self.run_page("""const asked = window.fetch("/api/state").catch(() => "no"); %s; out.answer = await asked; out.button = !!button();""" % how)
            self.assertEqual((got["workers"], got["waits"], got["button"], got["answer"]), (1, [], False, "no"))
            self.assertIn("打不開", got["shown"])

    def test_one_failure_is_counted_once_and_old_workers_are_ignored(self):
        """同一次失敗可能同時有 onerror 和 failed；已經換掉的 Worker 說什麼都不算。"""
        got = self.run_page("""const old = last();
          old.onerror({ message: "x" }); old.onmessage({ data: { failed: "x" } }); tick();
          old.onmessage({ data: { failed: "x" } }); old.onmessage({ data: { ready: true } });""")
        self.assertEqual((got["workers"], got["waits"].__len__(), got["shown"]), (2, 1, "ring"))

    def load(self, pyodide: str) -> str:
        """game.mjs 的 python()，loadPyodide 換成假的。回傳 "ok" 或錯誤；一直沒有結果是 "hang"。"""
        src = (Path(app.__file__).parent / "web" / "site" / "game.mjs").read_text(encoding="utf-8")
        js = """const ROOT = "", fetch = async () => ({ ok: true, arrayBuffer: async () => 0 });
          WebAssembly.instantiateStreaming = async () => { throw new Error("Failed to fetch"); };
          const has = (numpy) => ({ unpackArchive() {}, runPython(code) { if (code.includes("import numpy") && !numpy) throw new Error("No module named 'numpy'"); } });
          const loadPyodide = """ + pyodide + ";" + src[src.index("async function python()"):src.index("// ---- 幫忙算的 Worker")] + """
          Promise.race([python().then(() => "ok", (e) => e.message), new Promise((done) => setTimeout(done, 300, "hang"))]).then((x) => console.log(x));"""
        got = subprocess.run(["node", "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout.strip()

    def test_failures_pyodide_keeps_quiet_about_are_noticed(self):
        """Pyodide 抓不到 wasm 只印警告，然後永遠等下去；抓不到 numpy 也照樣說載入好了。兩種都要當成失敗，才會重試。"""
        quiet = "async () => { try { await WebAssembly.instantiateStreaming(); } catch {} await new Promise(() => {}); }"
        self.assertEqual(self.load(quiet), "Failed to fetch")
        self.assertIn("numpy", self.load("async () => has(false)"))
        self.assertEqual(self.load("async () => has(true)"), "ok")

    def test_a_crash_during_a_game_does_not_restart(self):
        """已經開始用了才壞掉：對局在那個 Worker 裡，重開會不見，所以照舊說明。"""
        got = self.run_page("""last().onmessage({ data: { ready: true } }); last().onerror({ message: "壞了" }); out.button = !!button();""")
        self.assertEqual((got["workers"], got["waits"], got["button"]), (1, [], False))
        self.assertIn("打不開", got["shown"])


@unittest.skipUnless(shutil.which("node"), "沒有安裝 node")
class HelperTeamTest(unittest.TestCase):
    """game.mjs 的 team()：幫忙算的 Worker 壞掉時，工作交給其他的，之後也不再分給它。"""

    def run_team(self, code):
        src = (Path(app.__file__).parent / "web" / "site" / "game.mjs").read_text(encoding="utf-8")
        js = """const all = [], waits = [], timers = [], setTimeout = (go, ms) => { waits.push(ms); timers.push(go); }, tick = () => timers.shift()();
          const last = () => all[all.length - 1], broken = { data: { broken: "載入失敗" } }, up = { data: { up: true } };
          class Worker { constructor() { this.got = []; all.push(this); } postMessage(m) { this.got.push(m); if (this.auto) this.reply(m); } terminate() { this.dead = true; }
            reply(m) { this.onmessage({ data: { id: m.id, out: m.data * 2 } }); } }
          """ + src[src.index("let jobs = 0;"):src.index("const CORES =")].replace("import.meta.url", '""') + """
          (async () => { const out = await (async () => {""" + code + """})(); console.log(JSON.stringify(out)); })();"""
        r = subprocess.run([shutil.which("node"), "-e", js], capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_helper_that_fails_to_load_is_replaced_by_the_others(self):
        for how in ('all[0].onmessage({ data: { broken: "載入失敗" } })', 'all[0].onerror({ message: "記憶體不夠" })'):
            got = self.run_team("""const t = team(3); const first = [1, 2, 3].map(t.run); all[1].auto = all[2].auto = true;
              for (const w of all.slice(1)) w.got.slice().forEach((m) => w.reply(m));
              %s; %s;
              const a = await Promise.all(first), n = all[0].got.length, b = await Promise.all([4, 5, 6].map(t.run));
              return [a, b, all[0].got.length - n, !!all[0].dead, !!all[1].dead];""" % (how, how))
            self.assertEqual(got, [[2, 4, 6], [8, 10, 12], 0, True, False])

    def test_several_helpers_that_fail_to_load(self):
        got = self.run_team("""const t = team(4), first = [1, 2].map(t.run); all[3].auto = true;
          for (const w of all.slice(0, 3)) w.onmessage({ data: { broken: "載入失敗" } });
          return await Promise.all(first);""")
        self.assertEqual(got, [2, 4])

    def test_a_job_that_breaks_helpers_stops(self):
        """工作本身會弄壞 Worker 時（例如記憶體不夠）：換一次還是壞就算失敗，不會一路弄壞全部。"""
        got = self.run_team("""const t = team(4), x = t.run(1).catch((e) => e.message);
          for (let k = 0; k < 4; k += 1) { const w = all.find((h) => !h.dead && h.got.length); if (w) w.onerror({ message: "記憶體不夠" }); }
          return [await x, all.filter((h) => h.dead).length];""")
        self.assertEqual(got, ["記憶體不夠", 2])

    def test_no_helper_left(self):
        got = self.run_team("""const t = team(1), x = t.run(1).catch((e) => e.message); all[0].onmessage({ data: { broken: "載入失敗" } });
          return [await x, await t.run(2).catch((e) => e.message)];""")
        self.assertEqual(got, ["載入失敗", "沒有可以計算的 Worker"])

    def test_the_only_helper_comes_back_after_a_failed_download(self):
        """手機只有一個：沒載入成功就在背後再試。等的時候馬上回答沒有提示，不擋出牌；載入好了才再分工作給它。"""
        for how in ("onmessage(broken)", 'onerror({ type: "error" })'):
            got = self.run_team("""const t = team(1), out = [t.state()], no = (e) => e.message; let x = t.run(1).catch(no);
              last().%s; await x; out.push(t.state()); await t.run(1).catch(no);
              tick(); out.push(all.length, t.state()); await t.run(1).catch(no); out.push(last().got.length);
              last().onmessage(up); last().auto = true; out.push(t.state(), await t.run(4)); return out;""" % how)
            self.assertEqual(got, ["ok", "later", 2, "later", 0, "ok", 8])

    def test_a_helper_that_never_loads_is_given_up(self):
        got = self.run_team("""const t = team(1); while (t.state() !== "gone" && all.length < 50) { last().onmessage(broken); if (timers.length) tick(); }
          return [all.length - 1 === waits.length, waits.length, waits.every((ms, i) => !i || ms > waits[i - 1]), all.every((w) => w.dead)];""")
        self.assertEqual(got, [True, 4, True, True])

    def test_the_others_do_the_work_while_one_is_loading_again(self):
        got = self.run_team("""const t = team(2), first = [1, 2].map(t.run); all[1].auto = true; all[1].reply(all[1].got[0]);
          all[0].onmessage(broken); const a = await Promise.all(first); tick(); const b = await t.run(3), n = last().got.length;
          last().onmessage(up); all[1].auto = false; [4, 5].forEach(t.run); return [a, b, n, last().got.length, t.state()];""")
        self.assertEqual(got, [[2, 4], 6, 0, 1, "ok"])

    def test_a_review_waits_for_its_helper(self):
        """覆盤分析不用馬上有答案：等它再載入；一直不行才算失敗。中途關掉就不再載入。"""
        got = self.run_team("""const t = team(1, true), x = t.run(1); last().onmessage(broken); const y = t.run(2); tick(); last().auto = true; last().onmessage(up);
          const a = await Promise.all([x, y]), u = team(1, true), z = u.run(1).catch((e) => e.message);
          while (u.state() !== "gone") { last().onmessage(broken); if (timers.length) tick(); }
          const v = team(1, true), q = v.run(1).catch((e) => e.message); last().onmessage(broken); v.stop(); const n = all.length; tick();
          return [a, await z, await q, all.length - n];""")
        self.assertEqual(got, [[2, 4], "載入失敗", "已經停止", 0])

    def test_a_helper_that_breaks_while_working_is_not_loaded_again(self):
        got = self.run_team("""const t = team(1), x = t.run(1).catch((e) => e.message); last().onmessage(up); last().onerror({ message: "" }); return [await x, waits.length, t.state()];""")
        self.assertEqual(got, ["計算中斷", 0, "gone"])


@unittest.skipUnless(advice.has_model(), "沒有模型")
class WorkerTest(unittest.TestCase):
    """網頁問 Worker 的每件事。"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        for m in (mock.patch.object(app, "REPLAYS"), mock.patch.object(app, "BROWSER"), mock.patch.object(app, "SERVER", app.Server()), mock.patch.object(card_art, "ONLINE"),
                  *(mock.patch.object(card_images, n) for n in ("art_uri", "data_uri", "table_css"))):
            m.start()
            self.addCleanup(m.stop)
        card_art._data.cache_clear()
        self.addCleanup(card_art._data.cache_clear)
        self.review, self.stopped = here, []
        self.boot()

    def boot(self, **more):
        web_worker.boot("http://x/", here, 3, str(self.dir), ["hBP01-104"], review=lambda: (self.review, lambda: self.stopped.append(1), 2), **more)

    def ask(self, path, **body):
        return json.loads(asyncio.run(web_worker.request(path, json.dumps(body))))

    def start(self):
        a, b = list(training_decks())[:2]
        return self.ask("/api/new", deck=a, ai_deck=b, ai="policy", seed=3, seat=0)["game"]

    def test_play_to_the_end_then_watch_the_replay(self):
        self.assertTrue(self.ask("/api/state")["setup"]["analyze"])
        g = self.start()
        while not g["result"]:
            g = self.ask("/api/act", i=g["decision"]["options"][0]["i"])["game"]
        (self.dir / g["replay"]).unlink()  # 只有紀錄會留著
        row = self.ask("/api/history")["games"][0]
        self.assertEqual((row["record"], row["replay"]), (g["record"], g["replay"]))
        self.assertIn("<html", self.ask("/replays/" + row["replay"])["html"])
        self.assertEqual(self.ask("/api/history")["total"], 1)
        self.ask("/api/delete-all")
        self.assertEqual((self.ask("/api/history")["total"], list(self.dir.glob("human_*.json"))), (0, []))

    def finished(self):
        """一場打完的對局：只留最後幾步是自己的選擇要分析，測試才快。"""
        g = self.start()
        while not g["result"]:
            g = self.ask("/api/act", i=g["decision"]["options"][-1]["i"])["game"]
        return g["record"]

    def analyze(self, name):
        async def go():
            first = json.loads(await web_worker.request("/api/analyze", json.dumps({"record": name})))
            again = json.loads(await web_worker.request("/api/analyze", json.dumps({"record": name})))  # 按兩次：不會重來
            mid = json.loads(await web_worker.request("/api/state"))  # 分析時照樣有回應
            await asyncio.gather(*web_worker.TASKS)
            return first, again, mid
        with mock.patch.object(web_worker, "analyze_frame", _frame):
            return asyncio.run(go())

    def test_review_in_the_background_and_after_reload(self):
        name = self.finished()
        for x in self.analyze(name):
            self.assertEqual((x["analysis"]["status"], x["analysis"]["record"]), ("running", name))
        an = self.ask("/api/state")["analysis"]
        self.assertEqual((an["status"], len(self.stopped)), ("done", 1))
        got = json.loads((self.dir / name).with_suffix(".analysis.json").read_text(encoding="utf-8"))
        n = len(json.loads((self.dir / name).read_text(encoding="utf-8"))["actions"]) + 1
        self.assertEqual([c[0] for c in got["curve"]], list(range(n)))  # 算的順序不同，結果照原本的順序
        (self.dir / an["file"]).unlink()  # 重新整理後只剩 .json
        self.boot()
        self.assertEqual(self.ask("/api/history")["games"][0]["review"], an["file"])
        self.assertIn("覆盤", self.ask("/replays/" + an["file"])["html"])

    def test_failed_review_can_be_tried_again(self):
        name = self.finished()

        async def broken(data):
            raise RuntimeError("壞了")
        self.review = broken
        with mock.patch.object(web_worker.traceback, "print_exc"):
            self.analyze(name)
        self.assertEqual((self.ask("/api/state")["analysis"]["status"], len(self.stopped)), ("error", 1))
        self.review = here
        self.analyze(name)
        self.assertEqual(self.ask("/api/state")["analysis"]["status"], "done")

    def test_review_workers_that_cannot_start(self):
        """分析用的 Worker 開不起來（記憶體不夠、被擋）：要算失敗，不能一直停在分析中、之後都不能再分析。"""
        name = self.finished()

        def refuse():
            raise RuntimeError("開不了 Worker")
        with mock.patch.object(web_worker, "REVIEW", refuse), mock.patch.object(web_worker.traceback, "print_exc"):
            self.analyze(name)
        self.assertEqual(self.ask("/api/state")["analysis"]["status"], "error")
        self.analyze(name)
        self.assertEqual(self.ask("/api/state")["analysis"]["status"], "done")

    def test_unfinished_game_goes_on_after_reload(self):
        g = self.start()
        g = self.ask("/api/act", i=g["decision"]["options"][0]["i"])["game"]
        app.SERVER.game = None
        self.boot()
        self.assertEqual(self.ask("/api/state")["game"]["log"], g["log"])

    def test_abandoned_game_does_not_come_back(self):
        """放棄沒打完的那場：重新整理後不會再出現，也不會換成更早以前蓋掉的那場；打完的對局不能動。"""
        self.start()
        first = app.SERVER.game.path
        done = first.with_name("human_20250101_000000_seed1.json")
        done.write_text(json.dumps({**json.loads(first.read_text(encoding="utf-8")), "result": ["win", 0]}), encoding="utf-8")
        old = first.with_name("human_20250102_000000_seed2.json")
        old.write_text(first.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertNotIn("game", self.ask("/api/abandon"))
        self.assertEqual([path.name for path in self.dir.glob("human_*.json")], [done.name])
        self.boot()
        self.assertNotIn("game", self.ask("/api/state"))

    def test_only_an_unfinished_game_can_be_abandoned(self):
        self.assertIn("error", self.ask("/api/abandon"))
        self.start()
        self.ask("/api/resign")
        self.assertIn("error", self.ask("/api/abandon"))
        self.assertTrue(app.SERVER.game.path.is_file())

    def test_broken_record_does_not_stop_the_page(self):
        (self.dir / "human_20990101_000000_seed1.json").write_text("{", encoding="utf-8")
        self.boot()
        self.assertNotIn("game", self.ask("/api/state"))

    def test_playing_while_the_hint_is_still_running(self):
        """算到一半先出牌：那個提示作廢，不能記成下一步的答案。"""
        g = self.start()

        async def both():
            hint = asyncio.create_task(web_worker.request("/api/hint", json.dumps({"n": len(g["log"])})))
            await asyncio.sleep(0)
            await web_worker.request("/api/act", json.dumps({"i": g["decision"]["options"][0]["i"]}))
            return json.loads(await hint)
        self.assertEqual(asyncio.run(both()), {"hint": None})
        self.assertIsNone(app.SERVER.game.answer)

    def test_every_way_of_moving_on_stops_the_hint(self):
        """出牌、投降、放棄、開新的一場、重選、關掉提示：正在算的提示都要停，沒送出的不送。之後照樣算得出新的提示。"""
        sent = []

        async def slow(data):
            sent.append(1)
            for _ in range(5):
                await asyncio.sleep(0)
            return await here(data)

        async def both(n, path, body):
            hint = asyncio.create_task(web_worker.request("/api/hint", json.dumps({"n": n})))
            while not sent:
                await asyncio.sleep(0)
            await web_worker.request(path, json.dumps(body))
            return json.loads(await hint)
        a, b = list(training_decks())[:2]
        for path, body in (("/api/act", {"i": 0}), ("/api/resign", {}), ("/api/abandon", {}), ("/api/new", {"deck": a, "ai_deck": b, "ai": "policy"}), ("/api/redo", {}), ("/api/hint", {"stop": True})):
            with self.subTest(path), mock.patch.object(web_worker, "RUN", slow), mock.patch.object(web_worker, "SHARES", 1), mock.patch.object(web_worker, "SHARE_SIZE", 32):
                g = self.start()
                if path == "/api/redo":  # 重選之後步數一樣，場面是另一份
                    app.SERVER.game.redo = lambda game=app.SERVER.game: setattr(game, "st", game.st.copy())
                sent.clear()
                self.assertIsNone(asyncio.run(both(len(g["log"]), path, body))["hint"])
                self.assertEqual(len(sent), 1)
        g = self.start()
        self.assertTrue(self.ask("/api/hint", n=len(g["log"]))["hint"]["rates"])

    def test_the_local_server_accepts_the_stop_request_too(self):
        self.start()
        self.assertEqual(app.SERVER.post("/api/hint", {"stop": True}), {"hint": None})

    def test_phones_may_use_fewer_simulations(self):
        g = self.start()
        for samples in (256, 128):
            self.boot(samples=samples)
            with mock.patch.object(app.SERVER.game, "advise_steps", side_effect=lambda n, **how: iter(())) as steps:
                self.ask("/api/hint", n=len(g["log"]))
            self.assertEqual(steps.call_args.args, (samples,))

    def test_phones_may_search_for_a_win_less_often(self):
        g = self.start()
        for more, again in (({}, True), ({"search_again": False}, False)):
            self.boot(**more)
            with mock.patch.object(app.SERVER.game, "advise_steps", side_effect=lambda n, **how: iter(())) as steps:
                self.ask("/api/hint", n=len(g["log"]))
            self.assertEqual(steps.call_args.kwargs, {"search_again": again})
        game = (build_site.WEB / "site" / "game.mjs").read_text(encoding="utf-8")
        self.assertIn('PHONE ? ", samples=128, share_size=32, search_again=False" : ""', game)

    def test_errors_come_back_as_text(self):
        self.assertIn("還沒開始", self.ask("/api/act", i=0)["error"])
        for bad in ("/api/nothing", "/replays/x.html", "/replays/..%2Fsecret.json"):
            self.assertIn("error", self.ask(bad))


class BuildTest(unittest.TestCase):
    def test_no_images_means_no_card_art_anywhere(self):
        """不放卡圖的版本：網頁、資料和壓縮檔都不能有卡圖或官方卡背（權利屬於 Cover）。"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(build_site, "pyodide", lambda: build_site.WEB / "sounds"):
            site = build_site.build(Path(d), images=False)
            self.assertFalse((site / "art").exists())
            html = (site / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("data:image/webp", html)
            self.assertNotIn("art/h", html)
            self.assertEqual(json.loads((site / "site.json").read_text(encoding="utf-8")), {"art": [], "css": ""})
            self.assertEqual(html.count('<script src="site.js"></script>'), 1)
            js = (site / "game.mjs").read_text(encoding="utf-8") + (site / "site.js").read_text(encoding="utf-8")
            for left in ("__APP__", "__BASE__", "__HELPERS__", "__REVIEWERS__"):
                self.assertNotIn(left, js)
            self.assertNotRegex(js, "下載並啟動|載入卡片和模型|19 MB")  # 載入時只放轉圈，不寫在做什麼
            self.assertIn("hocg-fan-sim-assets Contributors", (site / "licenses.txt").read_text(encoding="utf-8"))  # MIT 要附授權全文

    def test_phone_test_never_serves_card_art(self):
        """--phone 讓同一個網路的裝置都開得到：不放卡圖，也不動自己電腦用的那份。平常只有這台電腦連得到。"""
        with mock.patch.object(build_site, "server") as srv, mock.patch.object(build_site, "build", return_value=Path("nowhere")) as made, mock.patch("builtins.print"):
            for args, images, site, host in ((["--phone"], False, "site_phone", "0.0.0.0"), (["--serve"], True, "site", "127.0.0.1")):
                with mock.patch("sys.argv", ["build_site.py", *args]):
                    build_site.main()
                self.assertEqual((made.call_args.kwargs["images"], made.call_args.args[0].name, srv.call_args.args[2]), (images, site, host))

    def test_server_compresses_and_still_answers_not_modified(self):
        with tempfile.TemporaryDirectory() as d:
            body = b"const a = 1;" * 500
            (Path(d) / "a.js").write_bytes(body)
            (Path(d) / "b.zip").write_bytes(body)
            srv = build_site.server(Path(d), 0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                def get(name, **headers):
                    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
                    c.request("GET", name, headers={k.replace("_", "-"): v for k, v in headers.items()})
                    r = c.getresponse()
                    out = r.status, r.headers, r.read()
                    c.close()
                    return out
                _, h, got = get("/a.js", Accept_Encoding="gzip")
                self.assertEqual((h["Content-Encoding"], h["Content-Type"], gzip.decompress(got)), ("gzip", "text/javascript", body))
                self.assertEqual(get("/a.js", Accept_Encoding="gzip", If_Modified_Since=h["Last-Modified"])[0], 304)
                self.assertEqual(get("/a.js")[2], body)
                self.assertEqual(get("/b.zip", Accept_Encoding="gzip")[2], body)
                self.assertEqual(get("/none.js", Accept_Encoding="gzip")[0], 404)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_package_has_what_the_browser_needs_and_nothing_private(self):
        names = {f.relative_to(build_site.ROOT).as_posix() for f in build_site.app_files()}
        self.assertLessEqual({"holotcg/web_worker.py", "holotcg/play_template.html", "holotcg/web/board.js", "data/all_cards.json", "models/policy.npz", "decks/training/lists.json"}, names)
        self.assertFalse([n for n in names if n.startswith(("replays/", ".cache/", "tests/", "docs/")) or n.endswith((".png", ".webp", ".pyc"))])


if __name__ == "__main__":
    unittest.main()
