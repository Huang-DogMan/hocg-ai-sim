"""隨機 AI 對打大量對局，不能當機、不能出現違規場面、同一種子結果相同。

用法：python -I tools/stress.py [場數] [--no-check] [--decks 代號,代號]
- 每一步都跑 check_invariants（--no-check 可關掉，用來量純速度）。
- 每 100 場抽一場，用 record → replay 重跑一次，確認結果完全相同。
  --any：雙方都從所有能對戰的卡隨機組牌（--must 卡號,卡號 指定一定要放的卡，每副隨機挑 4 種）。--start N：從第 N 場開始（分開同時跑用）。
- 每場從全部入賞牌組（含考試用的）隨機抽兩副，--decks 只從指定的抽；先後攻由引擎抽籤。
"""

import random
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

from holotcg.cards import training_decks  # noqa: E402
from holotcg.deckbuild import random_any_deck  # noqa: E402
from holotcg.engine import apply, legal_actions, new_game, record, replay  # noqa: E402
from holotcg.play import deck  # noqa: E402
from holotcg.validate import check_invariants  # noqa: E402


def arg(name: str, default: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 10000
    check = "--no-check" not in sys.argv
    names = [x for x in arg("--decks", "").split(",") if x] or list(training_decks())
    start = int(arg("--start", "0"))
    results: Counter = Counter()
    decisions = 0
    turns = 0
    failures = []
    t0 = time.perf_counter()
    for g in range(start, start + n):
        r = random.Random(g)
        if "--any" in sys.argv:
            must = [n for n in arg("--must", "").split(",") if n]
            d0, d1 = (random_any_deck(r, tuple(r.sample(must, min(4, len(must))))) for _ in range(2))
        else:
            d0, d1 = deck(r.choice(names)), deck(r.choice(names))
        try:
            state = new_game(d0, d1, seed=g)
            r = random.Random(10**6 + g)
            if check:
                check_invariants(state)
            while not state.over:
                apply(state, r.choice(legal_actions(state)))
                decisions += 1
                if check:
                    check_invariants(state)
                if state.turn > 400:
                    raise RuntimeError("超過 400 回合，可能卡住")
            turns += state.turn
            results[state.result] += 1
            if g % 100 == 0:
                again = replay(record(state, d0, d1))
                assert again.result == state.result and again.players == state.players, "重現結果不同"
        except Exception:
            failures.append((g, traceback.format_exc()))
            if len(failures) >= 5:
                break
        if (g + 1) % 1000 == 0:
            print(f"{g + 1} 場，{time.perf_counter() - t0:.0f} 秒", flush=True)
    sec = time.perf_counter() - t0
    done = sum(results.values())
    print(f"\n完成 {done} 場，失敗 {len(failures)} 場，{sec:.1f} 秒（{done / sec:.1f} 場/秒，"
          f"{decisions / sec:.0f} 個決定/秒），平均 {turns / max(done, 1):.1f} 回合、"
          f"{decisions / max(done, 1):.0f} 個決定")
    print("結果：", dict(results))
    for g, tb in failures:
        print(f"\n第 {g} 場失敗：\n{tb}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
