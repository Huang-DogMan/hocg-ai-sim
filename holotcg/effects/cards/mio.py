"""大神ミオ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import BACK_OTHER, MASCOT_OR_FAN, ONE_GAMER, SELF, _mill_bonus


# ---------------- 推し
effect("hBP07-003", "oshi",
       "[ターンに1回]自分のデッキの上から2枚を見る。その中から、カード1枚を手札に加える。そして残ったカードをデッキの上に戻す。",
       "主要步驟", "ホロパワー 1；牌組 1 張以上", "自己；一定要拿（Q582），不公開",
       [("look_take", {"n": 2, "take": 1})], cost=1, usable="deck_not_empty")
effect("hBP07-003", "sp",
       "[ゲームに1回]自分のデッキの上から6枚を見る。その中から、カード3枚を手札に加える。そして残ったカードを好きな順でデッキの上に戻す。その後、自分のホロメン全員のHP50回復。",
       "主要步驟", "ホロパワー 2；牌組有牌，或有成員受傷", "自己；一定要拿滿 3 張（Q583）",
       [("look_take", {"n": 6, "take": 3}), ("heal_all", {"amount": 50})], cost=2, usable="deck_or_damaged")

# ---------------- 大神ミオ
effect("hBP02-024", "arts0", "自分のステージのエール1枚を自分の#JPを持つホロメンに付け替えられる。",
       "藝能", "可以不做", "自己的 #JP 成員（原本那位不行，Q73）",
       [("move_cheers", {"src": "stage", "dst": {"side": "self", "tag": "#JP"}, "optional": True})])
effect("hBP07-023", "collab",
       "自分が後攻で最初のターンなら、自分のデッキの上から3枚を見る。その中から、カード1枚を手札に加える。そして残ったカードを好きな順でデッキの上に戻す。",
       "聯動時", "自己是後攻且是第一回合", "自己",
       [("require", {"cond": "second_players_first_turn"}), ("look_take", {"n": 3, "take": 1})])
effect("hBP07-024", "gift", "[ターンに1回]このホロメンに〈ミオファ〉が付いた時、自分のデッキを1枚引く。",
       "這位成員付上ミオファ時", "每位每回合 1 次", "自己", [("draw", {"n": 1})])
effect("hBP07-024", "arts0",
       "自分のデッキの上から1枚をアーカイブできる。アーカイブしたカードがサポートカードなら、このアーツ+30。",
       "藝能", "可以不做", "這個藝能", _mill_bonus(30))
effect("hBP09-032", "collab",
       "自分の手札の[マスコットかファン]1枚を公開し、デッキの上に戻せる:自分のエールデッキの上から1枚を自分の#ゲーマーズを持つホロメンに送る。",
       "聯動時", "可選擇支付：手牌的マスコット或ファン 1 張放到牌組頂", "自己的 #ゲーマーズ 成員 1 人",
       [("reveal_hand_to_top", {"filter": MASCOT_OR_FAN}), ("if_paid", {}),
        ("send_cheer", {"source": "cheer_deck_top", "to": ONE_GAMER})])
effect("hBP02-026", "bloom",
       "自分のステージの#ゲーマーズを持つホロメン1人を選ぶ。自分のエールデッキから、選んだホロメンと同色のエール1枚を自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "Bloom 時", "吶喊的顏色和選的成員相同", "收的人不限（Q241）",
       [("choose_color_member", {"filter": ONE_GAMER, "var": "t"}), ("cheer_search", {"color_of": "t", "to": SELF})])
effect("hBP07-027", "bloom",
       "このホロメン以外の自分のバックホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+30。",
       "Bloom 時", "無", "這位以外的後排成員 1 人",
       [("choose_holomem", {"filter": BACK_OTHER, "var": "t"}), ("buff_arts", {"var": "t", "amount": 30})])
effect("hBP07-027", "arts0",
       "[センターポジション限定]このアーツで相手のホロメンをダウンさせた時、自分のデッキを1枚引く。",
       "這個藝能擊倒對手成員時", "這位在中心", "自己", [], on_down="downed_by_this_arts",
       down_ops=[("require", {"cond": "self_center"}), ("draw", {"n": 1})])
effect("hBP09-033", "bloom",
       "自分のデッキの上から1枚をアーカイブできる:アーカイブしたカードがサポートなら、自分のエールデッキの上から1枚を自分のホロメンに送る。",
       "Bloom 時", "可以不做；翻到支援卡才有吶喊", "自己的成員 1 人",
       [("mill_top", {"n": 1}), ("require", {"cond": "milled_support"}),
        ("send_cheer", {"source": "cheer_deck_top", "to": SELF})])
effect("hBP09-034", "collab",
       "自分のアーカイブの[マスコットとファン]合計2枚を好きな順でデッキの上に戻せる:自分のホロメン1人のHP100回復。",
       "聯動時", "可選擇支付：存檔區的マスコット、ファン合計 2 張（不夠不能付，Q772）", "自己的成員 1 人",
       [("archive_to_top", {"filter": MASCOT_OR_FAN, "n": 2}), ("if_paid", {}),
        ("choose_holomem", {"filter": SELF, "var": "t"}), ("heal", {"var": "t", "amount": 100})])
effect("hBP07-028", "collab",
       "自分のデッキの上から2枚を見る。その中から、カード1枚を手札に加える。そして残ったカードをデッキの上に戻す。",
       "聯動時", "無", "自己", [("look_take", {"n": 2, "take": 1})])
effect("hBP07-028", "arts0",
       "自分のデッキの上から1枚をアーカイブできる。アーカイブしたカードがサポートカードなら、このアーツ+50。",
       "藝能", "可以不做", "這個藝能", _mill_bonus(50))
effect("hBP09-035", "bloom",
       "自分の推しホロメンが〈大神ミオ〉なら、自分のデッキを3枚引き、手札2枚を好きな順でデッキの上に戻す。",
       "Bloom 時", "推し是大神ミオ", "自己",
       [("require", {"cond": "oshi_mio"}), ("draw", {"n": 3}), ("hand_to_top", {"n": 2})])
effect("hBP09-035", "arts0",
       "自分のデッキの上から2枚をアーカイブできる:自分のステージのホロメン1人を選ぶ。この能力でアーカイブしたサポート1枚につき、このターンの間、選んだホロメンのアーツ+30。",
       "藝能", "可以不做；牌組要有 2 張。一張支援卡都沒有時，選誰都沒差，不問", "自己的成員 1 人（可以選自己，這次藝能就算）",
       [("mill_top", {"n": 2}), ("require", {"cond": "milled_support"}),
        ("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": ("var", "supports", 30)})])
