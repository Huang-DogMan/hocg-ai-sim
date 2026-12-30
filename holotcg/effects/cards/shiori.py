"""シオリ・ノヴェラ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import ADVENT, OPP_ANY, OPP_BACK, effect


# ---------------- 推し技能
effect("hSD12-001", "oshi", "[ターンに1回]自分のデッキの上から3枚を見る。その中から、サポートカード1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "主要步驟", "ホロパワー 1", "牌組頂 3 張中的支援卡",
       [("look_top", {"n": 3, "max": 1, "filter": {"type": "support"}})], cost=1, usable="deck_not_empty")
effect("hSD12-001", "sp", "[ゲームに1回]相手のDebut以外のバックホロメン1人に、自分のアーカイブのサポートカード1枚につき、特殊ダメージ10を与える。",
       "主要步驟", "ホロパワー 3", "對手非 Debut 的後排成員 1 人",
       [("choose_holomem", {"filter": {"side": "opp", "pos": ("back",), "not_debut": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": ("per_archive_support", 10)})],
       cost=3, usable="opp_nondebut_back")
effect("hSD12-003", "collab", "相手のバックホロメン1人に特殊ダメージ10を与える。",
       "聯動時", "無", "對手後排成員 1 人",
       [("choose_holomem", {"filter": OPP_BACK, "var": "t"}), ("special_damage", {"var": "t", "amount": 10})])
effect("hSD12-004", "arts0", "このアーツは、相手のバックホロメンも対象にできる。",
       "藝能", "無", "對手後排也可當對象（Q561）", [], arts_can_target_back=True)
effect("hSD12-004", "arts1", "自分のアーカイブにサポートカードが4枚以上あるなら、自分のエールデッキの上から1枚を自分の#Adventを持つホロメンに送る。",
       "藝能", "存檔區支援卡 ≥ 4", "自己的 #Advent 成員",
       [("require", {"cond": "archive_support_ge_4"}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "tag": ADVENT}})])
effect("hSD12-005", "collab", "自分のアーカイブのエール1枚を自分の#Adventを持つホロメンに送る。",
       "聯動時", "無", "自己的 #Advent 成員",
       [("send_cheer", {"source": "archive", "to": {"side": "self", "tag": ADVENT}})])
effect("hSD12-006", "bloom", "自分の手札のサポートカード1枚をアーカイブできる:自分のデッキから、#Adventを持つ[Debutホロメンか1stホロメン]1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "Bloom 時", "可選擇支付：手牌支援卡 1 張", "牌組的 #Advent Debut／1st 成員",
       [("cost", {"what": "hand_support"}), ("if_paid", {}),
        ("search_deck", {"filter": {"type": "holomem", "tag": ADVENT, "levels": ("debut", "first")}})])
effect("hSD12-006", "arts0", "相手のホロメン1人に特殊ダメージ20を与える。",
       "藝能", "無", "對手成員 1 人",
       [("choose_holomem", {"filter": OPP_ANY, "var": "t"}), ("special_damage", {"var": "t", "amount": 20})])
effect("hSD12-007", "gift", "[ターンに1回]このホロメンが相手のホロメンをダウンさせた時、自分のアーカイブのLIMITED以外のサポートカード1枚を手札に戻す。",
       "這位成員擊倒對手成員時（擊倒處理中）", "每回合 1 次", "存檔區非 LIMITED 的支援卡",
       [("archive_to_hand", {"filter": {"type": "support", "not_limited": True}})], on_down="downed_by_self")
effect("hSD12-007", "arts0", "相手のDebut以外のホロメン1人に、自分のステージの#Adventを持つホロメン1人につき、特殊ダメージ10を与える。",
       "藝能", "無", "對手非 Debut 成員 1 人",
       [("choose_holomem", {"filter": {"side": "opp", "not_debut": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": ("per_stage_tag", 10, ADVENT)})])
