"""出牌網路：輸入、計算和自我對戰。"""

import random
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from helpers import small_net

from holotcg import policy, selfplay
from holotcg.agents import make_ai
from holotcg.effects import EFFECTS
from holotcg.engine import apply, new_game
from holotcg.play import deck, play_game
from holotcg.view import observe

ROOT = Path(__file__).resolve().parent.parent


def observations(n_games=6, decks=("kaela", "ZUA9A", "1ZGTRJ")):
    rng = random.Random(1)
    for g in range(n_games):
        state = new_game(deck(decks[g % 3]), deck(decks[(g + 1) % 3]), g)
        while not state.over:
            yield state, observe(state, state.pending.player, log=False)
            apply(state, rng.choice(state.pending.options))


class EncodeTest(unittest.TestCase):
    def test_batch_equals_single(self):
        """疊成一批算，和一個一個算，結果相同。"""
        net = small_net()
        encs = [policy.encode(o) for _, o in observations(3)][:200]
        logits, win = net.forward(policy.pack(encs))
        at = 0
        for i, e in enumerate(encs):
            one, w = net.forward(policy.pack([e]))
            np.testing.assert_allclose(logits[at:at + len(one)], one, atol=1e-4)
            self.assertAlmostEqual(float(win[i]), float(w[0]), places=5)
            at += len(one)
        self.assertEqual(at, len(logits))

    def test_no_hidden_information(self):
        """對手的手牌、雙方牌組的順序換掉，輸入不變（AI 只能拿看得到的資訊，4.1.2）。"""
        checked = 0
        for state, obs in observations(3):
            p = obs["player"]
            other = state.copy()
            q = other.players[1 - p]
            pool = q.hand + q.deck
            random.Random(0).shuffle(pool)
            k = len(q.hand)
            q.hand, q.deck = pool[:k], pool[k:]
            if not other.players[p].known_deck_bottom:
                random.Random(1).shuffle(other.players[p].deck)
            self.assertEqual(policy.encode(obs), policy.encode(observe(other, p, log=False)))
            checked += 1
        self.assertGreater(checked, 100)

    def test_options_are_distinguishable(self):
        """不同的選項要有不同的輸入。只有同一張卡、同樣狀態的成員可以一樣。"""
        same = total = 0
        for _, obs in observations(6):
            _, _, ms, opts = policy.encode(obs)
            keys = [(tuple(i), tuple(v), s, d) for i, v, s, d in opts]
            total += len(keys)
            same += len(keys) - len(set(keys))
        self.assertLess(same / total, 0.01, f"{same}/{total}")

    def test_kinds_listed(self):
        """引擎和效果裡的動作種類都有列進 ACTIONS；實際遇到的選擇都有列進 DECISIONS。"""
        src = "".join(f.read_text(encoding="utf-8") for f in [ROOT / "holotcg/engine.py", *(ROOT / "holotcg/effects").glob("*.py")])
        self.assertLessEqual(set(re.findall(r'Action\("([a-z_]+)"', src)), set(policy.ACTIONS))
        self.assertLessEqual({o["decision"]["kind"] for _, o in observations(6)}, set(policy.DECISIONS))

    def test_index_fits(self):
        self.assertLess(max(len(policy.G_NAMES), len(policy.M_NAMES), len(policy.O_NAMES)), 2 ** 15)


class NetTest(unittest.TestCase):
    def test_the_browser_multiplication_gives_the_same_numbers(self):
        """瀏覽器裡換一種乘法（_dot）只是比較快：整欄是 0、全部是 0、只有一列，結果都要一樣。"""
        rng = np.random.default_rng(3)
        x, weights = np.maximum(rng.normal(size=(40, 90)), 0).astype(np.float32), rng.normal(size=(90, 30)).astype(np.float32)
        x[:, ::3] = 0
        with mock.patch.object(policy, "SLOW_DOT", True):
            for some in (x, x[:1], x[:0], np.zeros_like(x)):
                got = policy._dot(some, weights)
                self.assertEqual((got.shape, got.dtype), ((len(some), 30), np.float32))
                np.testing.assert_allclose(got, some @ weights, atol=1e-5)

    def test_save_load_and_new_cards(self):
        """存檔再讀回來結果相同；舊檔少了幾格（之後加新卡）時，其他格照名字搬。"""
        net = small_net()
        b = policy.pack([policy.encode(o) for _, o in observations(1)])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x.npz"
            net.save(f)
            np.testing.assert_array_equal(policy.PolicyNet.load(f).forward(b)[0], net.forward(b)[0])
            keep = [i for i in range(len(policy.O_NAMES)) if i != 5]
            np.savez(f, **{**net.w, "o": net.w["o"][keep]}, names_g=policy.G_NAMES, names_m=policy.M_NAMES,
                     names_o=[policy.O_NAMES[i] for i in keep])
            old = policy.PolicyNet.load(f)
            self.assertFalse(old.w["o"][5].any())
            np.testing.assert_array_equal(old.w["o"][6:], net.w["o"][6:])

    def test_missing_model_says_so(self):
        with self.assertRaisesRegex(ValueError, "沒有出牌網路"):
            make_ai("policy@no_such_model")

    def test_never_starts_without_a_center(self):
        """開局一定要放中心（6.2.1.10.1，docs/OPEN_QUESTIONS.md 的結論）：網路看不到「不放」，其他選項的編號不變。"""
        seen = 0
        for s in range(20):
            state = new_game(deck("kaela"), deck("ZUA9A"), s)
            while state.turn == 0:
                p, options = state.pending.player, state.pending.options
                n = len(policy.encode(observe(state, p))[3])
                if state.pending.kind == "setup_center":
                    seen += 1
                    self.assertEqual(options[-1].kind, "setup_no_center")
                    self.assertEqual(n, len(options) - 1)
                else:
                    self.assertEqual(n, len(options))
                apply(state, options[policy.PolicyAI(small_net(s)).choose_index(observe(state, p))])
            self.assertTrue(all(player_state.center for player_state in state.players))
        self.assertEqual(seen, 40)

    def test_log_softmax(self):
        x = policy.log_softmax(np.array([1.0, 2.0, 500.0, 0.0, 0.0]), np.array([2, 1, 2]))
        np.testing.assert_allclose(np.exp(x), [0.26894, 0.73106, 1, 0.5, 0.5], atol=1e-4)


