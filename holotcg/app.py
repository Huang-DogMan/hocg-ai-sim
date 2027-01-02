"""對打網頁背後做的事：開局、出牌、提示、分析、大廳的資料。不含怎麼連線。

- 本機：tools/play_server.py 用 HTTP 呼叫。
- 瀏覽器版：web_worker.py 在瀏覽器裡的 Python（Pyodide）直接呼叫，網站由 tools/build_site.py 產生。
"""

from __future__ import annotations

import json
import os
import random
import sys
import threading
import traceback
from collections import Counter
from functools import lru_cache
from pathlib import Path

from . import backup, card_art, card_images
from .advice import finish, has_model
from .agents import make_ai
from .analysis import analyze_record
from .cards import card_db, training_decks
from .effects import PLAYABLE_CARDS
from .engine import record
from .human import AI_NAMES, HumanGame, shown_names
from .play import deck, play_game
from .replay_view import card_table, page, write_html
from .training_decks import SHARES, code_of, draw_opponent, group_of, groups, newest, results, same_cheers

ROOT = Path(__file__).resolve().parent.parent
BROWSER = sys.platform == "emscripten"  # 瀏覽器版：不能開執行緒和別的行程
REPLAYS = ROOT / "replays"
TEMPLATE = ROOT / "holotcg" / "play_template.html"


