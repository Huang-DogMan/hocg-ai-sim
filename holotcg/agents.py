"""依名稱建立 AI，所有工具共用。

名稱：
- rule、random
- policy：出牌網路（holotcg/policy.py），直接選分數最高的選項，不搜尋。預設用 models/policy.npz；
  policy@名稱 或 policy@檔案路徑 指定別的。
"""

from __future__ import annotations

from functools import lru_cache

from .ai import RandomAI, RuleAI

@lru_cache(maxsize=None)
def _policy(model: str):
    from pathlib import Path

    from .policy import MODELS, PolicyNet
    if not Path(model).is_file() and not (MODELS / f"{model}.npz").exists():
        raise ValueError(f"沒有出牌網路 {model}：先用 tools/train_policy.py 訓練")
    return PolicyNet.load(model)


def make_ai(name: str, seed: int = 0):
    if name == "rule":
        return RuleAI()
    if name == "random":
        return RandomAI(seed)
    if name == "policy" or name.startswith("policy@"):
        from .policy import PolicyAI
        return PolicyAI(_policy(name.partition("@")[2] or "policy"))
    raise ValueError(f"不認得的 AI：{name}")
