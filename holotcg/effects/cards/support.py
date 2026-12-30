"""支援卡（道具、活動、吉祥物、粉絲、工具）的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import ADVENT, JUSTICE, OPP_BACK, effect
from ..ops import MIO
from ..passive import ASOBI, DEBUT, ID1, KRONII, PROMISE, SELF, SUBARU, TORI, TSUZURI, WATAME, _front


# ---------------- スタッフ
effect("hSD01-016", "support", "自分のデッキを3枚引く。", "使用時", "牌組有牌", "自己",
       [("draw", {"n": 3})], playable="deck_not_empty")
effect("hSD14-010", "support", "自分のデッキを３枚引く。", "使用時", "牌組有牌", "自己",
       [("draw", {"n": 3})], playable="deck_not_empty")
effect("hSD01-017", "support", "自分の手札すべてをデッキに戻してシャッフルする。そして自分のデッキを5枚引く。",
       "使用時", "手牌不含本卡 ≥ 1 張（Q14）；牌組 0 張也能用，盡量抽（Q549）", "自己",
       [("hand_reset", {"n": 5})], playable="mane")
effect("hBP07-091", "support",
       "このカードは、自分のステージのエール1枚をアーカイブしなければ使えない。\n\n自分のアーカイブのファン1枚を自分のホロメンに付ける。付けたなら、自分のアーカイブのホロメン1枚を手札に戻す。",
       "使用時", "追加費用：舞台上的エール 1 張送存檔區", "存檔區的粉絲卡付給自己的成員；再拿回存檔區的成員 1 張",
       [("cost", {"what": "stage_cheer", "mandatory": True}), ("archive_fan_attach", {}),
        ("if_var", {"var": "attached"}), ("archive_to_hand", {"filter": {"type": "holomem"}})],
       playable="live_staff")

# ---------------- アイテム
effect("hBP01-104", "support", "自分のデッキから、Debutホロメン1枚を公開し、ステージに出す。そしてデッキをシャッフルする。",
       "使用時", "舞台未滿 6 人（Q115）", "自己牌組的 Debut 成員",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("debut",)}, "to": "stage"})],
       playable="stage_not_full")
effect("hBP02-077", "support", "このカードは、自分のライフが3以下でなければ使えない。\n\n自分のアーカイブのホロメン1枚を手札に戻す。",
       "使用時", "自己生命 ≤ 3；存檔區有成員（Q249）", "自己存檔區的成員 1 張",
       [("archive_to_hand", {"filter": {"type": "holomem"}})], playable="retro_pc")
effect("hBP05-074", "support",
       "自分のデッキから、エクストラ「このホロメンはデッキに何枚でも入れられる」を持つDebutホロメン1～2枚を公開し、ステージに出す。そしてデッキをシャッフルする。Debutホロメンを2枚出したなら、さらに、自分の手札1枚をデッキの下に戻す。",
       "使用時", "舞台未滿 6 人", "牌組中「何枚でも」的 Debut 成員 1～2 張",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "any_number": True}, "to": "stage",
                         "max": 2, "var": "placed"}),
        ("hand_to_deck_bottom", {"if_var": "placed", "if_min": 2})], playable="stage_not_full")
effect("hSD01-019", "support",
       "このカードは、自分のステージのエール1枚をアーカイブしなければ使えない。\n\n自分のデッキから、Buzz以外の[1stホロメンか2ndホロメン]1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "追加費用：舞台上的エール 1 張送存檔區（Q15）", "牌組中非 Buzz 的 1st／2nd 成員",
       [("cost", {"what": "stage_cheer", "mandatory": True}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("first", "second"), "not_buzz": True}})],
       playable="stage_has_cheer")
effect("hSD01-018", "support", "自分のデッキの上から5枚を見る。その中から、LIMITEDのサポートカード1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "牌組有牌", "牌組頂 5 張中的 LIMITED 支援卡",
       [("look_top", {"n": 5, "max": 1, "filter": {"type": "support", "limited": True}})], playable="deck_not_empty")
effect("hBP03-084", "support",
       "このカードは、自分のホロパワー1枚をアーカイブしなければ使えない。\n\n自分のデッキから、自分の推しホロメンと同色の1stホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "追加費用：ホロパワー 1 張；牌組有牌（Q341）", "牌組中和推し同色的 1st 成員",
       [("pay_holopower", {"n": 1}), ("search_oshi_color", {"filter": {"type": "holomem", "levels": ("first",)}})],
       playable="holopower_and_deck")
effect("hBP03-085", "support",
       "自分のデッキの上から4枚を見る。その中から、[Debutホロメンと1stホロメン]1枚ずつを公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "牌組有牌", "牌組頂 4 張中的 Debut、1st 成員各 1 張（可以少拿，Q342）",
       [("look_top", {"n": 4, "each": [{"type": "holomem", "levels": ("debut",)},
                                       {"type": "holomem", "levels": ("first",)}]})], playable="deck_not_empty")
effect("hBP04-090", "support",
       "このカードは、自分の手札がこのカードを含まずに6枚以下でなければ使えない。\n\n自分のデッキの上から4枚を見る。その中から、ホロメン1枚と[ツールかマスコットかファン]1枚を公開し、公開したカードを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "手牌（不含本卡）≤ 6", "牌組頂 4 張中的成員 1 張、ツール／マスコット／ファン 1 張",
       [("look_top", {"n": 4, "each": [{"type": "holomem"},
                                       {"type": "support", "support_type": ("tool", "mascot", "fan")}]})],
       playable="hand_le_6")
effect("hBP02-076", "support",
       "自分の手札のDebutホロメン1枚を公開し、デッキの下に戻す。自分のデッキから、戻したホロメンと同じカード名のBuzz以外の1stホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "追加費用：手牌的 Debut 1 張回牌組底（Q248）", "牌組中同名、Buzz 以外的 1st 成員",
       [("reveal_hand_to_bottom", {"filter": {"type": "holomem", "levels": ("debut",)}, "mandatory": True,
                                   "names_var": "names"}),
        ("search_same_name", {"filter": {"type": "holomem", "levels": ("first",), "not_buzz": True},
                              "name_of": "names"})], playable="hand_has_debut")
effect("hBP01-105", "support",
       "このカードは、自分のホロパワー1枚をアーカイブしなければ使えない。\n\n自分のエールデッキから、自分のホロメン1人と同色のエール1枚を公開し、自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "使用時", "追加費用：ホロパワー 1 張；只有 Spot 時也能用（Q98）", "選色用的成員可以和收エール的不同（Q223）",
       [("pay_holopower", {"n": 1}), ("choose_holomem", {"filter": SELF, "var": "c"}),
        ("cheer_search", {"color_of": "c", "to": SELF})], playable="holopower_and_cheer_deck")
effect("hBP08-091", "support",
       "自分のデッキから、エクストラ「このホロメンはデッキに何枚でも入れられる」を持つDebutホロメン1枚をステージに出す。そしてデッキをシャッフルする。その後、自分のアーカイブのDebutホロメン1枚をステージに出す。",
       "使用時", "舞台未滿 6 人", "牌組的可以不選（Q677）；存檔區的 Debut 不限種類",
       [("search_deck", {"filter": {**DEBUT, "any_number": True}, "to": "stage"}),
        ("archive_to_stage", {"filter": DEBUT, "var": "placed"})], playable="creator_pc")
effect("hBP07-092", "support",
       "自分のアーカイブのホロメン1～3枚をデッキに戻してシャッフルする。その後、自分のデッキを2枚引く。",
       "使用時", "牌組有牌，或存檔區有成員（Q606、Q607）", "自己存檔區的成員 1～3 張",
       [("archive_to_deck", {"filter": {"type": "holomem"}, "min": 1, "max": 3}), ("draw", {"n": 2})],
       playable="deck_or_archive_member")

# ---------------- イベント
effect("hBP01-108", "support", "相手のセンターホロメンとバックホロメン1人を交代させる。",
       "使用時", "對手有中心和後排（Q202）", "對手的後排成員 1 人（由使用者選，Q117）",
       [("swap_opp_center_back", {})], playable="opp_center_and_back")
effect("hBP03-088", "support",
       "このカードは、自分のライフが相手より少ない時にしか使えない。\n\n相手のコラボホロメンがいない時、相手は、自身のバックホロメン1人をコラボポジションに移動させる（移動はコラボとしては扱わない）。",
       "使用時", "自己生命 < 對手（Q345）；對手沒有聯動且有後排（Q348）", "對手的後排成員 1 人（由對手選，Q369）",
       [("opp_back_to_collab", {})], playable="totsumachi")
effect("hBP04-096", "support",
       "このカードは、自分の手札がこのカードを含まずに6枚以下でなければ使えない。\n\n自分のデッキの上から4枚を見る。その中から、#Adventを持つホロメンを好きな枚数公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "手牌（不含本卡）≤ 6", "牌組頂 4 張中的 #Advent 成員",
       [("look_top", {"n": 4, "filter": {"type": "holomem", "tag": ADVENT}})], playable="hand_le_6")
effect("hSD12-015", "support",
       "このカードは、自分のステージのホロメン全員が#Adventを持つホロメンでなければ使えない。\n\n相手のセンターホロメンに特殊ダメージ20を与える。その後、自分のアーカイブのエール1枚を自分のホロメンに送る。\n自分の〈脱獄を果たした共犯者たち〉はターンに1回しか使えない。",
       "使用時", "自己舞台全員 #Advent；同名卡每回合 1 次", "對手中心；自己的成員",
       [("choose_holomem", {"filter": {"side": "opp", "pos": ("center",)}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 20}),
        ("send_cheer", {"source": "archive", "to": {"side": "self"}})], playable="jailbreak", once_per_turn_name=True)
effect("hSD13-016", "support",
       "このカードは、自分の手札がこのカードを含まずに6枚以下でなければ使えない。\n\n自分のデッキの上から4枚を見る。その中から、#Justiceを持つホロメンを好きな枚数公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "手牌（不含本卡）≤ 6", "牌組頂 4 張中的 #Justice 成員",
       [("look_top", {"n": 4, "filter": {"type": "holomem", "tag": JUSTICE}})], playable="hand_le_6")
effect("hSD13-017", "support",
       "このカードは、自分のステージのホロメン全員が#Justiceを持つホロメンでなければ使えない。\n\n自分のステージのホロメン1人を選ぶ。選んだホロメンに重なっているホロメン1～2枚を手札に戻す。このターンの間、この能力で戻したホロメン1枚につき、選んだホロメンのアーツ+20。",
       "使用時", "自己舞台全員 #Justice；有成員下面疊著成員", "自己的成員 1 人",
       [("choose_holomem", {"filter": {"side": "self", "has_stacked": True}, "var": "t"}),
        ("return_stacked_to_hand", {"var": "t", "min": 1, "max": 2}),
        ("buff_arts", {"var": "t", "amount": ("var", "returned", 20)})], playable="jjlt")
effect("hBP05-080", "support", "自分のデッキを2枚引く。その後、自分のデッキの上から5枚を見る。その中から、1stホロメン1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "牌組有牌", "牌組頂 5 張中的 1st 成員",
       [("draw", {"n": 2}), ("look_top", {"n": 5, "max": 1, "filter": {"type": "holomem", "levels": ("first",)}})],
       playable="deck_not_empty")
effect("hBP06-090", "support", "自分のデッキを2枚引く。その後、自分のライフが4以下なら、自分のこのターンにDebutホロメンからBloomした1stホロメン1人を、自分の手札のホロメンを使ってもう1回Bloomできる。",
       "使用時", "後半：生命 ≤ 4；最初的回合不能 Bloom（Q769）",
       "這回合從 Debut Bloom 成的 1st（1st→1st 不算，Q559；疊著的 Debut 被送走也算，Q690）",
       [("draw", {"n": 2}), ("require", {"cond": "life_le_4"}),
        ("effect_bloom", {"target": {"side": "self", "bloomed_from_debut_this_turn": True},
                          "ignore_turn_limits": True})])
effect("hBP06-095", "support", "自分のデッキから、#ID1期生を持つホロメン2枚を公開し、手札に加える。そしてデッキをシャッフルする。その後、自分のエールデッキの枚数が0枚なら、このターンの間、自分の#ID1期生を持つホロメンが相手のセンターホロメンをダウンさせた時、相手のライフ-1。",
       "使用時", "自己舞台全員 #ID1期生；後半：吶喊牌組 0 張", "牌組的 #ID1期生 成員 2 張",
       [("search_deck", {"filter": {"type": "holomem", "tag": ID1}, "max": 2}),
        ("require", {"cond": "cheer_deck_empty"}),
        ("turn_effect", {"effect": {"kind": "down_center_life", "tag": ID1}})], playable="all_id1")
effect("hBP07-094", "support", "自分の手札すべてをデッキに戻してシャッフルする。そして自分のデッキを4枚引く。自分のライフが3以下なら、かわりに、お互いの手札すべてをデッキに戻してシャッフルする。そしてそれぞれのデッキを4枚引く。",
       "使用時", "生命 ≤ 3 時改成雙方", "自己（或雙方）",
       [("hand_reset", {"n": 4, "both_if_life_le": 3})])
effect("hBP07-097", "support", "自分のデッキから、#Promiseを持つホロメン2枚を公開し、手札に加える。そしてデッキをシャッフルする。その後、自分のライフが相手より少ないなら、自分のステージのホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+20。",
       "使用時", "自己舞台全員 #Promise；後半：生命比對手少", "牌組的 #Promise 成員 2 張；自己的成員 1 人",
       [("search_deck", {"filter": {"type": "holomem", "tag": PROMISE}, "max": 2}),
        ("require", {"cond": "life_lt_opp"}),
        ("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": 20})],
       playable="all_promise")
effect("hBP07-100", "support", "自分のアーカイブの〈AZKi〉1枚を手札に戻す。その後、自分のアーカイブの〈フロンティアスピリット〉1枚につき、自分のアーカイブのエール1枚を自分の〈AZKi〉1人に送る。",
       "使用時", "同名卡每回合 1 次；能不能用見 Q610、Q612", "存檔區的 AZKi；自己的 AZKi 1 人",
       [("frontier", {})], playable="frontier", once_per_turn_name=True)
effect("hBP09-091", "support", "自分のデッキから、1st[〈AZKi〉と〈風真いろは〉]1枚ずつをステージに出す。そしてデッキをシャッフルする。",
       "使用時", "推し是 AZKi 或風真いろは，而且前一個對手回合自己有成員被擊倒",
       "牌組的 1st AZKi、1st 風真いろは（直接出，Q734）",
       [("search_to_stage_each", {"filters": [{"type": "holomem", "levels": ("first",), "name": "AZKi"},
                                              {"type": "holomem", "levels": ("first",), "name": "風真いろは"}]})],
       playable="bestie")
effect("hBP09-098", "support", "自分のデッキを4枚引く。その後、自分のアーカイブにLIMITEDのサポートがあるなら、自分の手札4枚を好きな順でデッキの下に戻す。",
       "使用時", "後半：存檔區有 LIMITED 支援卡（處理中本卡不在存檔區，Q744）", "自己",
       [("draw", {"n": 4}), ("require", {"cond": "archive_has_limited"}), ("hand_to_bottom_n", {"n": 4})])
effect("hBP01-113", "support",
       "このカードは、自分の手札がこのカードを含まずに6枚以下でなければ使えない。\n\n自分のデッキの上から4枚を見る。その中から、#Promiseを持つホロメンを好きな枚数公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "手牌（不含本卡）≤ 6（Q104）", "牌組頂 4 張中的 #Promise 成員",
       [("look_top", {"n": 4, "filter": {"type": "holomem", "tag": PROMISE}})], playable="hand_le_6")
effect("hBP03-087", "support", "自分のステージのエール1枚を、自分のホロメンに付け替える。",
       "使用時", "舞台上至少 2 位成員、有エール（Q344）", "自己的其他成員",
       [("move_cheers", {"src": "stage", "dst": SELF})], playable="two_members_and_cheer")
effect("hBP01-106", "support", "自分のセンターホロメンとお休みしていないバックホロメン1人を交代させる。",
       "使用時", "有中心和沒有休息的後排", "自己沒有休息的後排成員 1 人",
       [("swap_own_center_back", {})], playable="own_center_and_active_back")
effect("hBP06-094", "support",
       "このカードは、自分のコラボホロメンがいるか、相手のコラボホロメンがいない時にしか使えない。\n\nこのターンの間、自分のステージのホロメン1人のアーツ+20。そのホロメンがBuzzホロメンか2ndホロメンなら、かわりに、そのホロメンのアーツ+50。",
       "使用時", "自己有聯動，或對手沒有聯動", "自己的成員 1 人",
       [("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_workout", {"var": "t"})], playable="workout")
effect("hEB01-028", "support",
       "自分のステージの2ndホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+30し、そのホロメンがアーツダメージでホロメンをダウンさせた時、自分のデッキを2枚引く。",
       "使用時", "舞台上有 2nd 成員", "自己的 2nd 成員 1 人（抽牌在擊倒處理中，每次擊倒都抽）",
       [("choose_holomem", {"filter": {"side": "self", "levels": ("second",)}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": 30}),
        ("turn_effect", {"effect": {"kind": "down_draw", "amount": 2}, "uid_var": "t"})], playable="own_second")
effect("hBP08-094", "support",
       "このカードは、自分のコラボホロメンがいる時にしか使えない。\n\n自分のセンターホロメンを選ぶ。次の相手のターンの間、選んだホロメンがセンターポジションで最初に受けるアーツダメージ-300。",
       "使用時；效果在下一個對手回合", "自己有聯動", "自己的中心成員（藝能傷害才算，Q678；沒受到傷害就還能用，Q680）",
       [("choose_holomem", {"filter": {"side": "self", "pos": ("center",)}, "var": "t"}),
        ("turn_effect", {"effect": {"kind": "first_arts_minus", "amount": 300, "until": "next_opp_turn"},
                         "uid_var": "t"})], playable="own_center_and_collab")
effect("hBP09-097", "support",
       "自分のデッキを2枚引く。その後、自分のステージのエール1枚をエールデッキの下に戻し、自分のエールデッキから、エール1枚を自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "使用時", "用了場面會變就能用（10.7.2.3.7）；舞台上 0 張吶喊也能從吶喊牌組送（Q759）",
       "放回的吶喊由自己選；收的人可以是同一位（Q741～Q743）",
       [("draw", {"n": 2}), ("cost", {"what": "stage_cheer_to_cheer_deck_bottom", "mandatory": True}),
        ("cheer_search", {"to": SELF})], playable="combi")
effect("hBP02-084", "support",
       "自分のデッキを2枚引き、サイコロを1回振る:3か5か6の時、自分のデッキから、Debutホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。2か4の時、自分のデッキを1枚引く。",
       "使用時", "牌組 1 張以上（Q551）；擲到 1 什麼都沒有（Q253）", "牌組的 Debut 成員 1 張",
       [("draw", {"n": 2}), ("roll", {}),
        ("when", {"var": "die", "values": (3, 5, 6),
                  "op": ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",)}})}),
        ("when", {"var": "die", "values": (2, 4), "op": ("draw", {"n": 1})})], playable="deck_not_empty")
effect("hBP07-099", "support",
       "自分のデッキを2枚引く。その後、直前の相手のターンに自分のホロメンがダウンしていたなら、自分のステージのホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+20。さらに、直前の相手のターンにダウンしていた自分のホロメンが〈ラプラス・ダークネス〉なら、自分のデッキを2枚引く。",
       "使用時", "後半：前一個對手回合自己有成員被擊倒", "自己的成員 1 人",
       [("draw", {"n": 2}), ("require", {"cond": "own_down_prev_opp_turn"}),
        ("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": 20}),
        ("require", {"cond": "laplus_down_prev_opp_turn"}), ("draw", {"n": 2})], playable="buhi")
effect("hBP02-079", "support",
       "相手のセンターホロメンかコラボホロメンに特殊ダメージ20を与える。ただし、ダウンしても相手のライフは減らない。自分の#魔法を持つイベントはターンに1回しか使えない。",
       "使用時", "這回合還沒用過 #魔法 的活動卡（Q251）", "對手中心或聯動",
       [_front(), ("special_damage_ex", {"var": "t", "amount": 20, "no_life": True})],
       playable="opp_front", once_per_turn_tag="#魔法")
effect("hBP05-079", "support",
       "自分のデッキを2枚引く。その後、直前の相手のターンに自分のホロメンがダウンしていて、自分のライフが相手のライフより少ないなら、アーカイブのエール1枚を自分のホロメン1人に送る。",
       "使用時", "後半：前一個對手回合自己有成員被擊倒，而且自己生命比對手少", "自己的成員 1 人",
       [("draw", {"n": 2}), ("require", {"cond": "own_down_prev_opp_turn"}), ("require", {"cond": "life_lt_opp"}),
        ("send_cheer", {"source": "archive", "to": SELF})], playable="miore")
effect("hSD17-010", "support",
       "相手のDebut以外のバックホロメン1人に特殊ダメージ20を与える。自分の〈ステラ〉はターンに1回しか使えない。",
       "使用時", "對手後排有 Debut 以外的成員（Q637、Q766）；同名每回合 1 次", "對手 Debut 以外的後排成員 1 人",
       [("choose_holomem", {"filter": {**OPP_BACK, "not_debut": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 20})], playable="opp_nondebut_back", once_per_turn_name=True)
effect("hBP06-086", "support", "自分のデッキを1枚引く。その後、自分のホロメン1人のHP100回復。",
       "使用時", "無", "自己的成員 1 人",
       [("draw", {"n": 1}), ("choose_holomem", {"filter": SELF, "var": "t"}), ("heal", {"var": "t", "amount": 100})],
       playable="deck_or_damaged")
effect("hBP07-098", "support",
       "このカードは、自分の推しホロメンが〈大神ミオ〉でなければ使えない。\n\n自分のデッキの上から3枚を公開する。このターンの間、この能力で公開したサポートカード1枚につき、自分のステージのホロメン全員のアーツ+20。そして公開したカードを好きな順でデッキの上に戻す。",
       "使用時", "推し是大神ミオ；牌組 1 張以上", "現在舞台上的自己成員全員（10.10.2）",
       [("look_take", {"n": 3, "reveal": True, "var": "supports"}), ("buff_group", {"amount": ("var", "supports", 20)})],
       playable="mio_deck")
effect("hBP09-093", "support",
       "自分のステージのエール1～2枚を選び、自分のホロメンに割り振って付け替える。その後、自分のエールが付いているホロメンが4人以上いるなら、自分のアーカイブのエール1枚を自分のホロメンに送る。",
       "使用時", "換得動吶喊才能用（Q735），而且一定要換（Q736、Q737）", "自己的成員",
       [("move_cheers", {"src": "stage", "dst": SELF, "n": 2, "optional": True, "up_to": True, "min": 1, "distinct": True}),
        ("require", {"cond": "cheered_ge_4"}), ("send_cheer", {"source": "archive", "to": SELF})],
       playable="two_members_and_cheer")

# ---------------- ツール
effect("hBP07-102", "static", "このツールが付いている〈角巻わため〉のアーツ+20。",
       "持續", "只能付給角巻わため；2nd 在中心再 +30", "付著的成員", [], attach_name=WATAME,
       on_arts_used_attached={"name": WATAME, "pos": ("center",), "levels": ("second",)})
effect("hBP07-102", "arts_used", "[センターポジション限定]このホロメンがアーツを使った時、サイコロを1回振る。3か5なら、このホロメン以外の自分のホロメン1人に特殊ダメージ50を与える。",
       "付著的 2nd 角巻わため在中心使用藝能時", "骰出 3 或 5", "這位以外的自己成員 1 人",
       [("roll", {}), ("require_var_in", {"var": "die", "values": (3, 5)}),
        ("choose_holomem", {"filter": {"side": "self", "not_self": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 50})])
effect("hBP01-114", "static", "■このツールが付いているホロメンのアーツ+20。", "持續",
       "ツール一人一張；特殊傷害不加（Q105）", "付著的成員", [], on_arts_used_attached={"any": True})
effect("hBP01-114", "arts_used", "■このツールが付いているホロメンがアーツを使った時、このホロメンに特殊ダメージ10を与える。",
       "付著的成員使用藝能時（藝能傷害結算後，Q63）", "強制；被擊倒也扣生命（Q61）", "付著的成員",
       [("special_damage", {"self": True, "amount": 10})])
effect("hBP01-114", "healed",
       "◆1st以上の〈アキ・ローゼンタール〉に付いていたら能力追加\n[ターンに1回]自分の能力で、このホロメンが回復した時、自分のデッキを1枚引く。",
       "自己的能力讓付著的成員回復時（Q225）", "付著的是 1st 以上的アキ・ローゼンタール；每回合 1 次", "自己",
       [("draw", {"n": 1})])
effect("hBP04-098", "static",
       "このツールが付いているホロメンのアーツ+10。\n\n◆#ID3期生を持つ1st以上のホロメンに付いていたら能力追加\nこのツールが付いているホロメンのアーツ+10。",
       "持續", "ツール一人一張", "付著的成員", [])
effect("hBP09-106", "static", "このツールが付いている[Buzzか2nd]の〈カエラ・コヴァルスキア〉のHP+40。",
       "持續", "付著的是 Buzz 或 2nd 的カエラ", "付著的成員", [], hp_bonus="kaela_shield_40")
effect("hBP09-107", "static", "このツールが付いている[Buzzか2nd]の〈カエラ・コヴァルスキア〉のアーツ+40。",
       "持續", "付著的是 Buzz 或 2nd 的カエラ", "付著的成員", [])
effect("hBP05-082", "support",
       "このカードは、自分の手札1枚か自分のステージの〈石の斧〉1枚をアーカイブしなければ使えない。",
       "從手牌付給成員時", "費用：其他手牌 1 張，或舞台的石の斧 1 張（效果從存檔區、牌組付上時不用，Q480）",
       "還沒有ツール的成員；身上的是石の斧時，要存檔那一把（Q475）",
       [("axe_cost_and_attach", {"number": "hBP05-082"})], attach_cost=True)
effect("hBP05-082", "static",
       "このツールが付いているホロメンのアーツ+10。\n\n◆2nd以上の〈アキ・ローゼンタール〉に付いていたら能力追加\nこのツールが付いているホロメンのアーツ+40。",
       "持續", "2nd 的アキ合計 +50", "付著的成員", [])

# ---------------- マスコット
effect("hSD12-016", "attach",
       "このマスコットを手札から1st以上の〈古石ビジュー〉に付けた時、自分のステージのエール1枚をアーカイブできる:自分のエールデッキから、エール1枚を公開し、自分のホロメンに送る。そしてエールデッキをシャッフルする。",
       "從手牌付給 1st 以上的古石ビジュー時", "可選擇支付：舞台上的エール 1 張送存檔區", "自己的成員",
       [("cost", {"what": "stage_cheer"}), ("if_paid", {}),
        ("send_cheer", {"source": "cheer_deck_search", "to": {"side": "self"}})])
effect("hSD12-016", "static", "このマスコットが付いているホロメンのHP+20。", "持續", "無", "付著的成員", [], hp_bonus="mascot_20")
effect("hSD13-018", "static", "このマスコットが付いているホロメンのHP+20。\n\n◆〈ジジ・ムリン〉に付いていたら能力追加\nこのホロメンに重なっているホロメンが0枚なら、このホロメンのアーツ+20。",
       "持續", "付著的是ジジ・ムリン且下面沒有疊著成員（Q578）", "付著的成員", [], hp_bonus="mascot_20")
effect("hBP07-107", "static", "このマスコットが付いているホロメンのHP+20。", "持續", "無", "付著的成員", [],
       hp_bonus="mascot_20")
effect("hBP07-106", "static", "このマスコットが付いているホロメンのHP+20。", "持續", "無", "付著的成員", [],
       hp_bonus="mascot_20")
effect("hBP07-106", "attached_collab",
       "◆〈大神ミオ〉に付いていたら能力追加\nこのホロメンがコラボした時、このホロメンに付いている〈ハトタウロス〉1枚をデッキの上に戻せる:自分のアーカイブのホロメン1枚を手札に戻す。",
       "付著的大神ミオ聯動時", "可選擇支付：這張放回牌組頂（HP 變 0 時先做完再擊倒，Q615）", "自己存檔區的成員 1 張",
       [("hat_to_top", {}), ("if_paid", {}), ("archive_to_hand", {"filter": {"type": "holomem"}})])

# ---------------- ファン
effect("hBP01-124", "static", "相手のターンで、このファンが付いているホロメンがダウンした時、このファンが付いているホロメンのエール1枚を、自分の他のホロメンに付け替える。",
       "對手回合，付著的成員被擊倒時（擊倒處理中）", "只能付給 AZKi，張數不限；Bloom 成別的名字就送存檔區（Q116）",
       "自己的其他成員",
       [("move_cheers", {"src": "var:downed", "dst": {"side": "self", "not_downed": True}})],
       attach_name="AZKi", attach_unlimited=True, on_down_attached="opp_turn")
effect("hBP07-109", "static", "このファンが付いているホロメンのアーツ+10。", "持續",
       "只能付給オーロ・クロニー，張數不限", "付著的成員", [], attach_name=KRONII, attach_unlimited=True)
effect("hBP02-101", "static",
       "相手のターンで、このファンが付いているホロメンがダウンした時、自分のデッキを1枚引く。\n\nこのファンは、自分の〈大神ミオ〉だけに付けられ、1人につき何枚でも付けられる。",
       "付著的成員在對手回合被擊倒時（先抽牌再從生命送吶喊，Q278）", "只能付給大神ミオ，張數不限；每張各抽 1", "自己",
       [("draw", {"n": 1})], attach_name=MIO, attach_unlimited=True, on_down_attached="opp_turn")
effect("hBP06-104", "static",
       "相手のターンで、このファンが付いているホロメンがダウンした時、自分のエールデッキの上から1枚を自分の〈大空スバル〉に送れる。\n\nこのファンは、自分の〈大空スバル〉だけに付けられ、1人につき何枚でも付けられる。",
       "付著的成員在對手回合被擊倒時（擊倒處理中）", "只能付給大空スバル，張數不限；每張各送 1 張，可以不送",
       "自己的大空スバル（被擊倒的那位也可以，Q537）",
       [("yes_no", {"prompt": "confirm"}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "name": SUBARU}})],
       attach_name=SUBARU, attach_unlimited=True, on_down_attached="opp_turn")

# ---------------- 大空スバル、ラムダック、通用
effect("hBP08-099", "support",
       "以下の能力から1つを選んで使う。\n\n■自分の#トリを持つホロメンのエール1枚をアーカイブする。アーカイブしたなら、自分のデッキを2枚引いた後、手札1枚をデッキの下に戻す。\n■自分のアーカイブのエール1枚を自分の#トリを持つホロメンに送る。\n\n自分の〈HOLOTORI〉はターンに1回しか使えない。",
       "使用時", "二選一；同名每回合 1 次", "自己的 #トリ 成員",
       [("choose_mode", {"ok": ("tori_draw", "tori_cheer")}),
        ("when", {"var": "mode", "values": (True,),
                  "op": ("cost", {"what": "stage_cheer", "mandatory": True, "filter": {"tag": TORI}})}),
        ("when", {"var": "mode", "values": (True,), "op": ("if_paid", {})}),
        ("when", {"var": "mode", "values": (True,), "op": ("draw", {"n": 2})}),
        ("when", {"var": "mode", "values": (True,), "op": ("hand_to_bottom_n", {"n": 1})}),
        ("when", {"var": "mode", "values": (False,),
                  "op": ("send_cheer", {"source": "archive", "to": {"side": "self", "tag": TORI}})})],
       playable="holotori", once_per_turn_name=True)
effect("hBP09-099", "support",
       "このカードは、自分の推しホロメンが〈大空スバル〉で、自分のステージのエールの枚数が相手より少ない時にしか使えない。\n\n自分のアーカイブのエール2枚を、自分のホロメン1人に送る。",
       "使用時", "推し是大空スバル；自己舞台的エール比對手少；存檔區有エール", "自己的成員 1 人（不夠 2 張就送 1 張，1.3.2）",
       [("choose_holomem", {"filter": SELF, "var": "t"}), ("send_archive_cheers", {"var": "t", "min": 2, "max": 2})],
       playable="speeding")
effect("hBP09-094", "support",
       "このカードは、自分の推しホロメンが〈大空スバル〉で、前の相手のターンに自分のホロメンがダウンしていなければ使えない。\n\n相手のバックホロメン1人を選ぶ。選んだホロメンをお休みさせる。そのホロメンは、次の相手のリセットステップでアクティブにならない。",
       "使用時", "推し是大空スバル；前一個對手回合自己有成員被擊倒；對手有後台", "對手後台成員 1 人（休息中的也可以，Q760）",
       [("choose_holomem", {"filter": OPP_BACK, "var": "t"}), ("rest_and_no_reset", {"var": "t"})], playable="police")
effect("hBP06-096", "support",
       "自分の[〈角巻わため〉と〈大空スバル〉]1人ずつを選ぶ。自分のアーカイブのエールを選んだホロメンに1枚ずつ送る。その後、このターンの間、選んだホロメンのアーツ+20。",
       "使用時", "舞台上有角巻わため或大空スバル", "角巻わため、大空スバル各 1 人（同一位不能選兩次，Q535）",
       [("ramduck", {"names": (WATAME, SUBARU), "amount": 20})], playable="ramduck")
effect("hSD01-020", "support", "サイコロを1回振る:3以上の時、自分のアーカイブのエール1枚を自分のホロメンに送る。",
       "使用時", "存檔區有エール（Q554）；骰出 3 以上", "自己的成員 1 人",
       [("roll", {}), ("require_var_in", {"var": "die", "values": (3, 4, 5, 6)}),
        ("send_cheer", {"source": "archive", "to": SELF})], playable="archive_has_cheer")
effect("hBP02-086", "static",
       "■このツールが付いているホロメンのアーツ+20。\n■このツールが付いている#お酒を持たないホロメンが受けるダメージ+10。",
       "持續", "ツール一人一張；特殊傷害也 +10（同 Q206）", "付著的成員", [])

# ---------------- 熱千めら、儒烏風亭らでん
effect("hSD20-013", "support",
       "このカードは、自分のステージのホロメン全員が#アソビ★まわり隊！を持つホロメンでなければ使えない。\n\n相手のバックホロメン1人を選ぶ。選んだホロメンと相手のセンターホロメンを交代させる。その後、相手と勝敗が決まるまでじゃんけんする。自分が勝ったなら、自分のデッキを3枚引く。",
       "使用時", "自己舞台全員 #アソビ★まわり隊！；對手沒有後台時只猜拳", "對手後台成員 1 人（Q117、Q201）",
       [("swap_opp_center_back", {}), ("janken", {}), ("if_var", {"var": "won"}), ("draw", {"n": 3})], playable="guruguru")
effect("hSD21-008", "static",
       "このツールが付いている〈熱千めら〉のアーツ+20。",
       "持續", "付給誰都可以，只有熱千めら有 +20", "付著的成員",
       [])
effect("hSD21-008", "downed",
       "◆1st以上の〈熱千めら〉に付いていたら能力追加\nこのホロメンが相手のホロメンをダウンさせた時、自分のデッキを1枚引き、手札1枚をアーカイブする。",
       "付著的 1st 以上熱千めら擊倒對手成員時（擊倒處理中）", "沒有次數限制", "自己",
       [("draw", {"n": 1}), ("archive_hand", {})], holder_name="熱千めら")
effect("hBP06-087", "support",
       "このカードは、自分の推しホロメンが〈儒烏風亭らでん〉でなければ使えない。\n\n自分のエールデッキの上から1枚をアーカイブする。その後、自分のアーカイブの〈儒烏風亭らでん〉1枚を手札に戻す。",
       "使用時", "推し是儒烏風亭らでん", "存檔區的儒烏風亭らでん 1 張（強制）",
       [("archive_cheer_top", {}), ("archive_to_hand", {"filter": {"type": "holomem", "name": "儒烏風亭らでん"}})], playable="shimeji")
effect("hBP08-101", "support",
       "このカードは、自分のステージのホロメン全員が#ReGLOSSを持つホロメンでなければ使えない。\n\n自分のデッキから、#ReGLOSSを持つホロメン2枚を公開し、手札に加える。そしてデッキをシャッフルする。その後、自分のステージのホロメンが相手より少ないなら、自分のデッキを1枚引いた後、手札1枚をアーカイブする。",
       "使用時", "自己舞台全員 #ReGLOSS；後半：自己的成員比對手少", "牌組的 #ReGLOSS 成員 2 張",
       [("search_deck", {"filter": {"type": "holomem", "tag": "#ReGLOSS"}, "max": 2}), ("require", {"cond": "fewer_members"}),
        ("draw", {"n": 1}), ("archive_hand", {})], playable="we_are_regloss")
effect("hBP09-090", "support",
       "このカードは、自分のホロパワー1枚をアーカイブしなければ使えない。\n\n自分のデッキから、コラボエフェクトを持つ、自分の推しホロメンと同じカード名のホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "費用：ホロパワー 1 張；牌組 1 張以上（同 Q341）", "牌組裡和推し同名、有コラボエフェクト的成員 1 張",
       [("pay_holopower", {"n": 1}), ("search_oshi_name", {"filter": {"type": "holomem", "keyword": "collab"}})], playable="holopower_and_deck")
effect("hBP10-093", "support",
       "このカードは、自分の推しホロメンが〈儒烏風亭らでん〉でなければ使えない。\n\n自分のデッキを2枚引き、手札1枚をホロパワーにする。その後、自分のアーカイブに#文化を持つサポートが3枚以上あるなら、自分のエールデッキの上から1枚を自分の#ReGLOSSを持つホロメンに送る。",
       "使用時", "推し是儒烏風亭らでん；後半：存檔區的 #文化 支援卡 3 張以上（使用中的這張還不算）", "自己的 #ReGLOSS 成員",
       [("draw", {"n": 2}), ("hand_to_holopower", {}), ("require", {"cond": "culture_ge_3"}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "tag": "#ReGLOSS"}})], playable="museum")
effect("hBP10-094", "support",
       "このカードは、自分の推しホロメンが〈儒烏風亭らでん〉でなければ使えない。\n\n自分のデッキの上から1枚をホロパワーにする。\n自分の〈儒烏風亭らでんの美術館巡り〉はターンに1回しか使えない。",
       "使用時", "推し是儒烏風亭らでん；同名每回合 1 次", "自己",
       [("deck_to_holopower", {"n": 1})], playable="art_museum", once_per_turn_name=True)

# ---------------- 天音かなた、獅白ぼたん
effect("hBP04-089", "support",
       "このカードは、自分のステージに色が1色で異なる色のホロメンが2人以上いなければ使えない。\n\n自分のステージの色が1色で異なる色のホロメン2人を選ぶ。自分のデッキから、Buzz以外のそれぞれ選んだホロメンと同色の1stホロメン1枚ずつを公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "自己舞台有只有 1 色、顏色不同的成員 2 人以上（Q402；Spot 是無色，不算，Q403）", "牌組的同色 1st（Buzz 以外）各 1 張（Q404）",
       [("two_colors", {}), *(("search_color", {"i": i, "filter": {"type": "holomem", "levels": ("first",), "not_buzz": True}})
                              for i in (0, 1))], playable="two_tone")
effect("hBP10-085", "support",
       "サイコロを1回振る。1なら、自分のデッキから、1stホロメン1枚を公開し、手札に加える。1以外なら、自分のデッキから、エクストラを持つDebutホロメン1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "使用時", "骰子 1 或 1 以外", "牌組的 1st 或有エクストラ的 Debut 1 張",
       [("roll", {}),
        ("when", {"var": "die", "values": (1,), "op": ("search_deck", {"filter": {"type": "holomem", "levels": ("first",)}})}),
        ("when", {"var": "die", "values": (2, 3, 4, 5, 6),
                  "op": ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "has_extra": True}})})],
       playable="deck_not_empty")
effect("hBP10-092", "support",
       "このカードは、自分の推しホロメンが〈獅白ぼたん〉でなければ使えない。\n\nこのターンの間、自分のステージの〈獅白ぼたん〉全員のアーツ+20し、自分のステージの〈獅白ぼたん〉がアーツダメージで相手のセンターホロメンをダウンさせた時、相手は、自身のバックホロメン1人を選ぶ。選んだホロメンと相手のセンターホロメンを交代させる。",
       "使用時；後半是這回合擊倒對手中心時（擊倒處理前，Q818、Q819）", "推し是獅白ぼたん；特殊傷害擊倒不算（Q806）", "對手自己選後台 1 人",
       [("buff_group", {"amount": 20, "name": "獅白ぼたん"}),
        ("turn_effect", {"effect": {"kind": "down_center_swap", "name": "獅白ぼたん"}})], playable="oshi_botan")
effect("hBP10-099", "static",
       "このツールが付いている〈獅白ぼたん〉のアーツ+20。\n\n相手のターンで、このツールが付いているホロメンがダウンした時、自分の手札1枚をアーカイブできる:このツールを手札に戻す。",
       "持續；對手回合被擊倒時（擊倒處理中）", "付給誰都可以，只有獅白ぼたん有 +20；可選擇支付手牌 1 張", "付著的成員",
       [("archive_hand", {"optional": True}), ("if_paid", {}), ("attached_to_hand", {"number": "hBP10-099"})],
       on_down_attached="opp_turn")

# ---------------- 白銀ノエル
effect("hBP05-075", "support",
       "自分のホロメン1人を選ぶ。このターンの間、選んだホロメンのバトンタッチに必要な無色エール-2。その後、選んだホロメンのHP20回復。",
       "使用時", "沒受傷、交棒不用付的成員也能選（Q472）", "自己的成員 1 人",
       [("choose_holomem", {"filter": SELF, "var": "t"}),
        ("turn_effect", {"uid_var": "t", "effect": {"kind": "baton_minus", "amount": 2}}),
        ("heal", {"var": "t", "amount": 20, "gyudon": True})])
effect("hBP09-100", "support",
       "自分のステージの〈白銀ノエル〉1人を選ぶ。このターンの間、選んだホロメンのアーツ+10。さらに、選んだホロメンがBuzzホロメンか2ndホロメンなら、そのホロメンのHP50回復。",
       "使用時", "場上有白銀ノエル；也當作〈牛丼〉（2.11.2.3）", "自己的白銀ノエル 1 人",
       [("choose_holomem", {"filter": {"side": "self", "name": "白銀ノエル"}, "var": "t"}), ("buff_turn", {"who": "t", "amount": 10}),
        ("big_gyudon", {"var": "t"})], playable="own_noel")
effect("hBP05-081", "static",
       "このツールが付いているホロメンのアーツ+10。\n\n◆1st以上の〈白銀ノエル〉に付いていたら能力追加\nこのツールが付いているホロメンにエールが3枚以上付いている間、このホロメンのアーツ+20。",
       "持續", "付給誰都可以；+20 要是 1st 以上的白銀ノエル、吶喊 3 張以上", "付著的成員", [])
effect("hBP02-100", "static",
       "このファンが付いているホロメンが受けるダメージ-10。\n\nこのファンは、自分の〈白銀ノエル〉だけに付けられ、1人につき何枚でも付けられる。",
       "持續", "每張都減；藝能、特殊傷害每次處理各減一次（Q246、Q256）", "付著的白銀ノエル", [],
       attach_name="白銀ノエル", attach_unlimited=True)
effect("hBP09-103", "support",
       "このカードは、自分の推しホロメンが〈白銀ノエル〉でなければ使えない。\n\n自分のアーカイブの[〈白銀ノエル〉と〈牛丼〉]1枚ずつを手札に戻す。",
       "使用時", "推し是白銀ノエル；存檔區有其中一種（只有一種就拿一種，1.3.2）", "存檔區的白銀ノエル、〈牛丼〉各 1 張（強制）",
       [("archive_to_hand", {"filter": {"type": "holomem", "name": "白銀ノエル"}}),
        ("archive_to_hand", {"filter": {"type": "support", "name": "牛丼"}})], playable="weird_move")
effect("hBP09-105", "support",
       "このカードは、自分の推しホロメンが〈大空スバル〉か〈白銀ノエル〉か〈雪花ラミィ〉でなければ使えない。\n\n自分のデッキを2枚引く。その後、自分のデッキの上から3枚を見る。その中から、自分の推しホロメンと同じカード名のホロメン1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "推し是大空スバル、白銀ノエル或雪花ラミィ", "牌組上面 3 張中和推し同名的成員 1 張",
       [("draw", {"n": 2}), ("look_top_oshi_name", {"n": 3, "max": 1})], playable="big3")
effect("hBP10-095", "support",
       "このカードは、前の相手のターンに自分のホロメンがダウンしていなければ使えない。\n\n自分のセンターホロメンを選ぶ。次の相手のパフォーマンスステップが開始する時、自分のコラボホロメンがいるなら、選んだホロメンをお休みさせてバックポジションに移動させる。そのホロメンは、次の自分のリセットステップでアクティブにならない。",
       "使用時；後半是下個對手表演步驟開始時", "前一個對手回合自己有成員被擊倒", "自己的中心",
       [("choose_holomem", {"filter": {"side": "self", "pos": ("center",)}, "var": "t"}),
        ("turn_effect", {"uid_var": "t", "effect": {"kind": "rest_center_later", "until": "next_opp_turn"}})], playable="chicken")
effect("hBP10-095", "later",
       "次の相手のパフォーマンスステップが開始する時、自分のコラボホロメンがいるなら、選んだホロメンをお休みさせてバックポジションに移動させる。そのホロメンは、次の自分のリセットステップでアクティブにならない。",
       "對手的表演步驟開始時", "那時有聯動成員（Q807、Q808）", "用的時候選到的成員，不管現在在哪個位置（Q809、Q810）",
       [("rest_chosen_center", {})])

effect("hBP04-094", "support",
       "自分の〈儒烏風亭らでん〉1人を選ぶ。自分のステージのエール1～2枚を、選んだホロメンに付け替えられる。その後、選んだホロメンにエールが3枚以上付いている時、このターンの間、選んだホロメンのアーツ+10。",
       "使用時", "有らでん，而且場面會改變（Q406、Q429）", "自己的儒烏風亭らでん 1 人",
       [("maitake", {})], playable="maitake")
effect("hSD20-012", "support",
       "このカードは、自分の手札がこのカードを含まずに6枚以下でなければ使えない。\n\n自分のデッキの上から4枚を見る。その中から、#アソビ★まわり隊！を持つホロメンを好きな枚数公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "手牌（不含本卡）≤ 6", "牌組頂 4 張中的 #アソビ★まわり隊！ 成員",
       [("look_top", {"n": 4, "filter": {"type": "holomem", "tag": ASOBI}})], playable="hand_le_6")
effect("hBP04-102", "static",
       "このマスコットが付いているホロメンのアーツ+10。\n\n◆#5期生を持つ1st以上のホロメンに付いていたら能力追加\n[バックポジション限定]このマスコットが付いているホロメンは相手からダメージを受けない。",
       "持續", "後半：付著的是 1st 以上的 #5期生，且在後台", "付著的成員（算在 passive.back_guard）",
       [])

# ---------------- 鈴鳴つづり的牌組用到的
effect("hBP10-088", "support",
       "このカードは、自分のステージのホロメン全員が#アソビ★まわり隊を持つホロメンでなければ使えない。\n\n自分のデッキを2枚引く。自分のステージのエールの枚数が相手より少ないなら、相手のホロメン1人に特殊ダメージ20を与える。",
       "使用時", "自己舞台全員 #アソビ★まわり隊！；後半：自己場上的吶喊比對手少", "對手的成員 1 人",
       [("draw", {"n": 2}), ("require", {"cond": "fewer_cheers"}), ("choose_holomem", {"filter": {"side": "opp"}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 20})], playable="asobi_deck")
effect("hBP07-095", "support",
       "このカードは、お互いのセンターホロメンが2ndホロメンでなければ使えない。\n\nお互いにサイコロを1回振る。自分の出た目の数が相手以上なら、このターンの間、自分のセンターホロメンのアーツ+100。自分の出た目の数が相手より小さいなら、自分のエールデッキの上から1枚を自分のホロメンに送る。",
       "使用時", "雙方中心都是 2nd", "骰贏或平手：自己現在的中心；骰輸：自己的成員 1 人",
       [("roll_both", {}),
        ("when", {"var": "win", "values": (True,), "op": ("choose_holomem", {"filter": {"side": "self", "pos": ("center",)}, "var": "t"})}),
        ("buff_arts", {"var": "t", "amount": 100}),
        ("when", {"var": "win", "values": (False,), "op": ("send_cheer", {"source": "cheer_deck_top", "to": SELF})})],
       playable="both_centers_2nd")
effect("hBP10-102", "static", "このツールが付いている〈鈴鳴つづり〉のアーツ+10。",
       "持續", "誰都能付，但只有鈴鳴つづり有加成", "付著的成員", [],
       on_arts_used_attached={"name": TSUZURI, "levels": ("first", "second")})
effect("hBP10-102", "arts_used", "◆1st以上の〈鈴鳴つづり〉に付いていたら能力追加\n■このホロメンがアーツを使った時、相手のエールが3枚以上付いているホロメン1人に特殊ダメージ20を与える。",
       "付著的 1st 以上鈴鳴つづり使用藝能時（藝能傷害結算後）", "處理時對手有吶喊 3 張以上的成員", "對手吶喊 3 張以上的成員 1 人",
       [("choose_holomem", {"filter": {"side": "opp", "cheers_ge": 3}, "var": "t"}), ("special_damage", {"var": "t", "amount": 20})])
effect("hSD03-013", "static",
       "このマスコットが付いているホロメンがセンターポジションかコラボポジションで受けるダメージ-10。\n\n◆〈猫又おかゆ〉に付いていたら能力追加\nこのマスコットが付いてるホロメンの能力でエールをアーカイブする時、アーカイブする青エール1枚のかわりに、このマスコットをアーカイブできる。",
       "持續", "在中心或聯動；藝能、特殊傷害每次處理都減（Q258）。猫又おかゆ的追加能力（Q277）沒有做：收錄的卡裡沒有猫又おかゆ", "付著的成員", [])

# ---------------- Buzz 用的支援卡（ミオ的ハコス、ゼータ牌組）
effect("hBP03-090", "support",
       "自分のデッキの上から4枚を見る。その中から、Debutホロメンを好きな枚数公開し、公開したホロメンを手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "使用時", "牌組有牌", "牌組頂 4 張中的 Debut 成員",
       [("look_top", {"n": 4, "filter": {"type": "holomem", "levels": ("debut",)}})], playable="deck_not_empty")
effect("hBP06-085", "support",
       "自分のデッキから、同じカード名の[DebutホロメンとBuzzホロメン]1枚ずつと#Buzzグッズを持つサポートカード1枚を公開し、公開したカードを手札に加える。そしてデッキをシャッフルする。",
       "使用時", "牌組有牌", "牌組的 Debut、同名 Buzz 成員、#Buzzグッズ 支援卡各 1 張（可以少拿，同 Q342）",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("debut",)}, "names_var": "names"}),
        ("search_same_name", {"filter": {"type": "holomem", "buzz": True}, "name_of": "names"}),
        ("search_deck", {"filter": {"type": "support", "tag": "#Buzzグッズ"}})], playable="deck_not_empty")
effect("hBP08-102", "static", "このツールが付いているホロメンのアーツ+10。",
       "持續", "ツール一人一張", "付著的成員", [])
effect("hBP08-102", "downed",
       "◆Buzzホロメンに付いていたら能力追加\n[ターンに1回]このホロメンが相手のホロメンをダウンさせた時、自分のデッキを2枚引く。",
       "付著的 Buzz 成員擊倒對手成員時（擊倒處理中）", "每回合 1 次", "自己",
       [("draw", {"n": 2})], holder_buzz=True, once=True)
effect("hBP06-097", "static",
       "◆Buzzホロメンに付いていたら能力追加\n■このツールが付いているホロメンのHP+30。\n■相手のメインステップの間、このツールが付いているホロメンのHPは相手の能力で減らず、変動しない。",
       "持續", "付著的是 Buzz；後半：對手的主要步驟，不是傷害的也擋（Q536）", "付著的成員（後半算在 passive.jacket_guard）",
       [], hp_bonus="buzz_30")
effect("hBP07-101", "static",
       "◆Buzzホロメンに付いていたら能力追加\nこのホロメンのアーツに必要な無色-1。",
       "持續", "付著的是 Buzz", "付著的成員（算在 core.COST_MODS）", [])
