"""組牌規則（6.1）和壓力測試用的隨機牌組。"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass

from .cards import ANY_NUMBER, card_db
from .engine import GameDeck

MAIN_SIZE, CHEER_SIZE, MAX_COPIES = 50, 20, 4  # 6.1.4.2、6.1.3.2、6.1.4.3
# 現行限制卡：每副牌各限 1 張（2026-06-19 起，https://hololive-official-cardgame.com/rules/deck-building-rule/）
RESTRICTED = {"hBP01-030": 1, "hBP07-101": 1}


@dataclass(frozen=True)
class DeckList:
    oshi: str
    main: tuple[tuple[str, int], ...]
    cheer: tuple[tuple[str, int], ...]

    @classmethod
    def of(cls, oshi: str, main: dict, cheer: dict) -> "DeckList":
        clean = lambda counts: tuple(sorted((number, count) for number, count in counts.items() if count))  # noqa: E731
        return cls(oshi, clean(main), clean(cheer))


def max_copies(number: str) -> int:
    return MAIN_SIZE if card_db()[number].extra == ANY_NUMBER else MAX_COPIES


def problems(deck: DeckList) -> list[str]:
    """不合組牌規則的地方；空清單代表可以用。"""
    from .effects import PLAYABLE_CARDS
    out = []
    for number in {deck.oshi, *dict(deck.main), *dict(deck.cheer)} - PLAYABLE_CARDS:
        out.append(f"{number} 的效果還沒做好，不能對戰")
    if sum(count for _, count in deck.main) != MAIN_SIZE:
        out.append("主牌組不是 50 張（6.1.4.2）")
    if sum(count for _, count in deck.cheer) != CHEER_SIZE:
        out.append("吶喊牌組不是 20 張（6.1.3.2）")
    for number, count in deck.main:
        card = card_db()[number]
        if card.card_type not in ("holomem", "support"):
            out.append(f"{number} 不能放進主牌組")
        if count > max_copies(number):
            out.append(f"{number} 超過 {max_copies(number)} 張（6.1.4.3）")
        if count > RESTRICTED.get(number, count):
            out.append(f"{number} 是限制卡，只能放 {RESTRICTED[number]} 張")
    if any(card_db()[number].card_type != "cheer" for number, _ in deck.cheer):
        out.append("吶喊牌組只能放エール")
    if card_db()[deck.oshi].card_type != "oshi_holomem":
        out.append("推し不是推しホロメン")
    if not any(card_db()[number].bloom_level in ("debut", "spot") for number, _ in deck.main):
        out.append("沒有能在開局放上舞台的成員")
    return out


def random_any_deck(rng: random.Random, must: tuple[str, ...] = ()) -> GameDeck:
    """壓力測試用：從所有能對戰的卡隨機組牌，must 的主牌組卡各放 4 張，推し隨機（must 裡有推し就一半機率用它）。
    同名的低等級成員跟著放，Bloom 才做得到。"""
    from .effects import PLAYABLE_CARDS
    playable = {number: card for number, card in card_db().items() if number in PLAYABLE_CARDS}
    mains = sorted(number for number, card in playable.items() if card.card_type in ("holomem", "support"))
    oshis = sorted(number for number, card in playable.items() if card.card_type == "oshi_holomem")
    mine = [number for number in must if number in oshis]
    oshi = mine[0] if mine and rng.random() < 0.5 else rng.choice(oshis)
    main: Counter = Counter({number: MAX_COPIES for number in must if number in mains})
    names = {playable[number].name for number in main if playable[number].is_holomem}
    debuts = [number for number in mains if playable[number].bloom_level == "debut"]
    near = [number for number in debuts if playable[number].name in names] or debuts
    while sum(main.values()) < MAIN_SIZE:
        total = sum(main.values())
        number = rng.choice(near if total < 24 and rng.random() < 0.6 else debuts if total < 30 else mains)
        if main[number] < min(max_copies(number), RESTRICTED.get(number, MAIN_SIZE)):
            main[number] += 1
    cheers = sorted(number for number, card in playable.items() if card.card_type == "cheer")
    return GameDeck(oshi, dict(main), dict(Counter(rng.choice(cheers) for _ in range(CHEER_SIZE))))
