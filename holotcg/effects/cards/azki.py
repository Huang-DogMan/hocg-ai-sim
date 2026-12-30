"""AZKi的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..passive import GEN0, IROHA, SELF, _front


effect("hBP07-006", "stage", "自分のホロパワー1枚につき、自分のセンターホロメンの〈AZKi〉のアーツ+20。",
       "持續（永續能力，12.2）", "無", "自己中心的 AZKi", [])
effect("hBP07-006", "oshi", "[ターンに1回]直前の相手のターンに自分のホロメンがダウンしていたなら、自分のデッキから、イベント1枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "主要步驟", "ホロパワー 1；前一個對手回合自己有成員被擊倒", "牌組的活動卡",
       [("search_deck", {"filter": {"type": "support", "support_type": ("event",)}})], cost=1,
       usable="own_down_prev_opp_turn")

# ---------------- AZKi
effect("hBP07-063", "collab", "自分が後攻で最初のターンで、自分の推しホロメンが〈AZKi〉なら、相手のステージのエール1枚をエールデッキの下に戻す。",
       "聯動時", "自己是後攻且是第一回合；推し是 AZKi", "對手舞台的エール 1 張",
       [("require", {"cond": "second_first_turn_oshi_azki"}), ("opp_cheer_to_bottom", {})])
effect("hBP07-064", "arts0", "自分のデッキから、〈開拓者〉1枚を公開し、自分の〈AZKi〉に付ける。そしてデッキをシャッフルする。",
       "藝能", "無", "自己的 AZKi",
       [("search_attach", {"filter": {"name": "開拓者"}, "to": {"side": "self", "name": "AZKi"}})])
effect("hBP07-065", "arts0", "自分のデッキを1枚引いた後、手札1枚をアーカイブする。", "藝能", "無", "自己",
       [("draw", {"n": 1}), ("archive_hand", {})])
effect("hBP07-066", "collab", "自分のホロメン1人のHP30回復。その後、自分のステージのホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+10。",
       "聯動時", "無", "自己的成員各 1 人",
       [("choose_holomem", {"filter": SELF, "var": "h"}), ("heal", {"var": "h", "amount": 30}),
        ("choose_holomem", {"filter": SELF, "var": "t"}), ("buff_arts", {"var": "t", "amount": 10})])
effect("hBP07-067", "bloom", "自分のデッキの上から4枚を見る。その中から、〈AZKi〉1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "Bloom 時", "無", "牌組頂 4 張中的 AZKi",
       [("look_top", {"n": 4, "max": 1, "filter": {"name": "AZKi"}})])
effect("hBP07-067", "arts0", "自分の手札1枚をアーカイブできる:相手のセンターホロメンかコラボホロメンに特殊ダメージ20を与える。",
       "藝能", "可選擇支付：手牌 1 張", "對手中心或聯動",
       [("archive_hand", {"optional": True}), ("if_var", {"var": "paid"}), _front(),
        ("special_damage", {"var": "t", "amount": 20})])
effect("hBP07-068", "collab", "このターンの間、自分のステージの異なるカード名の#0期生を持つホロメン1人につき、このホロメンのアーツ+20。",
       "聯動時", "無", "這位成員（一人只算一個名字，Q602）",
       [("count_distinct_names", {"tag": GEN0, "var": "n"}),
        ("buff_arts", {"self": True, "amount": ("var", "n", 20)})])
effect("hBP07-069", "arts0", "自分のデッキを2枚引く。", "藝能", "無", "自己", [("draw", {"n": 2})])
effect("hBP07-069", "arts1", "自分の推しホロメンが〈AZKi〉なら、自分のホロパワーの上から4枚をアーカイブできる:自分のアーカイブに〈フロンティアスピリット〉が4枚あるなら、相手のライフ-1。",
       "藝能", "推し是 AZKi；可選擇支付：ホロパワー 4 張（付完再數，Q611）", "對手生命",
       [("require", {"cond": "oshi_azki"}), ("archive_holopower", {"n": 4}), ("if_var", {"var": "paid"}),
        ("require", {"cond": "frontier_4"}), ("life_damage", {"side": "opp"})])
effect("hSD01-009", "collab",
       "サイコロを1回振れる:４以下の時、自分のエールデッキの上から1枚を、自分のバックホロメンに送る。１の時、さらに、このホロメンをバックポジションに移動できる。",
       "聯動時", "可以不擲；吶喊牌組 0 張也能用（Q7）", "自己的後排成員；擲到 1 時這位可以回後排",
       [("yes_no", {"prompt": "roll_die"}), ("roll", {}), ("require_var_in", {"var": "die", "values": (1, 2, 3, 4)}),
        ("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "pos": ("back",)}}),
        ("require_var_in", {"var": "die", "values": (1,)}), ("collab_to_back", {})])
effect("hBP01-046", "bloom", "自分のステージのエール1～3枚を選び、自分のホロメンに割り振って付け替えられる。",
       "Bloom 時", "可以不做；1～3 張", "自己的其他成員（原本那位不行，Q73）",
       [("move_cheers", {"src": "stage", "dst": SELF, "n": 3, "optional": True, "up_to": True})])
effect("hBP01-045", "gift",
       "自分のライフが3以下の間、このホロメンは、自分の手札の2nd〈AZKi〉に、Bloomレベルを無視してBloomできる。",
       "持續", "生命 3 以下（Q72）；回合限制和 HP 條件照舊", "這位成員（算在 engine.can_bloom）", [])

effect("hBP09-071", "collab",
       "自分のステージの〈風真いろは〉1人を選ぶ。このターンの間、自分のホロパワー1枚につき、選んだホロメンのアーツ+10。",
       "聯動時", "張數在使用能力時決定（Q731）", "自己的風真いろは 1 人",
       [("choose_holomem", {"filter": {"side": "self", "name": IROHA}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": ("per_holopower", 10)})])
effect("hBP09-071", "arts0",
       "自分のステージに〈風真いろは〉がいるなら、自分のデッキを1枚引く。",
       "藝能", "舞台上有風真いろは", "自己",
       [("require", {"cond": "stage_iroha"}), ("draw", {"n": 1})])
