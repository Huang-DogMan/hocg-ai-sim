"""獅白ぼたん的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
「このターンに使うN回目のアーツ」數的是自己這回合用過的所有藝能，「もう1回使う」也算（passive.arts_number）。
"""

from __future__ import annotations

from ..core import effect
from ..passive import BOTAN, CONTROLLER, _front

ONCE = {"once": True}  # [ターンに1回]…同じアーツをもう1回使える


effect("hBP10-001", "stage",
       "自分の〈獅白ぼたん〉がこのターンに3回目のアーツを使った時、自分のデッキを1枚引く。自分の〈獅白ぼたん〉がこのターンに4回目のアーツを使う時、そのアーツ+30。",
       "獅白ぼたん用這回合第 3 個藝能時；第 4 個藝能 +30（持續）", "自己這回合的藝能合計", "自己",
       [("draw", {"n": 1})], on_arts_used_name=BOTAN, on_arts_used_number=3)
effect("hBP10-001", "oshi",
       "[ターンに1回]自分の〈獅白ぼたん〉がこのターンに使った4回目のアーツで相手のホロメンをダウンさせた時に使える:自分のライフが2以上なら、自分のデッキを3枚引く。自分のライフが1なら、相手のライフ-1。",
       "獅白ぼたん用這回合第 4 個藝能擊倒對手成員時（12.1.5.3）", "ホロパワー 3；可以不用", "自己",
       [("pay_oshi_optional", {}), ("down_bonus", {})], cost=3, trigger="fourth_arts_down")

# ---------------- Debut
effect("hBP10-007", "arts0",
       "[センターポジション限定][ターンに1回]このアーツを使った後、同じアーツをもう1回使える。",
       "用完藝能後馬上（其他成員不能先用，Q782）", "在中心；每回合 1 次（Q780）", "重新選對象（Q781）",
       [], again={**ONCE, "pos": ("center",)})
effect("hBP10-008", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、［1st〈獅白ぼたん〉と〈獅白ぼたんのアケコン〉］1枚ずつを公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "牌組的 1st 獅白ぼたん、獅白ぼたんのアケコン各 1 張",
       [("require", {"cond": "second_players_first_turn"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("first",), "name": BOTAN}}),
        ("search_deck", {"filter": {"type": "support", "name": CONTROLLER}})])
effect("hBP10-008", "arts0",
       "このホロメンのエール1枚を自分の他のホロメンに付け替えられる。",
       "藝能", "可以不做", "自己的其他成員",
       [("move_cheers", {"src": "self", "dst": {"side": "self", "not_self": True}, "optional": True})])

# ---------------- 1st
effect("hBP03-019", "bloom",
       "自分のバックホロメンのエール1枚をアーカイブできる:相手のセンターホロメンかコラボホロメンに特殊ダメージ30を与える。自分のブルームエフェクト「歌う事は楽しい事」はターンに1回しか使えない。",
       "Bloom 時", "可選擇支付：後台成員的エール 1 張；同名每回合 1 次", "對手中心或聯動",
       [("once", {}), ("cost", {"what": "stage_cheer", "filter": {"side": "self", "pos": ("back",)}}), ("if_paid", {}),
        _front(), ("special_damage", {"var": "t", "amount": 30})])
effect("hBP03-019", "arts0",
       "自分の手札の〈角巻わため〉1枚を公開し、デッキの下に戻せる:このホロメンのHP20回復。",
       "藝能", "可選擇支付：手牌的角巻わため 1 張", "這位成員",
       [("reveal_hand_to_bottom", {"filter": {"name": "角巻わため"}}), ("if_paid", {}), ("heal", {"self": True, "amount": 20})])
effect("hBP03-020", "bloom",
       "自分のエールデッキの上から1枚を、自分のバックホロメンの〈獅白ぼたん〉に送る。",
       "Bloom 時", "無", "自己後台的獅白ぼたん",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "pos": ("back",), "name": BOTAN}})])
effect("hBP10-009", "bloom",
       "[センターポジション限定]相手のセンターホロメンに特殊ダメージ30を与える。",
       "Bloom 時", "這位成員在中心", "對手中心",
       [("require", {"cond": "self_center"}),
        ("choose_holomem", {"filter": {"side": "opp", "pos": ("center",)}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 30})])
effect("hBP10-009", "arts0",
       "このアーツがこのターンに使う3回目のアーツなら、このアーツ+30。",
       "藝能", "自己這回合的第 3 個藝能", "這個藝能",
       [], arts_text_bonus="third_arts_30")
effect("hBP10-010", "gift",
       "[センターポジション限定]このホロメンがアーツダメージを受ける時、受けるダメージが30～50なら、そのダメージを受けない。",
       "持續", "這位成員在中心；看其他增減算完後的藝能傷害", "這位成員",
       [], arts_guard=(30, 50))
effect("hBP10-010", "arts0",
       "このアーツでダメージを与えた時、前の相手のターンに自分のホロメンがダウンしていたなら、このアーツの対象のホロメンをお休みさせてバックポジションに移動させる。そのホロメンは次の相手のリセットステップでアクティブにならない。",
       "這個藝能造成傷害之後", "前一個對手回合自己有成員被擊倒", "藝能的對象（被擊倒就沒事）",
       [], dealt_ops=[("require", {"cond": "own_down_prev_opp_turn"}), ("rest_to_back", {"var": "t"})])
effect("hBP10-011", "collab",
       "自分のデッキから、〈獅白ぼたんのアケコン〉1枚を自分の〈獅白ぼたん〉に付ける。そしてデッキをシャッフルする。",
       "聯動時", "無", "自己的獅白ぼたん（ツール一人一張）",
       [("search_attach", {"filter": {"name": CONTROLLER}, "to": {"side": "self", "name": BOTAN}})])
effect("hBP10-011", "arts0",
       "[ターンに1回]このアーツを使った後、同じアーツをもう1回使える。",
       "用完藝能後馬上（其他成員不能先用，Q785）", "每回合 1 次（Q783）", "重新選對象（Q784）",
       [], again=ONCE)

# ---------------- 2nd
effect("hBP10-012", "collab",
       "自分のデッキから、#5期生を持つ2ndホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "無", "牌組的 #5期生 2nd 成員 1 張",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("second",), "tag": "#5期生"}})])
effect("hBP10-012", "arts0",
       "[ターンに1回]このアーツを使った後、同じアーツをもう1回使える。",
       "用完藝能後馬上（其他成員不能先用，Q788）", "每回合 1 次（Q786）", "重新選對象（Q787）",
       [], again=ONCE)
effect("hBP10-013", "arts0",
       "このアーツを使った後、このホロメンが持つ異なるアーツ名のアーツをもう1回使える。",
       "用完藝能後馬上", "另一個藝能的費用也要夠（5.25.1.1）", "重新選對象",
       [], again={"other": True})
effect("hBP10-013", "arts1",
       "このアーツがこのターンに使う3回目のアーツなら、このアーツ+50。4回目のアーツなら、かわりに、このアーツ+70し、自分のデッキの上から1枚をホロパワーにする。",
       "藝能", "自己這回合的第 3 個、第 4 個藝能", "這個藝能；自己",
       [("require", {"cond": "fourth_arts"}), ("deck_to_holopower", {"n": 1})], arts_text_bonus="botan_turn")
