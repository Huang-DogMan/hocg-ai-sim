"""讓兩個 AI 打一場。AI 每次只拿到 observe(state, 該玩家) 的結果。"""

from __future__ import annotations

from .cards import deck_lists
from .engine import GameDeck, apply, new_game
from .state import Action, GameState
from .training_decks import swapped
from .view import observe

MAX_TURNS = 400


def deck(key: str, oshi_index: int = 0) -> GameDeck:
    if "+" in key:  # 訓練用：換過卡的版本
        base, seed = key.split("+")
        d = deck_lists()[base]
        return GameDeck(d["oshi_choices"][oshi_index], swapped(base, int(seed)), d["cheer"])
    d = deck_lists()[key]
    return GameDeck(d["oshi_choices"][oshi_index], d["main"], d["cheer"])


def play_game(deck0: GameDeck, deck1: GameDeck, agents, seed: int) -> GameState:
    state = new_game(deck0, deck1, seed)
    while not state.over:
        player = state.pending.player
        choice = agents[player].choose(observe(state, player))
        apply(state, Action.from_json(choice))
        if state.turn > MAX_TURNS:
            raise RuntimeError("超過回合上限，可能卡住")
    return state
