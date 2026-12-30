"""白銀ノエル的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import GEN3, GYUDON, NOEL, SELF

BOWL = {"type": "support", "name": GYUDON}
SHUFFLE = "そしてデッキをシャッフルする。"


effect("hBP09-003", "stage",
       "[ターンに1回]自分が〈牛丼〉を使った時、自分のエールデッキの上から1枚を自分の〈白銀ノエル〉に送る。さらに、自分のステージに2ndホロメンがいるなら、自分のデッキを1枚引く。",
       "自己用了〈牛丼〉時（牛丼處理完之後）", "每回合 1 次；抽牌要自己場上有 2nd（名字不限）", "自己的白銀ノエル",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "name": NOEL}}),
        ("require", {"cond": "own_second"}), ("draw", {"n": 1})])
effect("hBP09-003", "oshi",
       "[ターンに1回]自分のアーカイブのエール1枚を自分の〈白銀ノエル〉に送る。自分のアーカイブに〈牛丼〉が3枚以上あるなら、かわりに、自分のアーカイブのエール1～2枚を自分の〈白銀ノエル〉に割り振って送る。",
       "主要步驟", "ホロパワー 2；存檔區 0 張也能用（同 Q43）", "自己的白銀ノエル，可以全部給同一位",
       [("noel_cheers", {})], cost=2)

# ---------------- hBP02、hBP05、hBP07
effect("hBP02-016", "bloom",
       "DebutからBloomした時、自分のデッキから、#3期生を持つ[Debutホロメンか1stホロメンかSpotホロメン]1枚を公開し、手札に加える。" + SHUFFLE,
       "Bloom 時", "從 Debut Bloom", "牌組的 #3期生 Debut、1st、Spot 1 張",
       [("require", {"cond": "bloomed_from_debut"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("debut", "first", "spot"), "tag": GEN3}})])
effect("hBP05-010", "gift",
       "[コラボポジション限定]自分の#3期生を持つセンターホロメンがいる間、相手のホロメンのアーツは、自分のコラボホロメンしか対象にできない。ただし、特殊ダメージは除く。",
       "持續", "這位在聯動、中心是 #3期生", "對手藝能的對象只能選自己的聯動（passive.only_collab_targeted）", [])
effect("hBP05-010", "arts0", "このターンに自分が〈牛丼〉を使っていたなら、このアーツ+30。", "藝能", "這回合用過〈牛丼〉", "這個藝能", [],
       arts_text_bonus="gyudon_used_30")
effect("hBP05-011", "bloom", "このターンの間、自分の#3期生を持つ[センターホロメンとコラボホロメン]のアーツ+10。",
       "Bloom 時", "無", "現在舞台上、用藝能時在中心或聯動的 #3期生（同 hBP01-030）",
       [("buff_group", {"amount": 10, "tag": GEN3, "pos": ("center", "collab")})])
effect("hBP05-011", "arts0", "自分のステージの異なるカード名の#3期生を持つホロメン1人につき、このアーツ+10。",
       "藝能", "同名只算 1 種（Q602）；自己也算", "這個藝能", [], arts_text_bonus="gen3_names_10")
effect("hBP07-022", "gift",
       "[コラボポジション限定]相手のターンで、自分の#3期生を持つセンターホロメンがダウンした時、そのホロメンを含め重なっているホロメンすべてを手札に戻す。",
       "對手回合，#3期生 中心被擊倒時（擊倒處理中）", "這位在聯動；生命照扣（Q592）；被 hBP10-092 換走就不是中心了（同 Q818、Q819）", "被擊倒的那疊成員卡",
       [("down_to_hand", {})], on_down="center_tag_from_collab", down_tag=GEN3)
effect("hBP07-022", "arts0",
       "自分の#3期生を持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツに必要な無色-1。そのホロメンが2ndホロメンの〈白銀ノエル〉なら、かわりに、そのアーツに必要な無色-2。",
       "藝能", "無", "自己的 #3期生 成員 1 人",
       [("choose_holomem", {"filter": {"side": "self", "tag": GEN3}, "var": "t"}), ("noel_cost", {"var": "t"})])

# ---------------- hBP09、hBP10
effect("hBP09-025", "gift", "自分の推しホロメンが推しステージスキルを持つなら、このホロメンのHP+20。",
       "持續", "推し有推しステージスキル", "這位成員", [], hp_bonus="oshi_stage_20")
effect("hBP09-026", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、[Debut〈白銀ノエル〉と〈牛丼〉]1枚ずつを公開し、手札に加える。" + SHUFFLE,
       "聯動時", "自己是後攻且是第一回合", "牌組的 Debut 白銀ノエル、〈牛丼〉各 1 張",
       [("require", {"cond": "second_players_first_turn"}),
        ("search_deck", {"filter": {"type": "holomem", "levels": ("debut",), "name": NOEL}}), ("search_deck", {"filter": BOWL})])
effect("hBP09-028", "bloom", "自分のデッキから、〈牛丼〉1枚を公開し、手札に加える。" + SHUFFLE,
       "Bloom 時", "無", "牌組的〈牛丼〉1 張", [("search_deck", {"filter": BOWL})])
effect("hBP09-029", "arts0", "自分のデッキから、2nd〈白銀ノエル〉1枚を公開し、手札に加える。" + SHUFFLE,
       "藝能", "無", "牌組的 2nd 白銀ノエル 1 張",
       [("search_deck", {"filter": {"type": "holomem", "levels": ("second",), "name": NOEL}})])
effect("hBP09-030", "collab", "自分のアーカイブの〈牛丼〉1枚につき、自分のホロメン1人のHP10回復。",
       "聯動時", "無", "自己的成員 1 人，一次回復全部", [("choose_holomem", {"filter": SELF, "var": "t"}),
                                               ("heal", {"var": "t", "amount": ("per_archive_name", 10, GYUDON)})])
effect("hBP09-030", "arts0", "自分のアーカイブの〈牛丼〉1枚につき、このアーツ+10。", "藝能", "無", "這個藝能", [],
       arts_text_bonus="gyudon_archive_10")
effect("hBP09-031", "gift", "[ターンに1回]このホロメンが〈牛丼〉の能力で回復するHP+100。",
       "被〈牛丼〉回復時", "每回合 1 次（每位各算）", "這位成員（ops._gyudon_heal_bonus）", [])
effect("hBP09-031", "arts0", "自分の推しホロメンが〈白銀ノエル〉で、このホロメンの残りHPが200以上なら、このアーツ+200。",
       "藝能", "推し是白銀ノエル、剩餘 HP ≥ 200", "這個藝能", [], arts_text_bonus="noel_hp_200")
effect("hBP10-027", "bloom",
       "自分のホロパワー1～2枚をアーカイブできる:アーカイブしたホロパワー1枚につき、自分のデッキから、〈牛丼〉1枚を公開し、手札に加える。" + SHUFFLE,
       "Bloom 時", "費用：ホロパワー 1～2 張，可以不付", "牌組的〈牛丼〉，付幾張找幾張",
       [("archive_holopower_up_to", {"max": 2, "var": "n"}), ("if_var", {"var": "n"}),
        ("search_deck_n", {"n_var": "n", "filter": BOWL})])
effect("hBP10-027", "arts0", "このターンに自分が〈牛丼〉を使っていたなら、このアーツ+60。", "藝能", "這回合用過〈牛丼〉", "這個藝能", [],
       arts_text_bonus="gyudon_used_60")

effect("hSD07-010", "collab",
       "このターンの間、自分のセンターホロメンのアーツ+10。",
       "聯動時", "無", "現在的中心成員",
       [("choose_holomem", {"filter": {"side": "self", "pos": ("center",)}, "var": "t"}), ("buff_arts", {"var": "t", "amount": 10})])
