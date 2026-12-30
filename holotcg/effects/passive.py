"""持續效果和引擎掛鉤：HP、藝能、費用的加減，能不能用的條件，和「〜した時」這類要引擎通知的效果。

條號指總合規則 ver. 1.10.1，Q 編號指 data/all_qna.json。
"""

from __future__ import annotations

from ..state import Action
from . import core
from .core import COND, PLAYABLE, USABLE, _player_of, card_matches, holomems_matching
from .ops import (
    AKI, ARMS, GAMERS, GEN3, GYUDON, ID3, KAELA, LAPLUS, MIO, NOEL, RISU, _engine, _archive_tool, _axe_costs, _cheers, _distinct,
    _holder, arms, maitake_targets, tools,
)


# ================================================================ 條件


def _oshi_def(state, player):
    return state.card(state.players[player].oshi)


def _holder_pos(state, frame):
    uid = frame.data.get("uid")
    return state.find_holomem(uid)[1] if uid is not None and _engine().on_stage(state, uid) else None


def prev_opp_turn_down(state, player) -> bool:
    """直前の相手のターンに自分のホロメンがダウンしていた（AZKi 推しスキル、BESTIE DAYS）。"""
    prev = [turn for turn in range(1, min(state.turn, len(state.turn_owners))) if state.turn_owners[turn] == 1 - player]
    return bool(prev) and prev[-1] in state.players[player].down_turns


def _stage_cheers(state, player) -> int:
    return sum(1 for member in state.players[player].holomems() for card_id in member.attached if state.card(card_id).card_type == "cheer")


COND.update({
    "self_center": lambda state, frame: _holder_pos(state, frame) == "center",
    "stage_le_5": lambda state, frame: state.players[_player_of(frame)].stage_count() <= 5,
    "life_le_4": lambda state, frame: len(state.players[_player_of(frame)].life) <= 4,
    "life_lt_opp": lambda state, frame: len(state.players[_player_of(frame)].life) < len(state.players[1 - _player_of(frame)].life),
    "cheer_deck_empty": lambda state, frame: not state.players[_player_of(frame)].cheer_deck,
    "self_cheers_ge_4": lambda state, frame: _holder(state, frame) is not None and len(_cheers(state, _holder(state, frame))) >= 4,
    "holopower_ge_10": lambda state, frame: len(state.players[_player_of(frame)].holopower) >= 10,
    "oshi_moona": lambda state, frame: _oshi_def(state, _player_of(frame)).has_name("ムーナ・ホシノヴァ"),
    "oshi_azki": lambda state, frame: _oshi_def(state, _player_of(frame)).has_name("AZKi"),
    "oshi_green_blue_yellow": lambda state, frame: any(card in ("green", "blue", "yellow")
                                                       for card in _oshi_def(state, _player_of(frame)).colors),
    "second_first_turn_oshi_azki": lambda state, frame: (core.is_second_players_first_turn(state, _player_of(frame))
                                                         and _oshi_def(state, _player_of(frame)).has_name("AZKi")),
    "id1_ge_5": lambda state, frame: sum(1 for member in state.players[_player_of(frame)].holomems()
                                         if "#ID1期生" in state.top_def(member).tags) >= 5,
    "frontier_4": lambda state, frame: sum(1 for card_id in state.players[_player_of(frame)].archive
                                           if state.card_number[card_id] == "hBP07-100") >= 4,
    "archive_has_limited": lambda state, frame: any(state.card(card_id).card_type == "support" and state.card(card_id).limited
                                                    for card_id in state.players[_player_of(frame)].archive),
})


def _archive_has(state, player, pred) -> bool:
    return any(pred(state.card(card_id)) for card_id in state.players[player].archive)


PLAYABLE.update({
    "mane": lambda state, player: len(state.players[player].hand) - 1 >= 1,  # Q14：1 張也可以；Q549：牌組 0 張也能用
    "all_id1": lambda state, player: core.all_stage_tag(state, player, "#ID1期生"),
    "all_promise": lambda state, player: core.all_stage_tag(state, player, "#Promise"),
    # Q610：沒有フロンティアスピリット但有 AZKi 可以；Q612：沒有 AZKi 也沒有エール不行
    "frontier": lambda state, player: _archive_has(state, player, lambda card: card.is_holomem and card.has_name("AZKi")) or (
        _archive_has(state, player, lambda card: card.card_type == "cheer")
        and _archive_has(state, player, lambda card: card.number == "hBP07-100")
        and bool(holomems_matching(state, player, {"side": "self", "name": "AZKi"}))),
    "bestie": lambda state, player: ((_oshi_def(state, player).has_name("AZKi") or _oshi_def(state, player).has_name("風真いろは"))
                                     and prev_opp_turn_down(state, player)),
})


USABLE.update({
    "stage_cheers_ge_6": lambda state, player: _stage_cheers(state, player) + _stage_cheers(state, 1 - player) >= 6,
    "center_2nd_kronii": lambda state, player: (state.players[player].center is not None
                                                and state.top_def(state.players[player].center).bloom_level == "second"
                                                and state.top_def(state.players[player].center).has_name("オーロ・クロニー")),
    "own_down_prev_opp_turn": lambda state, player: prev_opp_turn_down(state, player),
})


# ================================================================ 持續效果


def _bonus_group(state, member):
    """buff_group 的修正。"""
    out = 0
    pos = state.find_holomem(member.uid)[1]
    top = state.top_def(member)
    for turn_effect in state.turn_effects:
        if turn_effect["kind"] != "arts_plus_group" or member.uid not in turn_effect["uids"]:
            continue
        if (turn_effect["name"] and not top.has_name(turn_effect["name"])) or (turn_effect["tag"] and turn_effect["tag"] not in top.tags) \
                or (turn_effect["pos"] and pos not in turn_effect["pos"]):
            continue
        out += turn_effect["amount"]
    return out


def _bonus_azki_stage(state, member):
    """hBP07-006 推しステージスキル：自分のホロパワー1枚につき、自分のセンターホロメンの〈AZKi〉のアーツ+20。"""
    owner, pos, _ = state.find_holomem(member.uid)
    player_state = state.players[owner]
    if state.card_number[player_state.oshi] == "hBP07-006" and pos == "center" and state.top_def(member).has_name("AZKi"):
        return 20 * len(player_state.holopower)
    return 0


def _bonus_hammer(state, member):
    """hBP07-102：付いている〈角巻わため〉のアーツ+20；2nd 在中心再 +30。"""
    out = 0
    top = state.top_def(member)
    pos = state.find_holomem(member.uid)[1]
    for card_id in member.attached:
        if state.card_number[card_id] == "hBP07-102" and top.has_name("角巻わため"):
            out += 20
            if top.bloom_level == "second" and pos == "center":
                out += 30
    return out


def _bonus_boros(state, member):
    """hBP07-107：〈オーロ・クロニー〉に付いていて、このゲーム中に SP「時間の典獄」を使っていたならアーツ+20。"""
    player_state = state.players[state.find_holomem(member.uid)[0]]
    if not state.top_def(member).has_name("オーロ・クロニー"):
        return 0
    if not (player_state.sp_skill_done and state.card_number[player_state.oshi] == "hBP07-005"):
        return 0
    return 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP07-107")


core.OTHER_BONUS.extend([_bonus_group, _bonus_azki_stage, _bonus_hammer, _bonus_boros])


core.HP_BONUS["per_stacked_10"] = lambda state, member: 10 * len(core.stacked(member))


