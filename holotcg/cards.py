"""讀取 data/all_cards.json（全部的卡），轉成引擎用的唯讀卡片定義。只取日文欄位。

能對戰的卡（效果寫好了）是 holotcg.effects.PLAYABLE_CARDS；其他卡讀得到，但不能放進牌組。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

ANY_NUMBER = "このホロメンはデッキに何枚でも入れられる"
LIFE_MINUS_2 = "このホロメンがダウンした時、自分のライフ-2"
CANNOT_BLOOM = "このホロメンはBloomできない"
ALSO_NAMED = re.compile(r"^この(?:ホロメン|ツール|イベント)は((?:〈[^〉]+〉)+)としても扱う$")  # 2.11.2.3


@dataclass(frozen=True)
class ArtDef:
    name: str
    cheers: tuple[str, ...]
    power: int
    power_plus: bool  # 威力寫成 "100+"：文字會增加傷害
    advantage: tuple[str, int] | None
    text: str


@dataclass(frozen=True)
class CardDef:
    number: str
    name: str
    card_type: str  # oshi_holomem / holomem / support / cheer
    support_type: str | None = None  # item / event / staff / mascot / tool / fan
    colors: tuple[str, ...] = ()
    hp: int = 0
    life: int = 0
    bloom_level: str | None = None  # debut / first / second / spot
    buzz: bool = False
    limited: bool = False
    tags: tuple[str, ...] = ()
    baton_pass: tuple[str, ...] = ()
    arts: tuple[ArtDef, ...] = ()
    extra: str = ""
    text: str = ""
    raw: dict = field(default_factory=dict, compare=False, repr=False)

    @cached_property
    def names(self) -> tuple[str, ...]:
        """卡名，加上「〈名稱〉としても扱う」的追加卡名（2.11.2.3、Q546、Q619）。"""
        match = ALSO_NAMED.match(self.extra)
        return (self.name,) + (tuple(re.findall(r"〈([^〉]+)〉", match.group(1))) if match else ())

    def has_name(self, name: str) -> bool:
        return name in self.names

    @cached_property
    def keywords(self) -> frozenset:
        """這張卡有哪幾種關鍵字能力（bloom、collab、gift）：「ギフトを持つホロメン」「コラボエフェクトを持つ」。"""
        return frozenset(keyword["type"] for keyword in self.raw.get("keywords", ()))

    @cached_property
    def is_holomem(self) -> bool:
        return self.card_type == "holomem"

    @cached_property
    def can_be_bloomed(self) -> bool:
        # 5.14.1.2：Spot 不能被 Bloom；2.11.2.4：「Bloomできない」
        return self.bloom_level != "spot" and self.extra != CANNOT_BLOOM

    @property
    def life_loss_on_down(self) -> int:
        # 2.11.2.2
        return 2 if self.extra == LIFE_MINUS_2 else 1


def _art(art: dict) -> ArtDef:
    power = art["power"]
    advantage = art.get("advantage")
    return ArtDef(
        name=art["name"]["jp"],
        cheers=tuple(art["cheers"]),
        power=int(power.rstrip("+±")),
        power_plus=power.endswith(("+", "±")),  # 「160±」（hBP09-083）：傷害依文字增減
        advantage=(advantage[0], int(advantage[1])) if advantage else None,
        text=art.get("text", {}).get("jp", ""),
    )


def _card(raw: dict) -> CardDef:
    card_type = raw["card_type"]
    support = None
    if isinstance(card_type, dict):
        support = card_type["support"]
        card_type = "support"
    return CardDef(
        number=raw["card_number"],
        name=raw["name"]["jp"],
        card_type=card_type,
        support_type=support,
        colors=tuple(raw.get("colors", ())),
        hp=raw.get("hp", 0),
        life=raw.get("life", 0),
        bloom_level=raw.get("bloom_level"),
        buzz=bool(raw.get("buzz")),
        limited=bool(raw.get("limited")),
        tags=tuple(tag["jp"] for tag in raw.get("tags", ())),
        baton_pass=tuple(raw.get("baton_pass", ())),  # hSD12-014 沒有這個欄位：免費交棒
        arts=tuple(_art(art) for art in raw.get("arts", ())),
        extra=raw.get("extra", {}).get("jp", ""),
        text=raw.get("text", {}).get("jp", ""),
        raw=raw,
    )


@lru_cache(maxsize=1)
def card_db() -> dict[str, CardDef]:
    raw = json.loads((DATA / "all_cards.json").read_text(encoding="utf-8"))
    return {number: _card(card) for number, card in raw.items()}


DECKS = DATA.parent / "decks"  # 真實入賞牌組在 decks/training/


@lru_cache(maxsize=1)
def training_decks() -> dict:
    """真實入賞牌組（decks/training/）：選單、模擬賽、訓練和考試都用這些；見 training_decks.py。"""
    return json.loads((DECKS / "training" / "lists.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def deck_lists() -> dict:
    """所有認得的牌組：就是入賞牌組。測試會另外加進固定牌組（tests/fixture_decks.json）。"""
    return dict(training_decks())
