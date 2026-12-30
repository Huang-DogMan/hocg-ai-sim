"""產生瀏覽器版的網站：不用伺服器，Python 在訪客的瀏覽器裡跑（Pyodide）。輸出到 .cache/site/（不進 git）。

用法：python -I tools/build_site.py --serve      # 產生，並在這台電腦開 http://127.0.0.1:8771/
      python -I tools/build_site.py --no-images  # 不放卡圖和官方卡背
      python -I tools/build_site.py --phone      # 給手機測試：同一個 Wi-Fi 開得到，不放卡圖，輸出到 .cache/site_phone/

卡圖的權利屬於 Cover，不在本專案的授權範圍內（README 的「權利聲明」）。
Pyodide 的檔案第一次會從 jsDelivr 下載到 .cache/pyodide/，核對內容後才用。
"""

import argparse
import gzip
import hashlib
import json
import shutil
import socket
import subprocess
import sys
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from holotcg import app, card_art, card_images  # noqa: E402

VERSION = "314.0.8"
URL = f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/"
FILES = {
    "pyodide.mjs": "1bb8cc14f9405aaa7cd4e00c12edd0a8539de9cc026618d6ee5a9663f367dc70",
    "pyodide.asm.mjs": "22514b8be6980e28a02c8b1d6387ce8dfe666fc4edf8d547cff5dce29ff4d972",
    "pyodide.asm.wasm": "e14d49ceca9b4a0e274ea918f3a898de2d3880b6e5573a6cfe1a2267ecc70329",
    "python_stdlib.zip": "2bd3394a145bfbbe5bbc9d9d6ab9136abbb986c6fef6c142b3a2962227aa5c28",
    "pyodide-lock.json": "5dc2fc119108bc148c7457dc86e7675b5c87e1cafd420b9c34c1eaef7b36c010",
    "numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl": "a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf",
}
SITE, WEB = ROOT / ".cache" / "site", ROOT / "holotcg" / "web"
HELPERS = 6  # 最多幾個 Worker 一起算提示
REVIEWERS = 10  # 最多幾個 Worker 一起分析覆盤（分析完就關掉）


def pyodide() -> Path:
    d = ROOT / ".cache" / "pyodide" / VERSION
    d.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        f = d / name
        if not f.is_file():
            with urllib.request.urlopen(URL + name, timeout=60) as r:
                body = r.read()
            if hashlib.sha256(body).hexdigest() != sha:
                raise SystemExit(f"{name} 的內容和記下的不一樣，沒有使用")
            f.write_bytes(body)
    return d


def app_files() -> list[Path]:
    """瀏覽器裡的 Python 要用的檔案：程式、畫面範本、牌組、卡片和模型。"""
    out = [f for f in (ROOT / "holotcg").rglob("*") if f.is_file() and "__pycache__" not in f.parts and f.parent.name not in ("sounds", "site")]
    out += [f for f in (ROOT / "decks").rglob("*.json")]
    model = ROOT / "models" / "policy.npz"
    return sorted(out) + [ROOT / "data" / "all_cards.json", *([model] if model.is_file() else [])]


def precompile(site: Path, app_zip: Path) -> bool:
    """先把 Python 程式編譯好（precompile.mjs），開啟時不用在手機上重編。沒有 node 就照原樣放原始檔：一樣能玩，只是開啟比較久。"""
    node, std = shutil.which("node"), site / "py" / "python_stdlib.zip"
    if not (site / "py" / "pyodide.mjs").is_file():
        return False
    if not node:
        print("沒有安裝 node，不能先編譯：手機開啟會比較久")
        return False
    out, lib = app_zip.with_name("compiled.zip"), app_zip.with_name("stdlib.zip")
    subprocess.run([node, str(Path(__file__).with_name("precompile.mjs")), (site / "py").as_posix(), str(app_zip), str(out), str(lib)], check=True)
    out.replace(app_zip)
    lib.replace(std)
    return True


