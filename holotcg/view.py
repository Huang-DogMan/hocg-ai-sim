"""「某位玩家看得到的場面」。AI 只能拿到 observe() 的結果，不能碰 GameState。

看得到（4.1.2、4.2）：
- 自己：手牌、存檔區、舞台、推し；牌組只知道張數，以及自己放到牌組底或牌組頂、還沒洗掉的牌；找過牌組後知道ホロパワー裡有哪些牌。
- 對手：舞台（開局時裏向き的卡在翻開前看不到）、存檔區、推し；其餘只知道張數。
- 公開紀錄：雙方做過的選擇，但對手「祕密的選擇」會遮掉（例如放回牌組底的是哪張）。
"""

from __future__ import annotations

from . import effects
from .engine import max_hp_of
from .state import Action, GameState, Holomem

# 對手看不到內容的選擇：放回牌組底或牌組頂的卡、看過後放回吶喊牌組底的吶喊、看牌組後加入手牌（沒有公開）的卡、放進ホロパワー的卡、開局裏向き配置的卡
SECRET_KINDS = {"to_deck_bottom", "to_deck_top", "take_card", "to_holopower", "cheer_to_bottom", "setup_center", "setup_back"}


def _holomem(state: GameState, member: Holomem, mine: bool, player: int, mods_on: bool) -> dict:
    if member.face_down and not mine:
        return {"uid": member.uid, "face_down": True}
    card_number = state.card_number
    out = {
        "uid": member.uid,
        "stack": [card_number[card_id] for card_id in member.stack],
        "attached": [card_number[card_id] for card_id in member.attached],
        "damage": member.damage,
        "hp": max_hp_of(state, member),
        "rested": member.rested,
        "face_down": member.face_down,
    }
    costs = effects.observed_costs(state, member, player, mods_on)
    if costs is not None:
        # 減費後的藝能費用（沒有這欄就是卡面費用）；AI 模擬 Bloom 時會換掉最上面的卡，所以記下是哪張卡的
        out["costs"] = {"top": card_number[member.top], "arts": [list(cost) for cost in costs]}
    return out


def _stage(state: GameState, player: int, mine: bool, mods_on: bool) -> dict:
    player_state = state.players[player]
    return {
        "center": _holomem(state, player_state.center, mine, player, mods_on) if player_state.center else None,
        "collab": _holomem(state, player_state.collab, mine, player, mods_on) if player_state.collab else None,
        "back": [_holomem(state, member, mine, player, mods_on) for member in player_state.back],
    }


def public_action(actor: int, viewer: int, action: Action) -> list:
    if actor != viewer and action.kind in SECRET_KINDS:
        return [action.kind, "?"]
    return action.to_json()


def observe(state: GameState, player: int, log: bool = True) -> dict:
    """log=False 時不附對局紀錄（模擬時用，比較快）。"""
    me, opponent = state.players[player], state.players[1 - player]
    card_number = state.card_number
    known = set(me.known_deck_bottom)
    mods_on = effects.cost_mods_on(state)  # 推し整場不會換：每次 observe 只問一次
    obs = {
        "player": player,
        "turn": state.turn,
        "turn_player": state.turn_player,
        "first_player": state.first_player,
        "step": state.step,
        "result": list(state.result) if state.result else None,
        "you": {
            "oshi": state.card_number[me.oshi],
            "hand": sorted([card_number[card_id] for card_id in me.hand]),
            "deck_count": len(me.deck),
            # 自己知道位置的牌：[從牌組底數起的位置（0 是最底）, 卡號]；洗牌後清空
            "known_deck_positions": [[position, card_number[card_id]] for position, card_id in enumerate(reversed(me.deck)) if card_id in known]
            if known else [],
            "cheer_deck_count": len(me.cheer_deck),
            # 自己看過、放回吶喊牌組底的吶喊，格式同上
            "known_cheer_positions": [[position, card_number[card_id]] for position, card_id in enumerate(reversed(me.cheer_deck)) if card_id in known]
            if known else [],
            # 自己的牌組（主牌組，開局時就知道的公開給自己的資訊）
            "deck_list": state.deck_list(player),
            "life_count": len(me.life),
            "holopower_count": len(me.holopower),
            # 自己知道在ホロパワー裡的牌（找過牌組就推算得出來；不含之後才放的）
            "known_holopower": sorted([card_number[card_id] for card_id in me.known_holopower]),
            "archive": [card_number[card_id] for card_id in me.archive],
            "stage": _stage(state, player, True, mods_on),
            "downs_prev_opp_turn": len(effects._prev_opp_turn_downs(state, player)),  # 公開資訊
            "used": {"collab": me.collab_done, "baton": me.baton_done, "oshi_skill": me.oshi_skill_done,
                     "sp_skill": me.sp_skill_done, "limited": me.limited_done,
                     # 推しステージスキル的「ターンに1回」這回合用過了沒（發動時雙方都看得到）
                     "oshi_stage": effects.oshi_stage_used(state, player),
                     # 這回合用過〈牛丼〉了沒（公開資訊；估藝能傷害用）
                     "gyudon": effects.used_gyudon(state, player)},
        },
        "opponent": {
            "oshi": state.card_number[opponent.oshi],
            "hand_count": len(opponent.hand),
            "deck_count": len(opponent.deck),
            "cheer_deck_count": len(opponent.cheer_deck),
            "life_count": len(opponent.life),
            "holopower_count": len(opponent.holopower),
            "archive": [card_number[card_id] for card_id in opponent.archive],
            "stage": _stage(state, 1 - player, False, mods_on),
            "used": {"collab": opponent.collab_done, "baton": opponent.baton_done, "oshi_skill": opponent.oshi_skill_done,
                     "sp_skill": opponent.sp_skill_done, "limited": opponent.limited_done},
        },
        "turn_effects": [dict(turn_effect) for turn_effect in state.turn_effects],
        # 回合玩家這個表演步驟用過幾次藝能（「もう1回使う」也算；公開資訊）
        "arts_used": len(state.arts_used_uids) if state.step == "performance" else 0,
        "log": [[actor, public_action(actor, player, action)] for actor, action in state.history] if log else [],
        "decision": None,
    }
    decision = state.pending
    if decision is not None and decision.player == player:
        obs["decision"] = {"kind": decision.kind, "options": [action.to_json() for action in decision.options], "info": dict(decision.info)}
    return obs
