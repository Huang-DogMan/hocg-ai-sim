"""角巻わため的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import WATAME, _front


effect("hBP07-001", "stage", "自分の〈角巻わため〉がアーツを使った時、自分のデッキの上から1枚をホロパワーにする。",
       "自己的角巻わため使用藝能時（再用一次也算，Q579）", "無", "自己",
       [("deck_to_holopower", {"n": 1})], on_arts_used_name=WATAME)
effect("hBP07-001", "oshi", "[ターンに1回]このターンの間、自分のステージの〈角巻わため〉全員のアーツ+100。",
       "主要步驟", "ホロパワー 6", "現在舞台上的角巻わため（10.10.2）",
       [("buff_group", {"amount": 100, "name": WATAME})], cost=6)

# ---------------- 角巻わため
effect("hBP03-070", "bloom", "自分のステージのホロメンが5人以下なら、自分のデッキから、Debutホロメンの〈角巻わため〉1枚をステージに出せる。そしてデッキをシャッフルする。",
       "Bloom 時", "舞台 ≤ 5 人", "牌組的 Debut 角巻わため",
       [("require", {"cond": "stage_le_5"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "name": WATAME}, "to": "stage"})])
effect("hBP03-070", "arts0", "自分のエールデッキの上から1枚を、自分のバックホロメンの〈角巻わため〉に送る。",
       "藝能", "無", "自己後排的角巻わため",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "pos": ("back",), "name": WATAME}})])
effect("hBP07-008", "collab", "自分が後攻で最初のターンなら、自分の〈角巻わため〉1人を選ぶ。このターンの間、選んだホロメンはアーツを使った後、同じアーツをもう1回使える。",
       "聯動時", "自己是後攻且是第一回合", "自己的角巻わため 1 人",
       [("require", {"cond": "second_players_first_turn"}),
        ("choose_holomem", {"filter": {"side": "self", "name": WATAME}, "var": "t"}),
        ("turn_effect", {"uid_var": "t", "effect": {"kind": "arts_again"}})])
effect("hBP07-009", "arts0", "[センターポジション限定]このアーツ+20。", "藝能", "在中心", "這個藝能", [],
       arts_text_bonus="center_20")
effect("hBP07-010", "collab", "自分のデッキの上から1枚をホロパワーにする。その後、自分のホロパワーを見る。その中から1枚を手札に加える。そしてホロパワーをシャッフルする。",
       "聯動時", "無", "自己的ホロパワー",
       [("deck_to_holopower", {"n": 1}), ("holopower_pick", {"mandatory": True, "secret": True})])
effect("hBP07-011", "bloom", "自分のデッキから、1stホロメンの〈角巻わため〉1枚を公開し、手札に加える。そしてデッキをシャッフルする。自分のブルームエフェクト「グルグルシープ」はターンに1回しか使えない。",
       "Bloom 時", "同名效果每回合 1 次", "牌組的 1st 角巻わため",
       [("once", {}), ("search_deck", {"filter": {"type": "holomem", "levels": ("first",), "name": WATAME}})])
effect("hBP07-011", "arts0", "このホロメンに白エールが2枚以上付いているなら、このアーツに必要な無色-1。",
       "藝能費用", "白エール ≥ 2", "這個藝能", [], arts_cost="white2_minus1")
effect("hBP07-012", "bloom", "相手のセンターホロメンかコラボホロメンに特殊ダメージ30を与える。その後、相手は、自身のデッキを1枚引く。",
       "Bloom 時", "無", "對手中心或聯動；對手抽 1",
       [_front(), ("special_damage", {"var": "t", "amount": 30}), ("opp_draw", {"n": 1})])
effect("hBP07-012", "arts0", "自分のデッキを1枚引く。", "藝能", "無", "自己", [("draw", {"n": 1})])
effect("hBP07-014", "gift", "このホロメンに重なっているホロメン1枚につき、このホロメンのHP+10。",
       "持續", "無", "這位成員", [], hp_bonus="per_stacked_10")
effect("hBP07-014", "arts0", "[センターポジション限定]このアーツで相手のホロメンをダウンさせた時、与えたダメージが残りHPをオーバーしていたなら、相手の2ndホロメン1人に、オーバーしたダメージと同じ数値の特殊ダメージを与える。",
       "這個藝能擊倒對手成員時（擊倒處理中）", "在中心；傷害超過剩餘 HP", "對手的 2nd 成員 1 人",
       [], on_down="downed_by_this_arts",
       down_ops=[("require", {"cond": "self_center"}), ("compute_overkill", {}),
                 ("choose_holomem", {"filter": {"side": "opp", "levels": ("second",), "not_downed": True},
                                     "var": "t"}),
                 ("special_damage_ex", {"var": "t", "amount": ("overkill",)})])
effect("hBP09-022", "bloom", "相手のステージのホロメン1人を選ぶ。自分のホロパワーが10枚以上あるなら、このターンの間、選んだホロメンは2ndホロメンとしても扱う。",
       "Bloom 時", "ホロパワー ≥ 10", "對手成員 1 人（原本的等級也保留，Q706、Q766）",
       [("choose_holomem", {"filter": {"side": "opp"}, "var": "t"}), ("require", {"cond": "holopower_ge_10"}),
        ("turn_effect", {"uid_var": "t", "effect": {"kind": "also_second"}})])
effect("hBP09-022", "arts0", "自分のホロパワーが4枚以上あるなら、このアーツ+50。", "藝能", "ホロパワー ≥ 4", "這個藝能", [],
       arts_text_bonus="holopower_ge_4_50")
effect("hSD08-007", "collab", "自分のアーカイブのエール1枚を自分の#4期生を持つ2ndホロメンに送れる。",
       "聯動時", "可以不送", "自己的 #4期生 2nd 成員",
       [("send_cheer", {"source": "archive", "optional": True,
                        "to": {"side": "self", "tag": "#4期生", "levels": ("second",)}})])
