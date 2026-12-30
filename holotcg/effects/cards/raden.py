"""儒烏風亭らでん的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import CULTURE_SUPPORT, MUSHROOM_EVENT, REGLOSS

TO_REGLOSS = {"side": "self", "tag": REGLOSS}


effect("hBP10-004", "stage",
       "ゲーム開始前に、自分のデッキの上から10枚をホロパワーにする（ホロパワーは1枚ずつ置く）。",
       "生命放好之後、第一回合之前（6.2.1.12、Q777）", "無", "自己",
       [], before_game_holopower=10)
effect("hBP10-004", "oshi",
       "[ターンに1回]自分の#ReGLOSSを持つコラボホロメンがいるなら、この能力でホロパワーからアーカイブしたカードの中から1枚を手札に加える。",
       "主要步驟", "ホロパワー 3；聯動位置有 #ReGLOSS 成員", "這次付掉的 3 張裡的 1 張（前一回合付的不行，Q778）",
       [("require", {"cond": "collab_regloss"}), ("paid_to_hand", {})], cost=3)

# ---------------- Debut
effect("hBP10-046", "arts0",
       "自分のホロパワー1枚をアーカイブできる:自分のデッキから、#ReGLOSSを持つDebutホロメン2枚をステージに出す。そしてデッキをシャッフルする。",
       "藝能", "可選擇支付：ホロパワー 1 張", "牌組的 #ReGLOSS Debut 成員 2 張",
       [("archive_holopower", {"n": 1}), ("if_paid", {}),
        ("search_deck", {"filter": {"type": "holomem", "tag": REGLOSS, "levels": ("debut",)}, "max": 2, "to": "stage"})])
effect("hBP10-047", "collab",
       "自分のホロパワーを見る。その中から、#文化を持つサポート1枚を公開し、手札に加える。そしてホロパワーをシャッフルする。自分が後攻で最初のターンなら、自分のデッキを1枚引く。",
       "聯動時（剛放上去的那張也看得到，Q793）", "後半：自己是後攻且是第一回合", "ホロパワー的 #文化 支援卡 1 張",
       [("holopower_pick", {"filter": CULTURE_SUPPORT}), ("require", {"cond": "second_players_first_turn"}), ("draw", {"n": 1})])

# ---------------- 1st
effect("hBP06-033", "bloom",
       "このターンに自分が#きのこを持つイベントを使っていたなら、自分のデッキを2枚引く。自分のブルームエフェクト「濡羽色のほころび」はターンに1回しか使えない。",
       "Bloom 時", "同名效果每回合 1 次；這回合用過 #きのこ 的活動卡", "自己",
       [("once", {}), ("require", {"cond": "used_mushroom"}), ("draw", {"n": 2})])
effect("hBP06-033", "arts0",
       "自分のアーカイブのエール1枚を自分の#ReGLOSSを持つホロメンに送れる。",
       "藝能", "可以不送", "自己的 #ReGLOSS 成員",
       [("send_cheer", {"source": "archive", "optional": True, "to": TO_REGLOSS})])
effect("hBP10-048", "collab",
       "自分のホロパワー1枚をアーカイブできる:自分のエールデッキの上から1枚を自分の#ReGLOSSを持つホロメンに送る。",
       "聯動時", "可選擇支付：ホロパワー 1 張", "自己的 #ReGLOSS 成員",
       [("archive_holopower", {"n": 1}), ("if_paid", {}), ("send_cheer", {"source": "cheer_deck_top", "to": TO_REGLOSS})])
effect("hBP10-048", "arts0",
       "自分のアーカイブのエール1枚を自分の#ReGLOSSを持つホロメンに送れる。",
       "藝能", "可以不送", "自己的 #ReGLOSS 成員",
       [("send_cheer", {"source": "archive", "optional": True, "to": TO_REGLOSS})])
effect("hBP10-049", "gift",
       "自分のアーカイブに#文化を持つサポートが3枚以上あるなら、このホロメンのHP+30。",
       "持續", "存檔區的 #文化 支援卡 3 張以上", "這位成員",
       [], hp_bonus="culture_30")
effect("hBP10-049", "arts0",
       "自分のアーカイブに#文化を持つサポートが3枚以上あるなら、相手のホロメン1人に特殊ダメージ30を与える。",
       "藝能", "存檔區的 #文化 支援卡 3 張以上", "對手的成員 1 人",
       [("require", {"cond": "culture_ge_3"}), ("choose_holomem", {"filter": {"side": "opp"}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 30})])
effect("hBP10-050", "bloom",
       "自分のホロパワーが5枚以上あるなら、自分のデッキを2枚引き、手札1枚をホロパワーにする。自分のブルームエフェクト「湧き出る知識」はターンに1回しか使えない。",
       "Bloom 時", "同名效果每回合 1 次；ホロパワー 5 張以上", "自己",
       [("once", {}), ("require", {"cond": "holopower_ge_5"}), ("draw", {"n": 2}), ("hand_to_holopower", {})])

# ---------------- 2nd
effect("hBP10-051", "collab",
       "自分のデッキから、#文化を持つサポート1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "無", "牌組的 #文化 支援卡 1 張",
       [("search_deck", {"filter": CULTURE_SUPPORT})])
effect("hBP10-051", "arts0",
       "自分のホロパワー1～2枚をアーカイブできる:アーカイブしたホロパワー1枚につき、このアーツ+50。",
       "藝能", "可選擇支付：ホロパワー 1～2 張，先決定張數才翻（Q288）", "這個藝能",
       [("archive_holopower_up_to", {"max": 2, "var": "n"}), ("buff_turn", {"who": "self", "amount": ("var", "n", 50), "once": True})])
effect("hBP10-052", "gift",
       "自分のターンで、このホロメンがホロパワーからアーカイブに置かれた時、このホロメンを自分の手札に加える。",
       "自己的回合，這張從ホロパワー放進存檔區時（費用、能力都算）", "無", "這張卡",
       [("self_archive_to_hand", {})], on_holopower_archived=True)
effect("hBP10-052", "arts0",
       "自分の推しホロメンが〈儒烏風亭らでん〉なら、自分のホロパワー3枚をアーカイブできる:自分のアーカイブに#文化を持つサポートが5枚以上あるなら、相手のDebut以外のホロメン2人に特殊ダメージ100を与える。",
       "藝能", "推し是儒烏風亭らでん；可選擇支付：ホロパワー 3 張；之後存檔區的 #文化 支援卡 5 張以上（剛付的也算，Q794）", "對手 Debut 以外的成員 2 人",
       [("require", {"cond": "oshi_raden"}), ("archive_holopower", {"n": 3}), ("if_paid", {}),
        ("require", {"cond": "culture_ge_5"}),
        ("choose_holomems", {"filter": {"side": "opp", "not_debut": True}, "min": 2, "max": 2, "var": "ts"}),
        ("special_damage_each", {"var": "ts", "amount": 100})])

# ---------------- hBP04、hSD15
effect("hBP04-002", "oshi",
       "[ターンに1回]自分のアーカイブのエール1枚を、自分の#ReGLOSSを持つホロメンに送る。",
       "主要步驟", "ホロパワー 2；存檔區有吶喊", "自己的 #ReGLOSS 成員",
       [("send_cheer", {"source": "archive", "to": TO_REGLOSS})], cost=2, usable="raden_cheer")
effect("hBP04-002", "sp",
       "[ゲームに1回]自分のアーカイブの#きのこを持つイベント1～4枚を手札に戻す。そして手札に戻したカード2枚につき、自分のデッキを1枚引く。",
       "主要步驟", "ホロパワー 2；存檔區有 #きのこ 的活動卡", "存檔區的 #きのこ 活動卡 1～4 張；每 2 張抽 1 張",
       [("archive_to_hand_up_to", {"filter": MUSHROOM_EVENT, "max": 4, "var": "n"}), ("draw_per", {"var": "n", "each": 2})], cost=2, usable="raden_mushroom")
effect("hSD15-004", "collab",
       "自分が後攻で最初のターンなら、自分のエールデッキの上から1枚を自分のバックホロメンに送る。",
       "聯動時", "自己是後攻且是第一回合", "自己的後台成員 1 人",
       [("require", {"cond": "second_players_first_turn"}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "pos": ("back",)}})])
effect("hBP04-023", "gift",
       "相手のターンで、このホロメンがダウンした時、このホロメンのエール1枚を、自分の他の#ReGLOSSを持つホロメンに付け替えられる。",
       "對手回合，這位成員被擊倒時（擊倒處理中）", "可以不做", "自己其他的 #ReGLOSS 成員",
       [("move_cheers", {"src": "var:downed", "dst": {**TO_REGLOSS, "not_downed": True}, "optional": True})], on_down="self_opp_turn")
effect("hBP04-025", "collab",
       "自分のデッキから、#きのこを持つイベント1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "無", "牌組的 #きのこ 活動卡 1 張",
       [("search_deck", {"filter": MUSHROOM_EVENT})])
effect("hBP04-025", "arts0",
       "自分の推しホロメンが〈儒烏風亭らでん〉の時、このホロメンのエール2枚を、自分のバックホロメン2人に1枚ずつ付け替えられる:このアーツ+30。",
       "藝能（傷害之前，Q620）", "推し是儒烏風亭らでん；可以不做；要有 2 張吶喊和 2 位後台成員（Q383）", "自己的後台成員 2 人各 1 張",
       [("require", {"cond": "oshi_raden"}), ("cheers_to_two_back", {}), ("if_var", {"var": "paid"}),
        ("buff_turn", {"who": "self", "amount": 30, "once": True})])
