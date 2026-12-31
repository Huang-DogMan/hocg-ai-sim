"""覆盤分析：替一場對局算勝率曲線和每個選擇的勝率，輸出含分析的重播畫面。

用法：python -I tools/analyze.py replays/xxx.json [--rollouts 32] [--curve 48] [--players 0,1] [--jobs N]
- --rollouts：每個選項模擬幾場（0 = 不分析選擇）
- --curve：勝率曲線每一步模擬幾場（0 = 不畫曲線）
- --players：分析哪幾位玩家的選擇（0 是 P1）
輸出：同一個資料夾的 xxx.analysis.json 和 xxx.analysis.html
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from holotcg.analysis import analyze_record  # noqa: E402
from holotcg.replay_view import write_html  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("record")
    ap.add_argument("--rollouts", type=int, default=32)
    ap.add_argument("--curve", type=int, default=48)
    ap.add_argument("--players", default="0,1")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-images", action="store_true", help="不放卡圖（檔案小，可以給別人看）")
    args = ap.parse_args()

    path = Path(args.record)
    rec = json.loads(path.read_text(encoding="utf-8"))
    players = tuple(int(x) for x in args.players.split(",") if x != "")
    t0 = time.perf_counter()

    def progress(done, total):
        if done % 20 == 0 or done == total:
            print(f"  {done}/{total} 步（{time.perf_counter() - t0:.0f} 秒）", flush=True)

    an = analyze_record(rec, args.rollouts, args.curve, players, jobs=args.jobs, seed=args.seed, progress=progress)
    stem = path.with_suffix("")
    Path(f"{stem}.analysis.json").write_text(json.dumps(an, ensure_ascii=False), encoding="utf-8")
    names = rec.get("players") or ["P1", "P2"]
    out = write_html(rec, f"{stem}.analysis.html", title=f"覆盤：{' 對 '.join(names)}", analysis=an,
                     images=not args.no_images)
    print(out)


if __name__ == "__main__":
    main()
