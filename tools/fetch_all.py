"""收錄全部已知卡片的資料，寫進 data/all_cards.json、data/all_qna.json。引擎讀 all_cards.json。

用法：python -I tools/fetch_all.py
- 來源：hocg-fan-sim-assets 的固定 commit（MIT 授權），原始檔存在 .cache/hocg/，移除插圖資訊和英文（有一部分是別人的翻譯，沒有寫授權）。
- 收在這裡不代表能對戰：要先寫效果和測試（holotcg/effects/cards/），卡才會進 PLAYABLE_CARDS。
- 不逐張和官方卡頁核對，直接相信資料。
"""

import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / ".cache"
HOCG_COMMIT = "2f69cf36bf20d91a7d72cd508b9e681fa5f897ae"
HOCG_URL = f"https://raw.githubusercontent.com/Qrimpuff/hocg-fan-sim-assets/{HOCG_COMMIT}/"


def fetch(url: str, path: Path) -> bytes:
    if path.exists():
        return path.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(url), timeout=60) as r:
        body = r.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    time.sleep(1)
    return body

# 來源缺的日文欄位，照官方卡頁補上
JP_FIXES = {
    # 初版官方卡頁（id=587、705）有這行；再版的卡頁（id=2540、2640）沒印，來源跟著缺。
    # 其他 67 種 Buzz 卡都有同樣這行。
    ("hBP03-023", "extra"): "このホロメンがダウンした時、自分のライフ-2",
}


def japanese(value):
    """去掉所有 en 欄位。"""
    if isinstance(value, dict):
        return {k: japanese(v) for k, v in value.items() if k != "en"}
    return [japanese(v) for v in value] if isinstance(value, list) else value


def main() -> None:
    cards = json.loads(fetch(HOCG_URL + "hocg_cards.json", CACHE / "hocg" / "hocg_cards.json"))
    qnas = json.loads(fetch(HOCG_URL + "hocg_qnas.json", CACHE / "hocg" / "hocg_qnas.json"))
    out = {n: {k: v for k, v in cards[n].items() if k != "illustrations"} for n in sorted(cards)}
    for (n, field), jp in JP_FIXES.items():
        if out[n][field].get("jp"):
            sys.exit(f"{n} {field} 來源已經有日文，請移除 JP_FIXES 的這一筆")
        out[n][field] = {"jp": jp, **out[n][field]}
    for name, obj in (("all_cards.json", out), ("all_qna.json", qnas)):
        (DATA / name).write_text(json.dumps(japanese(obj), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"卡片 {len(out)} 種，Q&A {len(qnas)} 則")


if __name__ == "__main__":
    main()
