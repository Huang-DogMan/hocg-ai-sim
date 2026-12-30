"""真實入賞牌組（decks/training/）：選單、模擬賽、訓練和考試都從這裡拿。訓練時抽一副，再偶爾換幾張卡。

牌組代號就是 DeckLog 代碼：「2524TW」是原本的牌組；「2524TW+17」是用種子 17 換過卡的版本，同一個代號每次都換成一樣的。
實戰只知道對手的推し，不知道牌組，所以要讓網路看過同一種推し的各種變化，不能背牌組。
"""

from __future__ import annotations

import json
import random
from collections import Counter
from datetime import date
from functools import lru_cache

from .cards import DECKS, card_db, training_decks
from .deckbuild import DeckList, problems


HALF_LIFE = 30  # 猜對手的牌組、抽模擬賽的對手、抽訓練牌組：最近入賞日每早這麼多天，抽到的機會減半（沒有實測過）
MAX_SWAP = 10  # 換卡最多換幾張
SHARES = DECKS / "training" / "shares.json"  # 近期入賞佔比（出處和日期寫在檔案裡）
RESULTS = DECKS / "training" / "results.json"  # 每副牌組的最好名次和最近入賞日（出處寫在檔案裡）


@lru_cache(maxsize=None)
def groups(exam: bool = False) -> dict[str, tuple[str, ...]]:
    """{推し的組別: 牌組代號}。exam=True 是考試用的，不能拿來訓練。"""
    out: dict[str, list] = {}
    for key, deck_info in training_decks().items():
        if deck_info["exam"] == exam:
            out.setdefault(deck_info["group"], []).append(key)
    return {group: tuple(keys) for group, keys in out.items()}


@lru_cache(maxsize=None)
def ratios(without: tuple = ()) -> dict[str, float]:
    """每種推し的練習比例：一半平均分、一半照近期入賞佔比分，所有推し同一條規則。without 是不練的推し。"""
    share = json.loads(SHARES.read_text(encoding="utf-8"))["shares"]
    share = {group: share[group] for group in groups() if group not in without}
    total = sum(share.values())
    return {group: 0.5 / len(share) + 0.5 * value / total for group, value in share.items()}


@lru_cache(maxsize=1)
def results() -> dict[str, dict]:
    """{DeckLog 代碼: {rank 最好的名次, date 和 event 是那一次, last 最近的入賞日}}。"""
    return json.loads(RESULTS.read_text(encoding="utf-8"))["results"]


def same_cheers(cheer: dict[str, int]) -> dict[str, int]:
    """內容相同、只是卡號不同的吶喊（例如 hY05-008 和 hY05-001）合成號碼最小的那種。比較兩副牌差幾張時用。"""
    first: dict[tuple, str] = {}
    for number, card in sorted(card_db().items()):
        if card.card_type == "cheer":
            first.setdefault((card.name, card.raw["text"]["jp"]), number)
    out: Counter = Counter()
    for number, count in cheer.items():
        out[first[card_db()[number].name, card_db()[number].raw["text"]["jp"]]] += count
    return dict(out)


def code_of(deck_info: dict) -> str:
    """牌組的 DeckLog 代碼。"""
    return deck_info["decklog"].rsplit("/", 1)[1]


def last_day(deck_info: dict) -> int | None:
    """最近入賞日的天數；沒有名次紀錄的（測試的固定牌組）是 None。"""
    result = results().get(code_of(deck_info)) if "decklog" in deck_info else None
    return date.fromisoformat(result.get("last", result["date"]).replace("/", "-")).toordinal() if result else None


def recent_weights(days: list[int | None]) -> list[float]:
    """幾副牌組的 last_day → 抽到的比重，越近期越大。和其中最新的那副比，不和今天比：隔天算也要一樣。沒有日期的當成一樣新。"""
    latest = max((day for day in days if day is not None), default=0)
    return [1 if day is None else 0.5 ** ((latest - day) / HALF_LIFE) for day in days]


