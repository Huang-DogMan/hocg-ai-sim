"""エリザベス・ローズ・ブラッドフレイム的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import JUSTICE, effect


effect("hSD13-001", "oshi", "[ターンに1回]自分のホロメン1人が相手からアーツダメージを受ける時、自分のステージの[Buzzか2nd]の赤ホロメン1人を選べる:そのダメージを、選んだホロメンがかわりに受ける。",
       "自己成員受到對手藝能傷害時（選擇型置換，12.1.5.1）", "ホロパワー 3", "自己舞台上紅色 Buzz 或 2nd 成員 1 人",
       [], cost=3, replacement="liz_redirect")
effect("hSD13-001", "sp", "[ゲームに1回]自分のアーカイブの#Justiceを持つホロメン1枚をステージに出す。その後、自分のアーカイブのエール1～5枚をそのホロメンに送る。",
       "主要步驟", "ホロパワー 3", "自己存檔區的 #Justice 成員（1st、2nd 也可，Q566）",
       [("archive_to_stage", {"filter": {"type": "holomem", "tag": JUSTICE}, "var": "t"}),
        ("send_archive_cheers", {"var": "t", "min": 1, "max": 5})], cost=3, usable="liz_sp")
effect("hSD13-005", "gift", "相手のターンで、自分の#Justiceを持つホロメンがダウンした時、自分のエールデッキの上から1枚をこのホロメンに送る。自分のギフト「For Justice! -ERB-」はターンに1回しか使えない。",
       "對手回合，自己的 #Justice 成員被擊倒時（擊倒處理中）", "同名ギフト每回合 1 次", "這位成員（自己被擊倒也先送再存檔，Q570）",
       [("send_cheer", {"source": "cheer_deck_top", "to": "self"})], on_down="own_justice_opp_turn")
effect("hSD13-006", "bloom", "自分のステージの#Justiceを持つホロメン1人を選ぶ。このターンの間、選んだホロメンのアーツ+20。",
       "Bloom 時", "無", "自己的 #Justice 成員 1 人",
       [("choose_holomem", {"filter": {"side": "self", "tag": JUSTICE}, "var": "t"}),
        ("buff_arts", {"var": "t", "amount": 20})])
effect("hSD13-007", "gift", "このホロメンのエール1枚につき、このホロメンのHP+10。",
       "持續", "無", "這位成員", [], hp_bonus="per_cheer_10")
effect("hSD13-007", "arts0", "このホロメンのエール1枚につき、このアーツ+20。このアーツで相手のホロメンをダウンさせた時、自分のエールデッキの上から1枚をこのホロメンに送る。",
       "藝能（擊倒時的部分在擊倒處理中）", "無", "這位成員",
       [], arts_text_bonus="per_cheer_20", on_down="downed_by_this_arts",
       down_ops=[("send_cheer", {"source": "cheer_deck_top", "to": "self"})])