class Server:
    def __init__(self):
        self.game: HumanGame | None = None
        self.lock = threading.Lock()
        self.analysis = {"status": None, "file": None, "progress": "", "record": None}  # record：正在分析（或剛分析完）的是哪一場

    def options(self) -> dict:
        decks = {}
        prizes = json.loads(SHARES.read_text(encoding="utf-8"))
        share = prizes["shares"]
        for group in sorted(groups(), key=lambda group: -share.get(group, 0)):  # 每種推し放最新的冠軍牌組，近期常入賞的在前
            key = newest(group)
            deck_info = training_decks()[key]
            decks[key] = {"name": card_db()[deck_info["oshi_choices"][0]].name, "oshi": deck_info["oshi_choices"], "main": deck_info["main"], "cheer": deck_info["cheer"], "share": share.get(group, 0) / prizes["total"]}
        lists = training_decks()
        for key, deck_info in decks.items():
            deck_info["code"], deck_info["decklog"], deck_info["cheer"] = code_of(lists[key]), lists[key]["decklog"], same_cheers(deck_info["cheer"])
            deck_info.update(results()[deck_info["code"]])  # rank、date、event
            deck_info["title"], deck_info["art"] = list_title(lists[key]), card_art.deck_art(deck_info["code"])
        model = has_model()  # 沒有模型時才用人寫規則的 AI，也沒有提示和覆盤分析
        return {"decks": decks, "ais": ["policy"] if model else ["rule", "random"], "model": model, "analyze": model, "minutes": "2～10" if BROWSER else "2～4"}

    def state(self) -> dict:
        out = {"setup": self.options(), "analysis": self.analysis}
        if self.game:
            out["game"] = self.game.view()
        return out

    def new(self, body: dict) -> None:
        match = bool(body.get("match")) and has_model()
        if match:  # 對手一律是 AI，牌組照入賞佔比抽
            body = {**body, "ai_deck": draw_opponent(random.Random()), "ai_oshi": 0, "ai": "policy"}
        ai_name = body.get("ai", "rule")
        if ai_name not in AI_NAMES:  # make_ai 也收檔案路徑，那是給工具用的
            raise ValueError("沒有這個對手")
        self.game = HumanGame(
            match=match,
            human_seat=int(body.get("seat", 0)),
            human_deck=(body["deck"], int(body.get("oshi") or 0)),
            ai_deck=(body["ai_deck"], int(body.get("ai_oshi") or 0)),
            ai=ai_name,
            save_dir=REPLAYS,
        )
        if BROWSER:
            return
        used = sorted({face for face in self.game.faces.of if face in card_art.files()})  # 先縮好這場的卡圖，翻開時才不會慢一拍
        threading.Thread(target=lambda: [card_images.small(card_art.files()[face]) for face in used], daemon=True).start()

    def watch(self, body: dict) -> str:
        """看 AI 對打：雙方都是 AI，打完做成重播。不算對局紀錄，只留最近一場。"""
        ai_name, seed = "policy" if has_model() else "rule", random.randrange(10**6)
        decks = [deck(str(body[deck_key]), int(body.get(oshi_key) or 0)) for deck_key, oshi_key in (("deck", "oshi"), ("ai_deck", "ai_oshi"))]
        rec = record(play_game(*decks, [make_ai(ai_name, seed + 1), make_ai(ai_name, seed + 2)], seed), *decks)
        names = [card_db()[deck_info.oshi].name for deck_info in decks]
        rec["players"] = [f"{AI_NAMES[ai_name]}（{name}）" for name in names]
        return write_html(rec, REPLAYS / "watch.html", title=f"AI 對打：{' 對 '.join(names)}").name

    def to_analyze(self, name: str | None = None) -> tuple[Path, dict] | None:
        """要分析的對局：(檔案, 紀錄)，並記成分析中。name 是紀錄的檔名，沒給就是剛打完的這場；以前沒分析的也可以補。
        已經在分析、沒有模型時是 None。"""
        game = self.game
        if self.analysis["status"] == "running" or not has_model():
            return None
        if name is None:
            name = game.path.name if game and game.st.over else ""
        path = REPLAYS / Path(name).name  # 只能分析 replays/ 底下的對局
        if not (path.name.startswith("human_") and path.suffix == ".json" and not path.name.endswith(".analysis.json") and path.is_file()):
            raise ValueError("找不到這場對局的紀錄")
        rec = json.loads(path.read_text(encoding="utf-8"))
        if not rec.get("result"):
            raise ValueError("這場還沒打完")
        self.analysis = {"status": "running", "file": None, "progress": "開始", "record": path.name}
        return path, rec

    def delete(self, name: str) -> None:
        """刪除一場打完的對局，連同重播和覆盤。"""
        path = REPLAYS / Path(name).name
        if not backup.NAME.fullmatch(path.name) or not path.is_file():
            raise ValueError("找不到這場對局的紀錄")
        if self.analysis["record"] == path.name and self.analysis["status"] == "running":
            raise ValueError("這場正在分析，分析完才能刪除")
        if not json.loads(path.read_text(encoding="utf-8")).get("result"):
            raise ValueError("這場還沒打完")
        self._remove(path)

    def delete_all(self) -> None:
        """刪除所有打完的對局，連同重播和覆盤；清單沒列出來的、模擬賽的也算。沒打完的那場留著。"""
        if self.analysis["status"] == "running":
            raise ValueError("正在分析一場對局，分析完才能刪除")
        for path in finished():
            self._remove(path)

    def _remove(self, path: Path) -> None:
        for suffix in (".analysis.json", ".analysis.html", ".html", ".json"):
            path.with_suffix(suffix).unlink(missing_ok=True)
        if self.analysis["record"] == path.name:
            self.analysis = {"status": None, "file": None, "progress": "", "record": None}
        if self.game and self.game.path.name == path.name:
            self.game = None

    def abandon(self) -> None:
        """放棄還沒打完的這場：不算輸贏，紀錄刪掉。以前開新的一場時蓋掉的也一起刪，不然重新整理後會換它們跑出來。"""
        if not self.game or self.game.st.over:
            raise ValueError("沒有還沒打完的對局")
        for path in REPLAYS.glob("human_*.json"):
            if not backup.NAME.fullmatch(path.name):
                continue
            try:
                over = json.loads(path.read_text(encoding="utf-8")).get("result")
            except (OSError, ValueError):  # 讀不懂的不動
                continue
            if not over:
                path.unlink()
        self.game = None

    def progress(self, done: int, total: int) -> None:
        self.analysis["progress"] = f"{done}/{total} 步"

    def analyzed(self, path: Path, rec: dict, analysis: dict | None) -> None:
        """分析完了：存檔、做畫面。analysis 是 None 表示沒有完成。"""
        out = path.with_suffix(".analysis.html")
        if analysis:
            path.with_suffix(".analysis.json").write_text(json.dumps(analysis, ensure_ascii=False), encoding="utf-8")
            write_html(rec, out, title=review_title(rec), analysis=analysis)
        self.analysis = {"status": "done" if analysis else "error", "file": out.name if analysis else None, "progress": "", "record": path.name}

    def analyze(self, name: str | None = None) -> None:
        """在背景分析一場打完的對局（本機版；瀏覽器版在 web_worker.py）。"""
        got = self.to_analyze(name)
        if not got:
            return
        path, rec = got

        def work():
            try:
                analysis = analyze_record(rec, 32, 48, players=(rec["human_seat"],), jobs=max(1, (os.cpu_count() or 2) - 2), progress=self.progress)
                self.analyzed(path, rec, analysis)
            except Exception:
                traceback.print_exc()  # 細節印在伺服器的視窗，畫面只請人再試一次
                self.analyzed(path, rec, None)

        threading.Thread(target=work, daemon=True).start()


    def load(self, data: dict) -> dict:
        """匯入對局。本機版順便做好畫面，瀏覽器版要看時才做。"""
        got = backup.load(REPLAYS, data)
        if not BROWSER:
            for name in got["added"]:
                rec = json.loads((REPLAYS / name).read_text(encoding="utf-8"))
                write_html(rec, (REPLAYS / name).with_suffix(".html"), title=f"對局重播：{' 對 '.join(shown_names(rec))}")
            for name in got["reviews"]:
                analysis_path = (REPLAYS / name).with_suffix(".analysis.json")
                rec = json.loads((REPLAYS / name).read_text(encoding="utf-8"))
                write_html(rec, analysis_path.with_suffix(".html"), title=review_title(rec), analysis=json.loads(analysis_path.read_text(encoding="utf-8")))
        return {"added": len(got["added"]), "reviews": len(got["reviews"]), "skipped": got["skipped"], "bad": got["bad"]}

    def hint_steps(self, body: dict):
        """眼前選擇的提示，一步一步算（advice.finish 或 parallel.finish）。沒有提示時是 None。"""
        if body.get("stop"):  # 關掉提示：瀏覽器版會停下正在算的（web_worker.answer），這裡沒有事要做
            return None
        if not self.game:
            raise ValueError("還沒開始對局")
        # 自動提示可能在人選完之後才輪到處理：已經不是同一個選擇就不算
        stale = "n" in body and body["n"] != len(self.game.log)
        return None if stale or not has_model() or self.game.match else self.game.advise_steps(HINT_SAMPLES, search_again=SEARCH_AGAIN)

    def why(self, body: dict):
        """推薦的和玩家選擇差在哪：回傳計算用的函式（要算幾秒）。已經不是同一個選擇就是 None。"""
        game = self.game
        if not game or not game.answer or not game.answer[0] == body.get("n") == len(game.log):
            return None
        return game.why(int(body["i"]), game.answer[1]["best"], game.answer[1])

    def post(self, path: str, body: dict) -> dict | None:
        """/api/why 以外的動作。沒有這個動作就是 None。"""
        if path == "/api/watch":
            return {"file": self.watch(body)}
        if path == "/api/hint":
            steps = self.hint_steps(body)
            return {"hint": steps and finish(steps)}
        if path == "/api/export":
            return backup.export(REPLAYS, str(body["record"]) if "record" in body else None)  # 有 record 就只匯出那一場
        if path == "/api/import":
            return self.load(body)
        if path == "/api/new":
            self.new(body)
        elif path == "/api/act":
            if not self.game:
                raise ValueError("還沒開始對局")
            self.game.act(int(body["i"]), body.get("hand"), body.get("first"), body.get("face"))
        elif path in ("/api/redo", "/api/resign"):
            if not self.game:
                raise ValueError("還沒開始對局")
            (self.game.redo if path == "/api/redo" else self.game.resign)()
        elif path == "/api/abandon":
            self.abandon()
        elif path == "/api/delete":
            self.delete(str(body["record"]))
        elif path == "/api/delete-all":
            self.delete_all()
        elif path == "/api/analyze":
            self.analyze(str(body["record"]) if body.get("record") else None)
        else:
            return None
        return self.state()

