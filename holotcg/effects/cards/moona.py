"""ムーナ・ホシノヴァ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import OPP_BACK, effect
from ..passive import ID1, MOONA, SELF, _front


# ---------------- 推し
effect("hBP06-006", "oshi", "[ターンに1回]相手のホロメン1人に特殊ダメージを与えた時に使える:相手のセンターホロメンとコラボホロメンに特殊ダメージ20を与える。",
       "自己的效果只對對手 1 人造成特殊傷害後（Q752；12.1.5.3 不用不算次數）", "ホロパワー 1", "對手中心和聯動",
       [("pay_oshi_optional", {}), ("special_damage_each", {"positions": ("center", "collab"), "amount": 20})],
       cost=1, trigger="single_special_hit")
effect("hBP06-006", "sp", "[ゲームに1回]お互いのステージのエールが合計6枚以上あるなら、自分のエールデッキから、エール1～3枚を公開し、自分の#ID1期生を持つホロメンに割り振って送る。そしてエールデッキをシャッフルする。",
       "主要步驟", "ホロパワー 2；雙方舞台エール合計 ≥ 6", "自己的 #ID1期生 成員",
       [("cheer_search", {"to": {"side": "self", "tag": ID1}, "max": 3})], cost=2, usable="stage_cheers_ge_6")

# ---------------- ムーナ
effect("hBP01-088", "arts0", "サイコロを1回振れる。偶数なら、相手のバックホロメン1人に特殊ダメージ20を与える。ただし、ダウンしても相手のライフは減らない。",
       "藝能", "可以不擲；偶數", "對手後排成員 1 人",
       [("yes_no", {"prompt": "roll_die"}), ("roll", {}), ("require_var_in", {"var": "die", "values": (2, 4, 6)}),
        ("choose_holomem", {"filter": OPP_BACK, "var": "t"}),
        ("special_damage_ex", {"var": "t", "amount": 20, "no_life": True})])
effect("hBP01-090", "bloom", "自分のエールデッキから、[緑エールか青エール]1枚を自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "Bloom 時", "無", "自己的成員",
       [("cheer_search", {"colors": ("green", "blue"), "to": SELF})])
effect("hBP06-049", "collab", "自分が後攻で最初のターンなら、自分のエールデッキから、青エール1枚を公開し、自分の〈ムーナ・ホシノヴァ〉に送る。そしてエールデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "自己的ムーナ・ホシノヴァ",
       [("require", {"cond": "second_players_first_turn"}),
        ("cheer_search", {"colors": ("blue",), "to": {"side": "self", "name": MOONA}})])
effect("hBP06-053", "collab", "相手のセンターホロメンかコラボホロメンを選ぶ。選んだホロメンに、選んだホロメンが受けているダメージと同じ数値の特殊ダメージを与える。",
       "聯動時", "無", "對手中心或聯動",
       [_front(), ("special_damage_ex", {"var": "t", "amount": ("target_damage",)})])
effect("hBP06-053", "arts0", "このホロメンにエールが4枚以上付いているなら、相手のセンターホロメンかコラボホロメンに特殊ダメージ90を与える。",
       "藝能", "這位成員エール ≥ 4", "對手中心或聯動",
       [("require", {"cond": "self_cheers_ge_4"}), _front(), ("special_damage", {"var": "t", "amount": 90})])
effect("hBP08-054", "bloom", "自分の推しホロメンの色が緑か青か黄なら、自分のアーカイブの青エールを自分の#ID1期生を持つホロメン1～3人に1枚ずつ送る。",
       "Bloom 時", "推し是綠、藍或黃", "自己的 #ID1期生 成員 1～3 人",
       [("require", {"cond": "oshi_green_blue_yellow"}),
        ("archive_cheers_to_each", {"color": "blue", "to": {"side": "self", "tag": ID1}, "min": 1, "max": 3})])
effect("hBP08-054", "arts0", "このホロメンに付いているエール3枚をアーカイブできる:自分のデッキを3枚引く。",
       "藝能", "可選擇支付：這位成員的エール 3 張", "自己",
       [("archive_self_cheers", {"n": 3}), ("if_var", {"var": "paid"}), ("draw", {"n": 3})])
effect("hBP09-059", "gift", "相手のターンで、自分の〈ムーナ・ホシノヴァ〉がダウンした時、自分のエールデッキの上から1枚をこのホロメン以外の自分の#ID1期生を持つバックホロメンに送る。自分のギフト「月の歌い手」はターンに1回しか使えない。",
       "對手回合，自己的ムーナ・ホシノヴァ被擊倒時（擊倒處理中）", "同名ギフト每回合 1 次",
       "這位以外的 #ID1期生 後排成員",
       [("send_cheer", {"source": "cheer_deck_top",
                        "to": {"side": "self", "pos": ("back",), "tag": ID1, "not_self": True, "not_downed": True}})],
       on_down="own_name_opp_turn", down_name=MOONA)
effect("hBP09-060", "bloom", "自分のデッキの上から3枚を見る。その中から、#ID1期生を持つホロメン1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "Bloom 時", "無", "牌組頂 3 張中的 #ID1期生 成員",
       [("look_top", {"n": 3, "max": 1, "filter": {"type": "holomem", "tag": ID1}})])
effect("hBP09-060", "arts0", "相手のセンターホロメンとコラボホロメンに特殊ダメージ10を与える。",
       "藝能", "無", "對手中心和聯動",
       [("special_damage_each", {"positions": ("center", "collab"), "amount": 10})])
effect("hBP09-061", "collab", "自分の推しホロメンが〈ムーナ・ホシノヴァ〉なら、自分のエールデッキの上から1枚をこのホロメンに送る。",
       "聯動時", "推し是ムーナ・ホシノヴァ", "這位成員",
       [("require", {"cond": "oshi_moona"}), ("send_cheer", {"source": "cheer_deck_top", "to": "self"})])
effect("hBP09-061", "arts0", "このホロメンのエール2枚を自分の#ID1期生を持つバックホロメン1人に付け替える。",
       "藝能", "無", "自己的 #ID1期生 後排成員 1 人",
       [("move_cheers", {"src": "self", "dst": {"side": "self", "pos": ("back",), "tag": ID1}, "n": 2,
                         "same_dst": True})])
effect("hBP09-062", "gift", "このホロメンが相手のホロメンをダウンさせた時、自分のステージに#ID1期生を持つホロメンが5人以上いるなら、相手のホロメン1人に特殊ダメージ50を与える。",
       "這位成員擊倒對手成員時（擊倒處理中，Q767；再擊倒也能再用，Q773）", "自己舞台 #ID1期生 ≥ 5 人", "對手成員 1 人",
       [("require", {"cond": "id1_ge_5"}),
        ("choose_holomem", {"filter": {"side": "opp", "not_downed": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 50})], on_down="downed_by_self_repeat")
effect("hBP09-062", "arts0", "自分の推しホロメンが〈ムーナ・ホシノヴァ〉なら、このホロメンの青エール5枚をアーカイブできる:自分のステージの#ID1期生を持つホロメン1人につき、このアーツ+20。",
       "藝能", "推し是ムーナ・ホシノヴァ；可選擇支付：這位成員的藍エール 5 張", "這個藝能",
       [("require", {"cond": "oshi_moona"}), ("archive_self_cheers", {"n": 5, "color": "blue"}),
        ("if_var", {"var": "paid"}),
        ("buff_turn", {"who": "self", "once": True, "amount": ("per_stage_tag", 20, ID1)})])

# ---------------- 成員
effect("hBP06-052", "gift",
       "このホロメンが相手のホロメンにアーツダメージを与えた時に使える:その相手のホロメンに、そのホロメンが受けているダメージと同じ数値の特殊ダメージを与える。",
       "這位成員造成藝能傷害時（特殊傷害不算，Q525）；藝能已經擊倒對方就沒有對象", "可以不用", "受到傷害的那位成員",
       [("if_on_stage", {"var": "t"}), ("yes_no", {"prompt": "use_gift"}),
        ("special_damage_ex", {"var": "t", "amount": ("target_damage",)})], on_dealt_arts_damage=True)
effect("hBP06-052", "arts0",
       "自分の推しホロメンが〈ムーナ・ホシノヴァ〉で、このホロメンにエールが4枚以上付いているなら、このアーツ+60。",
       "藝能", "推し是ムーナ、吶喊 4 張以上", "這個藝能", [], arts_text_bonus="moona_4_cheers_60")
effect("hBP01-091", "arts1",
       "このホロメンの[緑エールか青エール]1枚をアーカイブできる:相手のバックホロメン1人に特殊ダメージ30を与える。",
       "藝能", "可選擇支付：這位成員的綠或藍吶喊 1 張", "對手後排成員 1 人",
       [("archive_self_cheers", {"n": 1, "colors": ("green", "blue")}), ("if_paid", {}),
        ("choose_holomem", {"filter": OPP_BACK, "var": "t"}), ("special_damage", {"var": "t", "amount": 30})])

# ---------------- 成員
effect("hBP06-051", "arts1",
       "自分の推しホロメンが〈ムーナ・ホシノヴァ〉なら、このホロメンのエール1枚をアーカイブできる:自分のデッキを1枚引く。",
       "藝能", "推し是ムーナ；可選擇支付：這位成員的吶喊 1 張", "自己",
       [("require", {"cond": "oshi_moona"}), ("archive_self_cheers", {"n": 1}), ("if_paid", {}), ("draw", {"n": 1})])
