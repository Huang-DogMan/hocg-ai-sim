"""IRyS的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import PROMISE


# ---------------- オーロ・クロニー
effect("hBP01-030", "bloom", "このターンの間、自分の#Promiseを持つ[センターホロメンとコラボホロメン]のアーツ+30。",
       "Bloom 時", "無", "現在舞台上、用藝能時在中心或聯動的 #Promise（只加藝能傷害，Q58；兩次會疊加，Q210）",
       [("buff_group", {"amount": 30, "tag": PROMISE, "pos": ("center", "collab")})])
effect("hBP08-009", "collab", "自分のホロパワーを見る。その中からサポートカード1枚を公開し、手札に加える。そしてホロパワーをシャッフルする。手札に加えたなら、自分のデッキの上から1枚をホロパワーにする。",
       "聯動時", "無", "自己的ホロパワー",
       [("holopower_pick", {"filter": {"type": "support"}}), ("if_var", {"var": "picked"}),
        ("deck_to_holopower", {"n": 1})])
effect("hBP08-008", "collab",
       "自分が後攻で最初のターンなら、自分のステージの#Promiseを持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+30。さらに、自分のステージに紫エールがあるなら、自分のデッキを1枚引く。",
       "聯動時", "自己是後攻且是第一回合（「さらに」的抽牌也要符合，見 OPEN_QUESTIONS）", "自己的 #Promise 成員 1 人",
       [("require", {"cond": "second_players_first_turn"}),
        ("choose_holomem", {"filter": {"side": "self", "tag": PROMISE}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": 30}),
        ("require", {"cond": "stage_has_purple_cheer"}), ("draw", {"n": 1})])
effect("hSD01-007", "collab", "自分のホロパワーを見る。その中から1枚を公開し、手札に加える。そして自分の手札1枚をホロパワーにする。",
       "聯動時", "一定要拿 1 張（同 Q59）；剛拿的也能放回去（Q6）；沒寫洗牌，順序不變（4.15.2）", "自己的ホロパワー",
       [("holopower_pick", {"mandatory": True, "no_shuffle": True}), ("hand_to_holopower", {})])
effect("hBP01-031", "collab", "自分のホロパワーを見る。その中から1枚を公開し、手札に加える。そして自分のデッキの上から1枚をホロパワーにする。",
       "聯動時", "一定要拿 1 張（Q59）；沒寫洗牌，順序不變（4.15.2）", "自己的ホロパワー",
       [("holopower_pick", {"mandatory": True, "no_shuffle": True}), ("deck_to_holopower", {"n": 1})])
effect("hBP01-031", "arts0", "自分の#Promiseを持つホロメン1人につき、このアーツ+20。", "藝能", "無", "這個藝能（自己也算）",
       [], arts_text_bonus="per_promise_20")
