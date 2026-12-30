"""卡片效果測試共用：擺場面、選動作、用藝能。"""

import random

from helpers import BLUE, LIZ_1, LIZ_D, SHIORI_D, A, uid
from helpers import make_state as _make_state

from holotcg.engine import apply, legal_actions, run

SD = SHIORI_D
BASE = {"cheer_deck": [BLUE] * 5, "deck": [SD] * 10}


def make_state(p0=None, p1=None, **kw):
    """沒寫成員的一方放一位 Debut 當中心（舞台沒人會直接輸，11.2.2）。"""
    p0, p1 = dict(p0 or {}), dict(p1 or {})
    for spec in (p0, p1):
        if "center" not in spec and "collab" not in spec and "back" not in spec:
            spec["center"] = LIZ_D
    if kw.get("at", "main") == "main":  # 手上留一張能出的牌，主要步驟才不會只剩「結束」而自動往下走
        (p0, p1)[kw.get("turn_player", 0)].setdefault("hand", [SD])
    return _make_state(p0, p1, **kw)


def go(state, kind, action):
    assert state.pending is not None, f"期待 {kind}，但引擎沒有在等選擇"
    assert state.pending.kind == kind, f"期待 {kind}，實際是 {state.pending.kind}：{state.pending.options}"
    assert action in state.pending.options, f"{action} 不在 {state.pending.options}"
    apply(state, action)


def drain(state, kind):
    """把連續的同種選擇都選第一個（例如放回牌組底的順序）。"""
    while state.pending is not None and state.pending.kind == kind:
        apply(state, state.pending.options[0])


def refresh(state):
    """改過場面後，讓引擎重新列出目前的選項。"""
    state.pending = None
    run(state)


def acts(state, kind):
    return [a for a in legal_actions(state) if a.kind == kind]


def hm(state, u):
    return state.find_holomem(u)[2]


class FixedDie(random.Random):
    """骰子固定擲出 value（其他亂數照常）。"""

    def __init__(self, value):
        super().__init__(0)
        self.value = value

    def randint(self, a, b):
        return self.value


def second_first_turn(p0, p1):
    """後攻（玩家 1）的最初回合，主要步驟。"""
    return make_state(p0, p1, turn_player=1, first_player=0, turns_taken=(1, 1))


def board(p0, p1=None, **kw):
    return make_state({**BASE, **p0}, {**BASE, **(p1 or {"center": LIZ_1})}, **kw)


def perform(p0, p1=None, **kw):
    return board(p0, p1, at="performance", **kw)


def arts(state, art=0, pos="center", target="center"):
    apply(state, A("arts", uid(state, 0, pos), art, uid(state, 1, target)))


def firsts(state):
    return {a.args[0] for a in legal_actions(state) if a.args}
