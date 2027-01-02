"""在瀏覽器裡和 AI 對打。只在本機開（127.0.0.1），一次一場。

用法：python -I tools/play_server.py [--port 8770]
然後用瀏覽器開 http://127.0.0.1:8770/
- 每個選擇之後對局紀錄自動存到 replays/human_*.json；打完會輸出重播畫面。
- 輪到你時自動顯示每個選項的估計勝率（「AI 提示」可以關掉）。
- 伺服器重開後要接著打：加上 --resume replays/human_xxx.json。
- 打完可以按「分析這場」，在背景算勝率曲線和你每個選擇的勝率（tools/analyze.py 同一套）；大廳也能補分析以前的對局。
"""

import argparse
import json
import os
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # 分析時開很多行程，每個行程只用一條執行緒才不會互搶（要在 numpy 之前設）

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from holotcg import app, card_art, card_images  # noqa: E402
from holotcg.app import SERVER  # noqa: E402
from holotcg.human import HumanGame  # noqa: E402

SOUNDS = ROOT / "holotcg" / "web" / "sounds"


MAX_BODY = 64 * 1024 * 1024  # 匯入對局的檔案也不會這麼大


class Handler(BaseHTTPRequestHandler):
    def _refused(self) -> bool:
        """只回答自己的網頁。Host 不是這台電腦：別人的網域指到這裡；Origin 不同：別的網站叫瀏覽器送來的。"""
        host = self.headers.get("Host", "")
        ours = host in {f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")}
        if ours and self.headers.get("Origin", f"http://{host}") == f"http://{host}":
            return False
        self.close_connection = True
        self._send(403, b"forbidden", "text/plain")
        return True

    def _send(self, code: int, body: bytes, ctype: str, cache: str = "no-store") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, fmt, *args):  # 不要每個請求都印
        pass

    def do_GET(self):
        if self._refused():
            return
        if self.path in ("/", "/index.html"):
            self._send(200, app.index_html({k: f"/art/{k}" for k in sorted(card_art.files())}).encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            with SERVER.lock:
                self._json(SERVER.state())
        elif self.path == "/api/history":
            self._json({"games": app.history(), "matches": app.matches(), "total": app.finished_count()})
        elif self.path.startswith("/art/"):  # 某個版本的卡圖：只給索引裡有的，用到才抓
            src = card_art.files().get(unquote(self.path[len("/art/"):]))
            if src:
                mime, body = card_images.small(src)
                self._send(200, body, mime, "private, max-age=86400")
            else:
                self._send(404, b"not found", "text/plain")
        elif self.path.startswith("/sounds/"):  # 音效（web/sounds/，CC0）
            f = SOUNDS / Path(unquote(self.path[len("/sounds/"):])).name
            if f.suffix == ".ogg" and f.is_file():
                self._send(200, f.read_bytes(), "audio/ogg", "private, max-age=86400")
            else:
                self._send(404, b"not found", "text/plain")
        elif self.path.startswith("/replays/"):
            name = Path(unquote(self.path[len("/replays/"):])).name  # 只能拿 replays/ 底下的檔案
            f = app.REPLAYS / name
            if f.suffix in (".html", ".json") and f.is_file():
                ctype = "text/html; charset=utf-8" if f.suffix == ".html" else "application/json; charset=utf-8"
                self._send(200, f.read_bytes(), ctype)
            else:
                self._send(404, b"not found", "text/plain")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if self._refused():
            return
        length = self.headers.get("Content-Length") or "0"
        if not length.isdecimal() or int(length) > MAX_BODY:
            self.close_connection = True
            self._json({"error": "內容太大或看不懂"}, 400)
            return
        try:
            body = json.loads(self.rfile.read(int(length)) or b"{}")
            if self.path == "/api/why":  # 要算幾秒：只有記場面時鎖住，算的時候可以繼續打
                with SERVER.lock:
                    work = SERVER.why(body)
                self._json({"diff": work and work()})
                return
            if self.path == "/api/watch":  # 不用鎖：和進行中的對局無關
                self._json(SERVER.post(self.path, body))
                return
            with SERVER.lock:
                out = SERVER.post(self.path, body)
            if out is None:
                self._send(404, b"not found", "text/plain")
            else:
                self._json(out)
        except Exception as e:
            self._json({"error": str(e)}, 400)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--resume", metavar="紀錄檔", help="接著打沒打完的對局，例如 replays/human_xxx.json（只開一個伺服器接，兩邊會寫同一個檔）")
    args = ap.parse_args()
    if args.resume:
        SERVER.game = HumanGame.resume(args.resume)
        print(f"接續 {args.resume}" if SERVER.game else f"{args.resume} 已經打完或格式太舊，不能接續")
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"開啟 http://127.0.0.1:{args.port}/ 開始對打（Ctrl+C 結束）")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
