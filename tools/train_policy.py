"""訓練出牌網路：從亂打開始，自己對打變強（PPO）。不模仿任何人寫的打法。

用法：python -I tools/train_policy.py 名稱 [--without moona] [--hours 2]
- --decks all：每場雙方各自照練習比例（training_decks.ratios）抽推し，再抽一副真實入賞牌組（越近期入賞的越常抽到，考試用的除外），
  有 --swap 的機率換幾張卡。--without 是不練的推し。也可以直接寫牌組代號（用逗號分開）。
- --iters N：練滿 N 輪就停，學習速度也照輪數變慢（要比較的網路練一樣多場才公平）；沒給就看 --hours。
- 名稱：結果放在 .cache/policy/<名稱>/。同名再執行一次會接著練（--hours 是總時數，含之前練過的）。
- --init 檔案.npz：從練好的網路開始（收錄新卡之後用）。權重依卡號和名稱搬，新卡的部分從 0 學起。
  加了新卡以後，舊的 ckpt.pt 大小不合，不能直接接著練，要用這個。
- --keep 數字：拉住舊打法。和 --init 那個網路的選擇差越多扣越多分（KL），只算沒有新卡的場面；新卡它不會，不拿來當標準。0 是不用。
- --often 代碼,代碼 --often-rate 0.2：每副牌有這個機率改從這幾副 DeckLog 代碼抽，讓少見的新卡多出現。
- 每一輪：用現在的網路打 --games 場，再拿這些對局更新網路。對手大多是自己，另外有 --old 比例是過去的自己。
- 每 --eval-every 輪和大約 100 輪前的自己打 --eval-games 場（分數最高的選項，不抽籤），記在 log.jsonl：
  eval_typical 用每種推し有代表性的那副，eval_exam 用沒練過的考試牌組，*_by 是各種牌的勝率。越練越強時會高於 0.5；接近 0.5 就是沒再進步。
- 輸出：policy.npz（最新）、snap_*.npz（過去的自己）、ckpt.pt（接著練用）、log.jsonl。
- 行程用較低的優先權跑，電腦還是可以用。--normal：用一般優先權，電腦沒人用的時候比較快。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from functools import lru_cache
from multiprocessing import Pool
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")  # 每個行程只用一個執行緒，不然會互搶 CPU；要在載入 numpy 之前設

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from holotcg import training_decks as td  # noqa: E402
from holotcg.cards import deck_lists  # noqa: E402
from holotcg.policy import G_NAMES, M_NAMES, PolicyNet, id_rows, join, shapes  # noqa: E402
from holotcg.selfplay import advantages, play  # noqa: E402

RUNS = ROOT / ".cache" / "policy"
TRAIN_SEED, EVAL_SEED = 10**8, 2 * 10**9
LAM = 0.95


# ---------------------------------------------------------------- 對打的行程


def low_priority() -> None:
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass(ctypes.c_void_p(kernel32.GetCurrentProcess()), 0x4000)  # BELOW_NORMAL


@lru_cache(maxsize=8)
def _old(path: str) -> PolicyNet:
    return PolicyNet.load(path)


def work(task: dict) -> dict:
    nets = {}
    if task["weights"] is not None:
        nets["cur"] = PolicyNet(task["weights"])
    if task["old"]:
        nets["old"] = _old(task["old"])
    res = play(task["games"], nets, task["seed"], task["record"], task["greedy"])
    if res["data"] is not None:
        res["data"]["adv"], res["data"]["target"] = advantages(res["data"], LAM)
    res["games"] = task["games"]
    return res


def make_tasks(games_total: int, workers: int, decks: list[str] | tuple, rng, seed0: int, controls, swap: float = 0.0,
               often: tuple = (), often_rate: float = 0.0, **extra) -> list[dict]:
    """games_total 場平均分給各行程。controls(i) 給第 i 場兩個座位的控制者。decks 是不練的推し（tuple）：照比例抽訓練牌組，每兩場抽一組（座位互換）；或牌組代號的清單。"""
    games = []

    def draw():
        if often and rng.random() < often_rate:
            return often[int(rng.integers(len(often)))]
        return td.sample(rng, swap, decks)
    for index in range(games_total):
        if isinstance(decks, list):
            deck0, deck1 = (decks[index // 2 % len(decks)], decks[index // 2 // len(decks) % len(decks)])
        elif index % 2 == 0:
            deck0, deck1 = draw(), draw()
        games.append((deck0, deck1, seed0 + index, controls(index)))
    base = {"weights": None, "old": None, "record": None, "greedy": False, **extra}
    olds = base.pop("olds", None)
    out = []
    for worker in range(workers):
        part = games[worker::workers]
        if part:
            out.append({**base, "games": part, "seed": int(rng.integers(2**62)),
                        "old": str(olds[int(rng.integers(len(olds)))]) if olds else None})
    return out


# ---------------------------------------------------------------- 網路（和 holotcg/policy.py 的算法相同）


def build_torch():
    import torch
    import torch.nn.functional as F
    from torch import nn

    class Net(nn.Module):
        def __init__(self, seed: int = 0):
            super().__init__()
            gen = torch.Generator().manual_seed(seed)
            self.keys = list(shapes())
            for name, shape in shapes().items():
                if len(shape) == 1:
                    tensor = torch.zeros(shape)
                elif name in ("g", "m", "o"):
                    tensor = torch.randn(shape, generator=gen) * 0.1
                    tensor[torch.from_numpy(id_rows(name))] = 0.0  # 卡號從 0 開始：沒練過的卡才會真的是空白，不是亂數
                else:
                    gain = 0.01 if name in ("c", "v") else 2 ** 0.5
                    tensor = nn.init.orthogonal_(torch.empty(shape), gain=gain, generator=gen)
                setattr(self, name, nn.Parameter(tensor))

        def numpy(self) -> dict:
            return {name: getattr(self, name).detach().cpu().numpy().copy() for name in self.keys}

        def forward(self, batch):
            def bag(weights, name):
                return F.embedding_bag(batch[f"{name}_i"], weights, batch[f"{name}_off"], mode="sum", per_sample_weights=batch[f"{name}_v"])
            count = batch["n"]
            members = F.relu(bag(self.m, "m"))
            pooled = torch.zeros(count * 6, members.shape[1], device=members.device, dtype=members.dtype).index_add_(0, batch["slot"], members)
            hidden = F.relu(torch.cat([F.relu(bag(self.g, "g")), pooled.view(count, -1)], 1) @ self.l1 + self.l1b)
            hidden = F.relu(hidden @ self.l2 + self.l2b)
            members_or_none = torch.cat([members, members.new_zeros(1, members.shape[1])])  # 最後一列是「沒有」
            options = F.relu(bag(self.o, "o") + members_or_none[batch["src"]] @ self.src + members_or_none[batch["dst"]] @ self.dst)
            option_hidden = F.relu((hidden @ self.a)[batch["state"]] + options @ self.b + self.ab)
            logits = members.new_full((count, batch["width"]), float("-inf"))
            logits[batch["state"], batch["local"]] = (option_hidden @ self.c)[:, 0].to(logits.dtype)
            return logits, (hidden @ self.v + self.vb)[:, 0]

    return Net


class Batch:
    """整輪的對局放在 GPU 上，再依場面編號取出小批。"""

    def __init__(self, data: dict, dev: str):
        import torch
        self.torch = torch
        self.data = {key: torch.from_numpy(array).to(dev) for key, array in data.items() if key not in ("game", "seat")}
        for key in ("g_i", "m_i", "o_i"):
            self.data[key] = self.data[key].int()
        for key in ("g_n", "m_n", "o_n", "s_m", "s_o", "m_pos", "o_src", "o_dst", "act"):
            self.data[key] = self.data[key].long()
        self.starts = {key: self._starts(self.data[key]) for key in ("g_n", "m_n", "o_n", "s_m", "s_o")}
        self.size = len(self.data["act"])

    def _starts(self, counts):
        return self.torch.cumsum(counts, 0) - counts

    def _rows(self, key: str, sel):
        """sel 這幾筆底下所有東西的編號，和每筆有幾個。"""
        counts = self.data[key][sel]
        offsets = self._starts(counts)
        total = int(counts.sum())
        idx = self.torch.repeat_interleave(self.starts[key][sel] - offsets, counts, output_size=total) + self.torch.arange(total, device=counts.device)
        return idx, counts, offsets

    def take(self, sel) -> dict:
        torch, data, size = self.torch, self.data, len(sel)
        ids = torch.arange(size, device=sel.device)
        out = {"n": size}
        members, member_counts, member_offsets = self._rows("s_m", sel)
        options, option_counts, option_offsets = self._rows("s_o", sel)
        for name, rows in (("g", sel), ("m", members), ("o", options)):
            idx, _, offsets = self._rows(f"{name}_n", rows)
            out[f"{name}_i"], out[f"{name}_v"], out[f"{name}_off"] = data[f"{name}_i"][idx], data[f"{name}_v"][idx], offsets.int()
        out["slot"] = torch.repeat_interleave(ids, member_counts) * 6 + data["m_pos"][members]
        state = torch.repeat_interleave(ids, option_counts)
        out["state"], out["local"] = state, torch.arange(len(options), device=sel.device) - option_offsets[state]
        out["width"] = int(option_counts.max())
        for key in ("src", "dst"):
            local = data[f"o_{key}"][options]
            out[key] = torch.where(local >= 0, member_offsets[state] + local, len(members))
        for key in ("act", "logp", "adv", "target", "z", "known"):
            if key in data:
                out[key] = data[key][sel]
        return out


# ---------------------------------------------------------------- 更新


def new_rows(path: str) -> dict[str, np.ndarray]:
    """g、m 兩張表裡，這個權重檔沒看過的列（新卡和新效果）。"""
    with np.load(path) as file:
        return {table: ~np.isin(now, file[f"names_{table}"]) for table, now in (("g", G_NAMES), ("m", M_NAMES))}


def familiar(data: dict, new: dict[str, np.ndarray]) -> np.ndarray:
    """每個場面：看得到的東西裡完全沒有新卡。"""
    count = len(data["g_n"])
    bad = np.zeros(count, bool)
    bad[np.repeat(np.arange(count), data["g_n"])[new["g"][data["g_i"]]]] = True
    member = np.repeat(np.arange(count), data["s_m"])
    bad[np.repeat(member, data["m_n"])[new["m"][data["m_i"]]]] = True
    return ~bad


def update(net, opt, data: dict, dev: str, cfg: dict, old=None) -> dict:
    """cfg：epochs、batch、ent（鼓勵多嘗試的程度）、keep（拉住 old 這個網路的力道，只算 data["known"] 的場面）。"""
    import torch
    import torch.nn.functional as F
    batch = Batch(data, dev)
    adv = batch.data["adv"]
    batch.data["adv"] = (adv - adv.mean()) / (adv.std() + 1e-6)
    logs: dict[str, list] = {}
    for _ in range(cfg["epochs"]):
        perm = torch.randperm(batch.size, device=dev)
        for start in range(0, batch.size - cfg["batch"] // 2, cfg["batch"]):
            part = batch.take(perm[start:start + cfg["batch"]])
            logits, win_logits = net(part)
            log_probs = F.log_softmax(logits.float(), 1)
            mine = log_probs.gather(1, part["act"][:, None])[:, 0]
            safe = log_probs.masked_fill(torch.isinf(log_probs), 0.0)
            probs = safe.exp() * ~torch.isinf(log_probs)
            ent = -(probs * safe).sum(1).mean()
            vloss = F.binary_cross_entropy_with_logits(win_logits.float(), part["target"].clamp(0, 1))
            ratio = (mine - part["logp"]).exp()
            ploss = -torch.min(ratio * part["adv"], ratio.clamp(0.8, 1.2) * part["adv"]).mean()
            loss = ploss + 0.5 * vloss - cfg["ent"] * ent
            extra = {"kl": ((ratio - 1) - (mine - part["logp"])).mean(), "clip": ((ratio - 1).abs() > 0.2).float().mean()}
            if old is not None:
                with torch.no_grad():
                    was = F.log_softmax(old(part)[0].float(), 1)
                was0 = was.masked_fill(torch.isinf(was), 0.0)
                far = ((was0.exp() * ~torch.isinf(was)) * (was0 - safe)).sum(1) * part["known"]
                far = far.sum() / part["known"].sum().clamp(min=1)
                loss = loss + cfg["keep"] * far
                extra["far"] = far
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 0.5)
            opt.step()
            for name, value in {"ploss": ploss, "vloss": vloss, "ent": ent, **extra}.items():
                logs.setdefault(name, []).append(value.detach())
    return {name: round(float(torch.stack(values).mean()), 4) for name, values in logs.items()}


def learner_score(results: list[dict], who: str) -> tuple[float, int]:
    """正在練的網路對 who 的分數和場數。"""
    total, count = 0.0, 0
    for result in results:
        for (_, _, _, ctrl), score in zip(result["games"], result["scores"]):
            if who in ctrl and "cur" in ctrl:
                total += score if ctrl[0] == "cur" else 1 - score
                count += 1
    return float(total), count


def score_by_group(results: list[dict]) -> dict:
    """正在練的網路拿每一種牌的勝率。"""
    got: dict[str, list] = {}
    for result in results:
        for (deck0, deck1, _, ctrl), score in zip(result["games"], result["scores"]):
            mine = 0 if ctrl[0] == "cur" else 1
            got.setdefault(td.group_of((deck0, deck1)[mine]), []).append(float(score if mine == 0 else 1 - score))
    return {group: round(sum(scores) / len(scores), 3) for group, scores in sorted(got.items())}


def past_self(snaps: list[Path], iteration: int, gap: int = 100) -> Path | None:
    """大約 gap 輪以前的自己；還沒練那麼久就用最早的。"""
    before = [path for path in snaps if int(path.stem.split("_")[1]) <= iteration - gap]
    return before[-1] if before else snaps[0] if snaps else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--decks", default="all")
    parser.add_argument("--without", default="", help="不練的推し（組別，用逗號分開）")
    parser.add_argument("--iters", type=int, default=0, help="練滿幾輪就停；0 是看 --hours")
    parser.add_argument("--swap", type=float, default=0.5, help="每副牌有多少機率換幾張卡")
    parser.add_argument("--init", default="", help="從這個 policy.npz 開始練")
    parser.add_argument("--hours", type=float, default=8.0)
    parser.add_argument("--games", type=int, default=1792)
    parser.add_argument("--old", type=float, default=0.2)
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch", type=int, default=4096)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--ent", type=float, default=0.01)
    parser.add_argument("--eval-every", type=int, default=20)
    parser.add_argument("--eval-games", type=int, default=600)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--keep", type=float, default=0.0, help="拉住 --init 的打法的力道")
    parser.add_argument("--often", default="", help="要多練的牌組（DeckLog 代碼，用逗號分開）")
    parser.add_argument("--often-rate", type=float, default=0.2)
    parser.add_argument("--normal", action="store_true", help="用一般優先權")
    args = parser.parse_args()
    real = args.decks == "all"
    without = tuple(name for name in args.without.split(",") if name)
    decks = without if real else args.decks.split(",")
    exams = {"eval_typical": [td.typical(group) for group in td.groups() if group not in without] if real else decks}
    if real:
        exams["eval_exam"] = [key for group, keys in td.groups(exam=True).items() if group not in without for key in keys]
        print("練習比例：" + "、".join(f"{group} {ratio:.1%}" for group, ratio in td.ratios(without).items()))
    unknown = [name for name in without if name not in td.groups()] + [name for name in ([] if real else decks) if name not in deck_lists()]
    if unknown:
        print(f"沒有這些牌組：{unknown}")
        return 1

    if args.keep and not args.init:
        print("--keep 要和 --init 一起用")
        return 1
    by_code = {td.code_of(deck_info): key for key, deck_info in td.training_decks().items() if not deck_info["exam"]}
    wrong = [code for code in args.often.split(",") if code and code not in by_code]
    if wrong:
        print(f"沒有這些代碼，或是考試用的牌組（不能拿來練）：{wrong}")
        return 1
    often = tuple(by_code[code] for code in args.often.split(",") if code)

    import torch
    torch.manual_seed(args.seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    out = RUNS / args.name
    out.mkdir(parents=True, exist_ok=True)
    Net = build_torch()
    net = Net(args.seed).to(dev)
    opt = torch.optim.Adam(net.parameters(), lr=args.lr, eps=1e-5)
    iteration, spent, played = 0, 0.0, 0
    setup = {option: getattr(args, option) for option in ("decks", "seed")}
    setup.update(swap=args.swap, without=args.without, iters=args.iters)
    if args.init:
        setup["init"] = args.init
    for option in ("keep", "often"):
        if getattr(args, option):
            setup[option] = getattr(args, option)
    old, new = None, None
    if args.keep:
        old, new = Net(args.seed).to(dev), new_rows(args.init)
        old.load_state_dict({name: torch.from_numpy(array) for name, array in PolicyNet.load(args.init).w.items()})
    ckpt = out / "ckpt.pt"
    if args.init and not ckpt.exists():
        start = PolicyNet.load(args.init)
        net.load_state_dict({name: torch.from_numpy(array) for name, array in start.w.items()})
        start.save(out / "snap_00000.npz")  # 起點也當「過去的自己」，才不會忘記原本會的
        print(f"從 {args.init} 開始練")
    if ckpt.exists():
        checkpoint = torch.load(ckpt, map_location=dev, weights_only=True)
        if checkpoint["setup"] != setup:
            print(f"{out} 是用不同設定練的（{checkpoint['setup']}），請換一個名稱")
            return 1
        net.load_state_dict(checkpoint["net"])
        opt.load_state_dict(checkpoint["opt"])
        iteration, spent, played = checkpoint["it"], checkpoint["spent"], checkpoint["played"]
        print(f"接著練：第 {iteration} 輪，已練 {spent / 3600:.2f} 小時")
    if not args.normal:
        low_priority()
    started = time.time() - spent
    log = (out / "log.jsonl").open("a", encoding="utf-8")

    def save():
        PolicyNet(net.numpy()).save(out / "policy.npz")
        tmp = out / "ckpt.tmp"
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "it": iteration, "spent": time.time() - started, "played": played,
                    "setup": setup}, tmp)
        os.replace(tmp, ckpt)

    with Pool(args.workers, initializer=None if args.normal else low_priority) as pool:
        while iteration < args.iters if args.iters else time.time() - started < args.hours * 3600:
            round_started = time.time()
            frac = iteration / args.iters if args.iters else min(1.0, (round_started - started) / (args.hours * 3600))
            rng = np.random.default_rng([args.seed, iteration])
            seed0 = TRAIN_SEED + iteration * args.games
            weights = net.numpy()
            snaps = sorted(out.glob("snap_*.npz"))
            roll = rng.random(args.games)

            def controls(index):
                who = "old" if snaps and roll[index] < args.old else "cur"
                return ("cur", who) if index % 2 else (who, "cur")
            tasks = make_tasks(args.games, args.workers, decks, rng, seed0, controls, args.swap, often, args.often_rate, weights=weights,
                               olds=snaps, record="cur")
            cfg = {"keep": args.keep, "epochs": args.epochs, "batch": args.batch, "ent": args.ent * (1 - 0.8 * frac)}
            lr = args.lr * (1 - 0.9 * frac)
            for param_group in opt.param_groups:
                param_group["lr"] = lr
            results = pool.map(work, tasks, chunksize=1)
            learn_started = time.time()
            data = join([result["data"] for result in results])
            if old is not None:
                data["known"] = familiar(data, new).astype(np.float32)
            info = update(net, opt, data, dev, cfg, old)
            iteration += 1
            played += args.games
            row = {"it": iteration, "hours": round((time.time() - started) / 3600, 4), "games": played,
                   "rows": len(data["act"]), "play_s": round(learn_started - round_started, 1), "learn_s": round(time.time() - learn_started, 1), **info}
            score, count = learner_score(results, "old")
            if count:
                row["vs_old"] = round(score / count, 3)
            if iteration % 25 == 0:
                PolicyNet(net.numpy()).save(out / f"snap_{iteration:05d}.npz")
            if iteration % args.eval_every == 0:
                past = past_self(sorted(out.glob("snap_*.npz")), iteration)
                for key, exam_decks in exams.items() if past else ():
                    tasks = make_tasks(args.eval_games, args.workers, exam_decks, rng, EVAL_SEED,
                                       lambda index: ("cur", "old") if index % 2 else ("old", "cur"), weights=net.numpy(),
                                       olds=[past], greedy=True)
                    results = pool.map(work, tasks, chunksize=1)
                    score, count = learner_score(results, "old")
                    row[key], row[key + "_by"] = round(score / count, 4), score_by_group(results)
                save()
            log.write(json.dumps(row) + "\n")
            log.flush()
            print(" ".join(f"{key}={value}" for key, value in row.items()), flush=True)
    save()
    print(f"完成：{iteration} 輪、{played} 場，{out / 'policy.npz'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
