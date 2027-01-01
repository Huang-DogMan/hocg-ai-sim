"""卡圖的版本（異圖、稀有度）：每副牌的每張卡用哪一張圖。只給畫面用，引擎和 AI 只看卡號。

版本資料是 decks/training/art.json，以 DeckLog 代碼為鍵；圖由 tools/fetch_card_art.py 下載。
畫面上的卡寫成「卡號__版本」，例如 hBP01-104__hPR-hBP01-104_P_02；不知道版本、或沒下載那張圖時就只寫卡號，用原本的圖。
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .cards import DECKS, training_decks
from .training_decks import code_of, same_cheers

ART = DECKS / "training" / "art.json"
BASE_ART = DECKS / "training" / "base_art.json"  # 每種卡的基本圖是哪個版本（tools/fetch_card_images.py 記的）
RARITY = ["C", "U", "R", "RR", "SR", "S", "SY", "OSR", "P", "HR", "UR", "OUR", "SEC"]  # 收錄卡片的排列順序
CACHE = DECKS.parent / ".cache" / "card_art"
SEP = "__"
ONLINE: set | None = None  # 瀏覽器版：網站上有的卡圖（寫法）。本機是 None，看圖檔有沒有下載


def base(face: str) -> str:
    """去掉版本，只留卡號。"""
    return face.split(SEP, 1)[0]


def key_of(number: str, img: str) -> str:
    return number + SEP + img.rsplit(".", 1)[0].replace("/", "-")


@lru_cache(maxsize=1)
def _data() -> tuple[dict, dict]:
    """({代碼: {卡號: [(寫法, 張數), …]}}, {寫法: 圖檔})。圖檔有沒有下載只看一次，伺服器和網頁才會一致。"""
    raw = json.loads(ART.read_text(encoding="utf-8")) if ART.is_file() else {}
    lists, files = {}, {}
    for code, cards in raw.items():
        lists[code] = {}
        for number, imgs in cards.items():
            face_counts = []
            for img, count in imgs:
                key = key_of(number, img)
                if key not in files and ((CACHE / img).is_file() if ONLINE is None else key in ONLINE):
                    files[key] = CACHE / img
                face_counts.append((key if key in files else number, count))
            lists[code][number] = face_counts
    return lists, files


def files() -> dict[str, Path]:
    return _data()[1]


def _same(oshi: str, main: dict, cheer: dict) -> tuple:
    return oshi, tuple(sorted(main.items())), tuple(sorted(cheer.items()))


@lru_cache(maxsize=1)
def _codes() -> dict[tuple, str]:
    return {_same(oshi, deck_info["main"], deck_info["cheer"]): code_of(deck_info) for deck_info in training_decks().values() for oshi in deck_info["oshi_choices"]}


def versions(deck) -> dict[str, list[tuple[str, int]]]:
    """這副牌（engine.GameDeck）每個卡號的版本和張數。用內容找是哪副牌，紀錄不用另外記，以前的對局也找得到。找不到的是 {}。"""
    return _data()[0].get(_codes().get(_same(deck.oshi, deck.main, deck.cheer)), {})


def deck_art(code: str) -> dict[str, list[str]]:
    """牌組頁用：{卡號: [寫法, …]}，張數多的在前。吶喊的卡號和畫面一樣，用 same_cheers 合併過的。"""
    counts: dict[str, Counter] = {}
    for number, face_counts in _data()[0].get(code, {}).items():
        number = next(iter(same_cheers({number: 1})), number) if number.startswith("hY") else number
        for key, count in face_counts:
            if key != base(key):
                counts.setdefault(number, Counter())[key] += count
    return {number: [key for key, _ in counter.most_common()] for number, counter in counts.items()}


def label(img: str) -> str:
    """圖檔名 → 「稀有度・收錄」，例如 hBP01/hBP01-104_C.png → C・hBP01。"""
    box, name = img.split("/")
    rare = [part for part in name.rsplit(".", 1)[0].split("_")[1:] if part in RARITY]
    return "・".join([*rare[-1:], box])


@lru_cache(maxsize=1)
def gallery() -> dict[str, list[list[str]]]:
    """收錄卡片切換異圖用：{卡號: [[寫法, 稀有度・收錄], …]}，只列有兩種圖以上的。基本圖不在牌組用過的版本裡時，寫法就是卡號。"""
    raw = json.loads(ART.read_text(encoding="utf-8")) if ART.is_file() else {}
    base_images = json.loads(BASE_ART.read_text(encoding="utf-8")) if BASE_ART.is_file() else {}
    available, out = files(), {}
    for number in sorted({number for cards in raw.values() for number in cards} | set(base_images)):
        used = {img for cards in raw.values() for img, _ in cards.get(number, ()) if key_of(number, img) in available}
        rows = {img: key_of(number, img) for img in used} | ({base_images[number]: number} if number in base_images and base_images[number] not in used else {})
        rank = lambda img: (RARITY.index(rarity) if (rarity := label(img).split("・")[0]) in RARITY else 99, img)  # noqa: E731
        if len(rows) > 1:
            out[number] = [[rows[img], label(img)] for img in sorted(rows, key=rank)]
    return out


ZONES = ("hand", "deck", "cheer_deck", "life", "holopower", "archive")


def locate(state) -> dict[int, tuple]:
    """每張實體卡在哪裡。正在看的牌算在 look；翻開的吶喊、處理中的支援卡不在任何一區，不列。"""
    places = {}
    for player, player_state in enumerate(state.players):
        for zone in ZONES:
            for card_id in getattr(player_state, zone):
                places[card_id] = (zone, player)
        for member in player_state.holomems():
            for card_id in (*member.stack, *member.attached):
                places[card_id] = ("stage", member.uid)
    for frame in state.stack:
        for card_id in (frame.data.get("os") or {}).get("looked") or []:
            places[card_id] = ("look", 0)
    return places


class Faces:
    """一場對局裡每張實體卡在畫面上的寫法。同卡號混放幾種版本時，照牌組的張數分給每一張。"""

    def __init__(self, state, decks=(None, None)):
        self.of = list(state.card_number)
        all_versions = [versions(deck_info) if deck_info else {} for deck_info in decks]
        unassigned = [{number: [key for key, count in face_counts for _ in range(count)] for number, face_counts in deck_versions.items()} for deck_versions in all_versions]
        for card_id, number in enumerate(state.card_number):
            unused_faces = unassigned[state.owner[card_id]].get(number)
            if unused_faces:
                self.of[card_id] = unused_faces.pop(0)
        self.was = self.now = locate(state)

    def step(self, state) -> None:
        """做完一個選擇之後呼叫：記下哪些卡換了地方。"""
        self.was, self.now = self.now, locate(state)

    def moved(self, state, player: int, number: str) -> int | None:
        """這一步這位玩家動到的那張 number（先看手牌和正在看的牌）。"""
        candidates = [card_id for card_id, other_number in enumerate(state.card_number) if other_number == number and state.owner[card_id] == player and self.was.get(card_id) != self.now.get(card_id)]
        return min(candidates, key=lambda card_id: (self.was.get(card_id, ("",))[0] not in ("hand", "look"), card_id)) if candidates else None

    def pick(self, state, player: int, number: str, face: str | None) -> None:
        """人點的是 face 這個版本。引擎只記卡號、同一種卡永遠拿第一張，所以和原本在同一區的那張對調。"""
        card_id = self.moved(state, player, number)
        if card_id is None or not face or self.of[card_id] == face:
            return
        for other_id, other_face in enumerate(self.of):
            if other_face == face and state.owner[other_id] == player and self.was.get(other_id) == self.was.get(card_id) is not None and self.now.get(other_id) == self.was.get(other_id):
                self.of[card_id], self.of[other_id] = face, self.of[card_id]
                return

    def find(self, state, player: int, number: str, away: bool = False) -> str:
        """只知道卡號時，是這位玩家的哪一張：away 是不在任何一區的（翻開的吶喊），其他先挑這一步動到的。"""
        candidates = [card_id for card_id, other_number in enumerate(state.card_number) if other_number == number and state.owner[card_id] == player]
        if away:
            candidates = [card_id for card_id in candidates if card_id not in self.now] or candidates
        card_id = self.moved(state, player, number) if not away else None
        return self.of[card_id if card_id is not None else candidates[0]] if candidates else number

    def source(self, state, player: int, number: str, uid: int | None) -> str:
        """效果的來源：成員 uid 自己或付在身上的那張；推し和已經不在舞台上的照卡號找。"""
        for player_state in state.players:
            for member in player_state.holomems():
                if member.uid == uid:
                    for card_id in [*reversed(member.stack), *member.attached]:
                        if state.card_number[card_id] == number:
                            return self.of[card_id]
        return self.find(state, player, number)

    def several(self, state, player: int, cards: list[str]) -> list[str]:
        """公開的好幾張：同卡號的每張各算一張，這一步動到的先挑。"""
        used, faces = set(), []
        for number in cards:
            candidates = [card_id for card_id, other_number in enumerate(state.card_number) if other_number == number and state.owner[card_id] == player and card_id not in used]
            if not candidates:
                faces.append(number)
                continue
            card_id = min(candidates, key=lambda card_id: (self.was.get(card_id) == self.now.get(card_id), card_id))
            used.add(card_id)
            faces.append(self.of[card_id])
        return faces
