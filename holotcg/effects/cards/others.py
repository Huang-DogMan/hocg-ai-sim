"""其他成員（每位只有一兩張）的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from .. import core
from ..core import JUSTICE, effect
from ..passive import DEBUT_ANY, WATAME


# ---------------- こぼ・かなえる
effect("hBP01-008", "oshi",
       "[ターンに1回]自分の青ホロメンの能力でエールをアーカイブした時に使える:相手のホロメン1人に特殊ダメージ20を与える。",
       "自己藍色成員的能力把吶喊送進存檔區之後（12.1.5.3：不用不算次數）", "ホロパワー 1", "對手的成員 1 人",
       [("pay_oshi_optional", {}), ("choose_holomem", {"filter": core.OPP_ANY, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 20})], cost=1, trigger="blue_archives_cheer")
effect("hBP01-008", "sp", "[ゲームに1回]自分のアーカイブのエール1～5枚を、自分の#IDを持つホロメンに割り振って送る。",
       "主要步驟", "ホロパワー 3；存檔區 0 張也能用（Q43）", "自己的 #ID 成員，可以全部給同一位（Q42）",
       [("archive_cheers_to_each", {"to": {"side": "self", "tag": "#ID"}, "max": 5, "repeat": True})], cost=3)

# ---------------- セシリア・イマーグリーン
effect("hSD13-014", "gift", "[センターポジション・コラボポジション限定][ターンに1回]自分の#Justiceを持つ[DebutホロメンかSpotホロメン]がステージに出た時、自分のデッキを1枚引く。",
       "自己的 #Justice Debut／Spot 成員上舞台時（不論方法，Q575）", "這位成員在中心或聯動；每回合 1 次", "自己",
       [("draw", {"n": 1})], on_enter="cecilia")
effect("hSD13-014", "arts0", "自分のエールデッキの上から1枚を自分の#Justiceを持つホロメンに送る。",
       "藝能", "無", "自己的 #Justice 成員",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "tag": JUSTICE}})])

# ---------------- ネリッサ・レイヴンクロフト
effect("hSD12-012", "arts0", "自分のライフが3以下なら、このアーツに必要な無色-2。",
       "藝能費用", "自己生命 ≤ 3", "這個藝能", [], arts_cost="life_le_3")

# ---------------- フワワ・アビスガード
effect("hSD12-014", "collab", "自分のステージのホロメン全員が#Adventを持つホロメンなら、自分のバックポジションのDebutホロメン1人をデッキの下に戻せる:自分のエールデッキの上から1枚を自分のホロメンに送る。",
       "聯動時", "自己舞台全員 #Advent；可選擇支付：後排 Debut 1 人回牌組底（Q563）", "自己的成員",
       [("require", {"cond": "all_advent"}), ("cost", {"what": "back_debut_to_deck_bottom"}), ("if_paid", {}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self"}})])

# ---------------- モココ・アビスガード
effect("hSD12-013", "collab", "自分のステージのホロメン全員が#Adventを持つホロメンなら、自分のバックポジションのDebutホロメン1人をデッキの下に戻せる:自分のデッキを2枚引く。",
       "聯動時", "自己舞台全員 #Advent；可選擇支付：後排 Debut 1 人回牌組底（付著的卡送存檔區，Q562）", "自己",
       [("require", {"cond": "all_advent"}), ("cost", {"what": "back_debut_to_deck_bottom"}), ("if_paid", {}),
        ("draw", {"n": 2})])

# ---------------- ラオーラ・パンテーラ
effect("hSD13-015", "collab", "自分のステージのエール1枚をエールデッキの下に戻せる。戻したなら、自分のエールデッキから、エール1枚を公開し、自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "聯動時", "可選擇支付：舞台上的エール 1 張回吶喊牌組底", "自己的成員（剛放回的那張也能選，Q576）",
       [("cost", {"what": "stage_cheer_to_cheer_deck_bottom"}), ("if_paid", {}),
        ("send_cheer", {"source": "cheer_deck_search", "to": {"side": "self"}})])
effect("hSD13-015", "arts0", "自分の#Justiceを持つ[センターホロメンとコラボホロメン]に異なる色のエールが付いているなら、このアーツ+20。",
       "藝能", "自己的中心和聯動都是 #Justice、都有エール，而且兩邊的エール顏色不同（見 OPEN_QUESTIONS）", "這個藝能", [],
       arts_text_bonus="laura")

# ---------------- ラムダック
effect("hBP06-083", "collab", "自分の手札の〈大空スバル〉1枚を公開し、デッキの下に戻せる:自分のアーカイブの[〈角巻わため〉か〈大空スバル〉]1枚を手札に戻す。",
       "聯動時", "可選擇支付：手牌的大空スバル 1 張公開放回牌組底", "存檔區的角巻わため或大空スバル",
       [("reveal_hand_to_bottom", {"filter": {"name": "大空スバル"}}), ("if_var", {"var": "paid"}),
        ("archive_to_hand", {"filter": {"names": (WATAME, "大空スバル")}})])
effect("hBP06-083", "arts0", "[コラボポジション限定]自分の推しホロメンが〈角巻わため〉か〈大空スバル〉なら、このアーツに必要な黄-1。自分のセンターホロメンが2ndホロメンの〈角巻わため〉なら、かわりに、このアーツに必要な黄-3。",
       "藝能費用", "在聯動位置", "這個藝能", [], arts_cost="lambduck")

# ---------------- 不知火フレア
effect("hSD09-007", "gift",
       "[コラボポジション限定]相手のターンで、このホロメンがダウンした時、自分のライフが相手より少ないなら、自分の減るライフ-1。",
       "這位成員在對手回合被擊倒時", "在聯動位置，而且生命比對手少", "這次擊倒減少的生命",
       [("require", {"cond": "self_collab"}), ("require", {"cond": "life_lt_opp"}), ("life_loss_minus", {"n": 1})],
       on_down="self_opp_turn")

# ---------------- 風真いろは
effect("hBP09-036", "collab", "自分のステージの〈AZKi〉1人を選ぶ。自分のエールデッキから、選んだホロメンと同色のエール1枚を選んだホロメンに送る。そしてエールデッキをシャッフルする。",
       "聯動時", "無", "自己的 AZKi 1 人",
       [("choose_holomem", {"filter": {"side": "self", "name": "AZKi"}, "var": "t"}),
        ("cheer_search", {"color_of": "t", "to": "var:t"})])
effect("hBP09-036", "arts0", "自分のセンターの〈AZKi〉のエール1枚につき、このアーツ+20。", "藝能", "無", "這個藝能", [],
       arts_text_bonus="center_azki_cheers_20")

# ---------------- 鷹嶺ルイ
effect("hBP08-062", "collab",
       "自分の手札1枚をアーカイブできる:自分のデッキから、エクストラ「このホロメンはデッキに何枚でも入れられる」を持つDebutホロメン1枚をステージに出す。そしてデッキをシャッフルする。",
       "聯動時", "可選擇支付：手牌 1 張；舞台滿 6 人時只洗牌（Q660）", "牌組的 Debut 成員 1 張",
       [("archive_hand", {"optional": True}), ("if_paid", {}), ("search_deck", {"filter": DEBUT_ANY, "to": "stage"})])

effect("hBP09-078", "collab",
       "自分が後攻で最初のターンなら、自分のデッキを3枚引き、手札1枚をアーカイブする。アーカイブしたカードが#ラミィのお酒を持たないなら、さらに自分の手札1枚をアーカイブする。",
       "聯動時", "自己是後攻且是第一回合；棄的不是 #ラミィのお酒 才再棄 1 張；手牌沒了就不棄", "自己",
       [("require", {"cond": "second_players_first_turn"}), ("draw", {"n": 3}), ("archive_hand", {}), ("if_var", {"var": "paid"}),
        ("require", {"cond": "last_archived_not_lamy_sake"}), ("archive_hand", {})])
