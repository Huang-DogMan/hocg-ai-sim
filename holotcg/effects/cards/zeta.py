"""ベスティア・ゼータ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect


effect("hBP07-015", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、#ID3期生を持つBuzzホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "牌組的 #ID3期生 Buzz 成員 1 張",
       [("require", {"cond": "second_players_first_turn"}),
        ("search_deck", {"filter": {"type": "holomem", "tag": "#ID3期生", "buzz": True}})])
effect("hBP07-016", "gift", "このホロメンにマスコットが付いているなら、このホロメンのHP+30。",
       "持續", "付有マスコット", "這位成員", [], hp_bonus="mascot_30")
effect("hBP01-027", "gift",
       "[ターンに1回][コラボポジション限定]自分のホロメンが相手からダメージを受ける時、サイコロを1回振れる:奇数の時、そのダメージを受けない。",
       "自己的成員要受到對手傷害時（藝能、特殊傷害都算）", "在聯動位置；可以不擲，不擲就不算用過（Q55、Q211）；不能軽減的傷害擋不住（Q539）",
       "要受傷的成員（算在 engine.handle_damage）", [], replacement="v7_dodge")
effect("hBP01-027", "arts0", "自分のセンターホロメンが#IDを持つ時、このアーツ+50。",
       "藝能", "自己的中心有 #ID", "這個藝能", [], arts_text_bonus="center_id_50")
