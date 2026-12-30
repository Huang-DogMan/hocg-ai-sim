"""古石ビジュー的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import ADVENT, effect


effect("hSD12-002", "oshi", "[ターンに1回]お互いのエールデッキの上から1枚をアーカイブする。アーカイブしたエール1色につき、自分のデッキを1枚引く。",
       "主要步驟", "ホロパワー 2", "雙方吶喊牌組頂",
       [("biboo_tax", {})], cost=2, usable="any_cheer_deck")
effect("hSD12-002", "sp", "[ゲームに1回]相手のセンターホロメンに、自分のアーカイブの[#Adventを持つホロメンとエール]1枚につき、特殊ダメージ10を与える。",
       "主要步驟", "ホロパワー 2", "對手中心",
       [("choose_holomem", {"filter": {"side": "opp", "pos": ("center",)}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": ("per_archive_advent_or_cheer", 10)})],
       cost=2, usable="opp_center")

# ---------------- 成員
effect("hBP04-063", "gift", "相手のターンで、このホロメンがダウンした時、自分のデッキを1枚引く。",
       "對手回合，這位成員被擊倒時（擊倒處理中，10.1.1.2.3）", "對手回合", "自己",
       [("draw", {"n": 1})], on_down="self_opp_turn")
effect("hSD12-008", "collab", "自分が後攻で最初のターンなら、お互いのステージのエール1枚につき、自分のデッキを1枚引く。",
       "聯動時", "自己是後攻且是第一回合", "自己",
       [("require", {"cond": "second_players_first_turn"}), ("draw", {"n": ("stage_cheers_both",)})])
effect("hSD12-009", "bloom", "自分のデッキの上から3枚を見る。その中から、#Adventを持つホロメン1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "Bloom 時", "無", "牌組頂 3 張中的 #Advent 成員",
       [("look_top", {"n": 3, "max": 1, "filter": {"type": "holomem", "tag": ADVENT}})])
effect("hSD12-010", "arts1", "このホロメンの紫以外のエール1枚をアーカイブできる:自分のアーカイブのホロメン1枚を手札に戻す。",
       "藝能", "可選擇支付：這位成員的非紫エール 1 張", "存檔區的成員",
       [("cost", {"what": "self_nonpurple_cheer"}), ("if_paid", {}),
        ("archive_to_hand", {"filter": {"type": "holomem"}})])
effect("hSD12-011", "bloom", "自分のデッキを1枚引く。その後、自分のステージのエール1枚をアーカイブできる。アーカイブしたなら、自分のステージのホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+40。",
       "Bloom 時", "無（後半可選擇支付）", "自己的成員 1 人",
       [("draw", {"n": 1}), ("cost", {"what": "stage_cheer"}), ("if_paid", {}),
        ("choose_holomem", {"filter": {"side": "self"}, "var": "t"}), ("buff_arts", {"var": "t", "amount": 40})])
effect("hSD12-011", "arts0", "お互いのアーカイブのエール1色につき、このアーツに必要な無色-1。",
       "藝能費用", "無", "這個藝能", [], arts_cost="biboo_colors")