core.ARTS_TEXT_BONUS.update({
    "center_20": lambda state, member, player: 20 if state.find_holomem(member.uid)[1] == "center" else 0,
    "oshi_kronii_100": lambda state, member, player: 100 if _oshi_def(state, player).has_name("オーロ・クロニー") else 0,
    "holopower_ge_4_50": lambda state, member, player: 50 if len(state.players[player].holopower) >= 4 else 0,
    "center_azki_cheers_20": lambda state, member, player: 20 * (
        len(_cheers(state, state.players[player].center))
        if state.players[player].center and state.top_def(state.players[player].center).has_name("AZKi") else 0),
})


def _cost_minus(cost, color, count):
    for _ in range(count):
        if color in cost:
            cost.remove(color)
    return cost


def _cost_lambduck(state, member, player, cost):
    """hBP06-083：[コラボポジション限定]推しが〈角巻わため〉か〈大空スバル〉なら黄-1；
    センターが 2nd〈角巻わため〉なら、かわりに黄-3。"""
    player_state = state.players[player]
    if state.find_holomem(member.uid)[1] != "collab":
        return cost
    center_card = player_state.center and state.top_def(player_state.center)
    if center_card and center_card.bloom_level == "second" and center_card.has_name("角巻わため"):
        return _cost_minus(cost, "yellow", 3)
    oshi = _oshi_def(state, player)
    if oshi.has_name("角巻わため") or oshi.has_name("大空スバル"):
        return _cost_minus(cost, "yellow", 1)
    return cost


core.ARTS_COST.update({
    "lambduck": _cost_lambduck,
    "white2_minus1": lambda state, member, player, cost: _cost_minus(
        cost, "colorless", 1 if sum(1 for card_id in _cheers(state, member) if "white" in state.card(card_id).colors) >= 2 else 0),
})


# ================================================================ 效果資料

ID1, PROMISE, GEN0 = "#ID1期生", "#Promise", "#0期生"


MOONA, KRONII, WATAME = "ムーナ・ホシノヴァ", "オーロ・クロニー", "角巻わため"


OPP_FRONT = {"side": "opp", "pos": ("center", "collab")}


SELF = {"side": "self"}


def _front(var="t"):
    return ("choose_holomem", {"filter": OPP_FRONT, "var": var})


MASCOT = {"type": "support", "support_type": ("mascot",)}


BAE_SP = "🎲ƎNOZ N∩Ⅎ ƎH⊥ O⊥ ƎWOϽ˥ƎM🎲"  # hBP06-005 ハコス・ベールズ的 SP 推しスキル


# ================================================================ 條件


def _bloomed_from_debut(state, frame) -> bool:
    me = _holder(state, frame)
    return bool(me and me.bloom_log and me.bloom_log[-1] == (state.turn, "debut"))


def _used_sp(state, player, name) -> bool:
    """「このゲーム中に、自分のSP推しスキル「…」を使っていたなら」"""
    player_state = state.players[player]
    return player_state.sp_skill_done and any(skill.get("kind") == "special" and skill["name"]["jp"] == name
                                              for skill in state.card(player_state.oshi).raw.get("oshi_skills", ()))


COND.update({
    "center_promise": lambda state, frame: (card := state.players[_player_of(frame)].center) is not None and PROMISE in state.top_def(card).tags,
    "bloomed_from_debut": _bloomed_from_debut,
    "stage_has_purple_cheer": lambda state, frame: any("purple" in state.card(card_id).colors
                                                       for member in state.players[_player_of(frame)].holomems() for card_id in _cheers(state, member)),
    "used_bae_sp": lambda state, frame: _used_sp(state, _player_of(frame), BAE_SP),
})


PLAYABLE.update({
    "holopower_and_deck": lambda state, player: bool(state.players[player].holopower and state.players[player].deck),  # Q341
    "hand_has_debut": lambda state, player: any(state.card(card_id).bloom_level == "debut" for card_id in state.players[player].hand),  # Q248
    # 吶喊牌組 0 張：除了付費用什麼都不會發生，比照 Q341 不能用
    "holopower_and_cheer_deck": lambda state, player: bool(state.players[player].holopower and state.players[player].cheer_deck),
    "two_members_and_cheer": lambda state, player: (state.players[player].stage_count() >= 2
                                                    and any(_cheers(state, member) for member in state.players[player].holomems())),  # Q344
    "own_center_and_active_back": lambda state, player: (state.players[player].center is not None
                                                         and any(not member.rested for member in state.players[player].back)),
    "workout": lambda state, player: state.players[player].collab is not None or state.players[1 - player].collab is None,
    "own_second": lambda state, player: any("second" in core.levels_of(state, member) for member in state.players[player].holomems()),
    "own_center_and_collab": lambda state, player: state.players[player].center is not None and state.players[player].collab is not None,
})


# ================================================================ 持續效果


core.ARTS_TEXT_BONUS.update({
    "other_promise_10": lambda state, member, player: 10 if any(
        PROMISE in state.top_def(member).tags and not state.top_def(member).has_name(KRONII) for member in state.players[player].holomems()) else 0,
    "per_promise_20": lambda state, member, player: 20 * sum(1 for member in state.players[player].holomems() if PROMISE in state.top_def(member).tags),
})


def _bonus_kronies(state, member):
    """hBP07-109：このファンが付いているホロメンのアーツ+10（每張都加）。"""
    return 10 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP07-109")


core.OTHER_BONUS.append(_bonus_kronies)


# ================================================================ 條件


def _prev_opp_turn_downs(state, player) -> list:
    """直前の相手のターンにダウンした自分のホロメン（被擊倒時最上面的卡）。"""
    prev = [turn for turn in range(1, min(state.turn, len(state.turn_owners))) if state.turn_owners[turn] == 1 - player]
    return [core.card_db()[number] for turn, number in state.players[player].down_cards if prev and turn == prev[-1]]


COND.update({
    "own_down_prev_opp_turn": lambda state, frame: prev_opp_turn_down(state, _player_of(frame)),
    "laplus_down_prev_opp_turn": lambda state, frame: any(card.has_name(LAPLUS) for card in _prev_opp_turn_downs(state, _player_of(frame))),
})


# 10.7.2.3.7：用了之後場面完全不變的支援卡不能用
PLAYABLE.update({
    "combi": lambda state, player: bool(state.players[player].deck or state.players[player].cheer_deck or _stage_cheers(state, player)),
    "buhi": lambda state, player: bool(state.players[player].deck) or prev_opp_turn_down(state, player),
    "opp_front": lambda state, player: bool(state.players[1 - player].center or state.players[1 - player].collab),
})


# ================================================================ 持續效果

core.ARTS_TEXT_BONUS["moona_4_cheers_60"] = lambda state, member, player: 60 if (
    state.card(state.players[player].oshi).has_name(MOONA) and len(_cheers(state, member)) >= 4) else 0


