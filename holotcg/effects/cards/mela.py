"""熱千めら的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import GIFT_MEMBER, MELA, SELF, _front


effect("hSD21-001", "stage",
       "自分のホロメンがコラボした時、自分のセンターが〈熱千めら〉なら、自分のデッキを1枚引き、手札1枚をアーカイブする。",
       "自己的成員聯動時（和コラボエフェクト的順序自己選，Q754）", "中心是熱千めら", "自己",
       [("require", {"cond": "center_mela"}), ("draw", {"n": 1}), ("archive_hand", {})], on_own_collab=True)
effect("hSD21-001", "oshi",
       "[ターンに1回]自分のステージのホロメン1人を選ぶ。自分のアーカイブのギフトを持つホロメン1枚につき、このターンの間、選んだホロメンのアーツ+10。さらに、選んだホロメンが〈熱千めら〉なら、そのホロメンのアーツに必要な無色-1。",
       "主要步驟", "ホロパワー 2；付掉的也算進張數（Q756），0 張也能用（Q755）", "自己的成員 1 人",
       [("choose_holomem", {"filter": SELF, "var": "t"}), ("blessing", {"var": "t", "name": MELA})], cost=2)

# ---------------- Debut
effect("hBP10-069", "gift",
       "[ターンに1回]このホロメンがアーツダメージを受けた時、自分のデッキを1枚引く。",
       "這位成員受到藝能傷害時（被擊倒也會誘發）", "每回合 1 次", "自己",
       [("draw", {"n": 1})], on_arts_damage_ge=1)
effect("hSD21-002", "gift",
       "このホロメンが受けるアーツダメージ-10。",
       "持續", "只減藝能傷害", "這位成員",
       [], arts_damage_minus=10)
effect("hSD21-003", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、ギフトを持つ〈熱千めら〉2枚を公開する。その中から1枚を手札に加え、残ったカードをアーカイブする。そしてデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "牌組有ギフト的熱千めら 2 張",
       [("require", {"cond": "second_players_first_turn"}), ("reveal_two_take_one", {"filter": {**GIFT_MEMBER, "name": MELA}})])

# ---------------- 1st
effect("hBP10-070", "bloom",
       "自分のデッキから、ギフトを持つホロメン1～3枚をアーカイブする。そしてデッキをシャッフルする。",
       "Bloom 時", "無", "牌組有ギフト的成員 1～3 張",
       [("search_deck", {"filter": GIFT_MEMBER, "max": 3, "to": "archive"})])
effect("hBP10-070", "arts0",
       "自分のアーカイブにギフトを持つホロメンが4枚以上あるなら、自分のデッキを1枚引く。",
       "藝能", "存檔區有ギフト的成員 4 張以上", "自己",
       [("require", {"cond": "gifts_ge_4"}), ("draw", {"n": 1})])
effect("hSD21-004", "gift",
       "このホロメンが受けるアーツダメージ-20。",
       "持續", "只減藝能傷害", "這位成員",
       [], arts_damage_minus=20)
effect("hSD21-004", "arts0",
       "自分のデッキを1枚引き、手札1枚をアーカイブする。",
       "藝能", "無", "自己",
       [("draw", {"n": 1}), ("archive_hand", {})])
effect("hSD21-005", "collab",
       "自分のアーカイブにギフトを持つホロメンが3枚以上あるなら、相手のセンターホロメンかコラボホロメンに特殊ダメージ20を与える。",
       "聯動時", "存檔區有ギフト的成員 3 張以上", "對手中心或聯動",
       [("require", {"cond": "gifts_ge_3"}), _front(), ("special_damage", {"var": "t", "amount": 20})])
effect("hSD21-006", "gift",
       "このホロメンがダウンした時、このホロメンのエール1～2枚を選び、自分の他のホロメンに割り振って付け替えられる。",
       "這位成員被擊倒時（擊倒處理中）", "可以不做", "自己的其他成員",
       [("move_cheers", {"src": "var:downed", "dst": {"side": "self", "not_downed": True}, "n": 2, "optional": True, "up_to": True})], on_down="self")

# ---------------- 2nd
effect("hBP10-071", "gift",
       "このホロメンがダウンした時、自分のアーカイブの〈熱千めら〉1枚を手札に戻せる。",
       "這位成員被擊倒時（擊倒處理中，自己還在舞台上，Q797）", "可以不做", "存檔區的熱千めら 1 張",
       [("archive_to_hand", {"filter": {"type": "holomem", "name": MELA}, "optional": True})], on_down="self")
effect("hBP10-071", "arts0",
       "自分のアーカイブのギフトを持つホロメン20枚をデッキに戻してシャッフルできる:相手のライフ-1。",
       "藝能", "可選擇支付：剛好 20 張，不夠不能付（Q815）", "對手的生命",
       [("return_exactly", {"filter": GIFT_MEMBER, "n": 20}), ("if_paid", {}), ("life_damage", {"side": "opp"})])
effect("hSD21-007", "gift",
       "このホロメンがダウンした時、自分のデッキを2枚引く。",
       "這位成員被擊倒時（擊倒處理中）", "無", "自己",
       [("draw", {"n": 2})], on_down="self")
effect("hSD21-007", "arts0",
       "自分のアーカイブにギフトを持つホロメンが3枚以上あるなら、このアーツ+50。",
       "藝能", "存檔區有ギフト的成員 3 張以上", "這個藝能",
       [], arts_text_bonus="gifts_ge_3_50")