SERVER = Server()
HINT_SAMPLES = 256  # 一次提示模擬幾次。瀏覽器版在手機上比較少（web_worker.boot）
SEARCH_AGAIN = True  # 每次提示都重新找致勝走法。手機是 False（HumanGame.advise_steps）


def review_title(rec: dict) -> str:
    return f"覆盤：{' 對 '.join(shown_names(rec))}"


@lru_cache(maxsize=256)
def _summary(path: Path, _changed: int) -> dict | None:
    """一場打完的對局，給大廳的「最近的對局」用；沒打完的是 None。"""
    rec = json.loads(path.read_text(encoding="utf-8"))
    if not rec.get("result"):
        return None
    result, name = rec["result"], path.stem
    return {"match": bool(rec.get("match")), "oshi": rec["decks"][1 - rec["human_seat"]]["oshi"], "names": shown_names(rec), "time": name.split("_", 1)[1],
            "won": None if result[0] == "draw" else result[1] == rec["human_seat"]}


def matches() -> dict | None:
    """模擬賽的戰績：對每種推し贏幾場、輸幾場，輸最多的在前。沒打完的不算。"""
    rows: dict[str, dict] = {}
    for path in REPLAYS.glob("human_*.json"):
        if path.name.endswith(".analysis.json"):
            continue
        try:
            got = _summary(path, path.stat().st_mtime_ns)
        except (OSError, ValueError, KeyError, IndexError):
            continue
        if got and got["match"]:
            row = rows.setdefault(got["oshi"], {"oshi": got["oshi"], "won": 0, "lost": 0, "draw": 0})
            row["draw" if got["won"] is None else "won" if got["won"] else "lost"] += 1
    if not rows:
        return None
    return {outcome: sum(row[outcome] for row in rows.values()) for outcome in ("won", "lost", "draw")} | {
        "rows": sorted(rows.values(), key=lambda row: (-row["lost"], row["won"]))}