class SelfPlayTest(unittest.TestCase):
    def test_same_as_play_game(self):
        """同時打很多場，和 play_game 一場一場打，結果相同。"""
        net = small_net()
        games = [("kaela", "ZUA9A", s, ("cur", "old")) for s in range(6)]
        res = selfplay.play(games, {"cur": net, "old": small_net(1)}, seed=0, greedy=True, width=4)
        for (a, b, s, _), score in zip(games, res["scores"]):
            state = play_game(deck(a), deck(b), [policy.PolicyAI(net), policy.PolicyAI(small_net(1))], s)
            self.assertEqual(selfplay.outcome(state, 0), score)

    def test_records_only_the_learner(self):
        games = [("kaela", "kaela", s, ("cur", "old") if s % 2 else ("old", "cur")) for s in range(6)]
        d = selfplay.play(games, {"cur": small_net(), "old": small_net(1)}, seed=0, record="cur", width=3)["data"]
        self.assertTrue(((d["game"] % 2 == 1) == (d["seat"] == 0)).all())
        self.assertEqual(len(d["act"]), len(d["s_o"]))
        self.assertTrue((d["act"] < d["s_o"]).all())
        self.assertEqual(int(d["s_o"].sum()), len(d["o_n"]))
        self.assertEqual(int(d["o_n"].sum()), len(d["o_i"]))

    def test_reproducible(self):
        games = [("kaela", "kaela", s, ("cur", "cur")) for s in range(4)]
        a, b = (selfplay.play(games, {"cur": small_net()}, seed=3, record="cur")["data"] for _ in range(2))
        for k in a:
            np.testing.assert_array_equal(a[k], b[k])

    def test_advantages(self):
        """λ=1 時，優勢就是最後結果減現在的估計；兩個座位分開算。"""
        d = {"act": np.zeros(5), "game": np.array([0, 0, 0, 0, 1]), "seat": np.array([0, 1, 0, 1, 0]),
             "win": np.array([.5, .4, .7, .2, .9], np.float32), "z": np.array([1, 0, 1, 0, 0], np.float32)}
        adv, target = selfplay.advantages(d, 1.0)
        np.testing.assert_allclose(adv, [.5, -.4, .3, -.2, -.9], atol=1e-6)
        np.testing.assert_allclose(target, d["z"], atol=1e-6)
        np.testing.assert_allclose(selfplay.advantages(d, 0.0)[0], [.2, -.2, .3, -.2, -.9], atol=1e-6)


