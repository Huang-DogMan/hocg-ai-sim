"""オーロ・クロニー的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import OPP_BACK, effect
from ..passive import KRONII, MASCOT, PROMISE


effect("hBP07-005", "oshi", "[ターンに1回]自分のデッキを下から2枚引いた後、手札1枚をアーカイブする。",
       "主要步驟", "ホロパワー 2", "自己（最下面那張先抽，Q588）",
       [("draw_bottom", {"n": 2}), ("archive_hand", {})], cost=2, usable="deck_not_empty")
effect("hBP07-005", "sp", "[ゲームに1回]自分のセンターホロメンが2ndの〈オーロ・クロニー〉なら、このターンの後に、もう1回自分のターンを開始する。",
       "主要步驟", "ホロパワー 4；中心是 2nd オーロ・クロニー", "自己（5.26、Q589）",
       [("extra_turn", {})], cost=4, usable="center_2nd_kronii")
effect("hBP01-092", "arts0", "このホロメンのエール1枚を、自分の他の#Promiseを持つホロメンに付け替えられる。",
       "藝能", "可以不做", "自己其他的 #Promise 成員",
       [("move_cheers", {"src": "self", "dst": {"side": "self", "tag": PROMISE, "not_self": True},
                         "optional": True})])
effect("hBP01-094", "bloom", "自分のステージの#Promiseを持つホロメン1人を選ぶ。自分のエールデッキから、選んだホロメンと同色のエール1枚を自分の#Promiseを持つホロメンに送る。そしてエールデッキをシャッフルする。",
       "Bloom 時", "無", "選色用的成員可以和收エール的不同（Q224）",
       [("choose_holomem", {"filter": {"side": "self", "tag": PROMISE}, "var": "c"}),
        ("cheer_search", {"color_of": "c", "to": {"side": "self", "tag": PROMISE}})])
effect("hBP01-095", "collab", "相手のバックホロメン1人をDebutホロメンに戻す（ダメージを無くした後、Debutホロメン1枚とエールすべてを残し、他のカードすべてを手札に戻す）。",
       "聯動時", "無", "對手後排成員 1 人（最下面不是 Debut 就什麼都不做，Q95；ツール也回手牌，Q775）",
       [("choose_holomem", {"filter": OPP_BACK, "var": "t"}), ("return_to_debut", {"var": "t"})])
effect("hBP01-095", "arts0", "自分のこのターンに出したDebutバックホロメン1人を、自分の手札の1stホロメンにBloomできる。",
       "藝能", "無（Bloom 效果在藝能處理後的檢查時機解決，Q94；之後還能再 Bloom，Q814）", "這回合出的 Debut 後排成員",
       [("effect_bloom", {"target": {"side": "self", "pos": ("back",), "levels": ("debut",),
                                     "entered_this_turn": True},
                          "levels": ("first",), "ignore_turn_limits": True})])
effect("hBP07-050", "collab", "自分が後攻で最初のターンなら、自分のセンターホロメンの〈オーロ・クロニー〉を、自分の手札の1stホロメンを使ってBloomできる。この能力では最初のターンでもBloomできる。",
       "聯動時", "自己是後攻且是第一回合", "自己中心的オーロ・クロニー（Q595）",
       [("require", {"cond": "second_players_first_turn"}),
        ("effect_bloom", {"target": {"side": "self", "pos": ("center",), "name": KRONII}, "levels": ("first",),
                          "allow_first_turn": True})])
effect("hBP07-051", "collab", "自分のステージのエール1枚をこのホロメン以外の自分の#Promiseを持つホロメンに付け替えられる。",
       "聯動時", "可以不做", "這位以外的自己 #Promise 成員",
       [("move_cheers", {"src": "stage", "dst": {"side": "self", "tag": PROMISE, "not_self": True},
                         "optional": True})])
effect("hBP07-053", "bloom", "自分のステージの#Promiseを持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+20。",
       "Bloom 時", "無", "自己的 #Promise 成員 1 人",
       [("choose_holomem", {"filter": {"side": "self", "tag": PROMISE}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": 20})])
effect("hBP07-053", "arts0", "自分のエールデッキの上から1枚を自分の#Promiseを持つホロメンに送る。",
       "藝能", "無", "自己的 #Promise 成員",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "tag": PROMISE}})])
effect("hBP07-055", "bloom", "自分のステージの#Promiseを持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+50。",
       "Bloom 時", "無", "自己的 #Promise 成員 1 人",
       [("choose_holomem", {"filter": {"side": "self", "tag": PROMISE}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": 50})])
effect("hBP07-056", "gift", "[センターポジション限定]自分のパフォーマンスステップが開始する時、このホロメン以外の自分の〈オーロ・クロニー〉1人を、このホロメンに重なっているホロメンを使ってBloomできる。",
       "自己的表演步驟開始時", "這位成員在中心", "這位以外的オーロ・クロニー（Q601）",
       [("bloom_from_stack", {"name": KRONII})], on_performance_start=("center",))
effect("hBP07-056", "arts0", "このホロメンのエール1枚を自分の他の#Promiseを持つホロメンに付け替えられる。その後、自分の推しホロメンが〈オーロ・クロニー〉なら、このアーツ+100。",
       "藝能", "+100：推し是オーロ・クロニー", "自己其他的 #Promise 成員",
       [("move_cheers", {"src": "self", "dst": {"side": "self", "tag": PROMISE, "not_self": True},
                         "optional": True})],
       arts_text_bonus="oshi_kronii_100")
effect("hBP09-063", "bloom", "自分のデッキを下から1枚引く。自分のブルームエフェクト「Student of Time」はターンに1回しか使えない。",
       "Bloom 時", "同名效果每回合 1 次", "自己（不公開，Q730）",
       [("once", {}), ("draw_bottom", {"n": 1})])
effect("hBP09-063", "arts0", "自分のデッキから、[〈Boros〉か〈Kronies〉]1枚を自分の〈オーロ・クロニー〉に付ける。そしてデッキをシャッフルする。",
       "藝能", "無", "自己的オーロ・クロニー",
       [("search_attach", {"filter": {"names": ("Boros", "Kronies")}, "to": {"side": "self", "name": KRONII}})])

# ---------------- オーロ・クロニー
effect("hBP07-052", "collab", "自分のアーカイブのマスコット1枚をこのホロメンに付けられる。",
       "聯動時", "可以不做；マスコット一人一張（5.17.3.2）", "這位成員", [("attach_from_archive", {"filter": MASCOT})])
effect("hBP07-052", "arts0", "自分のステージに〈オーロ・クロニー〉以外の#Promiseを持つホロメンがいるなら、このアーツ+10。",
       "藝能", "舞台上有別的名字的 #Promise", "這個藝能", [], arts_text_bonus="other_promise_10")
effect("hBP07-054", "arts0", "自分のエールデッキの上から1枚を自分の#Promiseを持つBuzzホロメンに送る。",
       "藝能", "無", "自己的 #Promise Buzz 成員",
       [("send_cheer", {"source": "cheer_deck_top", "to": {"side": "self", "tag": PROMISE, "buzz": True}})])
