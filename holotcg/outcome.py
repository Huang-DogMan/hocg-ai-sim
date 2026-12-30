"""勝率的共用計算：一場的分數、信賴區間，以及哪些選擇不分析。"""

from __future__ import annotations

from .state import GameState

# 這些選擇不分析：開局的選擇，以及只影響順序的選擇
NOT_ANALYZED = {"choose_first", "mulligan", "setup_center", "setup_back", "trigger_order"}


def score(state: GameState, player: int) -> float:
    """對這位玩家的分數：贏 1、平手 0.5、輸 0。沒打完時看剩下的生命。"""
    if state.result is not None:
        if state.result[0] == "draw":
            return 0.5
        return 1.0 if state.result[1] == player else 0.0
    mine, theirs = len(state.players[player].life), len(state.players[1 - player].life)
    return 0.5 if mine == theirs else (1.0 if mine > theirs else 0.0)


def wilson(wins: float, games: int, z_score: float = 1.96) -> tuple[float, float]:
    """勝率的 95% 信賴區間（Wilson）。"""
    if games == 0:
        return 0.0, 1.0
    rate = wins / games
    denominator = 1 + z_score * z_score / games
    center = (rate + z_score * z_score / (2 * games)) / denominator
    margin = z_score * ((rate * (1 - rate) + z_score * z_score / (4 * games)) / games) ** 0.5 / denominator
    return max(0.0, center - margin), min(1.0, center + margin)
