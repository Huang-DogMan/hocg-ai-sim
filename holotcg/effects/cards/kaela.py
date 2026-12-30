"""カエラ・コヴァルスキア的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect
from ..ops import ID3
from ..passive import ARMS_TOOL, OPP_COLLAB, SELF, TOOL


# ---------------- 推し
effect("hBP09-004", "stage",
       "[ターンに1回]自分の#カエラ'sアームズを持つツールを、〈カエラ・コヴァルスキア〉に付けた時、自分のデッキを2枚引く。",
       "有標籤的ツール付給カエラ時（Q720）", "每回合 1 次", "自己", [("draw", {"n": 2})])
effect("hBP09-004", "oshi",
       "[ターンに1回]自分のステージの#カエラ'sアームズを持つツール2枚をアーカイブする。この能力で2枚アーカイブしたなら、相手のDebut以外の[センターホロメンかコラボホロメン]に、特殊ダメージ100を与える。",
       "主要步驟", "ホロパワー 2；舞台有 1 張以上（Q708：只有 1 張時存檔但沒有傷害）", "對手 Debut 以外的中心或聯動（Q763）",
       [("archive_arms", {"n": 2, "var": "n"}), ("require_var_in", {"var": "n", "values": (2,)}),
        ("choose_holomem", {"filter": {"side": "opp", "pos": ("center", "collab"), "not_debut": True}, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 100})], cost=2, usable="stage_has_arms")
effect("hBP09-038", "collab", "このホロメンにツールが付いているなら、自分のデッキを1枚引く。",
       "聯動時", "這位付有ツール（不限標籤）", "自己",
       [("require", {"cond": "self_has_tool"}), ("draw", {"n": 1})])
effect("hBP09-039", "collab",
       "自分が後攻で最初のターンなら、自分のデッキから、ツール2枚を公開し、手札に加える。そしてデッキをシャッフルする。",
       "聯動時", "自己是後攻且是第一回合", "牌組的ツール 2 張",
       [("require", {"cond": "second_players_first_turn"}), ("search_deck", {"filter": TOOL, "max": 2})])
effect("hBP04-041", "bloom", "自分のアーカイブのツール1枚を手札に戻せる。",
       "Bloom 時", "可以不做", "自己存檔區的ツール 1 張", [("archive_to_hand", {"filter": TOOL, "optional": True})])
effect("hBP04-042", "arts0", "自分のステージにこのホロメン以外の#ID3期生を持つホロメンがいる時、自分のデッキを1枚引く。",
       "藝能", "舞台上有這位以外的 #ID3期生", "自己", [("require", {"cond": "other_id3"}), ("draw", {"n": 1})])
effect("hBP04-042", "arts1",
       "自分の#カエラ'sアームズを持つツールが付いているホロメンがいる時、相手のコラボホロメンに特殊ダメージ30を与える。",
       "藝能", "自己有成員付著有標籤的ツール", "對手聯動成員",
       [("require", {"cond": "stage_has_arms"}), ("choose_holomem", {"filter": OPP_COLLAB, "var": "t"}),
        ("special_damage", {"var": "t", "amount": 30})])
effect("hBP09-040", "collab", "自分のアーカイブの#カエラ'sアームズを持つツール1枚を手札に戻せる。",
       "聯動時", "可以不做", "自己存檔區有標籤的ツール 1 張", [("archive_to_hand", {"filter": ARMS_TOOL, "optional": True})])
effect("hBP09-041", "gift",
       "このホロメンに#カエラ'sアームズを持つツールが付いているなら、このホロメンのアーツに必要な赤-1。",
       "持續", "這位付有有標籤的ツール", "這位成員的藝能（算在 arts0 的 arts_cost）", [])
effect("hBP09-041", "arts0",
       "自分のBuzzホロメンか2ndホロメンに#カエラ'sアームズを持つツールが付いているなら、このアーツ+20。",
       "藝能", "自己的 Buzz 或 2nd 成員付有有標籤的ツール", "這個藝能", [],
       arts_text_bonus="arms_on_buzz_or_2nd_20", arts_cost="arms_red_1")
effect("hBP09-042", "gift",
       "このホロメンが相手のホロメンをダウンさせた時、自分のアーカイブのホロメン1枚を手札に戻す。",
       "這位成員擊倒對手成員時", "強制；沒有次數限制", "自己存檔區的成員 1 張",
       [("archive_to_hand", {"filter": {"type": "holomem"}})], on_down="downed_by_self_repeat")
effect("hBP09-042", "arts0", "自分のアーカイブの#カエラ'sアームズを持つツール1枚をこのホロメンに付ける。",
       "藝能", "強制；超過上限就付不上（5.17.3.4）", "這位成員（付上的ソード這次藝能就算，Q721）",
       [("attach_from_archive", {"filter": ARMS_TOOL, "mandatory": True})])
effect("hBP09-043", "collab",
       "自分のステージに#カエラ'sアームズを持つツールが2枚以上あるなら、自分のアーカイブのエール1枚を自分のホロメンに送る。",
       "聯動時", "舞台上有標籤的ツール 2 張以上", "自己的成員 1 人",
       [("require", {"cond": "stage_arms_ge_2"}), ("send_cheer", {"source": "archive", "to": SELF})])
effect("hBP09-043", "arts0", "相手のコラボホロメンに特殊ダメージ30を与える。", "藝能", "無", "對手聯動成員",
       [("choose_holomem", {"filter": OPP_COLLAB, "var": "t"}), ("special_damage", {"var": "t", "amount": 30})])
effect("hBP09-044", "gift",
       "このホロメンにツールが付いているなら、このホロメンは、#カエラ'sアームズを持つツールをもう1枚まで付けられる。",
       "持續", "已經付有ツール（不限標籤）", "這位成員（算在 can_attach_tool；第 2 張要有標籤，Q723）", [])
effect("hBP09-044", "arts0", "このホロメンに#カエラ'sアームズを持つツールが付いているなら、このアーツ+60。",
       "藝能", "這位付有有標籤的ツール", "這個藝能", [], arts_text_bonus="self_arms_60")
effect("hBP10-041", "collab",
       "自分のデッキの上から3枚を見る。その中から、#ID3期生を持つホロメン1枚を公開し、手札に加える。そして残ったカードを好きな順でデッキの下に戻す。",
       "聯動時", "無", "牌組頂 3 張中的 #ID3期生 成員",
       [("look_top", {"n": 3, "max": 1, "filter": {"type": "holomem", "tag": ID3}})])