class TorchTest(unittest.TestCase):
    """訓練用的 PyTorch 網路要和對打用的 numpy 網路算出一樣的數字。"""

    @classmethod
    def setUpClass(cls):
        try:
            import torch
        except ImportError:
            raise unittest.SkipTest("沒有 PyTorch")
        sys.path.insert(0, str(ROOT / "tools"))
        import train_policy
        cls.torch, cls.tool = torch, train_policy

    def data(self):
        games = [("kaela", "1ZGTRJ", s, ("cur", "cur")) for s in range(3)]
        self.net = self.tool.build_torch()(1)
        with self.torch.no_grad():
            self.net.c.mul_(100)
            self.net.v.mul_(100)
        d = selfplay.play(games, {"cur": policy.PolicyNet(self.net.numpy())}, seed=0, record="cur")["data"]
        d["adv"], d["target"] = selfplay.advantages(d, 0.95)
        return d

    def test_torch_matches_numpy(self):
        d = self.data()
        x = self.tool.Batch(d, "cpu").take(self.torch.randperm(len(d["act"]))[:150])
        logits, v = self.net(x)
        lp = self.torch.log_softmax(logits, 1).gather(1, x["act"][:, None])[:, 0]
        np.testing.assert_allclose(lp.detach().numpy(), x["logp"].numpy(), atol=2e-3)
        self.assertEqual(v.shape, (150,))

    def test_unseen_cards_start_blank(self):
        """沒練過的卡要真的是空白，不是亂數。"""
        w = self.tool.build_torch()(1).numpy()
        for t, names in (("g", policy.G_NAMES), ("m", policy.M_NAMES), ("o", policy.O_NAMES)):
            blank = ~w[t].any(1)
            for i, n in enumerate(names):
                self.assertEqual(blank[i], n.partition(":")[2] in policy.VOCAB or n.partition(":")[2] in EFFECTS, n)

    def test_past_self_is_about_100_rounds_old(self):
        snaps = [Path(f"snap_{k:05d}.npz") for k in (25, 50, 75, 100, 125)]
        self.assertEqual([self.tool.past_self(snaps, it).stem for it in (40, 150, 230)], ["snap_00025", "snap_00050", "snap_00125"])
        self.assertIsNone(self.tool.past_self([], 20))

    def test_ppo_moves_toward_better_option(self):
        """優勢為正的選擇機率上升，為負的下降。"""
        d = self.data()
        d["adv"] = np.where(d["act"] == 0, 1.0, -1.0).astype(np.float32)
        opt = self.torch.optim.Adam(self.net.parameters(), lr=1e-3)
        self.tool.update(self.net, opt, d, "cpu", {"epochs": 3, "batch": 128, "ent": 0.0})
        b = self.tool.Batch(d, "cpu")
        x = b.take(self.torch.arange(b.size))
        gain = (self.torch.log_softmax(self.net(x)[0], 1).gather(1, x["act"][:, None])[:, 0] - x["logp"]).detach().numpy()
        self.assertGreater(gain[d["act"] == 0].mean(), 0)
        self.assertLess(gain[d["act"] != 0].mean(), 0)

    def drift(self, keep, known=1.0):
        """從同一個網路更新一次，回傳和原本的選擇差多少。"""
        d = self.data()
        d["adv"] = np.where(d["act"] == 0, 1.0, -1.0).astype(np.float32)
        d["known"] = np.full(len(d["act"]), known, np.float32)
        old = self.tool.build_torch()(1)
        old.load_state_dict(self.net.state_dict())
        self.torch.manual_seed(0)
        opt = self.torch.optim.Adam(self.net.parameters(), lr=1e-3)
        self.tool.update(self.net, opt, d, "cpu", {"epochs": 3, "batch": 128, "ent": 0.0, "keep": keep}, old)
        b = self.tool.Batch(d, "cpu")
        x = b.take(self.torch.arange(b.size))
        with self.torch.no_grad():
            was, now = (self.torch.log_softmax(n(x)[0], 1) for n in (old, self.net))
        both = self.torch.where(self.torch.isinf(was), 0.0, was.exp() * (was - now))
        return float(both.nan_to_num().sum(1).mean())

    def test_keep_holds_the_old_way_of_playing(self):
        free = self.drift(0.0)
        self.assertLess(self.drift(5.0), 0.7 * free)
        self.assertAlmostEqual(self.drift(5.0, known=0.0), free, places=4)  # 有新卡的場面不拉

    def test_familiar_skips_states_with_a_new_card(self):
        d = self.data()
        new = {"g": np.zeros(len(policy.G_NAMES), bool), "m": np.zeros(len(policy.M_NAMES), bool)}
        self.assertTrue(self.tool.familiar(d, new).all())
        new["m"][d["m_i"][5]] = True
        ok = self.tool.familiar(d, new)
        self.assertTrue(0 < (~ok).sum())
        n, first = 0, 0
        for i, members in enumerate(d["s_m"]):  # 慢慢數一次，要和上面一樣
            cells = d["m_i"][first:first + int(d["m_n"][n:n + members].sum())]
            self.assertEqual(ok[i], not new["m"][cells].any())
            first, n = first + len(cells), n + members

    def test_exam_decks_cannot_be_practised(self):
        """考試牌組拿去練，考試分數就不再是「沒練過」的分數。"""
        import contextlib
        import io
        from unittest import mock

        from holotcg import training_decks as td
        code = td.code_of(td.training_decks()[next(k for ks in td.groups(exam=True).values() for k in ks)])
        out = io.StringIO()
        with mock.patch("sys.argv", ["train_policy.py", "x", "--often", code]), mock.patch.object(self.tool, "build_torch", side_effect=AssertionError("開始訓練了")), contextlib.redirect_stdout(out):
            self.assertEqual(self.tool.main(), 1)
        self.assertIn(code, out.getvalue())

    def test_often_decks_come_up_more(self):
        pick = ("azki:x",)
        tasks = self.tool.make_tasks(400, 2, (), np.random.default_rng(0), 0, lambda i: ("cur", "cur"), 0.0, pick, 0.3)
        seats = [d for t in tasks for g in t["games"] for d in g[:2]]
        self.assertAlmostEqual(sum(d in pick for d in seats) / len(seats), 0.3, delta=0.08)


if __name__ == "__main__":
    unittest.main()
