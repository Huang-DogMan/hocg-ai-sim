"""產生一場對局的回放畫面（HTML，直接用瀏覽器開）。

用法：
  python -I tools/make_replay.py                       # 規則式 AI（めら）對隨機 AI（ムーナ），種子 0
  python -I tools/make_replay.py --seed 7 --p1 policy:azki --p2 rule:ZUA9A  # 推し的代號，或某一副入賞牌組
  python -I tools/make_replay.py --record replays/xxx.json   # 用存好的對局紀錄
輸出：replays/ 下的 .json（對局紀錄）和 .html（回放）。
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from holotcg.agents import make_ai  # noqa: E402
from holotcg.engine import record  # noqa: E402
from holotcg.play import deck, play_game  # noqa: E402
from holotcg.replay_view import write_html  # noqa: E402
from holotcg.training_decks import groups, typical  # noqa: E402


def make_agent(kind: str, seed: int):
    return make_ai(kind, seed)


def parse_side(text: str) -> tuple[str, str]:
    """rule:azki（那種推し有代表性的牌組）或 rule:ZUA9A（指定一副）。沒寫牌組就用めら。"""
    kind, _, key = text.partition(":")
    key = key or "mela"
    return kind, typical(key) if key in groups() else key


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--p1", default="rule:mela")
    ap.add_argument("--p2", default="random:moona")
    ap.add_argument("--record", help="用存好的對局紀錄（JSON）")
    ap.add_argument("--out", default=str(ROOT / "replays"))
    ap.add_argument("--no-images", action="store_true", help="不放卡圖（檔案小，可以給別人看）")
    args = ap.parse_args()

    out = Path(args.out)
    if args.record:
        rec = json.loads(Path(args.record).read_text(encoding="utf-8"))
        stem = Path(args.record).stem
    else:
        sides = [parse_side(args.p1), parse_side(args.p2)]
        decks = [deck(d) for _, d in sides]
        agents = [make_agent(k, args.seed + 1000 * (i + 1)) for i, (k, _) in enumerate(sides)]
        state = play_game(decks[0], decks[1], agents, seed=args.seed)
        rec = record(state, decks[0], decks[1])
        rec["players"] = [f"{k}（{d}）" for k, d in sides]
        stem = f"seed{args.seed}_{args.p1.replace(':', '-')}_vs_{args.p2.replace(':', '-')}"
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{stem}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    path = write_html(rec, out / f"{stem}.html", title=f"對局回放：{' 對 '.join(rec.get('players') or ['P1', 'P2'])}",
                      images=not args.no_images)
    print(path)


if __name__ == "__main__":
    main()
