"""卡片效果。

- core.py：效果的寫法（EFFECTS、effect()）、篩選條件、最基本的動作、持續效果的查詢（引擎呼叫）
- ops.py：其他動作
- passive.py：持續效果、費用和 HP 的加減、能不能用的條件、要引擎通知的效果
- cards/：每張卡的效果資料，依成員分檔，支援卡在 support.py

其他模組一律 `from holotcg import effects` 或 `from holotcg.effects import 名字`；
這裡把 core、ops、passive 的名字都放進來。
"""

from . import core, ops, passive
from . import cards  # noqa: F401  登記卡片效果

for _m in (core, ops, passive):
    globals().update({k: v for k, v in vars(_m).items() if not k.startswith("__")})
del _m

# 沒有任何能力、不用寫效果就能對戰的卡（逐張確認過才加）
VANILLA = frozenset({
    "hBP01-044",
    "hBP01-048",
    "hBP01-093",
    "hBP02-014",
    "hBP02-035",
    "hBP03-016",
    "hBP03-067",
    "hBP04-020",
    "hBP04-039",
    "hBP04-050",
    "hBP04-067",
    "hSD13-003",
    "hSD13-004",
    "hSD13-010",
    "hY01-001",
    "hY02-006",
    "hY03-001",
    "hY04-001",
    "hY04-004",
    "hY04-006",
    "hY04-011",
    "hY05-001",
    "hY05-008",
    "hY06-001",
})

# 能對戰的卡：效果寫好的卡和 VANILLA。牌組只能用這些卡；勝率模型的卡片編號也只看這些
# 效果寫好了，但文字有疑問、還沒定案的卡（docs/OPEN_QUESTIONS.md），先不能對戰
ON_HOLD: frozenset = frozenset()
PLAYABLE_CARDS = (frozenset(e["card"] for e in core.EFFECTS.values() if e["card"] != "rule") | VANILLA) - ON_HOLD