def build(site: Path = SITE, images: bool = True) -> Path:
    site.mkdir(parents=True, exist_ok=True)
    for old in site.glob("app.*.zip"):
        old.unlink()
    for name, src in (("py", pyodide()), ("sounds", WEB / "sounds")):
        shutil.copytree(src, site / name, dirs_exist_ok=True)
    pics = {**{n: f for n in app.card_numbers() if (f := card_images.source(n))}, **card_art.files()} if images else {}  # 卡號是原版的圖，「卡號__版本」是異圖
    art = sorted(pics)
    if not images and (site / "art").is_dir():
        shutil.rmtree(site / "art")

    def shrink(key):
        to, src = site / "art" / f"{key}.webp", pics[key]
        if not to.is_file() or to.stat().st_mtime < src.stat().st_mtime:
            to.write_bytes(card_images.small(src)[1])
    if art:
        (site / "art").mkdir(exist_ok=True)
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(shrink, art))
    z = site / "app.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as out:
        for f in app_files():
            out.write(f, f.relative_to(ROOT).as_posix())
    ready = precompile(site, z)
    name = f"app.{hashlib.sha256(z.read_bytes()).hexdigest()[:12]}.zip"  # 內容變了網址就變，瀏覽器才不會用到舊的
    z.replace(site / name)
    (site / "site.json").write_text(json.dumps({"art": art, "css": card_images.table_css() if images else ""}), encoding="utf-8")
    game = (WEB / "site" / "game.mjs").read_text(encoding="utf-8").replace("__APP__", name).replace("__BASE__", "/" if ready else "/app").replace("__HELPERS__", str(HELPERS)).replace("__REVIEWERS__", str(REVIEWERS))
    (site / "game.mjs").write_text(game, encoding="utf-8")
    for f in ("site.js", "licenses.txt"):
        shutil.copy2(WEB / "site" / f, site / f)
    urls = {k: f"art/{k}.webp" for k in art}
    html = app.index_html({k: u for k, u in urls.items() if card_art.SEP in k}, images, {k: u for k, u in urls.items() if card_art.SEP not in k})
    html = html.replace("<head>", '<head><script src="site.js"></script>', 1)
    (site / "index.html").write_text(html, encoding="utf-8")
    return site


@lru_cache(64)
def zipped(path: Path, mtime: float) -> bytes:
    return gzip.compress(path.read_bytes(), 6)


class Files(SimpleHTTPRequestHandler):
    PACK = {".wasm", ".mjs", ".js", ".json", ".html", ".css"}  # 壓縮再傳（Python 核心 9.4 MB → 3.5 MB），真的網站也會這樣做

    def do_GET(self):
        f = Path(self.translate_path(self.path))
        f = f / "index.html" if f.is_dir() else f
        if f.suffix not in self.PACK or not f.is_file() or "gzip" not in self.headers.get("Accept-Encoding", "") or self.headers.get("If-Modified-Since"):
            super().do_GET()  # 已經有舊的：照原本的做法問有沒有變
            return
        body = zipped(f, f.stat().st_mtime)
        self.send_response(200)
        for k, v in (("Content-Type", self.guess_type(str(f))), ("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding"),
                     ("Content-Length", str(len(body))), ("Last-Modified", self.date_time_string(f.stat().st_mtime))):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm", ".ogg": "audio/ogg", ".webp": "image/webp"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")  # 每次都問有沒有變，改了重新整理就看得到
        super().end_headers()

    def log_message(self, *args):
        pass


def lan_address() -> str:
    """這台電腦在家裡網路上的位址（不會真的送出資料）。"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]


def server(site: Path, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), lambda *a: Files(*a, directory=str(site)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-images", action="store_true", help="不放卡圖")
    ap.add_argument("--serve", action="store_true", help="產生後在這台電腦開起來")
    ap.add_argument("--phone", action="store_true", help="給手機測試：同一個 Wi-Fi 開得到，不放卡圖")
    ap.add_argument("--port", type=int, default=8771)
    args = ap.parse_args()
    if args.phone:  # 別台裝置也看得到，所以不放卡圖；另外一個資料夾，才不會刪掉原本的圖
        args.no_images = args.serve = True
    site = build(SITE.with_name("site_phone") if args.phone else SITE, images=not args.no_images)
    size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file())
    print(f"{site}：{size / 1e6:.0f} MB" + ("" if args.no_images else "（有卡圖，權利屬於 Cover）"))
    if args.serve:
        print(f"開啟 http://127.0.0.1:{args.port}/（Ctrl+C 結束）")
        if args.phone:
            print(f"手機連同一個 Wi-Fi，開 http://{lan_address()}:{args.port}/（同一個網路的人都開得到，測完就關掉）", flush=True)
        server(site, args.port, "0.0.0.0" if args.phone else "127.0.0.1").serve_forever()


if __name__ == "__main__":
    main()
