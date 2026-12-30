"""練完一段後的考試：要不要接著練、舊牌組有沒有退步、新推し會不會打。

用法：python -I tools/exam.py 新.npz 上一段.npz [--now models/policy.npz] [--new risu,tsuzuri] [--focus watame,subaru] [--reps 23]
1. 對上一段：每種推し輪流當主角，對手是其他推し。整體不到 52%、也沒有推し明顯進步，就停。
2. 對現在用的模型（--now）：只考練過的舊推し（不含 --new）。整體 ≥50%，而且沒有一種明顯變差才算過。
3. --new：新推し（可以寫好幾種）拿考試牌組，對手是現在用的模型拿其他推し。門檻 --goal（預設 35%）。
4. --focus：這幾種推し另外多打（--more 倍場數），確認小幅的進退步。
同一副牌、同一個種子，先後攻各半；同樣的牌局讓舊的自己打一次當基準，牌的強弱會抵銷。明顯＝差超過 2.8 倍標準誤（一次看很多種推し，所以比較嚴）。
"""

import argparse
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from holotcg import selfplay  # noqa: E402
from holotcg import training_decks as td  # noqa: E402
from holotcg.policy import PolicyNet  # noqa: E402

BETTER_AT = 2.8  # 差距超過幾個標準誤才算真的變好或變差


def games(heroes, foes, reps: int, seed: int, exam: bool = False) -> dict[str, list[tuple]]:
    """{主角推し: [(主角的牌, 對手的牌, 種子, 主角坐哪)]}：每種對手場次相同，同一個種子兩個座位各打一場。exam：主角拿考試牌組。"""
    G, mine = td.groups(), td.groups(exam=exam)
    return {g: [(mine[g][i % len(mine[g])], G[h][(i * 3 + b) % len(G[h])], seed + a * 100_000 + i * 20 + b, seat)
                for i in range(reps) for b, h in enumerate(foes) if h != g for seat in (0, 1)] for a, g in enumerate(heroes)}


def work(task) -> list[float]:
    me, foe, rows = task
    nets = {"me": PolicyNet.load(me), "foe": PolicyNet.load(foe)}
    gs = [(a, b, s, ("me", "foe")) if seat == 0 else (b, a, s, ("foe", "me")) for a, b, s, seat in rows]
    got = selfplay.play(gs, nets, 0, greedy=True)["scores"]
    return [float(x if row[3] == 0 else 1 - x) for x, row in zip(got, rows)]


def run(pool, rows: dict) -> dict:
    """{名字: (主角的模型, 對手的模型, 牌局)} → {名字: 每組種子（兩場）的平均分數}。"""
    tasks = [(k, (str(m), str(f), gs[i:i + 100])) for k, (m, f, gs) in rows.items() for i in range(0, len(gs), 100)]
    out: dict = {}
    for (k, _), r in zip(tasks, pool.map(work, [t for _, t in tasks], chunksize=1)):
        out.setdefault(k, []).extend(r)
    return {k: np.array(v).reshape(-1, 2).mean(1) for k, v in out.items()}


def standard_error(gains) -> float:
    return float(gains.std(ddof=1) / len(gains) ** 0.5)


def compare(new: dict, old: dict) -> dict:
    """new、old：{推し: 每組種子的分數}，同樣的牌局。"""
    x = np.concatenate(list(new.values()))
    d = {g: new[g] - old[g] for g in new}
    return {"games": 2 * len(x), "rate": float(x.mean()), "ci": 1.96 * standard_error(x), "gain": {g: (float(v.mean()), 1.96 * standard_error(v)) for g, v in d.items()},
            "better": [g for g, v in d.items() if v.mean() > BETTER_AT * standard_error(v)], "worse": [g for g, v in d.items() if v.mean() < -BETTER_AT * standard_error(v)]}


def versus(pool, new, old, lists: dict) -> dict:
    r = run(pool, {(w, g): (n, old, lists[g]) for g in lists for w, n in (("new", new), ("old", old))})
    return compare({g: r["new", g] for g in lists}, {g: r["old", g] for g in lists})


def show(title: str, c: dict) -> str:
    rows = "、".join(f"{g} {100 * m:+.1f}±{100 * e:.1f}" for g, (m, e) in c["gain"].items())
    return (f"{title}：{c['rate']:.1%} ±{c['ci']:.1%}（{c['games']} 場）\n  各推し的差：{rows}\n"
            f"  明顯進步：{'、'.join(c['better']) or '沒有'}；明顯變差：{'、'.join(c['worse']) or '沒有'}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("nets", nargs=2, metavar=("新", "上一段"))
    ap.add_argument("--now", default=str(ROOT / "models" / "policy.npz"))
    ap.add_argument("--new", default="")
    ap.add_argument("--goal", type=float, default=0.35)
    ap.add_argument("--focus", default="")
    ap.add_argument("--more", type=int, default=4)
    ap.add_argument("--reps", type=int, default=23)
    ap.add_argument("--workers", type=int, default=14)
    a = ap.parse_args()
    new, prev, now = (Path(x).resolve() for x in (*a.nets, a.now))
    every, focus, fresh = list(td.groups()), [g for g in a.focus.split(",") if g], [g for g in a.new.split(",") if g]
    old = [g for g in every if g not in fresh]
    bad = [g for g in focus if g not in old] + [g for g in fresh if g not in td.groups(exam=True)]
    if bad:
        print(f"沒有這些推し（或沒有考試牌組）：{bad}")
        return 1
    with Pool(a.workers) as pool:
        seg = versus(pool, new, prev, games(every, every, a.reps, 96_000_000))
        print(show("1. 對上一段", seg), "\n  →", "可以接著練" if seg["rate"] >= 0.52 or seg["better"] else "停", flush=True)
        base = versus(pool, new, now, games(old, old, a.reps, 97_000_000))
        print(show("2. 舊推し對現在用的模型", base), "\n  →", "過" if base["rate"] >= 0.5 and not base["worse"] else "沒過", flush=True)
        for name in fresh:
            gs = games([name], old, 5 * a.reps, 98_000_000, exam=True)[name]
            r = run(pool, {"new": (new, now, gs), "now": (now, now, gs)})
            print(f"3. {name} 的考試牌組（{len(gs)} 場）：新 {r['new'].mean():.1%} ±{1.96 * standard_error(r['new']):.1%}，現在用的 {r['now'].mean():.1%}\n  →",
                  "過" if r["new"].mean() >= a.goal else "沒過", flush=True)
            foes = [td.group_of(g[1]) for g in gs[::2]]
            print("  各對手：" + "、".join(f"{g} {np.mean([x for x, f in zip(r['new'], foes) if f == g]):.0%}" for g in old))
        if focus:
            print(show("4. 加場數，對現在用的模型", versus(pool, new, now, games(focus, old, a.more * a.reps, 99_000_000))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
