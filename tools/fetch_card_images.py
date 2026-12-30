"""下載卡圖到 .cache/card_images/（不進 git）。

卡圖的權利屬於 Cover，不在本專案的授權範圍內（README 的「權利聲明」）。原圖留在 .cache，網站用縮小過的。

用法：python -I tools/fetch_card_images.py            # 所有能對戰的卡（holotcg.effects.PLAYABLE_CARDS）
      python -I tools/fetch_card_images.py hBP09-001  # 指定卡號
      python -I tools/fetch_card_images.py --table    # 只抓卡背和卡桌（官方新手頁的圖，沒指定卡號時也會一起抓）
- 用卡號搜尋日版官方卡表，取最新的版本，從卡頁找圖片網址。
- 已經下載過的不會重抓；要更新就刪掉 .cache/card_images/ 裡那張。
"""

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / ".cache" / "card_images"
NAMES = ROOT / "decks" / "training" / "base_art.json"  # 每張抓的是哪個版本，收錄卡片標稀有度用
BASE = "https://hololive-official-cardgame.com"
UA = {"User-Agent": "Mozilla/5.0"}


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read()
    time.sleep(0.5)
    return body


def page_id(number: str) -> int:
    """用卡號搜尋，取這個卡號最新的版本（再版時文字可能改過措辭）。"""
    html = get(f"{BASE}/cardlist/cardsearch_ex?keyword={number}&view=image&page=1").decode("utf-8")
    ids = sorted(int(i) for i, img in re.findall(r'cardlist/\?id=(\d+)[^>]*><img src="[^"]*/([^/"]+)\.png"', html)
                 if img.split("_")[0] == number)
    if not ids:
        raise ValueError(f"官方卡表找不到 {number}")
    return ids[-1]


def image_path(number: str) -> str:
    html = get(f"{BASE}/cardlist/?id={page_id(number)}&view=text").decode("utf-8")
    m = re.search(rf'src="(/wp-content/images/cardlist/[^"]*/{re.escape(number)}_[^"/]*\.(?:png|jpg|webp))"', html)
    if not m:
        raise ValueError(f"{number}：官方卡頁裡找不到卡圖")
    return m.group(1)


OFFICIAL = ROOT / ".cache" / "official"
GUIDE = "/wp-content/uploads/2024/07/"  # 新手頁 https://hololive-official-cardgame.com/beginners/ 的圖
BACKS = {"back_main": ("img_sec4_01-pc.jpg", (1264, 57, 1573, 486)), "back_cheer": ("img_sec4_02-pc.jpg", (1049, 57, 1359, 486))}
# 場地圖上印的格子和文字：抹掉，格子由畫面自己畫（位置照我們的卡桌）
PRINTED = [(40, 32, 382, 550), (40, 668, 292, 1008), (330, 712, 690, 1000), (530, 100, 786, 520), (918, 100, 1174, 520),
           (1324, 100, 1580, 520), (1656, 32, 2000, 286), (1744, 314, 2000, 658), (1744, 666, 2000, 1010), (465, 575, 1650, 690), (1180, 975, 1650, 1010)]


def fetch_table() -> None:
    """卡背兩張（各有直的、橫的）和卡桌的底圖，存到 .cache/official/（不進 git，只給本機的畫面用）。"""
    import io

    import numpy as np
    from PIL import Image, ImageFilter

    OFFICIAL.mkdir(parents=True, exist_ok=True)

    def source(name):
        f = OFFICIAL / name
        if not f.exists():
            f.write_bytes(get(BASE + GUIDE + name))
        return Image.open(io.BytesIO(f.read_bytes())).convert("RGB")

    for out, (name, box) in BACKS.items():
        im = source(name).crop(box).resize((300, 419), Image.LANCZOS)
        im.save(OFFICIAL / f"{out}.png")
        im.rotate(90, expand=True).save(OFFICIAL / f"{out}_land.png")
    im = source("img_sec4_04.jpg")
    mask = Image.new("L", im.size, 255)
    for box in PRINTED:
        mask.paste(0, box)
    out = np.asarray(im, dtype=float)
    keep = np.asarray(mask.filter(ImageFilter.GaussianBlur(5)), dtype=float)[..., None] / 255
    keep = np.clip(keep * 2 - 1, 0, 1)  # 格子邊緣慢慢接過去
    hole = np.asarray(im, dtype=float) * (np.asarray(mask)[..., None] / 255)
    fill, done = np.zeros_like(out), np.zeros(out.shape[:2] + (1,))
    for r in (12, 30, 70, 160):  # 印刷的格子用附近的顏色補：近的先補，補不到的再看遠一點
        blur = lambda x: np.asarray(Image.fromarray(x.clip(0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(r)), dtype=float)
        weight = blur(np.asarray(mask, dtype=float))[..., None] / 255
        k = np.clip(weight * 4, 0, 1) * (1 - done)
        fill += k * blur(hole) / np.maximum(weight, 0.02)
        done += k
    fill = fill / np.maximum(done, 0.01)
    out = out * keep + fill * (1 - keep)
    mat = Image.fromarray(out.clip(0, 255).astype("uint8")).resize((1200, 614), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
    table = Image.new("RGB", (1200, 1228))  # 對手的場地轉 180 度，兩張接在一起
    table.paste(mat.rotate(180), (0, 0))
    table.paste(mat, (0, 614))
    table.save(OFFICIAL / "table.png")


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] == "--table":
        fetch_table()
        if len(sys.argv) > 1:
            return 0
    if len(sys.argv) > 1:
        numbers = sys.argv[1:]
    else:
        from holotcg.effects import PLAYABLE_CARDS
        numbers = sorted(PLAYABLE_CARDS)
    OUT.mkdir(parents=True, exist_ok=True)
    got, skipped, names = 0, 0, json.loads(NAMES.read_text(encoding="utf-8")) if NAMES.is_file() else {}
    for number in numbers:
        if any((OUT / f"{number}{ext}").exists() for ext in (".png", ".jpg", ".webp")):
            skipped += 1
            continue
        path = image_path(number)
        (OUT / f"{number}{Path(path).suffix}").write_bytes(get(BASE + path))
        names[number] = path.split("/cardlist/")[1]
        NAMES.write_text(json.dumps(dict(sorted(names.items())), ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")
        got += 1
    print(f"下載 {got} 張，已經有的 {skipped} 張，存在 {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