def finished() -> list[Path]:
    """所有打完的對局紀錄，包括清單列不出來的舊紀錄。讀不懂的不算。"""
    out = []
    for path in REPLAYS.glob("human_*.json"):
        if not backup.NAME.fullmatch(path.name):
            continue
        try:
            if not _summary(path, path.stat().st_mtime_ns):
                continue
        except (KeyError, IndexError):  # 有結果，只是太舊、少了別的欄位
            pass
        except (OSError, ValueError):
            continue
        out.append(path)
    return out


def finished_count() -> int:
    return len(finished())


def history(limit: int = 12) -> list[dict]:
    out = []
    for path in sorted(REPLAYS.glob("human_*.json"), reverse=True):
        if path.name.endswith(".analysis.json"):
            continue
        try:
            got = _summary(path, path.stat().st_mtime_ns)
        except (OSError, ValueError, KeyError, IndexError):  # 寫到一半或太舊的檔案：不列
            continue
        if got:
            review, replay = path.with_suffix(".analysis.html"), path.with_suffix(".html")
            if not BROWSER and not review.is_file() and not replay.is_file():  # 沒有畫面可以看的（覆盤刪掉了）：不列
                continue
            out.append({**got, "record": path.name, "review": review.name if (review.with_suffix(".json") if BROWSER else review).is_file() else None, "replay": replay.name if BROWSER or replay.is_file() else None})  # 瀏覽器版只存紀錄，要看時才做畫面
        if len(out) == limit:
            break
    return out


