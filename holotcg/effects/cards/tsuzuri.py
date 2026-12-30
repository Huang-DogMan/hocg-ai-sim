"""鈴鳴つづり的卡片效果資料（支援卡在 support.py）。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
把吶喊送給對手的成員時，送給誰都由使用能力的玩家選（Q779）。
"""

from __future__ import annotations

from ..core import OPP_ANY, effect
from ..passive import SELF, TSUZURI

MEMBER = {"type": "holomem", "name": TSUZURI}

effect("hBP10-006", "oshi",
       "[ターンに1回]相手のエールデッキの上から2枚を相手のホロメン1人に送る。この能力で送ったエール1枚につき、自分のデッキを1枚引く。",
       "主要步驟", "ホロパワー 2；對手應援牌組至少 1 張（10.7.2.3.7）", "對手的成員 1 人，2 張都給同一位；只有 1 張就送 1 張、抽 1 張",
       [("cheer_to_opp", {"n": 2, "var": "t"}), ("draw", {"n": ("var", "sent")})], cost=2, usable="opp_cheer_deck")
effect("hBP10-006", "sp",
       "[ゲームに1回]相手のステージのホロメン1人を選ぶ。選んだホロメンに、そのホロメンのエール1枚につき、特殊ダメージ30を与える。",
       "主要步驟", "ホロパワー 2", "對手的成員 1 人",
       [("choose_holomem", {"filter": OPP_ANY, "var": "t"}), ("special_damage", {"var": "t", "amount": ("per_target_cheer", 30, "t")})], cost=2)

# ---------------- Debut
effect("hBP10-072", "arts0", "自分のステージのエールの枚数が相手より少ないなら、このアーツ+20。",
       "藝能", "自己場上的吶喊比對手少", "這個藝能", [], arts_text_bonus="fewer_cheers_20")
effect("hBP10-073", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、〈鈴鳴つづり〉2枚を公開し、手札に加える。そしてデッキをシャッフルする。さらに、相手のエールデッキの上から1枚を相手のホロメンに送る。",
       "聯動時", "自己是後攻且是第一回合（「さらに」後面也要，見 OPEN_QUESTIONS）", "牌組的鈴鳴つづり 2 張；對手的成員 1 人",
       [("require", {"cond": "second_players_first_turn"}), ("search_deck", {"filter": MEMBER, "max": 2}), ("cheer_to_opp", {"n": 1, "var": "t"})])

# ---------------- 1st
effect("hBP10-074", "collab",
       "自分のデッキを1枚引く。自分のステージのエールの枚数が相手より少ないなら、かわりに、自分のデッキを2枚引き、手札1枚をデッキの下に戻す。",
       "聯動時", "自己場上的吶喊比對手少就改成抽 2 張、放回 1 張", "自己",
       [("check", {"cond": "fewer_cheers", "var": "fewer"}),
        ("when", {"var": "fewer", "values": (False,), "op": ("draw", {"n": 1})}),
        ("when", {"var": "fewer", "values": (True,), "op": ("draw", {"n": 2})}),
        ("when", {"var": "fewer", "values": (True,), "op": ("hand_to_deck_bottom", {})})])
effect("hBP10-075", "bloom",
       "相手のエールデッキの上から1枚を相手のホロメンに送れる:この能力でエールを送られたホロメンに特殊ダメージ30を与える。自分のブルームエフェクト「どんどん届けちゃいますよ？」はターンに1回しか使えない。",
       "Bloom 時", "可以不送；同名每回合 1 次（有送才算用過）", "對手的成員 1 人",
       [("cheer_to_opp", {"n": 1, "var": "t", "optional": True, "once": True}), ("special_damage", {"var": "t", "amount": 30})])
effect("hBP10-075", "arts0", "相手のステージにエールが5枚以上あるなら、このアーツ+30。",
       "藝能", "對手場上吶喊 5 張以上", "這個藝能", [], arts_text_bonus="opp_cheers_ge_5_30")
effect("hBP10-076", "gift",
       "相手のパフォーマンスステップが終了する時、自分のステージのエールの枚数が相手より少ないなら、自分のアーカイブのエール1枚をこのホロメンに送る。",
       "對手的表演步驟結束時", "自己場上的吶喊比對手少；哪個位置都可以", "這位成員",
       [("require", {"cond": "fewer_cheers"}), ("send_cheer", {"source": "archive", "to": "self"})])
effect("hBP10-076", "arts0",
       "自分のデッキの上から4枚を見る。その中から、〈鈴鳴つづり〉1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用藝能時", "無", "牌組上面 4 張中的鈴鳴つづり 1 張", [("look_top", {"n": 4, "max": 1, "filter": MEMBER})])

# ---------------- 2nd
effect("hBP10-077", "collab", "相手のアーカイブのエール1～3枚を相手のホロメン1人に送る。",
       "聯動時", "至少 1 張；對手存檔區沒有吶喊就什麼都不做", "對手的成員 1 人，全部給同一位",
       [("opp_archive_cheers_to_opp", {"max": 3})])
effect("hBP10-077", "arts0",
       "自分のステージのエールの枚数が相手より少ないなら、自分のステージのホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+30。",
       "使用藝能時", "自己場上的吶喊比對手少", "自己的成員 1 人；選自己的話這次藝能就有加（12.3.4）",
       [("require", {"cond": "fewer_cheers"}), ("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": 30})])
effect("hBP10-078", "gift",
       "[センターポジション限定]相手のターンで、自分のステージのエールの枚数が相手より少ないなら、このホロメンが受けるアーツダメージ-20。",
       "持續", "在中心、對手的回合、自己場上的吶喊比對手少（算在 passive.tsuzuri_guard）", "這位成員", [])
effect("hBP10-078", "arts0",
       "相手のステージにエールが5枚以上あるなら、このアーツ+50。相手のステージのエールが7枚以上あるなら、かわりに、このアーツ+80。",
       "藝能", "對手場上吶喊 5 張以上／7 張以上", "這個藝能", [], arts_text_bonus="opp_cheers_50_80")
