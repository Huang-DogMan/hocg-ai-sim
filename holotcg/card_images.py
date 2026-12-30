"""卡圖：從 .cache/card_images/（tools/fetch_card_images.py 下載）讀出來，縮小後轉成 data URI 放進本機的 HTML。

卡圖的權利屬於 Cover。原圖留在 .cache（不進 git），畫面和網站用縮小過的。
沒有下載卡圖時一切照舊，畫面用文字和顏色。
"""

from __future__ import annotations

import base64
import io
from functools import lru_cache
from pathlib import Path

from . import card_art

CACHE = Path(__file__).resolve().parent.parent / ".cache" / "card_images"
WIDTH = 300  # 畫面上最大顯示寬度約 260px


def source(number: str) -> Path | None:
    for ext in (".png", ".jpg", ".webp"):
        path = CACHE / f"{number}{ext}"
        if path.is_file():
            return path
    return None


def data_uri(number: str) -> str | None:
    src = source(number)  # 沒有圖的不記住：之後補抓了，伺服器不用重開
    return _encode(src) if src else None


def _encode(src: Path) -> str:
    mime, body = small(src)
    return f"data:{mime};base64,{base64.b64encode(body).decode()}"


def art_uri(key: str) -> str | None:
    """某個版本的卡圖（card_art 的寫法）。"""
    src = card_art.files().get(key)
    return _encode(src) if src else None


@lru_cache(maxsize=None)
def small(src: Path) -> tuple[str, bytes]:
    """縮小後的圖：(種類, 內容)。"""
    try:
        from PIL import Image
    except ImportError:  # 沒有 Pillow 就原檔放進去（比較大）
        mime = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}[src.suffix[1:]]
        return mime, src.read_bytes()
    image = Image.open(src).convert("RGBA")  # 先轉 RGBA，透明的圓角鋪白底
    background = Image.new("RGB", image.size, (255, 255, 255))
    background.paste(image, mask=image.getchannel("A"))
    image = background
    if image.width > WIDTH:
        image = image.resize((WIDTH, round(image.height * WIDTH / image.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=80, method=6)
    return "image/webp", buffer.getvalue()


OFFICIAL = CACHE.parent / "official"  # 官方的卡背和卡桌底圖（tools/fetch_card_images.py --table）


@lru_cache(maxsize=None)
def _table_image(name: str, width: int) -> str | None:
    path = OFFICIAL / f"{name}.png"
    if not path.is_file():
        return None
    from PIL import Image
    image = Image.open(path).convert("RGB")
    if image.width > width:
        image = image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", quality=82, method=6)
    return f"data:image/webp;base64,{base64.b64encode(buffer.getvalue()).decode()}"


def table_css() -> str:
    """官方卡背和卡桌的樣式。沒下載的就不寫，用 board.css 畫的。"""
    rules = []
    for cls, name in ((".card.back", "back_main"), (".card.back.land", "back_main_land"),
                      (".card.back.cheer", "back_cheer"), (".card.back.cheer.land", "back_cheer_land")):
        uri = _table_image(name, 220)
        if uri:
            rules.append(f"{cls}{{background:url({uri}) center/100% 100%;border:0}}")
    uri = _table_image("table", 1200)
    if uri:
        rules.append(f".table{{background:linear-gradient(rgba(28,26,84,.34),rgba(28,26,84,.34)),url({uri}) center/100% 100%}}")
    return "\n" + "\n".join(rules) + "\n"
