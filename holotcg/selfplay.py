"""自我對戰：一個行程同時打很多場，把同時要選的場面疊成一批給出牌網路算（一場一場算太慢）。

規則和 play.play_game 一樣：每次只給 AI observe() 的結果（tests/test_policy.py 檢查兩邊打出來的對局相同）。
控制座位的是網路的名字："cur" 是正在訓練的，"old" 是過去的自己。
"""

from __future__ import annotations

import numpy as np

from .engine import apply, new_game
from .play import MAX_TURNS, deck
from .policy import PolicyNet, encode, join, log_softmax, pack, pick, group_starts
from .state import GameState
from .view import observe

class _Game:
    __slots__ = ("id", "state", "ctrl")

    def __init__(self, gid: int, state: GameState, ctrl: tuple):
        self.id, self.state, self.ctrl = gid, state, ctrl


def outcome(state: GameState, player: int) -> float:
    if state.result is None or state.result[0] == "draw":
        return 0.5
    return 1.0 if state.result[1] == player else 0.0


def play(games: list[tuple], nets: dict[str, PolicyNet], seed: int, record: str | None = None, greedy: bool = False,
         width: int = 64) -> dict:
    """games 是 [(牌組 0, 牌組 1, 亂數種子, (座位 0 的控制者, 座位 1 的控制者))]。

    record：要記下哪個控制者的選擇（訓練資料）。greedy=False 時網路依機率抽選項。
    回傳 {"scores": 每場座位 0 的分數, "first": 先攻是誰, "data": 訓練資料或 None}。"""
    rng = np.random.default_rng(seed)
    todo = list(enumerate(games))[::-1]
    scores, first = np.zeros(len(games), np.float32), np.zeros(len(games), np.int8)
    active: list[_Game] = []
    packs, meta = [], []
    while todo or active:
        while todo and len(active) < width:
            gid, (deck0, deck1, game_seed, ctrl) = todo.pop()
            active.append(_Game(gid, new_game(deck(deck0), deck(deck1), game_seed), ctrl))
        waiting: dict[str, list] = {}
        for game in active:  # 沒打完的都停在某個人的選擇
            player = game.state.pending.player
            waiting.setdefault(game.ctrl[player], []).append((game, player, encode(observe(game.state, player, log=False))))
        for who, rows in waiting.items():
            batch = pack([row[2] for row in rows])
            logits, win = nets[who].forward(batch)
            option_counts = batch["s_o"]
            acts = pick(logits if greedy else logits + rng.gumbel(size=len(logits)), option_counts)
            if who == record:
                log_probs = log_softmax(logits, option_counts)[group_starts(option_counts) + acts]
                packs.append(batch)
                meta += [(game.id, player, int(choice), float(log_prob), float(win_rate)) for (game, player, _), choice, log_prob, win_rate in zip(rows, acts, log_probs, win)]
            for (game, _, _), choice in zip(rows, acts):
                apply(game.state, game.state.pending.options[choice])
        still = []
        for game in active:
            if game.state.over or game.state.turn > MAX_TURNS:
                scores[game.id], first[game.id] = outcome(game.state, 0), game.state.first_player
            else:
                still.append(game)
        active = still
    data = None
    if packs:
        gid, seat, act, logp, win = (np.array(column) for column in zip(*meta))
        data = {**join(packs), "game": gid.astype(np.int32), "seat": seat.astype(np.int8), "act": act.astype(np.int16),
                "logp": logp.astype(np.float32), "win": win.astype(np.float32),
                "z": np.where(seat == 0, scores[gid], 1.0 - scores[gid]).astype(np.float32)}
    return {"scores": scores, "first": first, "data": data}


def advantages(data: dict, lam: float) -> tuple[np.ndarray, np.ndarray]:
    """GAE（中間沒有獎勵，只有最後的輸贏；不打折）。回傳 (優勢, 勝率的訓練目標)。"""
    count = len(data["act"])
    order = np.lexsort((np.arange(count), data["seat"], data["game"]))  # 同一場同一座位照時間排在一起
    game, seat, win, result = (data[key][order] for key in ("game", "seat", "win", "z"))
    adv = np.zeros(count, np.float32)
    acc = 0.0
    for index in range(count - 1, -1, -1):
        last = index == count - 1 or game[index + 1] != game[index] or seat[index + 1] != seat[index]
        if last:
            acc = result[index] - win[index]
        else:
            acc = win[index + 1] - win[index] + lam * acc
        adv[index] = acc
    out = np.zeros(count, np.float32)
    out[order] = adv
    return out, out + data["win"]