core.OTHER_BONUS.append(lambda state, member: 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP01-114"))


# ================================================================ engine 呼叫的掛鉤


def on_dealt_arts_damage(state, src_uid, target_uid) -> None:
    """「このホロメンが相手のホロメンにアーツダメージを与えた時」（傷害真的大於 0 才算）。"""
    if src_uid is None or not _engine().on_stage(state, src_uid):
        return
    player, _, src = state.find_holomem(src_uid)
    eid = f"{state.card_number[src.top]}:gift"
    if core.EFFECTS.get(eid, {}).get("on_dealt_arts_damage"):
        _engine().add_trigger(state, player, eid, src_uid, src.top, v={"t": target_uid})
    on_dealt_by_arts(state, src_uid, target_uid)


def watches_archived_cheers(state, data: dict) -> bool:
    """推し是「自分の青ホロメンの能力でエールをアーカイブした時に使える」，而且這個效果是自己藍色成員的能力。"""
    ability = core._oshi_ability(state, data["player"], "oshi")
    if not ability or ability.get("trigger") != "blue_archives_cheer":
        return False
    card = core.card_db().get(data["eid"].split(":")[0])
    return bool(card and card.is_holomem and "blue" in card.colors)


def archived_cheers(state) -> set:
    return {card_id for player_state in state.players for card_id in player_state.archive if state.card(card_id).card_type == "cheer"}


def on_cheers_archived(state, player: int) -> None:
    player_state = state.players[player]
    eid = f"{state.card_number[player_state.oshi]}:oshi"
    if not player_state.oshi_skill_done and len(player_state.holopower) >= core.EFFECTS[eid]["cost"]:
        _engine().add_trigger(state, player, eid, None, player_state.oshi)


TOOL = {"type": "support", "support_type": ("tool",)}


ARMS_TOOL = {**TOOL, "tag": ARMS}


DEBUT = {"type": "holomem", "levels": ("debut",)}


OPP_COLLAB = {"side": "opp", "pos": ("collab",)}


def can_attach_tool(state, member, number: str) -> bool:
    """5.17.3.1：ツール 1 人 1 張；hBP09-044 付有ツール時，可以再付 1 張有標籤的（5.17.3.3、Q723）。"""
    have = len(tools(state, member))
    return have == 0 or (have == 1 and state.card_number[member.top] == "hBP09-044" and ARMS in core.card_db()[number].tags)


def tool_limit(state, member) -> int:
    return 2 if state.card_number[member.top] == "hBP09-044" and arms(state, member) else 1


def archive_extra_tools(state, frame) -> bool:
    """11.4.2、Q722：ツール超過上限時，由主人選一張存檔，直到不超過。等人選的時候回傳 False。"""
    for player in (state.turn_player, 1 - state.turn_player):
        for member in state.players[player].holomems():
            while len(member.attached) > 1 and (tool_count := len(tools(state, member))) > 1 and tool_count > tool_limit(state, member):
                opts = [Action("pay", (member.uid, number)) for number in _distinct(state, tools(state, member))]
                answer = _engine().ask(state, frame, player, "archive_tool", opts)
                if answer is None:
                    return False
                _archive_tool(state, player, answer)
    return True


ONCE_STAGE = {"hBP09-004": "to_the_forge", "hBP09-003": "iron_stomach", "hBP10-002": "cool_ayunda"}  # 有「ターンに1回」的推しステージスキル：記在 state.once 的名字


def oshi_stage_used(state, player: int) -> bool:
    key = ONCE_STAGE.get(state.card_number[state.players[player].oshi])
    return key is not None and _engine().used_this_turn(state, (key, player))


def on_tool_attached(state, player: int, member, card_id: int) -> None:
    """hBP09-004 的舞台技能：有標籤的ツール付給カエラ時（從手牌、牌組、存檔區都算，Q720）。每回合 1 次。"""
    player_state = state.players[player]
    if state.card_number[player_state.oshi] != "hBP09-004" or _engine().used_this_turn(state, ("to_the_forge", player)):
        return
    card = state.card(card_id)
    if card.support_type == "tool" and ARMS in card.tags and state.top_def(member).has_name(KAELA):
        _engine().mark_used(state, ("to_the_forge", player))
        _engine().add_trigger(state, player, "hBP09-004:stage", member.uid, player_state.oshi)


# ================================================================ 條件


def _members(state, player):
    return state.players[player].holomems()


def _buzz_or_2nd(state, member) -> bool:
    return state.top_def(member).buzz or "second" in core.levels_of(state, member)


def _archive_has_f(state, player, wanted) -> bool:
    return any(card_matches(state.card(card_id), wanted) for card_id in state.players[player].archive)


COND.update({
    "self_has_tool": lambda state, frame: (member := _holder(state, frame)) is not None and bool(tools(state, member)),
    "stage_arms_ge_2": lambda state, frame: sum(len(arms(state, member)) for member in _members(state, _player_of(frame))) >= 2,
    "stage_has_arms": lambda state, frame: any(arms(state, member) for member in _members(state, _player_of(frame))),
    "other_id3": lambda state, frame: any(ID3 in state.top_def(member).tags for member in _members(state, _player_of(frame)) if member.uid != frame.data["uid"]),
    "self_has_purple_cheer": lambda state, frame: (member := _holder(state, frame)) is not None
    and any("purple" in state.card(card_id).colors for card_id in _cheers(state, member)),
    "archive_has_holomem": lambda state, frame: _archive_has_f(state, _player_of(frame), {"type": "holomem"}),
})


# 10.7.2.3.7：用了之後場面完全不變的支援卡不能用
PLAYABLE.update({
    "miore": lambda state, player: bool(state.players[player].deck) or (
        prev_opp_turn_down(state, player) and len(state.players[player].life) < len(state.players[1 - player].life)
        and _archive_has_f(state, player, {"type": "cheer"})),
    "creator_pc": lambda state, player: state.players[player].stage_count() < _engine().STAGE_LIMIT and (
        bool(state.players[player].deck) or _archive_has_f(state, player, DEBUT)),
    "opp_nondebut_back": USABLE["opp_nondebut_back"],  # Q637
    "deck_or_damaged": lambda state, player: bool(state.players[player].deck) or any(member.damage for member in _members(state, player)),
    "deck_or_archive_member": lambda state, player: bool(state.players[player].deck) or _archive_has_f(state, player, {"type": "holomem"}),  # Q606、Q607
})


USABLE["stage_has_arms"] = lambda state, player: any(arms(state, member) for member in _members(state, player))  # Q708：1 張也能用


# ================================================================ 持續效果


def _sword_holder(state, member) -> bool:
    return state.top_def(member).has_name(KAELA) and _buzz_or_2nd(state, member)


def _tool_bonus(state, member) -> int:
    out = 0
    for card_id in member.attached:
        number = state.card_number[card_id]
        if number == "hBP04-098":
            card = state.top_def(member)
            out += 20 if ID3 in card.tags and core.levels_of(state, member) & {"first", "second"} else 10
        elif number == "hBP09-107" and _sword_holder(state, member):
            out += 40
    return out


def _cost_minus_red(state, member, player, cost):
    if arms(state, member) and "red" in cost:
        cost.remove("red")
    return cost


core.OTHER_BONUS.append(_tool_bonus)


core.ATTACHED_HP_BONUS["kaela_shield_40"] = lambda state, member: 40 if _sword_holder(state, member) else 0


core.ARTS_COST["arms_red_1"] = _cost_minus_red


core.ARTS_TEXT_BONUS.update({
    "arms_on_buzz_or_2nd_20": lambda state, member, player: 20 if any(
        arms(state, own_member) and _buzz_or_2nd(state, own_member) for own_member in _members(state, player)) else 0,
    "self_arms_60": lambda state, member, player: 60 if arms(state, member) else 0,
})


MASCOT_OR_FAN = {"type": "support", "support_type": ("mascot", "fan")}


DEBUT_ANY = {"type": "holomem", "levels": ("debut",), "any_number": True}


def axe_targets(state, player: int, number: str) -> list[int]:
    return [member.uid for member in state.players[player].holomems() if _axe_costs(state, player, member, number)]


# ================================================================ 條件


COND.update({
    "oshi_mio": lambda state, frame: state.card(state.players[_player_of(frame)].oshi).has_name(MIO),
    "self_collab": lambda state, frame: _holder_pos(state, frame) == "collab",
    "milled_support": lambda state, frame: frame.data["v"].get("supports", 0) > 0,
    "cheered_ge_4": lambda state, frame: sum(1 for member in state.players[_player_of(frame)].holomems() if _cheers(state, member)) >= 4,
})


PLAYABLE["mio_deck"] = lambda state, player: state.card(state.players[player].oshi).has_name(MIO) and bool(state.players[player].deck)


USABLE["deck_or_damaged"] = PLAYABLE["deck_or_damaged"]


# ================================================================ 持續效果、engine 呼叫的掛鉤


def _axe_bonus(state, member) -> int:
    count = sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP05-082")
    return count * (50 if state.top_def(member).has_name(AKI) and "second" in core.levels_of(state, member) else 10) if count else 0


core.OTHER_BONUS.append(_axe_bonus)


def overwrite(state, member, card) -> bool:
    """hBP01-045「自分のライフが3以下の間…手札の2nd〈AZKi〉に、Bloomレベルを無視してBloomできる」（Q71、Q72）。"""
    return (state.card_number[member.top] == "hBP01-045" and card.bloom_level == "second" and card.has_name("AZKi")
            and len(state.players[state.find_holomem(member.uid)[0]].life) <= 3)


def on_miofa_attached(state, player: int, member, card_id: int) -> None:
    """hBP07-024：このホロメンに〈ミオファ〉が付いた時。每位每回合 1 次。"""
    if state.card_number[member.top] == "hBP07-024" and state.card(card_id).name == "ミオファ" and not _engine().used_this_turn(state, ("miofa", member.uid)):
        _engine().mark_used(state, ("miofa", member.uid))
        _engine().add_trigger(state, player, "hBP07-024:gift", member.uid, member.top)


def on_collab(state, player: int, member) -> None:
    """付著的卡的「このホロメンがコラボした時」（hBP07-106 付給大神ミオ時）。"""
    for card_id in member.attached:
        if state.card_number[card_id] == "hBP07-106" and state.top_def(member).has_name(MIO):
            _engine().add_trigger(state, player, "hBP07-106:attached_collab", member.uid, card_id)
    oshi = state.players[player].oshi
    if core._static_field(state.card_number[oshi], "stage", "on_own_collab"):  # 「自分のホロメンがコラボした時」（hSD21-001）
        _engine().add_trigger(state, player, f"{state.card_number[oshi]}:stage", member.uid, oshi)


# ================================================================ 效果資料

BACK_OTHER = {"side": "self", "pos": ("back",), "not_self": True}


ONE_GAMER = {"side": "self", "tag": GAMERS}


def _mill_bonus(bonus: int) -> list:
    """「上から1枚をアーカイブできる。…サポートカードなら、このアーツ+n」"""
    return [("mill_top", {"n": 1}), ("buff_turn", {"who": "self", "amount": ("var", "supports", bonus), "once": True})]


SUBARU, BAE = "大空スバル", "ハコス・ベールズ"


SUBATOMO = "スバ友"


OSHI = "hBP09-001"


def _is_subaru(state, member) -> bool:
    return state.top_def(member).has_name(SUBARU)


# ================================================================ 引擎掛鉤


def on_took_arts_damage(state, owner: int, target, amount: int) -> None:
    """「[ターンに1回]相手のターンで、このホロメンが1回にN以上のアーツダメージを受けた時」（hBP09-008、011、014）。
    一次受到的傷害才算，中心和聯動合計不算（Q714、Q715、Q717）。被擊倒也照樣發動（10.8.7、10.7.2.5.3）。"""
    if state.turn_player == owner:
        return
    number = state.card_number[target.top]
    ability = core.EFFECTS.get(f"{number}:gift")
    need = ability and ability.get("on_arts_damage_ge")
    if need and amount >= need and not _engine().used_this_turn(state, ("gift_damage", target.uid)):
        _engine().mark_used(state, ("gift_damage", target.uid))
        _engine().add_trigger(state, owner, f"{number}:gift", target.uid, target.top)


def reduce_damage_from_first(state, owner: int, data: dict) -> None:
    """hBP09-009「次の相手のターンの間、自分の〈大空スバル〉全員が1stホロメンから受けるアーツダメージ-100」：
    每次受到的傷害都減（Q415 的「一度に受けるダメージ」是另一種寫法，這張沒有次數限制）。
    對象是使用時在舞台上的成員（10.10.2，和 buff_group 相同），名字在受到傷害時再檢查。"""
    if data["kind"] != "arts" or data["amount"] <= 0 or state.turn_player == owner:
        return
    src = data.get("src_uid")
    if src is None or not _engine().on_stage(state, src) or "first" not in core.levels_of(state, _engine().find_member(state, src)):
        return
    target = _engine().find_member(state, data["target"])
    if not _is_subaru(state, target):
        return
    for turn_effect in state.turn_effects:
        if turn_effect["kind"] == "arts_minus_from_first" and turn_effect["player"] == owner and target.uid in turn_effect["uids"]:
            data["amount"] = max(0, data["amount"] - turn_effect["amount"])
            _engine().log_effect_fired(state, owner, turn_effect["eid"], target.uid)


def _cost_oshi_subaru(state, member, cost: tuple) -> tuple:
    """hBP09-001 推しステージスキル「秩序を守る署長」：自分の〈大空スバル〉全員のアーツに必要な白-1。"""
    if "white" not in cost or not _is_subaru(state, member):
        return cost
    if state.card_number[state.players[state.find_holomem(member.uid)[0]].oshi] != OSHI:
        return cost
    out = list(cost)
    out.remove("white")
    return tuple(out)


core.COST_MODS.append(_cost_oshi_subaru)


core.COST_MOD_OSHI.add(OSHI)


# ================================================================ 條件與持續效果


def _stage_has_subaru(state, player) -> bool:
    return any(_is_subaru(state, member) for member in state.players[player].holomems())


COND.update({
    "oshi_subaru": lambda state, frame: _oshi_def(state, _player_of(frame)).has_name(SUBARU),
    "center_subaru": lambda state, frame: (card := state.players[_player_of(frame)].center) is not None and _is_subaru(state, card),
    "opp_holopower_ge_2": lambda state, frame: len(state.players[1 - _player_of(frame)].holopower) >= 2,
    "self_red_cheer": lambda state, frame: (member := _holder(state, frame)) is not None and any(
        "red" in state.card(card_id).colors for card_id in _cheers(state, member)),
})


USABLE["subaru_police"] = lambda state, player: (state.players[player].stage_count() < _engine().STAGE_LIMIT and bool(state.players[player].deck)
                                                 and bool(state.players[1 - player].holomems()))


PLAYABLE["live_staff"] = PLAYABLE["stage_has_cheer"]


core.ARTS_TEXT_BONUS.update({
    "prev_down_50": lambda state, member, player: 50 if prev_opp_turn_down(state, player) else 0,
    "per_prev_down_40": lambda state, member, player: 40 * len(_prev_opp_turn_downs(state, player)),
    "per_subaru_20": lambda state, member, player: 20 * sum(1 for member in state.players[player].holomems() if _is_subaru(state, member)),
    "stage_subaru_20": lambda state, member, player: 20 if _stage_has_subaru(state, player) else 0,
    "per_subatomo_20": lambda state, member, player: 20 * sum(1 for card_id in member.attached if state.card(card_id).name == SUBATOMO),
    "cheers_ge_2_20": lambda state, member, player: 20 if len(_cheers(state, member)) >= 2 else 0,
})


# ================================================================ 效果資料

OPP_COLLAB_20 = ("special_damage_each", {"positions": ("collab",), "amount": 20})


# ================================================================ 大空スバル、ラムダック、通用

TORI, OSAKE = "#トリ", "#お酒"


def _has_cheer(state, player) -> bool:
    return _archive_has_f(state, player, {"type": "cheer"})


PLAYABLE.update({
    "archive_has_cheer": lambda state, player: _has_cheer(state, player) and bool(state.players[player].holomems()),  # Q554
    # hBP08-099 的兩種能力各自做不做得到（10.7.2.3.7：場面不會變就不能用）
    "tori_draw": lambda state, player: any(_cheers(state, member) for member in holomems_matching(state, player, {"tag": TORI})),
    "tori_cheer": lambda state, player: _has_cheer(state, player) and bool(holomems_matching(state, player, {"tag": TORI})),
    "holotori": lambda state, player: PLAYABLE["tori_draw"](state, player) or PLAYABLE["tori_cheer"](state, player),
    "speeding": lambda state, player: (_oshi_def(state, player).has_name(SUBARU) and _has_cheer(state, player)
                                       and _stage_cheers(state, player) < _stage_cheers(state, 1 - player)),
    "police": lambda state, player: (_oshi_def(state, player).has_name(SUBARU) and prev_opp_turn_down(state, player)
                                     and bool(state.players[1 - player].back)),
    "ramduck": lambda state, player: any(state.top_def(member).has_name(number) for member in state.players[player].holomems() for number in (WATAME, SUBARU)),
})


core.ARTS_COST["oshi_subaru_colorless_3"] = lambda state, member, player, cost: (
    _cost_minus(cost, "colorless", 3) if _oshi_def(state, player).has_name(SUBARU) else cost)


# hBP02-086 ホロスパークリング
core.OTHER_BONUS.append(lambda state, member: 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP02-086"))


def more_damage_taken(state, data: dict) -> None:
    """hBP02-086「このツールが付いている#お酒を持たないホロメンが受けるダメージ+10」：藝能、特殊傷害都算（同 Q206、Q323）。
    比軽減先算（Q733：190 先變成 200，才看「200 以上」）；沒有傷害就不加。"""
    if data["amount"] <= 0:
        return
    member = _engine().find_member(state, data["target"])
    count = sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP02-086")
    if count and OSAKE not in state.top_def(member).tags:
        data["amount"] += 10 * count


# ================================================================ 熱千めら、儒烏風亭らでん

MELA, RADEN, REGLOSS, ASOBI, CULTURE = "熱千めら", "儒烏風亭らでん", "#ReGLOSS", "#アソビ★まわり隊！", "#文化"
GIFT_MEMBER = {"type": "holomem", "keyword": "gift"}
CULTURE_SUPPORT = {"type": "support", "tag": CULTURE}


def _count_archive(state, player, wanted) -> int:
    return sum(card_matches(state.card(card_id), wanted) for card_id in state.players[player].archive)


def gifts_in_archive(state, player) -> int:
    """自分のアーカイブのギフトを持つホロメンの枚數。"""
    return _count_archive(state, player, GIFT_MEMBER)


core.gifts_in_archive = gifts_in_archive


def on_before_game(state, player: int) -> None:
    """6.2.1.12「ゲーム開始前に」：hBP10-004 把牌組頂 10 張一張一張變成ホロパワー（後放的在上面，Q777）。"""
    player_state = state.players[player]
    number = state.card_number[player_state.oshi]
    count = core._static_field(number, "stage", "before_game_holopower")
    if count:
        for _ in range(min(count, len(player_state.deck))):
            player_state.holopower.insert(0, player_state.deck.pop(0))
        _engine().log_effect_fired(state, player, f"{number}:stage", None)


def on_holopower_archived(state, player: int, cards) -> None:
    """hBP10-052「自分のターンで、このホロメンがホロパワーからアーカイブに置かれた時」：每張各自誘發。"""
    if state.turn_player != player:
        return
    for card_id in cards:
        if core._static_field(state.card_number[card_id], "gift", "on_holopower_archived"):
            _engine().add_trigger(state, player, f"{state.card_number[card_id]}:gift", None, card_id)


COND.update({
    "fourth_arts": lambda state, frame: (member := _holder(state, frame)) is not None and arts_number(state, member) == 4,
    "center_mela": lambda state, frame: (card := state.players[_player_of(frame)].center) is not None and state.top_def(card).has_name(MELA),
    "gifts_ge_3": lambda state, frame: gifts_in_archive(state, _player_of(frame)) >= 3,
    "gifts_ge_4": lambda state, frame: gifts_in_archive(state, _player_of(frame)) >= 4,
    "culture_ge_3": lambda state, frame: _count_archive(state, _player_of(frame), CULTURE_SUPPORT) >= 3,
    "culture_ge_5": lambda state, frame: _count_archive(state, _player_of(frame), CULTURE_SUPPORT) >= 5,
    "collab_regloss": lambda state, frame: (card := state.players[_player_of(frame)].collab) is not None and REGLOSS in state.top_def(card).tags,
    "holopower_ge_5": lambda state, frame: len(state.players[_player_of(frame)].holopower) >= 5,
    "used_mushroom": lambda state, frame: _engine().used_this_turn(state, ("event_tag", _player_of(frame), "#きのこ")),
    "oshi_raden": lambda state, frame: _oshi_def(state, _player_of(frame)).has_name(RADEN),
    "fewer_members": lambda state, frame: state.players[_player_of(frame)].stage_count() < state.players[1 - _player_of(frame)].stage_count(),
})


# 10.7.2.3.7：用了之後場面完全不變的支援卡不能用
PLAYABLE.update({
    "guruguru": lambda state, player: core.all_stage_tag(state, player, ASOBI) and (
        bool(state.players[player].deck) or PLAYABLE["opp_center_and_back"](state, player)),
    "shimeji": lambda state, player: _oshi_def(state, player).has_name(RADEN) and (
        bool(state.players[player].cheer_deck) or _archive_has_f(state, player, {"type": "holomem", "name": RADEN})),
    "we_are_regloss": lambda state, player: core.all_stage_tag(state, player, REGLOSS) and (bool(state.players[player].deck) or (
        state.players[player].stage_count() < state.players[1 - player].stage_count() and len(state.players[player].hand) > 1)),
    "museum": lambda state, player: _oshi_def(state, player).has_name(RADEN) and (
        bool(state.players[player].deck) or len(state.players[player].hand) > 1
        or (_count_archive(state, player, CULTURE_SUPPORT) >= 3 and bool(state.players[player].cheer_deck)
            and bool(holomems_matching(state, player, {"tag": REGLOSS})))),
    "art_museum": lambda state, player: _oshi_def(state, player).has_name(RADEN) and bool(state.players[player].deck),
})


core.HP_BONUS["culture_30"] = lambda state, member: 30 if _count_archive(
    state, state.find_holomem(member.uid)[0], CULTURE_SUPPORT) >= 3 else 0


core.ARTS_TEXT_BONUS["gifts_ge_3_50"] = lambda state, member, player: 50 if gifts_in_archive(state, player) >= 3 else 0


# hSD21-008 熱千めらの拍子木
core.OTHER_BONUS.append(lambda state, member: 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hSD21-008")
                        if member.attached and state.top_def(member).has_name(MELA) else 0)


def _cost_blessing(state, member, cost: tuple) -> tuple:
    """hSD21-001 推しスキル：這回合選到的成員，藝能需要的無色 -1。"""
    minus = sum(turn_effect["kind"] == "colorless_minus" and turn_effect["uid"] == member.uid for turn_effect in state.turn_effects)
    return tuple(_cost_minus(list(cost), "colorless", minus)) if minus else cost


core.COST_MODS.append(_cost_blessing)


# ================================================================ 天音かなた、獅白ぼたん

BOTAN, CONTROLLER, BOTAN_OSHI = "獅白ぼたん", "獅白ぼたんのアケコン", "hBP10-001"


def arts_number(state, member) -> int:
    """這位成員正在用（或接下來用）的藝能，是主人這回合的第幾個。自己的成員合計、「もう1回使う」也各算一次。
    不是自己回合的表演步驟就是 0。"""
    if state.step != "performance" or state.find_holomem(member.uid)[0] != state.turn_player:
        return 0
    now = any(frame.kind == "arts" and frame.pc > 0 and frame.data["uid"] == member.uid for frame in state.stack)
    return len(state.arts_used_uids) + (0 if now else 1)


def on_repeatable_arts(state, player: int, member, art: int, pos: str) -> None:
    """「このアーツを使った後、同じ／異なるアーツ名のアーツをもう1回使える」（5.25.1）。效果資料的 again：
    pos：位置限定；once：[ターンに1回]（Q780、Q783、Q786）；other：換成名稱不同的藝能。"""
    eid = f"{state.card_number[member.top]}:arts{art}"
    again = core._static_field(state.card_number[member.top], f"arts{art}", "again")
    if not again or pos not in again.get("pos", (pos,)):
        return
    if again.get("once"):
        key = ("arts_again", member.uid, eid)
        if _engine().used_this_turn(state, key):
            return
        _engine().mark_used(state, key)
    if again.get("other"):
        all_arts = state.top_def(member).arts
        arts = [art_index for art_index, other_art in enumerate(all_arts) if other_art.name != all_arts[art].name]
    else:
        arts = [art]
    if arts:
        _engine().add_trigger(state, player, "rule:arts_again", member.uid, None, art=art, arts=arts)


def on_dealt_by_arts(state, src_uid, target_uid) -> None:
    """「このアーツでダメージを与えた時」（hBP10-010）：對象是藝能指定的成員，傷害被別人代替承受時也一樣。"""
    frame = next((stack_frame for stack_frame in reversed(state.stack) if stack_frame.kind == "arts" and stack_frame.data["uid"] == src_uid), None)
    if frame is None or not _engine().on_stage(state, src_uid):
        return
    player, _, src = state.find_holomem(src_uid)
    eid = f"{state.card_number[src.top]}:arts{frame.data['art']}"
    if core.EFFECTS.get(eid, {}).get("dealt_ops"):
        _engine().add_trigger(state, player, eid, src_uid, src.top, v={"t": frame.data["target"]})


def guard_range(state, owner: int, data: dict) -> None:
    """hBP10-010「[センターポジション限定]…受けるダメージが30～50なら、そのダメージを受けない」：看其他增減算完之後的數字。"""
    _, pos, member = state.find_holomem(data["target"])
    number = state.card_number[member.top]
    damage_range = core._static_field(number, "gift", "arts_guard")
    if damage_range and pos == "center" and damage_range[0] <= data["amount"] <= damage_range[1]:
        data["amount"] = 0
        _engine().log_effect_fired(state, owner, f"{number}:gift", member.uid)


def oshi_down_abilities(state, side: int, src, downed) -> list[dict]:
    """推しスキル「自分の〈獅白ぼたん〉がこのターンに使った4回目のアーツで相手のホロメンをダウンさせた時に使える」（12.1.5.3）。"""
    player_state = state.players[side]
    ability = core._oshi_ability(state, side, "oshi")
    if not ability or ability.get("trigger") != "fourth_arts_down" or player_state.oshi_skill_done or len(player_state.holopower) < ability["cost"]:
        return []
    if downed.last_hit[1] != "arts" or not state.top_def(src).has_name(BOTAN) or side != state.turn_player \
            or len(state.arts_used_uids) != 4:
        return []
    return [{"player": side, "eid": f"{state.card_number[player_state.oshi]}:oshi", "uid": None, "ops": ability["ops"]}]


PLAYABLE.update({
    "two_tone": lambda state, player: bool(state.players[player].deck) and len(core.ops.one_colors(state, player)) >= 2,
    "oshi_botan": lambda state, player: _oshi_def(state, player).has_name(BOTAN),
})


core.ARTS_TEXT_BONUS.update({
    "third_arts_30": lambda state, member, player: 30 if arts_number(state, member) == 3 else 0,
    "botan_turn": lambda state, member, player: {3: 50, 4: 70}.get(arts_number(state, member), 0),
})


core.OTHER_BONUS.append(lambda state, member: 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP10-099")
                        if member.attached and state.top_def(member).has_name(BOTAN) else 0)


def _bonus_fourth_arts(state, member) -> int:
    """hBP10-001 推しステージスキル：自分の〈獅白ぼたん〉がこのターンに4回目のアーツを使う時、そのアーツ+30。"""
    owner = state.find_holomem(member.uid)[0]
    return 30 if (state.card_number[state.players[owner].oshi] == BOTAN_OSHI and state.top_def(member).has_name(BOTAN)
                  and arts_number(state, member) == 4) else 0


core.OTHER_BONUS.append(_bonus_fourth_arts)


# ================================================================ 白銀ノエル


def on_event_used(state, player: int, card) -> None:
    """用了〈牛丼〉（含當作〈牛丼〉的 hBP09-100）：記下這回合用過；hBP09-003 推しステージスキル進入待機（每回合 1 次）。"""
    if not card.has_name(GYUDON):
        return
    _engine().mark_used(state, ("gyudon", player))
    player_state = state.players[player]
    if state.card_number[player_state.oshi] == "hBP09-003" and not _engine().used_this_turn(state, ("iron_stomach", player)):
        _engine().mark_used(state, ("iron_stomach", player))
        _engine().add_trigger(state, player, "hBP09-003:stage", None, player_state.oshi)


def used_gyudon(state, player: int) -> bool:
    return _engine().used_this_turn(state, ("gyudon", player))


def baton_cost(state, member) -> tuple:
    """バトンタッチに必要なエール；hBP05-075「このターンの間、…無色エール-2」（Q471）。"""
    cost = state.top_def(member).baton_pass
    minus = sum(turn_effect["amount"] for turn_effect in state.turn_effects if turn_effect["kind"] == "baton_minus" and turn_effect["uid"] == member.uid)
    return tuple(_cost_minus(list(cost), "colorless", minus)) if minus else cost


def only_collab_targeted(state, player: int) -> bool:
    """hBP05-010「[コラボポジション限定]自分の#3期生を持つセンターホロメンがいる間、相手のホロメンのアーツは、
    自分のコラボホロメンしか対象にできない」。"""
    player_state = state.players[player]
    return bool(player_state.collab and player_state.center and state.card_number[player_state.collab.top] == "hBP05-010" and GEN3 in state.top_def(player_state.center).tags)


def fan_guard(state, data: dict) -> None:
    """hBP02-100「このファンが付いているホロメンが受けるダメージ-10」：每張都減，藝能、特殊傷害每次處理各減一次（Q246、Q256）。"""
    count = sum(1 for card_id in _engine().find_member(state, data["target"]).attached if state.card_number[card_id] == "hBP02-100")
    if count:
        data["amount"] = max(0, data["amount"] - 10 * count)


def on_opp_performance_start(state, player: int) -> None:
    """hBP10-095「次の相手のパフォーマンスステップが開始する時」：對手的表演步驟開始，player 的效果進入待機。
    hBP10-096「次の自分のパフォーマンスステップが開始する時」：1 - player 自己的，用了幾張就觸發幾次。"""
    for turn_effect in [turn_effect for turn_effect in state.turn_effects if turn_effect["kind"] == "archive_hand_later" and turn_effect["player"] == 1 - player]:
        state.turn_effects.remove(turn_effect)
        _engine().add_trigger(state, 1 - player, "hBP10-096:later", None, None)
    for turn_effect in [turn_effect for turn_effect in state.turn_effects if turn_effect["kind"] == "rest_center_later" and turn_effect["player"] == player]:
        state.turn_effects.remove(turn_effect)
        if _engine().on_stage(state, turn_effect["uid"]):
            _engine().add_trigger(state, player, "hBP10-095:later", turn_effect["uid"], None)


def _oshi_has_stage_skill(state, member) -> bool:
    oshi = _oshi_def(state, state.find_holomem(member.uid)[0])
    return any(skill.get("kind") == "stage" for skill in oshi.raw.get("oshi_skills", ()))


core.HP_BONUS["oshi_stage_20"] = lambda state, member: 20 if _oshi_has_stage_skill(state, member) else 0

core.ARTS_TEXT_BONUS.update({
    "gyudon_used_30": lambda state, member, player: 30 if used_gyudon(state, player) else 0,
    "gyudon_used_60": lambda state, member, player: 60 if used_gyudon(state, player) else 0,
    "gyudon_archive_10": lambda state, member, player: 10 * sum(state.card(card_id).has_name(GYUDON) for card_id in state.players[player].archive),
    "gen3_names_10": lambda state, member, player: 10 * len({state.top_def(member).name for member in state.players[player].holomems() if GEN3 in state.top_def(member).tags}),
    "noel_hp_200": lambda state, member, player: 200 if _oshi_def(state, player).has_name(NOEL) and _engine().max_hp_of(state, member) - member.damage >= 200 else 0,
})


def _bonus_mace(state, member) -> int:
    """hBP05-081：アーツ+10；1st以上の〈白銀ノエル〉に付いていて、エールが3枚以上ならさらに+20。"""
    count = sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP05-081")
    if not count:
        return 0
    more = state.top_def(member).has_name(NOEL) and core.levels_of(state, member) & {"first", "second"} and len(_cheers(state, member)) >= 3
    return count * (30 if more else 10)


core.OTHER_BONUS.append(_bonus_mace)

COND["own_second"] = lambda state, frame: any("second" in core.levels_of(state, member) for member in state.players[_player_of(frame)].holomems())

PLAYABLE.update({
    "own_noel": lambda state, player: any(state.top_def(member).has_name(NOEL) for member in state.players[player].holomems()),
    "weird_move": lambda state, player: _oshi_def(state, player).has_name(NOEL) and _archive_has(state, player, lambda card: card.has_name(NOEL) or card.has_name(GYUDON)),
    "big3": lambda state, player: bool(state.players[player].deck) and any(_oshi_def(state, player).has_name(number) for number in ("大空スバル", NOEL, "雪花ラミィ")),
    "chicken": lambda state, player: state.players[player].center is not None and prev_opp_turn_down(state, player),
})


# ================================================================ アユンダ・リス


GBY = frozenset(("green", "blue", "yellow"))


def _colors_on(state, hms) -> set:
    return {color for member in hms for card_id in _cheers(state, member) for color in state.card(card_id).colors}


def second_cheer_step(state, player: int) -> bool:
    """hBP10-002「[ターンに1回]自分のセンターが〈アユンダ・リス〉なら、自分のエールステップの後に、もう1回エールステップを開始する」。"""
    player_state = state.players[player]
    if state.card_number[player_state.oshi] != "hBP10-002" or _engine().used_this_turn(state, ("cool_ayunda", player)):
        return False
    if player_state.center is None or not state.top_def(player_state.center).has_name(RISU):
        return False
    _engine().mark_used(state, ("cool_ayunda", player))
    if player_state.cheer_deck:  # 畫面用：應援牌組空了就什麼都不會發生
        _engine().log_effect_fired(state, player, "hBP10-002:stage", None)
    return True


def arts_not_reduced(state, data: dict) -> bool:
    """hBP10-026「自分のエールデッキの枚数が0枚なら、このホロメンのアーツダメージは軽減されない」。"""
    src = data.get("src_uid")
    if data["kind"] != "arts" or src is None or not _engine().on_stage(state, src):
        return False
    player, _, member = state.find_holomem(src)
    return state.card_number[member.top] == "hBP10-026" and not state.players[player].cheer_deck


COND.update({
    "stage_gby": lambda state, frame: GBY <= _colors_on(state, state.players[_player_of(frame)].holomems()),  # Q816
    "self_gby": lambda state, frame: (member := _holder(state, frame)) is not None and GBY <= _colors_on(state, [member]),
    "self_has_green": lambda state, frame: (member := _holder(state, frame)) is not None and "green" in _colors_on(state, [member]),
    "self_has_yellow": lambda state, frame: (member := _holder(state, frame)) is not None and "yellow" in _colors_on(state, [member]),
    "stage_cheers_ge_10": lambda state, frame: _stage_cheers(state, _player_of(frame)) >= 10,
})

PLAYABLE.update({
    "risu_return": lambda state, player: _archive_has(state, 1 - player, lambda card: card.card_type != "cheer"),
    "risu_tool": lambda state, player: any(tools(state, member) for member in state.players[1 - player].holomems()),
    "risu_mode": lambda state, player: _oshi_def(state, player).has_name(RISU) and (PLAYABLE["risu_return"](state, player) or PLAYABLE["risu_tool"](state, player)),
    "risu_deck": lambda state, player: _oshi_def(state, player).has_name(RISU) and bool(state.players[player].deck),
})

core.ARTS_TEXT_BONUS.update({
    "self_blue_20": lambda state, member, player: 20 if "blue" in _colors_on(state, [member]) else 0,
    "self_gby_10_200": lambda state, member, player: 200 if sum(bool(GBY & set(state.card(card_id).colors)) for card_id in _cheers(state, member)) >= 10 else 0,
    "risu_id1_cheers_10": lambda state, member, player: 10 * min(10, sum(
        len(_cheers(state, member)) for member in state.players[player].holomems() if ID1 in state.top_def(member).tags)) if _oshi_def(state, player).has_name(RISU) else 0,
})

# ================================================================ 其他卡片

IROHA, BAE, LAMY_SAKE, GEN5, MUSHROOM_EVENT = (
    "風真いろは", "ハコス・ベールズ", "#ラミィのお酒", "#5期生", {"type": "support", "support_type": ("event",), "tag": "#きのこ"})


COND.update({
    "stage_iroha": lambda state, frame: bool(holomems_matching(state, _player_of(frame), {"name": IROHA})),
    "stage_bae": lambda state, frame: bool(holomems_matching(state, _player_of(frame), {"name": BAE})),
    "last_archived_not_lamy_sake": lambda state, frame: LAMY_SAKE not in state.card(state.players[_player_of(frame)].archive[-1]).tags,
})


PLAYABLE["maitake"] = lambda state, player: bool(maitake_targets(state, player))


USABLE.update({
    "raden_cheer": lambda state, player: _archive_has_f(state, player, {"type": "cheer"}) and bool(holomems_matching(state, player, {"tag": REGLOSS})),
    "raden_mushroom": lambda state, player: _archive_has_f(state, player, MUSHROOM_EVENT),
})


core.ARTS_TEXT_BONUS["subaru_ge_4_70"] = lambda state, member, player: (
    70 if sum(_is_subaru(state, member) for member in state.players[player].holomems()) >= 4 else 0)


# hBP04-102 やめなー
core.OTHER_BONUS.append(lambda state, member: 10 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP04-102"))


def back_guard(state, owner: int, data: dict) -> None:
    """hBP04-102「◆#5期生を持つ1st以上…[バックポジション限定]…相手からダメージを受けない」：藝能、特殊傷害都算，
    改由這位代替承受的也不受（Q408、Q565）。"""
    _, pos, member = state.find_holomem(data["target"])
    if (pos == "back" and data["src_player"] != owner and data["amount"] > 0 and GEN5 in state.top_def(member).tags
            and core.levels_of(state, member) & {"first", "second"}
            and any(state.card_number[card_id] == "hBP04-102" for card_id in member.attached)):
        data["amount"] = 0
        _engine().log_effect_fired(state, owner, "hBP04-102:static", member.uid)


# ================================================================ 鈴鳴つづり

TSUZURI = "鈴鳴つづり"


def _fewer_cheers(state, player) -> bool:
    """自分のステージのエールの枚数が相手より少ない。"""
    return _stage_cheers(state, player) < _stage_cheers(state, 1 - player)


def _bonus_78(state, member, player) -> int:
    cheer_count = _stage_cheers(state, 1 - player)
    return 80 if cheer_count >= 7 else 50 if cheer_count >= 5 else 0  # 「かわりに」：不會兩個都加


COND["fewer_cheers"] = lambda state, frame: _fewer_cheers(state, _player_of(frame))

USABLE["opp_cheer_deck"] = lambda state, player: bool(state.players[1 - player].cheer_deck)

PLAYABLE.update({
    "asobi_deck": lambda state, player: core.all_stage_tag(state, player, ASOBI) and (bool(state.players[player].deck) or _fewer_cheers(state, player)),
    "both_centers_2nd": lambda state, player: all(player_state.center is not None and "second" in core.levels_of(state, player_state.center)
                                                  for player_state in state.players),
})

core.ARTS_TEXT_BONUS.update({
    "fewer_cheers_20": lambda state, member, player: 20 if _fewer_cheers(state, player) else 0,
    "opp_cheers_ge_5_30": lambda state, member, player: 30 if _stage_cheers(state, 1 - player) >= 5 else 0,
    "opp_cheers_50_80": _bonus_78,
})

# hBP10-102：付在別人身上時沒有加成
core.OTHER_BONUS.append(lambda state, member: 10 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hBP10-102")
                        if state.top_def(member).has_name(TSUZURI) else 0)


def tsuzuri_guard(state, owner: int, data: dict) -> None:
    """hBP10-078（中心、對手回合、吶喊比對手少：藝能傷害 -20）；hSD03-013（中心或聯動：每次處理傷害都 -10，Q258）。"""
    if data["amount"] <= 0:
        return
    _, pos, member = state.find_holomem(data["target"])
    minus = 0
    if data["kind"] == "arts" and pos == "center" and state.turn_player != owner and state.card_number[member.top] == "hBP10-078" and _fewer_cheers(state, owner):
        minus += 20
    if pos != "back":
        minus += 10 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hSD03-013")
    data["amount"] = max(0, data["amount"] - minus)


def on_performance_end(state, player: int) -> bool:
    """hBP10-076「相手のパフォーマンスステップが終了する時」：player 的表演步驟結束，對手的ギフト進入待機。
    先攻第一回合沒有表演步驟（7.6.1），不會誘發。有誘發才回傳 True。"""
    other = 1 - player
    if not _fewer_cheers(state, other):
        return False
    found = [member for member in state.players[other].holomems() if state.card_number[member.top] == "hBP10-076"]
    for member in found:
        _engine().add_trigger(state, other, "hBP10-076:gift", member.uid, member.top)
    return bool(found)


# ================================================================ ハコス・ベールズ、ベスティア・ゼータ、#Buzzグッズ

PARKA, JACKET, MIC, V7 = "hBP08-102", "hBP06-097", "hBP07-101", "hBP01-027"


def on_buzz(state, member, number: str) -> bool:
    """「◆Buzzホロメンに付いていたら能力追加」"""
    return bool(member.attached) and state.top_def(member).buzz and any(state.card_number[card_id] == number for card_id in member.attached)


def jacket_guard(state, owner: int, member) -> bool:
    """hBP06-097「相手のメインステップの間、…HPは相手の能力で減らず、変動しない」：特殊傷害和 hBP01-001（Q536）都擋。"""
    if state.step != "main" or state.turn_player == owner or not on_buzz(state, member, JACKET):
        return False
    _engine().log_effect_fired(state, owner, f"{JACKET}:static", member.uid)
    return True


def v7_holder(state, owner: int, data: dict):
    """hBP01-027「V.7」現在能不能用：能用就回傳那位聯動成員。"""
    member = state.players[owner].collab
    if (member is None or state.card_number[member.top] != V7 or data["amount"] <= 0 or data["src_player"] == owner
            or _engine().used_this_turn(state, ("v7", member.uid)) or arts_not_reduced(state, data)):
        return None
    return member


def on_sp_used(state, player: int) -> None:
    """「自分のSP推しスキルを使った時」（hBP07-045）"""
    for pos in ("center", "collab"):
        member = getattr(state.players[player], pos)
        number = member and state.card_number[member.top]
        if number and pos in (core._static_field(number, "gift", "on_sp_used") or ()):
            _engine().add_trigger(state, player, f"{number}:gift", member.uid, member.top)


def _cost_mic(state, member, cost: tuple) -> tuple:
    return tuple(_cost_minus(list(cost), "colorless", 1)) if on_buzz(state, member, MIC) else cost


core.COST_MODS.append(_cost_mic)
core.OTHER_BONUS.append(lambda state, member: 10 * sum(1 for card_id in member.attached if state.card_number[card_id] == PARKA))
core.ATTACHED_HP_BONUS["buzz_30"] = lambda state, member: 30 if state.top_def(member).buzz else 0
core.HP_BONUS["mascot_30"] = lambda state, member: 30 if any(state.card(card_id).support_type == "mascot" for card_id in member.attached) else 0
core.ARTS_TEXT_BONUS.update({
    "per_hand_20": lambda state, member, player: 20 * len(state.players[player].hand),
    "center_id_50": lambda state, member, player: (
        50 if (center := state.players[player].center) and "#ID" in state.top_def(center).tags else 0),
})
