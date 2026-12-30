"""天音かなた的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import SELF


effect("hBP01-001", "oshi",
       "[ターンに1回]相手のセンターホロメンの残りHPを50にする。",
       "主要步驟", "ホロパワー 3；不是傷害也不是回復（Q18～Q26），40 以下也變成 50（Q19）", "對手中心",
       [("set_remaining_hp", {"n": 50})], cost=3, usable="opp_center")
effect("hBP01-001", "sp",
       "[ゲームに1回]このターンの間、自分のホロメン1人のアーツ+50。そのホロメンの色が白の時、さらに、そのアーツ+50。",
       "主要步驟", "ホロパワー 2；顏色在使用時看", "自己的成員 1 人",
       [("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": 50}),
        ("buff_if_color", {"var": "t", "color": "white", "amount": 50})], cost=2)

effect("hBP01-009", "arts0", "このアーツは、相手のセンターホロメンしか対象にできない。",
       "藝能", "選不到中心就不能用（Q44）", "對手中心（core.arts_targets）", [], center_only=True)
effect("hBP01-013", "bloom", "相手のセンターホロメンに特殊ダメージ30を与える。ただし、ダウンしても相手のライフは減らない。",
       "Bloom 時", "倒下不扣生命，Buzz 也一樣（Q47）", "對手中心",
       [("choose_holomem", {"filter": {"side": "opp", "pos": ("center",)}, "var": "t"}),
        ("special_damage_ex", {"var": "t", "amount": 30, "no_life": True})])
effect("hBP01-014", "collab", "相手のセンターホロメンに特殊ダメージ50を与える。",
       "聯動時", "倒下照樣扣生命（Q48）", "對手中心",
       [("choose_holomem", {"filter": {"side": "opp", "pos": ("center",)}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 50})])
effect("hBP01-014", "arts0", "このアーツで相手のホロメンをダウンさせた時、与えたダメージが残りHPを50以上オーバーしていれば、相手のライフ-1。",
       "這個藝能擊倒對手成員時（擊倒處理中）", "傷害超過剩餘 HP 50 以上", "對手；和 Buzz 的 -2 相加（Q228）",
       [], on_down="downed_by_this_arts",
       down_ops=[("compute_overkill", {"at_least": 50}), ("life_damage", {"side": "opp"})])