def card_numbers() -> set[str]:
    """網頁上會出現的卡：所有牌組用到的，和其他能對戰的（收錄卡片用）。"""
    numbers = {number for number in PLAYABLE_CARDS if card_db()[number].card_type != "cheer"}
    for deck_info in training_decks().values():
        numbers.update(deck_info["oshi_choices"], deck_info["main"], deck_info["cheer"], same_cheers(deck_info["cheer"]))  # 牌組頁的吶喊寫合併後的卡號
    return numbers


def all_cards(images: dict | None = None) -> dict:
    """images：{卡號: 卡圖網址}（瀏覽器版）。沒給就把下載好的卡圖直接放進資料裡（只給本機用）。"""
    table = card_table(card_numbers(), images is None)
    for number, url in (images or {}).items():
        table[number]["img"] = url
    return table


def list_title(deck_info: dict) -> str:
    """牌組在 DeckLog 上的名稱。"""
    return deck_info.get("title") or deck_info["name"].removesuffix(f"（{code_of(deck_info)}）")


@lru_cache(maxsize=1)
def variants() -> dict[str, dict]:
    """大廳每種推し的其他入賞牌組：AI 練習時用的那些，名次好的在前。考試用的 AI 沒練過，不列。"""
    out = {}
    for base_key, deck_info in Server().options()["decks"].items():
        base_cards, rows = Counter(deck_info["main"]) + Counter(deck_info["cheer"]), {}
        for key in groups()[group_of(base_key)]:
            other = training_decks()[key]
            cheer = same_cheers(other["cheer"])
            other_cards = Counter(other["main"]) + Counter(cheer)
            difference = max((base_cards - other_cards).total(), (other_cards - base_cards).total())
            if difference:  # 和大廳那副完全一樣的不列
                rows[key] = {"name": other["name"], "oshi": other["oshi_choices"], "main": other["main"], "cheer": cheer, "diff": difference,
                             "code": code_of(other), "decklog": other["decklog"], **results()[code_of(other)], "title": list_title(other), "art": card_art.deck_art(code_of(other))}
        out[base_key] = dict(sorted(rows.items(), key=lambda row: (row[1]["rank"], row[1]["diff"])))
    return out


@lru_cache(maxsize=1)
def families() -> list[dict]:
    """收錄卡片的分類：每種推し的入賞牌組用到哪些卡、幾副有放（cards：卡號 → 幾副）。照近期入賞的件數排。
    考試用的不算，副數才會和選牌組時列出的一樣。"""
    share = json.loads(SHARES.read_text(encoding="utf-8"))["shares"]
    practised, by_group = groups(), {}
    for deck_info in training_decks().values():
        if not deck_info["exam"] or deck_info["group"] not in practised:
            by_group.setdefault(deck_info["group"], []).append(deck_info)
    out = []
    for group, deck_infos in by_group.items():
        used = Counter(number for deck_info in deck_infos for number in {deck_info["oshi_choices"][0], *deck_info["main"], *deck_info["cheer"]})
        out.append({"key": group, "oshi": Counter(deck_info["oshi_choices"][0] for deck_info in deck_infos).most_common(1)[0][0], "lists": len(deck_infos), "cards": dict(used)})
    return sorted(out, key=lambda family: -share.get(family["key"], 0))


def index_html(art: dict, table: bool = True, images: dict | None = None) -> str:
    """對打網頁。art：{各版本卡圖的寫法: 網址}。table：放官方的卡背和卡桌。images：看 all_cards。"""
    safe = lambda value: json.dumps(value, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731
    faces = {number: versions for number, versions in card_art.gallery().items() if all(face == number or face in art for face, _ in versions)}
    return page(TEMPLATE, table, FACES_DATA=json.dumps(faces, ensure_ascii=False), CARDS_DATA=safe(all_cards(images)), ART_DATA=json.dumps(art), VARIANTS_DATA=safe(variants()), FAMILIES_DATA=json.dumps(families()))
