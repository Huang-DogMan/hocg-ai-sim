"""ハコス・ベールズ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import BAE, BAE_SP, OPP_COLLAB_20, PROMISE, SUBARU, _front


effect("hBP06-040", "arts0", "サイコロを1回振る。奇数なら、相手のセンターホロメンとコラボホロメンに特殊ダメージ10を与える。",
       "藝能", "奇數", "對手中心和聯動",
       [("roll", {}), ("require_var_in", {"var": "die", "values": (1, 3, 5)}),
        ("special_damage_each", {"positions": ("center", "collab"), "amount": 10})])
effect("hBP06-041", "collab", "自分が後攻で最初のターンなら、自分のデッキを3枚引いた後、手札2枚をアーカイブする。",
       "聯動時", "自己是後攻且是第一回合", "自己",
       [("require", {"cond": "second_players_first_turn"}), ("draw", {"n": 3}), ("archive_hand", {}),
        ("archive_hand", {})])
effect("hBP06-043", "collab",
       "自分の手札の#Promiseを持つホロメン1枚をアーカイブできる:相手のセンターホロメンかコラボホロメンに特殊ダメージ30を与える。",
       "聯動時", "可選擇支付：手牌的 #Promise 成員 1 張", "對手中心或聯動",
       [("archive_hand", {"optional": True, "filter": {"type": "holomem", "tag": PROMISE}}), ("if_paid", {}),
        _front(), ("special_damage", {"var": "t", "amount": 30})])
effect("hBP06-045", "arts0", "自分のアーカイブのホロメン1～5枚を好きな順でデッキの下に戻す。戻したホロメン1枚につき、このアーツ+10。",
       "藝能", "有成員就至少放回 1 張", "自己存檔區的成員",
       [("archive_to_deck_bottom", {"filter": {"type": "holomem"}, "min": 1, "max": 5, "var": "n"}),
        ("buff_turn", {"who": "self", "amount": ("var", "n", 10), "once": True})])
effect("hBP06-045", "arts1",
       f"このゲーム中に、自分のSP推しスキル「{BAE_SP}」を使っていたなら、相手のセンターホロメンかコラボホロメンに特殊ダメージ100を与える。",
       "藝能", "推し是 hBP06-005 而且用過 SP", "對手中心或聯動",
       [("require", {"cond": "used_bae_sp"}), _front(), ("special_damage", {"var": "t", "amount": 100})])

# ---------------- ハコス・ベールズ
effect("hBP01-072", "arts0",
       "このホロメンに赤エールが付いているなら、サイコロを1回振れる。奇数なら、相手のコラボホロメンに特殊ダメージ20を与える。",
       "藝能", "這位成員有紅エール；可以不擲；奇數", "對手聯動",
       [("require", {"cond": "self_red_cheer"}), ("yes_no", {"prompt": "roll_die"}), ("roll", {}),
        ("require_var_in", {"var": "die", "values": (1, 3, 5)}), OPP_COLLAB_20])
effect("hBP09-047", "collab", "自分のセンターが〈大空スバル〉なら、自分のデッキを1枚引く。",
       "聯動時", "中心是大空スバル", "自己", [("require", {"cond": "center_subaru"}), ("draw", {"n": 1})])
effect("hBP09-047", "arts0", "自分のステージに〈大空スバル〉がいるなら、このアーツ+20。",
       "藝能", "舞台上有大空スバル", "這個藝能", [], arts_text_bonus="stage_subaru_20")
effect("hBP09-048", "bloom",
       "自分の推しホロメンが〈大空スバル〉なら、自分のデッキから、1st[〈大空スバル〉と〈ハコス・ベールズ〉]1枚ずつを公開し、手札に加える。そしてデッキをシャッフルする。",
       "Bloom 時", "推し是大空スバル", "牌組的 1st 大空スバル、1st ハコス・ベールズ各 1 張",
       [("require", {"cond": "oshi_subaru"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("first",), "name": SUBARU}}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("first",), "name": BAE}})])
effect("hBP09-048", "arts0", "サイコロを1回振る。奇数なら、相手のコラボホロメンに特殊ダメージ20を与える。",
       "藝能", "奇數", "對手聯動",
       [("roll", {}), ("require_var_in", {"var": "die", "values": (1, 3, 5)}), OPP_COLLAB_20])
effect("hBP09-050", "collab",
       "自分の推しホロメンが〈大空スバル〉なら、相手のバックホロメン1人を選ぶ。選んだホロメンと相手のコラボホロメンを交代させる。相手のコラボホロメンがいないなら、かわりに、選んだホロメンをコラボポジションに移動させる。",
       "聯動時", "推し是大空スバル；對手有後台", "對手後台成員 1 人（移動不算聯動，Q725）",
       [("require", {"cond": "oshi_subaru"}), ("opp_back_swap_collab", {})])
effect("hBP09-050", "arts0", "自分のステージの〈大空スバル〉1人につき、このアーツ+20。",
       "藝能", "無", "這個藝能", [], arts_text_bonus="per_subaru_20")
effect("hBP09-049", "gift", "自分の推しホロメンが〈大空スバル〉なら、このホロメンのアーツに必要な無色-3。",
       "持續", "推し是大空スバル", "這位成員的藝能（算在 arts0 的 arts_cost）", [])
effect("hBP09-049", "arts0",
       "自分の推しホロメンが〈大空スバル〉なら、自分のアーカイブの[〈大空スバル〉か〈ハコス・ベールズ〉]1枚を手札に戻す。",
       "藝能", "推し是大空スバル；強制", "自己存檔區的大空スバル或ハコス・ベールズ 1 張",
       [("require", {"cond": "oshi_subaru"}), ("archive_to_hand", {"filter": {"names": (SUBARU, BAE)}})],
       arts_cost="oshi_subaru_colorless_3")

effect("hBP01-074", "bloom",
       "DebutからBloomした時、自分のアーカイブの[Debutホロメンか1stホロメン]1枚を手札に戻せる:戻したカードが#ENを持つ時、相手のコラボホロメンに特殊ダメージ20を与える。",
       "Bloom 時", "從 Debut Bloom（Q89）；可以不做；拿回的是 #EN 才有傷害", "自己存檔區的 Debut 或 1st 成員 1 張；對手聯動",
       [("require", {"cond": "bloomed_from_debut"}),
        ("archive_to_hand", {"filter": {"type": "holomem", "levels": ("debut", "first")}, "optional": True, "paid_tag": "#EN"}),
        ("if_paid", {}), OPP_COLLAB_20])
effect("hBP07-045", "gift", "[センターポジション・コラボポジション限定]自分のSP推しスキルを使った時、自分のデッキの上から1枚をホロパワーにする。",
       "使用 SP 推しスキル時", "在中心或聯動", "自己", [("deck_to_holopower", {"n": 1})], on_sp_used=("center", "collab"))
effect("hBP07-045", "arts0", "自分の手札1枚につき、このアーツ+20。",
       "藝能", "無", "這個藝能", [], arts_text_bonus="per_hand_20")
