"""匯出、匯入對局紀錄（一個 JSON 檔）。

瀏覽器版的紀錄存在瀏覽器裡，清掉網站資料就沒了，所以要能備份；兩個版本的檔案相同，可以互相搬。
匯入的檔案可能是別人給的：檔名、文字都要檢查，每一場照紀錄重打一遍，合規則才收。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .engine import replay
from .replay_view import build_replay

KIND, VERSION = "hololive-games", 1
NAME = re.compile(r"human_[0-9]{8}_[0-9]{6}_seed[0-9]{1,20}\.json")
UNSAFE = re.compile(r"[<>\"&'`]")  # 會被當成網頁內容的字。正常的紀錄都沒有


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def export(folder: Path, name: str | None = None) -> dict:
    """所有打完的對局，分析過的連分析一起。沒打完的不放。給 name（紀錄的檔名）就只匯出那一場，格式相同；沒有這場或還沒打完是 ValueError。"""
    if name is not None and (not NAME.fullmatch(name) or not (folder / name).is_file()):  # 檔名符合格式，就不會跑出 folder
        raise ValueError("找不到這場對局的紀錄")
    games = {}
    for path in sorted(folder.glob("human_*.json")) if name is None else [folder / name]:
        rec = _read(path) if NAME.fullmatch(path.name) else None
        if rec and rec.get("result"):
            analysis = _read(path.with_suffix(".analysis.json"))
            games[path.name] = {"record": rec, **({"analysis": analysis} if analysis else {})}
    if name is not None and not games:
        raise ValueError("這場還沒打完，或紀錄讀不出來")
    return {"kind": KIND, "version": VERSION, "games": games}


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _safe(value) -> bool:
    return isinstance(value, dict) and not any(UNSAFE.search(text) for text in _strings(value))


def _good_record(rec) -> bool:
    """打完了、照紀錄重打結果一樣。"""
    try:
        if not _safe(rec) or rec["human_seat"] not in (0, 1) or len(rec["players"]) != 2 or not all(isinstance(name, str) for name in rec["players"]):
            return False
        state = replay(rec)
        return bool(state.over and rec["result"]) and list(state.result) == rec["result"]
    except Exception:  # 內容可能是任何東西，看不懂就是不能用
        return False


def _good_analysis(rec: dict, analysis) -> bool:
    """做得出覆盤畫面。"""
    try:
        if not _safe(analysis) or len(analysis["curve"]) != len(rec["actions"]) + 1:
            return False
        build_replay(rec, False, analysis)
        return True
    except Exception:
        return False


def load(folder: Path, data) -> dict:
    """匯入：{added: [檔名], reviews: [補上分析的檔名], skipped: 已經有的幾場, bad: 不能用的幾場}。已經有的不會被蓋掉。"""
    if not isinstance(data, dict) or data.get("kind") != KIND or not isinstance(data.get("games"), dict):
        raise ValueError("這不是匯出的對局紀錄檔")
    if data.get("version") != VERSION:
        raise ValueError("這個檔案是比較新的版本匯出的，請先更新")
    folder.mkdir(parents=True, exist_ok=True)
    out = {"added": [], "reviews": [], "skipped": 0, "bad": 0}
    for name, game in data["games"].items():
        if not NAME.fullmatch(name) or not isinstance(game, dict):
            out["bad"] += 1
            continue
        path, rec = folder / name, game.get("record")
        review, new = path.with_suffix(".analysis.json"), not path.is_file()
        if new and not _good_record(rec):
            out["bad"] += 1
            continue
        analysis = game.get("analysis")
        # 已經有這場：內容相同才補分析
        add = bool(analysis) and not review.is_file() and (new or _read(path) == rec) and _good_analysis(rec, analysis)
        if new:
            path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
            out["added"].append(name)
        if add:
            review.write_text(json.dumps(analysis, ensure_ascii=False), encoding="utf-8")
            out["reviews"].append(name)
        if not new and not add:
            out["skipped"] += 1
    return out
