"""瀏覽器版的 Python 這一側：在 Worker 裡的 Pyodide 執行，回答網頁原本要問伺服器的事。

web/site/game.mjs 載入這裡：先 boot()，之後每個 /api/… 和 /replays/… 都交給 request()。
提示和「差在哪」交給其他 Worker 算（parallel.py），覆盤分析再另外開一組，算的時候可以繼續打。
"""

from __future__ import annotations

import asyncio
import json
import pickle
import traceback
from functools import partial
from pathlib import Path
from urllib.parse import quote, unquote

from . import app, card_art, card_images, parallel
from .analysis import analyze_frame, assemble, recheck_steps
from .human import HumanGame

RUN, SHARES, SHARE_SIZE = None, 1, None  # 把工作送給別的 Worker 的函式、同時送幾份、一份最多幾次模擬（None：剛好分成 SHARES 份）
STOPS = 0  # 玩家關掉提示幾次：正在算的不用再算
REVIEW = None  # 分析覆盤用的另一組 Worker：開幾個 → (送工作的函式, 關掉的函式, 幾個)。和提示分開，分析時照樣能打
TASKS: set = set()  # 正在分析的工作：要留著，不然會被回收
ROLLOUTS, CURVE = 32, 48  # 和本機版相同


def boot(root: str, run, shares: int, replays: str, art: list, css: str = "", review=None, samples: int = 256, share_size: int | None = None,
         search_again: bool = True) -> None:
    """root：網站的網址。art：網站上有的卡圖。沒打完的最近一場接著打（重新整理或關掉分頁之後）。
    samples、share_size：一次提示模擬幾次、一份最多幾次（手機用比較小的）。search_again：每次提示都重新找致勝走法（手機不要）。"""
    global RUN, SHARES, SHARE_SIZE, REVIEW
    RUN, SHARES, SHARE_SIZE, REVIEW, app.HINT_SAMPLES, app.SEARCH_AGAIN = run, shares, share_size, review, samples, search_again
    app.BROWSER, app.REPLAYS = True, Path(replays)
    card_art.ONLINE = set(art)
    card_images.art_uri = lambda key: f"{root}art/{quote(key)}.webp" if key in card_art.ONLINE else None
    card_images.data_uri = card_images.art_uri  # 原版的卡圖用卡號當檔名
    card_images.table_css = lambda: css
    last = max((path for path in app.REPLAYS.glob("human_*.json") if not path.name.endswith(".analysis.json")), default=None)
    if last:
        try:
            app.SERVER.game = HumanGame.resume(last)
        except (ValueError, KeyError, IndexError, TypeError):  # 紀錄壞了：當作沒有，不能讓網頁打不開
            app.SERVER.game = None


def replay(name: str) -> str:
    """一場的重播畫面。只存紀錄，畫面要看的時候才做。"""
    page_path = app.REPLAYS / Path(unquote(name)).name
    if page_path.suffix != ".html":
        raise ValueError("找不到這場對局")
    if not page_path.is_file():
        review = page_path.name.endswith(".analysis.html")
        record_path, analysis_path = page_path.with_name(page_path.name.split(".")[0] + ".json"), page_path.with_suffix(".json")
        if not record_path.is_file() or not analysis_path.is_file():  # 不是覆盤時，兩個是同一個檔
            raise ValueError("找不到這場對局")
        rec = json.loads(record_path.read_text(encoding="utf-8"))
        app.write_html(rec, page_path, title=app.review_title(rec) if review else f"對局重播：{' 對 '.join(app.shown_names(rec))}",
                       analysis=json.loads(analysis_path.read_text(encoding="utf-8")) if review else None)
    return page_path.read_text(encoding="utf-8")


async def analyze(path: Path, rec: dict) -> None:
    """分析一場：每一格交給一個 Worker。自己做選擇的格子比較久，先算，最後才不會只剩一個在忙。"""
    server, me, frame_count = app.SERVER, rec["human_seat"], len(rec["actions"]) + 1
    try:
        run, stop, workers = REVIEW()
    except Exception:  # 開不了 Worker（記憶體不夠、被擋）
        traceback.print_exc()
        server.analyzed(path, rec, None)
        return
    todo = sorted(range(frame_count), key=lambda index: index == frame_count - 1 or rec["actions"][index][0] != me)
    results = [None] * frame_count

    async def work():
        while todo:
            index = todo.pop(0)
            frame = pickle.loads(await run(pickle.dumps(partial(analyze_frame, rec, index, ROLLOUTS, CURVE, (me,), quick=True))))
            if "todo" in frame:
                frame["check"] = await parallel.finish(recheck_steps(*frame.pop("todo")), run, workers)
            results[index] = frame
            server.progress(sum(frame is not None for frame in results), frame_count)
    team = [asyncio.ensure_future(work()) for _ in range(workers)]
    try:
        await asyncio.gather(*team)
        server.analyzed(path, rec, assemble(results, ROLLOUTS, CURVE))
    except Exception:
        traceback.print_exc()
        for task in team:
            task.cancel()
        server.analyzed(path, rec, None)
    finally:
        stop()


async def hint(body: dict) -> dict:
    """眼前選擇的提示。人往下走了、開了別場或關掉提示，就不再算。"""
    server, stops = app.SERVER, STOPS
    steps = server.hint_steps(body)
    if not steps:
        return {"hint": None}
    game, played = server.game, server.game.moved_on()
    return {"hint": await parallel.finish(steps, RUN, SHARES, SHARE_SIZE, lambda: server.game is not game or played() or stops != STOPS)}


async def answer(path: str, body: dict):
    global STOPS
    server = app.SERVER
    if path == "/api/state":
        return server.state()
    if path == "/api/history":
        return {"games": app.history(), "matches": app.matches(), "total": app.finished_count()}
    if path.startswith("/replays/"):
        return {"html": replay(path[len("/replays/"):])}
    if path == "/api/hint":
        if body.get("stop"):
            STOPS += 1
            return {"hint": None}
        return await hint(body)
    if path == "/api/why":
        work = server.why(body)
        return {"diff": work and pickle.loads(await RUN(pickle.dumps(work)))}
    if path == "/api/analyze":
        got = server.to_analyze(str(body["record"]) if body.get("record") else None)
        if got:
            task = asyncio.ensure_future(analyze(*got))
            TASKS.add(task)
            task.add_done_callback(TASKS.discard)
        return server.state()
    out = server.post(path, body)
    if out is None:
        raise ValueError("沒有這個功能")
    return out


async def request(path: str, body: str = "{}") -> str:
    try:
        return json.dumps(await answer(path, json.loads(body or "{}")), ensure_ascii=False)
    except Exception as error:
        return json.dumps({"error": str(error)}, ensure_ascii=False)
