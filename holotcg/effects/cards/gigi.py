"""ジジ・ムリン的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import JUSTICE, effect


effect("hSD13-002", "oshi", "[ターンに1回]相手のセンターポジションとコラボポジションのホロメンを入れ替える。",
       "主要步驟", "ホロパワー 1", "對手中心與聯動（兩邊都要有，Q567）",
       [("swap_opp_center_collab", {})], cost=1, usable="opp_center_and_collab")
effect("hSD13-002", "sp", "[ゲームに1回]自分のデッキから、2ndホロメンの〈ジジ・ムリン〉2枚を公開し、ステージに出す。そしてデッキをシャッフルする。その後、自分のアーカイブのエールを自分のホロメン全員に1枚ずつ送る。",
       "主要步驟", "ホロパワー 3", "牌組的 2nd ジジ・ムリン（直接出，Q569）；自己全部成員",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("second",), "name": "ジジ・ムリン"},
                         "to": "stage", "max": 2}),
        ("archive_cheer_to_each", {})], cost=3)
effect("hSD13-008", "collab", "自分のアーカイブのエール1枚を自分の#Justiceを持つホロメンに送る。",
       "聯動時", "無", "自己的 #Justice 成員",
       [("send_cheer", {"source": "archive", "to": {"side": "self", "tag": JUSTICE}})])
effect("hSD13-009", "collab", "自分が後攻で最初のターンなら、自分のデッキから、#Justiceを持つ1stホロメン1枚を公開し、ステージに出す。そしてデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "牌組的 #Justice 1st 成員（直接出，Q572）",
       [("require", {"cond": "second_players_first_turn"}),
        ("search_deck", {"filter": {"type": "holomem", "tag": JUSTICE, "levels": ("first",)}, "to": "stage"})])
effect("hSD13-011", "bloom", "このホロメンに重なっているDebutホロメン1枚をアーカイブできる:相手のコラボホロメンに特殊ダメージ20を与える。",
       "Bloom 時", "可選擇支付：下面疊著的 Debut 1 張", "對手聯動成員",
       [("cost", {"what": "stacked_debut_self"}), ("if_paid", {}),
        ("choose_holomem", {"filter": {"side": "opp", "pos": ("collab",)}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 20})])
effect("hSD13-011", "arts0", "このホロメンに重なっているホロメンが0枚なら、このアーツ+20。",
       "藝能", "下面沒有疊著成員（Q573）", "這個藝能", [], arts_text_bonus="no_stacked_20")
effect("hSD13-012", "gift", "相手のターンで、自分のバックホロメンが相手から特殊ダメージを受ける時、このホロメンに重なっているホロメン1枚をアーカイブできる:このターンの間、自分のバックホロメン全員は特殊ダメージを受けない。",
       "對手回合，自己後排成員受到對手特殊傷害時（選擇型）", "可選擇支付：下面疊著的成員 1 張", "自己全部後排",
       [], replacement="gigi_guard")
effect("hSD13-013", "gift", "[ターンに1回]自分のメインステップで、自分の〈ジジ・ムリン〉に重なっているホロメン1枚をアーカイブできる:自分のエールデッキの上から1枚をこのホロメンに送る。",
       "自己的主要步驟（起動）", "每回合 1 次；支付：任一ジジ・ムリン下面疊著的成員 1 張", "這位成員",
       [("cost", {"what": "stacked_gigi", "mandatory": True}),
        ("send_cheer", {"source": "cheer_deck_top", "to": "self"})], activated="gigi_has_stacked")
effect("hSD13-013", "arts0", "このホロメンに重なっているホロメンが0枚なら、このアーツ+90。",
       "藝能", "下面沒有疊著成員（Q574）", "這個藝能", [], arts_text_bonus="no_stacked_90")
