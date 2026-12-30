"""沙花叉クロヱ的卡片效果資料。

每筆是 effect(卡號, 能力, 日文原文, 時機, 條件, 對象, 動作清單)；動作在 ops.py、core.py。
"""

from __future__ import annotations

from ..core import effect


effect("hBP02-038", "bloom",
       "自分のエールデッキの上から3枚を見る。その中から、エール1枚を公開し、自分のホロメンに送る。そして残ったエールを好きな順でエールデッキの下に戻す。",
       "Bloom 時", "無", "吶喊牌組頂 3 張中的 1 張，送給自己的成員（一定要送）", [("look_cheer_send", {"n": 3})])
