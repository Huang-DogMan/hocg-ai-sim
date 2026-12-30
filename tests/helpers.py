"""測試用：直接擺出指定場面，跳過開局。"""

import random
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
ROOT_DATA = Path(__file__).resolve().parent.parent / "data"

from holotcg.engine import MANUAL_KINDS, _new_card, run  # noqa: E402
from holotcg.state import Action, Frame, GameState, Holomem  # noqa: E402

import json  # noqa: E402

from holotcg.cards import deck_lists  # noqa: E402

# 測試用的固定牌組（兩副預組和冠軍牌組，出處寫在 data/SOURCE.md），只在測試裡加進 deck_lists()，選單看不到
deck_lists().update(json.loads((Path(__file__).resolve().parent / "fixture_decks.json").read_text(encoding="utf-8")))

# 沒有任何能力的卡，測基本規則用
SHIORI_D = "hBP04-050"  # 藍 Debut HP110，交棒 1，藝能 無 30
LIZ_D = "hSD13-003"  # 紅 Debut HP140，交棒 2，藝能 無 30
LIZ_1 = "hSD13-004"  # 紅 1st HP170，藝能 無 40／赤無無無 140
GIGI_1 = "hSD13-010"  # 黃 1st HP180，藝能 黃 40／黃無 60
FUWAWA_D = "hSD12-014"  # 藍 Debut HP100，沒有交棒費用
SHIORI_BUZZ = "hSD12-006"  # 藍 1st Buzz HP250
LIZ_2 = "hSD13-007"  # 紅 2nd，藝能有紫特攻 +50
SPOT = "hSD13-014"  # Spot
SUPPORT = "hBP01-104"  # 支援卡（沒有成員）
RED, BLUE, YELLOW, PURPLE = "hY03-001", "hY04-001", "hY06-001", "hY05-001"
OSHI_LIZ, OSHI_SHIORI = "hSD13-001", "hSD12-001"

PCS = {"start": 0, "hand": 3, "cheer": 4, "main": 5, "performance": 7, "end": 8}


def _hm(state, p, spec):
    if isinstance(spec, str):
        spec = {"stack": [spec]}
    stack = spec["stack"] if "stack" in spec else [spec["card"]]
    member = Holomem(uid=state.next_uid, stack=[_new_card(state, n, p) for n in stack])
    state.next_uid += 1
    member.attached = [_new_card(state, n, p) for n in spec.get("cheers", [])]
    member.damage = spec.get("damage", 0)
    member.rested = spec.get("rested", False)
    member.entered_turn = spec.get("entered_turn", 0)
    member.bloomed_turn = spec.get("bloomed_turn", -1)
    return member


def make_state(p0=None, p1=None, turn_player=0, first_player=0, turns_taken=(2, 2), at="main", seed=0, manual=()):
    """p0、p1 是 dict：oshi、hand、deck、cheer_deck、archive、holopower 是卡號清單，
    life 是張數或卡號清單，center、collab 是成員，back 是成員清單。
    成員可以寫卡號，或 dict(stack=[...], cheers=[...], damage=, rested=, entered_turn=, bloomed_turn=)。"""
    state = GameState(seed=seed, rng=random.Random(seed), manual_steps=manual, manual_kinds=MANUAL_KINDS)
    for p, spec in enumerate((p0 or {}, p1 or {})):
        player_state = state.players[p]
        player_state.oshi = _new_card(state, spec.get("oshi", OSHI_LIZ), p)
        for zone in ("hand", "deck", "cheer_deck", "archive", "holopower"):
            setattr(player_state, zone, [_new_card(state, n, p) for n in spec.get(zone, [])])
        life = spec.get("life", 5)
        player_state.life = [_new_card(state, n, p) for n in (life if isinstance(life, list) else [RED] * life)]
        if "center" in spec:
            player_state.center = _hm(state, p, spec["center"])
        if "collab" in spec:
            player_state.collab = _hm(state, p, spec["collab"])
        player_state.back = [_hm(state, p, b) for b in spec.get("back", [])]
        player_state.turns_taken = turns_taken[p] - (1 if at == "start" and p == turn_player else 0)
    state.first_player = first_player
    state.turn_player = turn_player
    state.turn = sum(turns_taken) - (1 if at == "start" else 0)
    # 回合輪流：第 1 回合是先攻（測試沒有額外回合）
    state.turn_owners = [-1] + [(first_player + i) % 2 for i in range(state.turn)]
    state.step = at
    state.stack.append(Frame("turn", pc=PCS[at]))
    run(state)
    return state


def A(kind, *args):
    return Action(kind, tuple(args))


def uid(state, p, pos, i=0):
    player_state = state.players[p]
    return (player_state.back[i] if pos == "back" else getattr(player_state, pos)).uid


def numbers(state, cids):
    return [state.card_number[c] for c in cids]


def small_net(seed=0):
    """隨機的小網路，只測程式會不會動。"""
    import numpy as np

    from holotcg import policy
    rng = np.random.default_rng(seed)
    sizes = {"g": 16, "m": 8, "h1": 16, "h2": 8, "o": 8}
    return policy.PolicyNet({k: rng.normal(0, 0.3, s) for k, s in policy.shapes(sizes).items()})


def use_tiny_model():
    """測提示和覆盤用：AI 換成隨機的小網路（測試不靠 models/ 裡的檔案）。回傳還原的函式。"""
    from holotcg import advice

    tmp = tempfile.TemporaryDirectory()
    path = Path(tmp.name) / "policy.npz"
    small_net().save(path)
    old = advice.HINT_MODEL
    advice.HINT_MODEL = path
    advice.coach.cache_clear()

    def restore():
        advice.HINT_MODEL = old
        advice.coach.cache_clear()
        tmp.cleanup()
    return restore
