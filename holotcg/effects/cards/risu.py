"""アユンダ・リス的卡片效果資料（支援卡也在這裡）。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
「[緑青黄]エールがある」是綠、藍、黃各至少 1 張（Q816）；寫「合計」的才是不分色加總（Q817）。
"""

from __future__ import annotations

from ..core import effect
from ..passive import ID1, RISU, SELF

SHUFFLE = "そしてデッキをシャッフルする。"
ID1_MEMBER = {"side": "self", "tag": ID1}
RISU_ONLY = "このカードは、自分の推しホロメンが〈アユンダ・リス〉でなければ使えない。\n\n"

effect("hBP10-002", "stage",
       "[ターンに1回]自分のセンターが〈アユンダ・リス〉なら、自分のエールステップの後に、もう1回エールステップを開始する。",
       "自己的吶喊步驟之後", "每回合 1 次；那時中心是アユンダ・リス", "再做一次吶喊步驟（算在 engine.h_turn）", [])
effect("hBP10-002", "oshi",
       "[ターンに1回]自分のアーカイブの[緑青黄]エールすべてを自分のセンターホロメンに送る。自分のステージにエールが10枚以上あるなら、このターンの間、自分のステージの〈アユンダ・リス〉全員のアーツ+50。",
       "主要步驟", "ホロパワー 5；+50 是送完之後數場上的吶喊（不限顏色）", "中心不限名字；+50 給現在場上的アユンダ・リス",
       [("all_archive_cheers_to_center", {"colors": ("green", "blue", "yellow")}), ("require", {"cond": "stage_cheers_ge_10"}),
        ("buff_group", {"amount": 50, "name": RISU})], cost=5)

# ---------------- 成員：hBP10
effect("hBP10-020", "collab", "自分のステージに[緑青黄]エールがあるなら、自分のデッキから、Debut〈アユンダ・リス〉1枚をステージに出す。" + SHUFFLE,
       "聯動時", "自己場上綠、藍、黃吶喊各有 1 張以上（Q816）", "牌組的 Debut アユンダ・リス 1 張",
       [("require", {"cond": "stage_gby"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "name": RISU}, "to": "stage"})])
effect("hBP10-020", "arts0", "このホロメンに緑エールが付いているなら、自分のデッキを1枚引く。",
       "使用藝能時", "身上有綠吶喊", "自己", [("require", {"cond": "self_has_green"}), ("draw", {"n": 1})])
effect("hBP10-021", "collab",
       "自分が後攻で最初のターンなら、自分のエールデッキの上から2枚を見る。その中から、エール1枚を自分のホロメンに送る。そして残ったエールをアーカイブする。",
       "聯動時", "自己是後攻且是第一回合", "自己的成員（一定要送）",
       [("require", {"cond": "second_players_first_turn"}), ("look_cheer_send", {"n": 2, "rest": "archive"})])
effect("hBP10-022", "collab", "自分のステージのホロメン1人を選ぶ。自分のステージに[緑青黄]エールがあるなら、選んだホロメンのHP30回復。",
       "聯動時", "自己場上綠、藍、黃吶喊各有 1 張以上", "自己的成員 1 人",
       [("choose_holomem", {"filter": SELF, "var": "t"}), ("require", {"cond": "stage_gby"}), ("heal", {"var": "t", "amount": 30})])
effect("hBP10-022", "arts0", "このホロメンに青エールが付いているなら、このアーツ+20。このホロメンに黄エールが付いているなら、自分のデッキを1枚引く。",
       "使用藝能時", "藍、黃吶喊各看各的", "這次藝能；自己",
       [("require", {"cond": "self_has_yellow"}), ("draw", {"n": 1})], arts_text_bonus="self_blue_20")
effect("hBP10-023", "arts0",
       "自分のエールデッキの上から1枚を自分の#ID1期生を持つBuzzホロメンに送る。このホロメンに[緑青黄]エールが合計10枚以上付いているなら、このアーツ+200。",
       "使用藝能時", "先送吶喊再算張數（12.3.4.2）；同色 10 張也算（Q817）", "自己的 #ID1期生 Buzz 成員",
       [("send_cheer", {"source": "cheer_deck_top", "to": {**ID1_MEMBER, "buzz": True}})], arts_text_bonus="self_gby_10_200")
effect("hBP10-024", "bloom",
       "このホロメンのエール1枚をアーカイブできる:自分のデッキの上から4枚を見る。その中から、〈アユンダ・リス〉1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "Bloom 時", "可選擇支付身上吶喊 1 張", "牌組上面 4 張中的アユンダ・リス 1 張",
       [("archive_self_cheers", {"n": 1}), ("if_paid", {}), ("look_top", {"n": 4, "max": 1, "filter": {"type": "holomem", "name": RISU}})])
effect("hBP10-025", "bloom", "自分のステージのエール1～3枚を選び、自分のホロメンに割り振って付け替えられる。",
       "Bloom 時", "可以不做；1～3 張", "自己的其他成員（原本那位不行，Q73）",
       [("move_cheers", {"src": "stage", "dst": SELF, "n": 3, "optional": True, "up_to": True, "distinct": True})])
effect("hBP10-025", "arts0", "このホロメンに[緑青黄]エールが付いているなら、自分のデッキを2枚引く。",
       "使用藝能時", "身上綠、藍、黃吶喊各有 1 張以上", "自己", [("require", {"cond": "self_gby"}), ("draw", {"n": 2})])
