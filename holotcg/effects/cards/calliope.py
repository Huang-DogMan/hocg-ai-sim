"""森カリオペ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect


effect("hBP02-054", "arts0", "自分のアーカイブにホロメンがあるなら、このアーツ+10。",
       "藝能", "存檔區有成員", "這個藝能",
       [("require", {"cond": "archive_has_holomem"}), ("buff_turn", {"who": "self", "amount": 10, "once": True})])
effect("hBP06-058", "collab", "自分のデッキを3枚引いた後、手札2枚をアーカイブする。",
       "聯動時", "無", "自己", [("draw", {"n": 3}), ("archive_hand", {}), ("archive_hand", {})])
effect("hBP06-058", "arts0", "このホロメンに紫エールが付いているなら、自分のデッキを1枚引く。その後、自分のデッキの上から2枚をアーカイブする。",
       "藝能", "這位有紫吶喊；沒有就抽牌和送存檔區都不做（沒有 Q&A，採用這個解釋）", "自己",
       [("require", {"cond": "self_has_purple_cheer"}), ("draw", {"n": 1}), ("archive_deck_top", {"n": 2})])