def newest(group: str) -> str:
    """這種推し最新的冠軍牌組（大廳預設放這副）。同一天有好幾副就選最有代表性的（typical）。沒有冠軍就從名次最好的挑。"""
    got = {key: results()[code_of(training_decks()[key])] for key in groups()[group]}
    best = min(result["rank"] for result in got.values())
    wins = {key: result["date"] for key, result in got.items() if result["rank"] == best}
    return max(sorted(key for key in wins if wins[key] == max(wins.values())), key=lambda key: _overlap(group, key))


def _overlap(group: str, key: str) -> int:
    """和同推し的牌組重複的卡共幾張（吶喊也算）。"""
    main = {other: Counter(training_decks()[other]["main"]) + Counter(same_cheers(training_decks()[other]["cheer"])) for other in groups()[group]}
    return sum((main[key] & cards).total() for cards in main.values())


@lru_cache(maxsize=None)
def typical(group: str) -> str:
    """訓練時測試用的：這種推し最有代表性的冠軍牌組：和同推し其他牌組重複的卡最多的那副（吶喊也算）。不挑考試用的。沒有冠軍就從名次最好的挑（リス）。"""
    rank = {key: results()[code_of(training_decks()[key])]["rank"] for key in groups()[group]}
    return max(sorted(key for key in rank if rank[key] == min(rank.values())), key=lambda key: _overlap(group, key))


@lru_cache(maxsize=None)
def pool(group: str) -> dict[str, int]:
    """同一種推し的入賞牌組用過的主牌組卡：{卡號: 幾副在用}。考試牌組的卡也算（卡要認得，牌組不能看過）。"""
    out: Counter = Counter()
    for deck_info in training_decks().values():
        if deck_info["group"] == group:
            out.update(set(deck_info["main"]))
    return dict(sorted(out.items()))


def swapped(key: str, seed: int) -> dict:
    """換 1～MAX_SWAP 張：每次拿掉隨機 1 張，換成同一種推し的入賞牌組有在用的卡（越多副在用越常抽到）。換完仍符合 6.1。"""
    deck_info = training_decks()[key]
    rng = random.Random(f"{key}+{seed}")
    main = Counter(deck_info["main"])
    cards = pool(deck_info["group"])
    for _ in range(rng.randint(1, MAX_SWAP)):
        for _ in range(50):
            out = rng.choice(sorted(main.elements()))
            new = rng.choices(list(cards), list(cards.values()))[0]
            trial = main + Counter({new: 1})
            trial[out] -= 1
            trial = +trial
            if new != out and not problems(DeckList.of(deck_info["oshi_choices"][0], trial, deck_info["cheer"])):
                main = trial
                break
    return {number: main[number] for number in sorted(main)}


def sample(rng, swap: float, without: tuple = ()) -> str:
    """抽一副訓練牌組：先照練習比例抽推し，再抽牌組，越近期入賞的越常抽到；有 swap 的機率換卡。rng 是 numpy 的 Generator。"""
    ratio_by_group = ratios(without)
    keys = groups()[str(rng.choice(list(ratio_by_group), p=list(ratio_by_group.values())))]
    weights = recent_weights([last_day(training_decks()[key]) for key in keys])
    key = keys[int(rng.choice(len(keys), p=[weight / sum(weights) for weight in weights]))]
    return f"{key}+{int(rng.integers(2**31))}" if rng.random() < swap else key


def draw_opponent(rng: random.Random) -> str:
    """模擬賽的對手：推し照近期入賞佔比抽，再從那種推し的入賞牌組抽一副，越近期入賞的越常抽到。不換卡，考試用的也算。"""
    share = json.loads(SHARES.read_text(encoding="utf-8"))["shares"]
    keys = {group: [key for exam in (False, True) for key in groups(exam).get(group, ())] for group in share}
    names = [group for group in share if keys[group]]
    lists = keys[rng.choices(names, [share[group] for group in names])[0]]
    return rng.choices(lists, recent_weights([last_day(training_decks()[key]) for key in lists]))[0]


def group_of(key: str) -> str:
    """牌組代號屬於哪一種推し；不是入賞牌組的（測試用）就是自己。"""
    return training_decks().get(key.split("+")[0], {}).get("group", key)
