"""下載每副牌用到的卡圖版本（異圖、稀有度）。重建網站前跑一次。

用法：python -I tools/fetch_card_art.py
- 要哪些圖寫在 decks/training/art.json：{牌組代號: {牌組檔裡的卡號: [[圖檔路徑, 張數], …]}}。同一卡號混放幾種版本時依牌組順序列出。
- 異圖的吶喊在牌組檔裡換成了普通版的卡號（例如 hY03-017 → hY03-001），圖檔路徑仍是原本的異圖。
- 只影響外觀：引擎和 AI 只看卡號。
- 圖存到 .cache/card_art/<圖檔路徑>（不進 git，權利屬於 Cover）；下載過的不重抓。
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from fetch_card_images import BASE, get  # noqa: E402

from holotcg.cards import DECKS  # noqa: E402

ART = DECKS / "training" / "art.json"
OUT = ROOT / ".cache" / "card_art"
IMG = re.compile(r"\w+/[\w-]+\.(png|jpg|webp)")  # 例如 hBP07/hBP07-001_OUR.png


def images_of(art: dict) -> list[str]:
    """art.json 裡全部的圖檔路徑，不重複。"""
    images = sorted({i for deck in art.values() for versions in deck.values() for i, _ in versions})
    for i in images:
        if not IMG.fullmatch(i):
            raise ValueError(f"看不懂的圖檔路徑：{i}")
    return images


def main() -> int:
    images = images_of(json.loads(ART.read_text(encoding="utf-8")))
    print(f"{len(images)} 種卡圖版本", flush=True)
    got, failed = 0, []
    for i in images:
        path = OUT / i
        if path.exists():
            continue
        try:
            body = get(f"{BASE}/wp-content/images/cardlist/{i}")
        except OSError as e:
            failed.append(f"{i}：{e}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        got += 1
    print(f"下載 {got} 張，已經有的 {len(images) - got - len(failed)} 張，存在 {OUT}")
    if failed:
        print("抓不到：\n" + "\n".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
