"""七詩ムメイ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import PROMISE


# ---------------- 其他 #Promise 成員
effect("hBP01-016", "collab", "自分のセンターホロメンが#Promiseを持つ時、自分のデッキを1枚引く。",
       "聯動時", "自己的中心是 #Promise", "自己", [("require", {"cond": "center_promise"}), ("draw", {"n": 1})])
effect("hBP01-019", "bloom",
       "DebutからBloomした時、自分のデッキから、#Promiseを持つBuzz以外の[Debutホロメンか1stホロメン]1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "Bloom 時", "從 Debut Bloom（1st→1st 不算，Q52）", "牌組的 #Promise Debut／1st 成員（Buzz 以外）",
       [("require", {"cond": "bloomed_from_debut"}),
        ("search_deck", {"filter": {"type": "holomem", "tag": PROMISE, "levels": ("debut", "first"),
                                    "not_buzz": True}})])
effect("hBP01-020", "collab", "自分のデッキから、#Promiseを持つホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "無", "牌組的 #Promise 成員", [("search_deck", {"filter": {"type": "holomem", "tag": PROMISE}})])
effect("hBP01-020", "arts0",
       "このターンの間、自分のバックホロメン1人につき、自分のセンターホロメンとコラボホロメンのアーツ+10。",
       "藝能", "無", "自己的中心和聯動（這個藝能也算）",
       [("count_back", {"var": "n"}),
        ("buff_group", {"amount": ("var", "n", 10), "pos": ("center", "collab")})])