effect("hBP10-026", "gift", "自分のエールデッキの枚数が0枚なら、このホロメンのアーツダメージは軽減されない。",
       "持續", "自己的應援牌組 0 張", "這位成員的藝能傷害；「受けない」也是軽減，一樣擋不住（5.22.3.1、5.22.4、Q539、Q613；算在 core.reduce_damage）", [])
effect("hBP10-026", "arts0",
       "[センターポジション限定]このホロメンのエールすべてをアーカイブする。自分のデッキを2枚引き、自分のデッキの上から2枚をホロパワーにする。自分のアーカイブのエール2枚を#ID1期生を持つホロメン1人に送る。",
       "使用藝能時", "在中心；在聯動時整段都不做（Q791）", "自己的 #ID1期生 成員 1 人，兩張都給同一位",
       [("require", {"cond": "self_center"}), ("archive_all_self_cheers", {}), ("draw", {"n": 2}), ("deck_to_holopower", {"n": 2}),
        ("choose_holomem", {"filter": ID1_MEMBER, "var": "t"}), ("send_archive_cheers", {"var": "t", "min": 2, "max": 2})])

# ---------------- 成員：hBP03、hBP05、hBP09
effect("hBP03-073", "arts1", "このホロメンのエール1枚を、自分の〈戌神ころね〉に付け替えられる。",
       "使用藝能時", "可以不做", "自己的戌神ころね",
       [("move_cheers", {"src": "self", "dst": {"side": "self", "name": "戌神ころね"}, "optional": True})])
effect("hBP03-076", "bloom", "自分のエールデッキから、[緑エールか黄エール]1枚を公開し、自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "Bloom 時", "無", "自己的成員", [("cheer_search", {"colors": ("green", "yellow"), "to": SELF})])
effect("hBP03-077", "bloom", "自分のステージのホロメンが5人以下の時、自分のデッキから、#ID1期生を持つDebutホロメン1枚を公開し、ステージに出せる。" + SHUFFLE,
       "Bloom 時", "自己舞台 5 人以下；可以不選，照樣洗牌（Q335）", "牌組的 #ID1期生 Debut 1 張",
       [("require", {"cond": "stage_le_5"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "tag": ID1}, "to": "stage"})])
effect("hBP05-073", "collab",
       "自分のエールデッキの上から3枚を見る。その中から、エール1枚を公開し、自分の〈アユンダ・リス〉に送る。そして残ったエールを好きな順でエールデッキの下に戻す。その後、自分のデッキを1枚引く。",
       "聯動時", "應援牌組 0 張也照樣抽牌（Q468）", "自己的アユンダ・リス（一定要送）",
       [("look_cheer_send", {"n": 3, "to": {"side": "self", "name": RISU}}), ("draw", {"n": 1})])
effect("hBP05-073", "arts0",
       "自分の推しホロメンが〈アユンダ・リス〉なら、自分の#ID1期生を持つホロメン全員のエール1枚につき、このアーツ+10。ただし、数える枚数は10枚まで。",
       "使用藝能時", "推し是アユンダ・リス；最多算 10 張", "這次藝能", [], arts_text_bonus="risu_id1_cheers_10")
effect("hBP09-089", "bloom", "自分のステージに[緑と青と黄]エールがあるなら、自分の#ID1期生を持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+30。",
       "Bloom 時", "自己場上綠、藍、黃吶喊各有 1 張以上", "自己的 #ID1期生 成員 1 人",
       [("require", {"cond": "stage_gby"}), ("choose_holomem", {"filter": ID1_MEMBER, "var": "t"}), ("buff_turn", {"who": "t", "amount": 30})])
effect("hBP09-089", "arts0", "自分の推しホロメンの色が緑か青か黄なら、自分のエールデッキの上から1枚を自分の#ID1期生を持つホロメンに送る。",
       "使用藝能時", "推し的顏色是綠、藍或黃", "自己的 #ID1期生 成員",
       [("require", {"cond": "oshi_green_blue_yellow"}), ("send_cheer", {"source": "cheer_deck_top", "to": ID1_MEMBER})])

# ---------------- 支援卡
effect("hBP10-086", "support",
       RISU_ONLY + "以下の能力から1つを選んで使う。\n\n■相手のアーカイブのエール以外のカードを1枚選ぶ。選んだカードを相手のデッキの下に戻す。\n■相手は、自身のステージのツール1枚をアーカイブする。\n\n自分の〈アユンダモード〉はターンに1回しか使えない。",
       "使用時", "推し是アユンダ・リス；二選一；同名每回合 1 次",
       "對手存檔區的卡由自己選；要存檔的ツール由對手選，存檔後才處理擊倒（Q812、Q813）",
       [("choose_mode", {"ok": ("risu_return", "risu_tool")}),
        ("when", {"var": "mode", "values": (True,), "op": ("opp_archive_to_deck_bottom", {})}),
        ("when", {"var": "mode", "values": (False,), "op": ("opp_archives_tool", {})})],
       playable="risu_mode", once_per_turn_name=True)
effect("hBP10-096", "support",
       RISU_ONLY + "自分のデッキを4枚引く。次の自分のパフォーマンスステップが開始する時、自分の手札2枚をアーカイブする。",
       "使用時；後半是自己下一次表演步驟開始時", "推し是アユンダ・リス；不能跳過表演步驟（Q811）", "自己",
       [("draw", {"n": 4}), ("turn_effect", {"effect": {"kind": "archive_hand_later"}})], playable="risu_deck")
effect("hBP10-096", "later", "次の自分のパフォーマンスステップが開始する時、自分の手札2枚をアーカイブする。",
       "自己的表演步驟開始時", "手牌不夠就有幾張存幾張（1.3.2）", "自己選手牌", [("archive_hand", {}), ("archive_hand", {})])
