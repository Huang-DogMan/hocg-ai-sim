"""效果的動作（OPS）：卡片資料的 ops 清單裡寫的名字，和這些動作用到的小工具。

最基本的動作在 core.py；條號指總合規則 ver. 1.10.1，Q 編號指 data/all_qna.json。
"""

from __future__ import annotations

from ..cards import card_db
from ..state import Action
from . import core
from .core import EFFECTS, OPS, _ask, _player_of, _op_memory, _target_uid, effect_amount, card_matches, holomems_matching


def _engine():
    """engine 模組（effects.core.engine 在 engine 載入後才設好）。"""
    return core.engine


# ================================================================ 共用小工具


def _distinct(state, card_ids, pred=lambda card: True) -> list[str]:
    out = []
    for card_id in card_ids:
        number = state.card_number[card_id]
        if number not in out and pred(state.card(card_id)):
            out.append(number)
    return out


def _cheers(state, member) -> list[int]:
    return [card_id for card_id in member.attached if state.card(card_id).card_type == "cheer"]


def _holder(state, frame):
    """這個效果的成員（uid）；不在舞台上就是 None。"""
    uid = frame.data.get("uid")
    return _engine().find_member(state, uid) if uid is not None and _engine().on_stage(state, uid) else None


# ================================================================ 動作


def op_hand_reset(state, frame, params):
    """手札すべてをデッキに戻してシャッフルする。そしてデッキを n 枚引く。
    both_if_life_le：自分のライフがそれ以下なら、かわりにお互いに行う（hBP07-094）。"""
    player = _player_of(frame)
    players = [player]
    if "both_if_life_le" in params and len(state.players[player].life) <= params["both_if_life_le"]:
        players = [player, 1 - player]
    for side in players:
        player_state = state.players[side]
        player_state.deck.extend(player_state.hand)
        player_state.hand.clear()
        player_state.hand_resets += 1
        _engine()._shuffle(state, player_state.deck)
    for side in players:
        _engine()._draw(state, side, params["n"])  # Q549：牌組不夠就盡量抽
    return True


def op_hand_to_bottom_n(state, frame, params):
    """自分の手札 n 枚を好きな順でデッキの下に戻す（一次一張，依放下的順序）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("done", 0)
    while op_memory["done"] < params["n"] and player_state.hand:
        answer = _ask(state, frame, player, "to_deck_bottom", [Action("to_deck_bottom", (number,)) for number in _distinct(state, player_state.hand)],
                      remaining=params["n"] - op_memory["done"])
        if answer is None:
            return False
        card_id = _engine()._take_from_hand(state, player, answer.args[0])
        player_state.deck.append(card_id)
        _engine().remember_bottom(state, player, card_id)
        op_memory["done"] += 1
    return True


def op_archive_hand(state, frame, params):
    """手札 n 枚をアーカイブする（強制）。optional=True 時是「できる」的費用，付了 v['paid']=True。
    filter：限定哪種手牌（hBP06-043）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    frame.data["v"]["paid"] = False
    names = _distinct(state, player_state.hand, lambda card: core.card_matches(card, params.get("filter", {})))
    if not names:
        return True
    opts = [Action("choose_card", (number,)) for number in names]
    if params.get("optional"):
        opts.append(Action("skip"))
    answer = _ask(state, frame, player, "archive_hand", opts)
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    player_state.archive.append(_engine()._take_from_hand(state, player, answer.args[0]))
    frame.data["v"]["paid"] = True
    return True


def op_draw_bottom(state, frame, params):
    """デッキを下から n 枚引く（Q588：最下面那張先抽；Q730：不公開）。"""
    player_state = state.players[_player_of(frame)]
    for _ in range(params["n"]):
        if not player_state.deck:
            break
        card_id = player_state.deck.pop()
        if card_id in player_state.known_deck_bottom:
            player_state.known_deck_bottom.remove(card_id)
        player_state.hand.append(card_id)
    return True


def op_opp_draw(state, frame, params):
    _engine()._draw(state, 1 - _player_of(frame), params["n"])
    return True


def op_life_damage(state, frame, params):
    """「相手のライフ-1」：ライフダメージ +1（3.2、11.5 由規則處理送エール）。"""
    opponent = 1 - _player_of(frame) if params.get("side") == "opp" else _player_of(frame)
    state.players[opponent].life_damage += params.get("n", 1)
    return True


def op_deck_to_holopower(state, frame, params):
    """自分のデッキの上から n 枚をホロパワーにする。"""
    player_state = state.players[_player_of(frame)]
    for _ in range(params.get("n", 1)):
        if player_state.deck:
            _engine().deck_to_holopower(player_state)
    return True


def op_holopower_pick(state, frame, params):
    """自分のホロパワーを見る。その中から（條件）1枚を手札に加える。そしてホロパワーをシャッフルする。
    mandatory：「加える」是強制（hBP07-010、hBP01-031）；否則可以不選（hBP08-009）。
    secret：原文沒有「公開し」（hBP07-010），對手不知道拿了哪張；其他都要公開（hSD01-007、hBP01-031）。
    no_shuffle：原文沒有寫洗牌，順序不變（hSD01-007、hBP01-031）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    _engine().remember_seen(state, player, player_state.holopower)
    _engine().remember_holopower(state, player)
    names = _distinct(state, player_state.holopower, lambda card: core.card_matches(card, params.get("filter", {})))
    frame.data["v"]["picked"] = False
    if names:
        # 沒公開的用另一種動作，對手的紀錄才會遮掉（view.SECRET_KINDS）
        opts = [Action("take_card" if params.get("secret") else "choose_card", (number,)) for number in names]
        if not params.get("mandatory"):
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "holopower_pick", opts)
        if answer is None:
            return False
        if answer.kind != "skip":
            card_id = next(card_id for card_id in player_state.holopower if state.card_number[card_id] == answer.args[0])
            player_state.holopower.remove(card_id)
            player_state.known_holopower.remove(card_id)
            if not params.get("secret"):
                _engine().reveal(state, player, [card_id], "holo")
            player_state.hand.append(card_id)
            frame.data["v"]["picked"] = True
    if not params.get("no_shuffle"):
        _engine()._shuffle(state, player_state.holopower)
    return True


def op_if_var(state, frame, params):
    """變數為假就結束效果。"""
    if not frame.data["v"].get(params["var"]):
        frame.data["stop"] = True
    return True


def op_yes_no(state, frame, params):
    """「〜できる」「〜振れる」這類可以不做的部分：問一次，不做就結束效果。"""
    answer = _ask(state, frame, _player_of(frame), params.get("prompt", "confirm"), [Action("yes"), Action("no")])
    if answer is None:
        return False
    if answer.kind == "no":
        frame.data["stop"] = True
    return True


def op_roll(state, frame, params):
    """5.24.1：擲一顆六面骰，點數存到變數。"""
    if state.fired is not None and state.blow is None and frame.data["pc"] > 0 and frame.data["eid"].endswith(":support"):
        state.blow = _engine().scene(state)  # 畫面用：先演完前面的抽牌，再擲骰子（hBP02-084）
    roll = state.rng.randint(1, 6)
    state.dice.append(roll)
    frame.data["v"][params.get("var", "die")] = roll
    return True


def op_require_var_in(state, frame, params):
    if frame.data["v"].get(params["var"]) not in params["values"]:
        frame.data["stop"] = True
    return True


def op_heal(state, frame, params):
    """5.23.1：HP 回復＝減少受到的傷害，最低 0。"""
    uid = _target_uid(frame, params)
    if uid is not None and _engine().on_stage(state, uid):
        member = _engine().find_member(state, uid)
        amount = effect_amount(state, frame, params["amount"]) + (_gyudon_heal_bonus(state, member) if params.get("gyudon") else 0)
        before, member.damage = member.damage, max(0, member.damage - amount)
        if member.damage < before:
            on_healed(state, _player_of(frame), member)
    return True


def op_buff_turn(state, frame, params):
    """這回合的藝能修正。who：var（選到的成員）、self、front_tag（中心和聯動中有某標籤的）、name（某名字全員）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    amount = effect_amount(state, frame, params["amount"])
    if not amount:
        return True
    who = params["who"]
    if who == "front_tag":
        for member in (player_state.center, player_state.collab):
            if member and params["tag"] in state.top_def(member).tags:
                state.turn_effects.append({"kind": "arts_plus", "uid": member.uid, "amount": amount})
    elif who == "name":  # 「自分のステージの〈名稱〉全員」：這回合之後才上場的也算
        state.turn_effects.append({"kind": "arts_plus_name", "player": player, "name": params["name"], "amount": amount})
    else:
        uid = frame.data.get("uid") if who == "self" else frame.data["v"].get(who)
        if uid is not None:
            state.turn_effects.append({"kind": "arts_plus_once" if params.get("once") else "arts_plus", "uid": uid,
                                       "amount": amount})
    return True


def op_turn_effect(state, frame, params):
    """把一筆「このターンの間」的效果加到 turn_effects；uid_var 指定要記的成員。"""
    turn_effect = dict(params["effect"])
    if "uid_var" in params:
        uid = frame.data["v"].get(params["uid_var"])
        if uid is None:
            return True
        turn_effect["uid"] = uid
    turn_effect.setdefault("player", _player_of(frame))
    turn_effect.setdefault("eid", frame.data.get("eid"))
    state.turn_effects.append(turn_effect)
    return True


def op_choose_holomems(state, frame, params):
    """選 min～max 位不同的成員，存成清單。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    op_memory.setdefault("got", [])
    while len(op_memory["got"]) < params["max"]:
        cands = [member for member in holomems_matching(state, player, params["filter"], frame) if member.uid not in op_memory["got"]]
        if not cands:
            break
        opts = [Action("choose_holomem", (member.uid,)) for member in cands]
        if len(op_memory["got"]) >= params.get("min", 1):
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "choose_holomem", opts, got=len(op_memory["got"]))
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        op_memory["got"].append(answer.args[0])
    frame.data["v"][params["var"]] = list(op_memory["got"])
    return True


def op_special_damage_each(state, frame, params):
    """變數清單裡的每位成員各受特殊傷害（例如「相手のセンターホロメンとコラボホロメンに」）。"""
    op_memory = _op_memory(frame)
    if "todo" not in op_memory:
        player = _player_of(frame)
        if "positions" in params:
            opponent_state = state.players[1 - player]
            op_memory["todo"] = [member.uid for member in (getattr(opponent_state, pos) for pos in params["positions"]) if member]
        else:
            op_memory["todo"] = list(frame.data["v"].get(params["var"]) or [])
    while op_memory["todo"]:
        uid = op_memory["todo"].pop(0)
        if _engine().on_stage(state, uid):
            _engine().push(state, "damage", target=uid, amount=effect_amount(state, frame, params["amount"]), kind="special",
                           src_player=_player_of(frame), src_uid=frame.data.get("uid"))
            return False
    return True


def op_special_damage_ex(state, frame, params):
    """特殊ダメージ，可以帶旗標：no_life（hBP01-088「ダウンしても相手のライフは減らない」）、
    amount 可以是 ('target_damage',)（hBP06-053：選んだホロメンが受けているダメージと同じ數值）或 ('overkill',)。"""
    op_memory = _op_memory(frame)
    if op_memory.get("pushed"):
        return True
    uid = _target_uid(frame, params)
    if uid is None or not _engine().on_stage(state, uid):
        return True
    spec = params["amount"]
    if spec == ("target_damage",):
        amount = _engine().find_member(state, uid).damage
    elif spec == ("overkill",):
        amount = frame.data["v"].get("overkill", 0)
    else:
        amount = effect_amount(state, frame, spec)
    if amount <= 0:
        return True
    op_memory["pushed"] = True
    _engine().push(state, "damage", target=uid, amount=amount, kind="special", src_player=_player_of(frame),
                   src_uid=frame.data.get("uid"), no_life=params.get("no_life", False))
    return False


def op_compute_overkill(state, frame, params):
    """hBP07-014：這次藝能打倒的成員，傷害超過 HP 的部分（擊倒處理中，成員還在舞台上）。沒超過 at_least 就停（hBP01-014：50）。"""
    uid = frame.data.get("downed")
    excess = 0
    if uid is not None and _engine().on_stage(state, uid):
        member = _engine().find_member(state, uid)
        excess = max(0, member.damage - _engine().max_hp_of(state, member))
    frame.data["v"]["overkill"] = excess
    if excess < params.get("at_least", 1):
        frame.data["stop"] = True
    return True


def _bloom_cards_in(state, zone_card_ids, member, ignore):
    """手札（或指定的卡）中能 Bloom 到 member 的卡號。"""
    out = []
    for card_id in zone_card_ids:
        number = state.card_number[card_id]
        card = state.card(card_id)
        if number not in out and card.is_holomem and card.bloom_level in ("first", "second") \
                and _engine().can_bloom(state, member, card, ignore_turn_limits=ignore):
            out.append(number)
    return out


def op_effect_bloom(state, frame, params):
    """效果造成的 Bloom（5.14）。
    target：篩選條件（自己的成員），或 'var:名稱'
    levels：手札裡可以用的卡等級；ignore_turn_limits：這回合出場／Bloom 過也可以
    allow_first_turn：hBP07-050「この能力では最初のターンでもBloomできる」
    optional：可以不 Bloom"""
    player = _player_of(frame)
    player_state = state.players[player]
    if not params.get("allow_first_turn") and player_state.turns_taken == 1:  # 5.14.1.1、Q769
        return True
    ignore = params.get("ignore_turn_limits", False)
    tgt = params["target"]
    if isinstance(tgt, str) and tgt.startswith("var:"):
        uid = frame.data["v"].get(tgt[4:])
        cands = [_engine().find_member(state, uid)] if uid is not None and _engine().on_stage(state, uid) else []
    else:
        cands = holomems_matching(state, player, tgt, frame)
    levels = params.get("levels", ("first", "second"))
    opts = []
    for other_member in cands:
        for number in _bloom_cards_in(state, player_state.hand, other_member, ignore):
            if card_db()[number].bloom_level in levels:
                opts.append(Action("bloom", (number, other_member.uid)))
    if not opts:
        return True
    if params.get("optional", True):
        opts.append(Action("skip"))
    answer = _ask(state, frame, player, "effect_bloom", opts)
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    member = _engine().find_member(state, answer.args[1])
    _engine().do_bloom(state, player, member, _engine()._take_from_hand(state, player, answer.args[0]))
    return True


def op_bloom_from_stack(state, frame, params):
    """hBP07-056：このホロメン以外の自分の〈名稱〉1人を、このホロメンに重なっているホロメンを使ってBloomできる（Q601）。"""
    player = _player_of(frame)
    me = _holder(state, frame)
    if me is None:
        return True
    opts = []
    for member in holomems_matching(state, player, {"side": "self", "name": params["name"], "not_self": True}, frame):
        for number in _bloom_cards_in(state, core.stacked(me), member, False):
            opts.append(Action("bloom", (number, member.uid)))
    if not opts:
        return True
    answer = _ask(state, frame, player, "effect_bloom", opts + [Action("skip")])
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    card_id = next(card_id for card_id in core.stacked(me) if state.card_number[card_id] == answer.args[0])
    me.stack.remove(card_id)
    _engine().do_bloom(state, player, _engine().find_member(state, answer.args[1]), card_id)
    return True


def op_return_to_debut(state, frame, params):
    """5.15：Debutホロメンに戻す。ダメージを無くした後、Debutホロメン1枚とエールすべてを残し、他のカードすべてを手札に戻す。
    最下面不是 Debut（直接出的 1st）就什麼都不做（Q95）；只有 Debut 也會把ツール等送回手札（Q775）。"""
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        return True
    owner, _, member = state.find_holomem(uid)
    keep = member.stack[0]
    if state.card(keep).bloom_level != "debut":
        return True
    member.damage = 0
    player_state = state.players[owner]
    for card_id in member.stack[1:]:
        player_state.hand.append(card_id)
    member.stack = [keep]
    for card_id in [card_id for card_id in member.attached if state.card(card_id).card_type != "cheer"]:
        member.attached.remove(card_id)
        player_state.hand.append(card_id)
    return True


def op_move_cheers(state, frame, params):
    """付け替える（5.17.4）。
    src：'self'（這位成員）、'stage'（自己舞台上任一位）、'var:名稱'
    dst：篩選條件
    n：張數；optional：可以不做（「付け替えられる」）；up_to：搬了幾張之後隨時可以停（「1～3枚」）
    min：至少要搬幾張；distinct：同一張不能搬兩次（「1～2枚を選び」）"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    op_memory.setdefault("moved", 0)
    count = params.get("n", 1)
    src = params["src"]
    while op_memory["moved"] < count:
        if src == "self":
            holders = [member for member in [_holder(state, frame)] if member]
        elif src.startswith("var:"):
            uid = frame.data["v"].get(src[4:]) if src != "var:downed" else frame.data.get("downed")
            holders = [_engine().find_member(state, uid)] if uid is not None and _engine().on_stage(state, uid) else []
        else:
            holders = state.players[player].holomems()
        pairs = []
        for member in holders:
            names = _distinct(state, [card_id for card_id in _cheers(state, member) if card_id not in op_memory.get("cids", ())])
            if not names:
                continue
            targets = holomems_matching(state, player, params["dst"], frame)
            targets = [target for target in targets if target.uid != member.uid]
            if op_memory.get("dst") is not None:
                targets = [target for target in targets if target.uid == op_memory["dst"]]
            for number in names:
                for target in targets:
                    pairs.append(Action("move_cheer", (member.uid, number, target.uid)))
        if not pairs:
            break
        if params.get("optional") and (op_memory["moved"] == 0 or params.get("up_to")) and op_memory["moved"] >= params.get("min", 0):
            pairs.append(Action("skip"))
        answer = _ask(state, frame, player, "move_cheer", pairs, moved=op_memory["moved"])
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        member = _engine().find_member(state, answer.args[0])
        card_id = next(card_id for card_id in _cheers(state, member) if state.card_number[card_id] == answer.args[1] and card_id not in op_memory.get("cids", ()))
        if params.get("distinct"):
            op_memory.setdefault("cids", []).append(card_id)
        member.attached.remove(card_id)
        _engine().find_member(state, answer.args[2]).attached.append(card_id)
        op_memory["moved"] += 1
        if params.get("same_dst"):
            op_memory["dst"] = answer.args[2]
    frame.data["v"]["moved"] = op_memory["moved"]
    return True


def op_cheer_search(state, frame, params):
    """自分のエールデッキから、（顏色條件）エール n 枚を公開し、（對象）に送る。そしてエールデッキをシャッフルする。
    colors：可選的顏色；color_of：用變數成員的顏色（Q224：選紅色成員可以把紅エール送給藍色成員）。
    to：篩選條件；each_once：每次送給不同的成員（割り振って送る）；min/max 張數。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("sent", [])
    colors = params.get("colors")
    if "color_of" in params:
        uid = frame.data["v"].get(params["color_of"])
        colors = list(state.top_def(_engine().find_member(state, uid)).colors) if uid is not None and _engine().on_stage(state, uid) else []
    while len(op_memory["sent"]) < params.get("max", 1):
        names = _distinct(state, player_state.cheer_deck, lambda card: card.card_type == "cheer" and (
            colors is None or any(color in colors for color in card.colors)))
        if isinstance(params["to"], str):  # "var:名稱"：送給選好的成員
            uid = frame.data["v"].get(params["to"][4:])
            targets = [_engine().find_member(state, uid)] if uid is not None and _engine().on_stage(state, uid) else []
        else:
            targets = holomems_matching(state, player, params["to"], frame)
        if params.get("each_once"):
            targets = [member for member in targets if member.uid not in op_memory["sent"]]
        if not names or not targets:
            break
        opts = [Action("cheer_to", (number, member.uid)) for number in names for member in targets]
        opts.append(Action("skip"))  # 10.7.2.3.5：非公開領域可以不選
        answer = _ask(state, frame, player, "cheer_search", opts, sent=len(op_memory["sent"]))
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.cheer_deck if state.card_number[card_id] == answer.args[0])
        player_state.cheer_deck.remove(card_id)
        _engine().find_member(state, answer.args[1]).attached.append(card_id)
        op_memory["sent"].append(answer.args[1])
    _engine()._shuffle(state, player_state.cheer_deck)
    return True


def op_archive_cheers_to_each(state, frame, params):
    """自分のアーカイブの（顏色）エールを、選んだ成員 1～3 人に1枚ずつ送る（hBP08-054）。
    repeat：「割り振って送る」，同一位可以收好幾張（hBP01-008，Q42）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("done", [])
    while len(op_memory["done"]) < params["max"]:
        names = _distinct(state, player_state.archive, lambda card: card.card_type == "cheer" and (
            "color" not in params or params["color"] in card.colors))
        targets = [member for member in holomems_matching(state, player, params["to"], frame) if params.get("repeat") or member.uid not in op_memory["done"]]
        if not names or not targets:
            break
        opts = [Action("cheer_to", (number, member.uid)) for number in names for member in targets]
        if len(op_memory["done"]) >= params.get("min", 1):
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "cheer_from_archive", opts, sent=len(op_memory["done"]))
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        _engine().find_member(state, answer.args[1]).attached.append(card_id)
        op_memory["done"].append(answer.args[1])
    return True


def op_archive_self_cheers(state, frame, params):
    """このホロメンの（顏色）エール n 枚をアーカイブできる（費用）。付了 v['paid']=True。"""
    me = _holder(state, frame)
    frame.data["v"]["paid"] = False
    if me is None:
        return True
    want = params.get("colors") or ((params["color"],) if "color" in params else None)
    pool = [card_id for card_id in _cheers(state, me) if want is None or set(want) & set(state.card(card_id).colors)]
    if len(pool) < params["n"]:
        return True
    # 同色エール可以互換；顏色混合時讓玩家選組合
    from itertools import combinations
    combos = sorted({tuple(sorted(state.card_number[card_id] for card_id in combo)) for combo in combinations(pool, params["n"])})
    opts = [Action("pay_cheers", (combo,)) for combo in combos] + [Action("skip")]
    answer = _ask(state, frame, _player_of(frame), "pay_cost", opts, what="self_cheers")
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    for number in answer.args[0]:
        card_id = next(card_id for card_id in _cheers(state, me) if state.card_number[card_id] == number)
        me.attached.remove(card_id)
        state.players[_player_of(frame)].archive.append(card_id)
    frame.data["v"]["paid"] = True
    return True


def op_archive_holopower(state, frame, params):
    """自分のホロパワーの上から n 枚をアーカイブできる（費用）。"""
    player_state = state.players[_player_of(frame)]
    frame.data["v"]["paid"] = False
    if len(player_state.holopower) < params["n"]:
        return True
    answer = _ask(state, frame, _player_of(frame), "pay_cost", [Action("yes"), Action("no")], what="holopower", n=params["n"])
    if answer is None:
        return False
    if answer.kind == "yes":
        _engine().archive_holopower(state, _player_of(frame), params["n"])
        frame.data["v"]["paid"] = True
    return True


def op_reveal_hand_to_bottom(state, frame, params):
    """自分の手札の（條件）1枚を公開し、デッキの下に戻せる（費用）。
    mandatory：「戻さなければ使えない」；names_var：把放回去那張的卡名存起來。"""
    player = _player_of(frame)
    player_state = state.players[player]
    frame.data["v"]["paid"] = False
    names = _distinct(state, player_state.hand, lambda card: core.card_matches(card, params["filter"]))
    if not names:
        return True
    opts = [Action("pay", (number,)) for number in names] + ([] if params.get("mandatory") else [Action("skip")])
    answer = _ask(state, frame, player, "pay_cost", opts, what="reveal_hand")
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    card_id = _engine()._take_from_hand(state, player, answer.args[0])
    player_state.deck.append(card_id)
    _engine().remember_bottom(state, player, card_id)
    _engine().reveal(state, player, [card_id], "hand")  # 公開
    if "names_var" in params:
        frame.data["v"][params["names_var"]] = list(state.card(card_id).names)
    frame.data["v"]["paid"] = True
    return True


def op_search_attach(state, frame, params):
    """自分のデッキから、（條件）1枚を（公開し、）自分の（篩選條件的成員）に付ける。そしてデッキをシャッフルする。"""
    player = _player_of(frame)
    player_state = state.players[player]
    _engine().remember_holopower(state, player)
    holders = holomems_matching(state, player, params["to"], frame)
    opts = []
    for number in _distinct(state, player_state.deck, lambda card: core.card_matches(card, params["filter"])):
        for other_member in holders:
            if core.can_attach(state, other_member, number):
                opts.append(Action("attach", (number, other_member.uid)))
    if opts:
        answer = _ask(state, frame, player, "search_attach", opts + [Action("skip")])
        if answer is None:
            return False
        if answer.kind == "attach":
            card_id = next(card_id for card_id in player_state.deck if state.card_number[card_id] == answer.args[0])
            player_state.deck.remove(card_id)
            member = _engine().find_member(state, answer.args[1])
            member.attached.append(card_id)
            core.on_attached(state, player, member, card_id)
    _engine()._shuffle(state, player_state.deck)
    return True


def op_search_to_stage_each(state, frame, params):
    """自分のデッキから、[A と B] 1枚ずつをステージに出す（hBP09-091，Q734：直接出 1st）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("i", 0)
    _engine().remember_holopower(state, player)  # 舞台滿了放不下，照樣看得到牌組（Q492）
    while op_memory["i"] < len(params["filters"]):
        wanted = params["filters"][op_memory["i"]]
        names = _distinct(state, player_state.deck, lambda card: core.card_matches(card, wanted)) if player_state.stage_count() < _engine().STAGE_LIMIT else []
        if names:
            answer = _ask(state, frame, player, "search_deck", [Action("choose_card", (number,)) for number in names] + [Action("skip")])
            if answer is None:
                return False
            if answer.kind == "choose_card":
                card_id = next(card_id for card_id in player_state.deck if state.card_number[card_id] == answer.args[0])
                player_state.deck.remove(card_id)
                _engine().enter_stage(state, player, card_id)
        op_memory["i"] += 1
    _engine()._shuffle(state, player_state.deck)
    return True


def op_opp_cheer_to_bottom(state, frame, params):
    """相手のステージのエール1枚をエールデッキの下に戻す（選ぶのは使用者）。"""
    player = _player_of(frame)
    opponent_state = state.players[1 - player]
    opts = [Action("choose_cheer_on", (member.uid, number)) for member in opponent_state.holomems() for number in _distinct(state, _cheers(state, member))]
    if not opts:
        return True
    answer = _ask(state, frame, player, "opp_cheer", opts)
    if answer is None:
        return False
    member = _engine().find_member(state, answer.args[0])
    card_id = next(card_id for card_id in _cheers(state, member) if state.card_number[card_id] == answer.args[1])
    member.attached.remove(card_id)
    opponent_state.cheer_deck.append(card_id)
    _engine().note_placed(state, 1 - player, card_id, "bottom")
    return True


def op_frontier(state, frame, params):
    """hBP07-100：自分のアーカイブの〈AZKi〉1枚を手札に戻す。その後、アーカイブの〈フロンティアスピリット〉1枚につき、
    自分のアーカイブのエール1枚を自分の〈AZKi〉1人に送る（處理中這張卡還不在存檔區，同 Q744 的道理）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if not op_memory.get("returned"):
        names = _distinct(state, player_state.archive, lambda card: card.is_holomem and card.has_name("AZKi"))
        if names:
            answer = _ask(state, frame, player, "archive_to_hand", [Action("choose_card", (number,)) for number in names])
            if answer is None:
                return False
            card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
            player_state.archive.remove(card_id)
            player_state.hand.append(card_id)
        op_memory["returned"] = True
        op_memory["left"] = sum(1 for card_id in player_state.archive if state.card_number[card_id] == "hBP07-100")
    if op_memory["left"] <= 0:
        return True
    if op_memory.get("to") is None:
        azkis = holomems_matching(state, player, {"side": "self", "name": "AZKi"})
        if not azkis:
            return True
        answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in azkis])
        if answer is None:
            return False
        op_memory["to"] = answer.args[0]
    while op_memory["left"] > 0:
        names = _distinct(state, player_state.archive, lambda card: card.card_type == "cheer")
        if not names or not _engine().on_stage(state, op_memory["to"]):
            break
        answer = _ask(state, frame, player, "choose_cheer", [Action("choose_card", (number,)) for number in names], left=op_memory["left"])
        if answer is None:
            return False
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        _engine().find_member(state, op_memory["to"]).attached.append(card_id)
        op_memory["left"] -= 1
    return True


def op_pay_oshi_optional(state, frame, params):
    """12.1.5.3：「〜した時に使える」推しスキル。要用就付ホロパワー並算一次；不用就不算次數。"""
    player = _player_of(frame)
    player_state = state.players[player]
    ability = EFFECTS[frame.data["eid"]]
    if player_state.oshi_skill_done or len(player_state.holopower) < ability["cost"]:
        frame.data["stop"] = True
        return True
    answer = _ask(state, frame, player, "use_oshi_skill", [Action("yes"), Action("no")])
    if answer is None:
        return False
    if answer.kind == "no":
        frame.data["stop"] = True
        return True
    _engine().archive_holopower(state, player, ability["cost"])
    player_state.oshi_skill_done = True
    return True


def op_arts_again(state, frame, params):
    """5.25.1：同じアーツをもう1回使える。重新確認 9.2.1（9.2.1.5 除外）；對象重新選。"""
    player = _player_of(frame)
    me = _holder(state, frame)
    if me is None:
        return True
    pos = state.find_holomem(me.uid)[1]
    if pos not in ("center", "collab") or me.rested or state.step != "performance":
        return True
    opts = []
    for art in frame.data.get("arts") or [frame.data["art"]]:  # arts：「異なるアーツ名のアーツをもう1回」可以用哪幾個
        if not _engine()._can_pay(core.arts_cost(state, me, art), _engine()._cheer_colors(state, me)):
            continue
        opts += [Action("arts", (me.uid, art, target.uid)) for target in core.arts_targets(state, player, me, art)]
    if not opts:
        return True
    opts.append(Action("skip"))
    answer = _ask(state, frame, player, "arts_again", opts)
    if answer is None:
        return False
    if answer.kind == "arts":
        _engine().push(state, "arts", uid=me.uid, art=answer.args[1], target=answer.args[2], again=True)
        frame.data["pc"] += 1  # 這個動作做完了；下一次回到這個效果時直接結束
        frame.data.pop("os", None)
        return False
    return True


def op_extra_turn(state, frame, params):
    state.players[_player_of(frame)].extra_turn = True  # 5.26
    return True


OPS.update({
    "hand_reset": op_hand_reset,
    "hand_to_bottom_n": op_hand_to_bottom_n,
    "archive_hand": op_archive_hand,
    "draw_bottom": op_draw_bottom,
    "opp_draw": op_opp_draw,
    "life_damage": op_life_damage,
    "deck_to_holopower": op_deck_to_holopower,
    "holopower_pick": op_holopower_pick,
    "if_var": op_if_var,
    "yes_no": op_yes_no,
    "roll": op_roll,
    "require_var_in": op_require_var_in,
    "heal": op_heal,
    "buff_turn": op_buff_turn,
    "turn_effect": op_turn_effect,
    "choose_holomems": op_choose_holomems,
    "special_damage_each": op_special_damage_each,
    "special_damage_ex": op_special_damage_ex,
    "compute_overkill": op_compute_overkill,
    "effect_bloom": op_effect_bloom,
    "bloom_from_stack": op_bloom_from_stack,
    "return_to_debut": op_return_to_debut,
    "move_cheers": op_move_cheers,
    "cheer_search": op_cheer_search,
    "archive_cheers_to_each": op_archive_cheers_to_each,
    "archive_self_cheers": op_archive_self_cheers,
    "archive_holopower": op_archive_holopower,
    "reveal_hand_to_bottom": op_reveal_hand_to_bottom,
    "search_attach": op_search_attach,
    "search_to_stage_each": op_search_to_stage_each,
    "opp_cheer_to_bottom": op_opp_cheer_to_bottom,
    "frontier": op_frontier,
    "pay_oshi_optional": op_pay_oshi_optional,
    "arts_again": op_arts_again,
    "extra_turn": op_extra_turn,
})


def op_once(state, frame, params):
    """「自分の〈X〉はターンに1回しか使えない」：同名能力這回合用過就結束（Q560：強制發揮也算用過）。"""
    key = ("once_name", frame.data["player"], frame.data["eid"])
    if _engine().used_this_turn(state, key):
        frame.data["stop"] = True
    else:
        _engine().mark_used(state, key)
    return True


def op_count_distinct_names(state, frame, params):
    """自分のステージの異なるカード名の（標籤）ホロメンの人數（Q602：一人只算一個名字）。"""
    player_state = state.players[_player_of(frame)]
    frame.data["v"][params["var"]] = len({state.top_def(member).name for member in player_state.holomems() if params["tag"] in state.top_def(member).tags})
    return True


def op_buff_group(state, frame, params):
    """「このターンの間、自分の（條件）全員のアーツ+X」：對象是現在舞台上的成員（10.10.2：之後才上舞台的不算），
    名稱、標籤、位置在使用藝能時再檢查。"""
    player = _player_of(frame)
    state.turn_effects.append({"kind": "arts_plus_group", "player": player, "amount": core.effect_amount(state, frame, params["amount"]),
                               "uids": [member.uid for member in state.players[player].holomems()],
                               "name": params.get("name"), "tag": params.get("tag"), "pos": params.get("pos")})
    return True


OPS.update({"once": op_once, "count_distinct_names": op_count_distinct_names, "buff_group": op_buff_group})


# ================================================================ 動作


def op_pay_holopower(state, frame, params):
    """「ホロパワー n 枚をアーカイブしなければ使えない」：追加費用（10.7.2.4.1），PLAYABLE 已確認付得起。"""
    _engine().archive_holopower(state, _player_of(frame), params["n"])
    return True


def op_search_oshi_color(state, frame, params):
    """自分の推しホロメンと同色の（條件）1枚（Q340：多色的卡有一色相同就可以）。"""
    colors = state.card(state.players[_player_of(frame)].oshi).colors
    return OPS["search_deck"](state, frame, {**params, "filter": {**params["filter"], "colors": colors}})


def op_search_same_name(state, frame, params):
    """剛才公開放回牌組的成員（v[name_of]）同名的卡。"""
    names = frame.data["v"].get(params["name_of"])  # 前一張沒拿（hBP06-085）就不限名字
    return OPS["search_deck"](state, frame, {**params, "filter": {**params["filter"], **({"names": names} if names else {})}})


def op_swap_own_center_back(state, frame, params):
    """自分のセンターホロメンとお休みしていないバックホロメン1人を交代させる（不是交棒，8.7 的次數不變）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    cands = [member for member in player_state.back if not member.rested]
    if not player_state.center or not cands:
        return True
    answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in cands])
    if answer is None:
        return False
    member = _engine().find_member(state, answer.args[0])
    index = player_state.back.index(member)
    player_state.back[index], player_state.center = player_state.center, member
    return True


def op_hand_to_holopower(state, frame, params):
    """自分の手札1枚をホロパワーにする（放在最上面；非公開，對手看不到是哪張）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    if not player_state.hand:
        return True
    answer = _ask(state, frame, player, "to_holopower", [Action("to_holopower", (number,)) for number in _distinct(state, player_state.hand)])
    if answer is None:
        return False
    card_id = _engine()._take_from_hand(state, player, answer.args[0])
    player_state.holopower.insert(0, card_id)
    player_state.known_holopower.append(card_id)
    return True


def op_archive_to_deck_bottom(state, frame, params):
    """自分のアーカイブの（條件）min～max 枚を好きな順でデッキの下に戻す。張數存到 var。
    選哪幾張是公開的；同時離開存檔區，順序只有自己知道（4.1.5.1），所以選完才排。舊紀錄是選一張放一張。"""
    player = _player_of(frame)
    player_state = state.players[player]
    variables = frame.data["v"]
    variables.setdefault(params["var"], 0)
    op_memory = _op_memory(frame)
    looked = op_memory.setdefault("looked", [])
    while not op_memory.get("picked") and variables[params["var"]] < params["max"]:
        names = _distinct(state, player_state.archive, lambda card: core.card_matches(card, params["filter"]))
        if not names:
            break
        opts = [Action("choose_card", (number,)) for number in names]
        if variables[params["var"]] >= params["min"]:
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "archive_to_deck_bottom", opts, returned=variables[params["var"]])
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        if state.old_record:
            player_state.deck.append(card_id)
            _engine().remember_bottom(state, player, card_id)
        else:
            looked.append(card_id)
        variables[params["var"]] += 1
    op_memory["picked"] = True
    while looked:
        card_id = looked[0]
        if variables[params["var"]] > 1:  # 只有 1 張不用排
            answer = _ask(state, frame, player, "to_deck_bottom", [Action("to_deck_bottom", (number,)) for number in _distinct(state, looked)],
                          remaining=len(looked))
            if answer is None:
                return False
            card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        player_state.deck.append(card_id)
        _engine().remember_bottom(state, player, card_id)
    return True


def op_attach_from_archive(state, frame, params):
    """自分のアーカイブの（條件）1枚をこのホロメンに付けられる（5.17.3 的上限照算）。mandatory：「付ける」不能不做。"""
    player = _player_of(frame)
    player_state = state.players[player]
    me = _holder(state, frame)
    if me is None:
        return True
    names = [number for number in _distinct(state, player_state.archive, lambda card: core.card_matches(card, params["filter"])) if core.can_attach(state, me, number)]
    if not names:
        return True
    opts = [Action("attach", (number, me.uid)) for number in names] + ([] if params.get("mandatory") else [Action("skip")])
    answer = _ask(state, frame, player, "archive_attach", opts)
    if answer is None:
        return False
    if answer.kind == "attach":
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        me.attached.append(card_id)
        core.on_attached(state, player, me, card_id)
    return True


def op_count_back(state, frame, params):
    frame.data["v"][params["var"]] = len(state.players[_player_of(frame)].back)
    return True


def op_buff_workout(state, frame, params):
    """hBP06-094：アーツ+20；選的是 Buzz 或 2nd 時，かわりに +50。"""
    uid = frame.data["v"].get(params["var"])
    if uid is not None:
        member = _engine().find_member(state, uid)
        big = state.top_def(member).buzz or "second" in core.levels_of(state, member)
        state.turn_effects.append({"kind": "arts_plus", "uid": uid, "amount": 50 if big else 20})
    return True


OPS.update({
    "pay_holopower": op_pay_holopower,
    "search_oshi_color": op_search_oshi_color,
    "search_same_name": op_search_same_name,
    "swap_own_center_back": op_swap_own_center_back,
    "hand_to_holopower": op_hand_to_holopower,
    "archive_to_deck_bottom": op_archive_to_deck_bottom,
    "attach_from_archive": op_attach_from_archive,
    "count_back": op_count_back,
    "buff_workout": op_buff_workout,
})


AKI, LAPLUS = "アキ・ローゼンタール", "ラプラス・ダークネス"


# ================================================================ 動作


def op_when(state, frame, params):
    """變數的值在 values 裡才執行 op（「3か5か6の時…2か4の時…」這種分岔）；不在就跳過，效果繼續往下。"""
    if frame.data["v"].get(params["var"]) not in params["values"]:
        return True
    name, args = params["op"]
    return OPS[name](state, frame, args)


def op_collab_to_back(state, frame, params):
    """このホロメンをバックポジションに移動できる（Q8：休息狀態不變；Q9：這回合的聯動次數已經用掉）。"""
    me = _holder(state, frame)
    player_state = state.players[_player_of(frame)]
    if me is None or player_state.collab is not me:
        return True
    answer = _ask(state, frame, _player_of(frame), "move_to_back", [Action("yes"), Action("no")])
    if answer is None:
        return False
    if answer.kind == "yes":
        player_state.collab = None
        player_state.back.append(me)
    return True


def op_if_on_stage(state, frame, params):
    """變數記的成員已經不在舞台上（例如被藝能擊倒），就不用問，直接結束。"""
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        frame.data["stop"] = True
    return True


OPS.update({"when": op_when, "collab_to_back": op_collab_to_back, "if_on_stage": op_if_on_stage})


def on_healed(state, healer: int, member) -> None:
    """「自分の能力で、このホロメンが回復した時」（石の斧；[ターンに1回] 每張各算）。"""
    owner = state.find_holomem(member.uid)[0]
    top = state.top_def(member)
    if healer != owner or not top.has_name(AKI) or top.bloom_level not in ("first", "second"):
        return
    for card_id in member.attached:
        if state.card_number[card_id] == "hBP01-114" and not _engine().used_this_turn(state, ("axe", card_id)):
            _engine().mark_used(state, ("axe", card_id))
            _engine().add_trigger(state, owner, "hBP01-114:healed", member.uid, card_id)


KAELA, ARMS, ID3 = "カエラ・コヴァルスキア", "#カエラ'sアームズ", "#ID3期生"


# ================================================================ ツール


TOOLS = frozenset(number for number, card in core.card_db().items() if card.support_type == "tool")


def tools(state, member) -> list[int]:
    num = state.card_number
    return [card_id for card_id in member.attached if num[card_id] in TOOLS]


def arms(state, member) -> list[int]:
    """付著的、有 #カエラ'sアームズ 的ツール。"""
    return [card_id for card_id in tools(state, member) if ARMS in state.card(card_id).tags]


def _archive_tool(state, player, answer) -> None:
    member = _engine().find_member(state, answer.args[0])
    card_id = next(card_id for card_id in tools(state, member) if state.card_number[card_id] == answer.args[1])
    member.attached.remove(card_id)
    state.players[player].archive.append(card_id)


# ================================================================ 動作


def op_archive_arms(state, frame, params):
    """自分のステージの#カエラ'sアームズを持つツール n 枚をアーカイブする（Q708：不夠就有幾張存幾張）。實際張數存到 var。"""
    player = _player_of(frame)
    variables = frame.data["v"]
    variables.setdefault(params["var"], 0)
    while variables[params["var"]] < params["n"]:
        opts = [Action("pay", (member.uid, number)) for member in state.players[player].holomems() for number in _distinct(state, arms(state, member))]
        if not opts:
            break
        answer = _ask(state, frame, player, "archive_tool", opts)
        if answer is None:
            return False
        _archive_tool(state, player, answer)
        variables[params["var"]] += 1
    return True


def op_archive_to_deck(state, frame, params):
    """自分のアーカイブの（條件）min～max 枚をデッキに戻してシャッフルする（Q606：0 張時只洗牌）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = core._op_memory(frame)
    op_memory.setdefault("n", 0)
    while op_memory["n"] < params["max"]:
        names = _distinct(state, player_state.archive, lambda card: card_matches(card, params["filter"]))
        if not names:
            break
        opts = [Action("choose_card", (number,)) for number in names]
        if op_memory["n"] >= params["min"]:
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "archive_to_deck", opts, returned=op_memory["n"])
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        player_state.deck.append(card_id)
        op_memory["n"] += 1
    _engine()._shuffle(state, player_state.deck)
    return True


OPS.update({"archive_arms": op_archive_arms, "archive_to_deck": op_archive_to_deck})


MIO, GAMERS, STONE_AXE = "大神ミオ", "#ゲーマーズ", "石の斧"


# ================================================================ 動作


def _put_top(state, player, card_id, position: int = 0) -> None:
    """放回牌組最上面（at：上面已經放了幾張）。自己記得位置。"""
    state.players[player].deck.insert(position, card_id)
    _engine().remember_top(state, player, card_id)


def _order_to_top(state, frame, zone, count) -> bool:
    """zone 的 count 張「好きな順でデッキの上に戻す」：一次選一張，先選的在上面。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    op_memory.setdefault("placed", 0)
    while op_memory["placed"] < count and zone:
        answer = _ask(state, frame, player, "to_deck_top", [Action("to_deck_top", (number,)) for number in _distinct(state, zone)],
                      placed=op_memory["placed"], total=count)
        if answer is None:
            return False
        card_id = next(card_id for card_id in zone if state.card_number[card_id] == answer.args[0])
        zone.remove(card_id)
        _put_top(state, player, card_id, op_memory["placed"])
        op_memory["placed"] += 1
    return True


def op_look_take(state, frame, params):
    """自分のデッキの上から n 枚を見る。その中から take 枚を手札に加える（強制，Q582、Q583；不公開）。
    そして残ったカードを好きな順でデッキの上に戻す。
    reveal：「公開する」，對手也看到；公開的支援卡張數存到 var（hBP07-098）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if "looked" not in op_memory:
        op_memory["looked"] = player_state.deck[:params["n"]]
        op_memory["look"], op_memory["open"] = "deck", bool(params.get("reveal"))  # 只給畫面用（replay_view._looking）
        del player_state.deck[:params["n"]]
        _engine().remember_seen(state, player, op_memory["looked"])
        if params.get("reveal"):
            _engine().reveal(state, player, op_memory["looked"], "deck")
            frame.data["v"][params["var"]] = sum(state.card(card_id).card_type == "support" for card_id in op_memory["looked"])
        op_memory["taken"] = 0
        op_memory["rest"] = None
    looked = op_memory["looked"]
    while op_memory["taken"] < params.get("take", 0) and looked:
        answer = _ask(state, frame, player, "look_take", [Action("take_card", (number,)) for number in _distinct(state, looked)],
                      taken=op_memory["taken"], total=params["take"])
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        player_state.hand.append(card_id)
        op_memory["taken"] += 1
    if op_memory["rest"] is None:
        op_memory["rest"] = len(looked)
    return _order_to_top(state, frame, looked, op_memory["rest"])


def op_hand_to_top(state, frame, params):
    """手札 n 枚を好きな順でデッキの上に戻す（手牌不夠就有幾張放幾張，1.3.2）。"""
    return _order_to_top(state, frame, state.players[_player_of(frame)].hand, params["n"])


def op_mill_top(state, frame, params):
    """自分のデッキの上から n 枚をアーカイブできる。有做的話 v['paid']=True，支援卡張數存到 v['supports']。
    不夠 n 張就不能做（費用要付得出全部，同 Q772）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    variables = frame.data["v"]
    variables["paid"], variables["supports"] = False, 0
    if len(player_state.deck) < params["n"]:
        return True
    answer = _ask(state, frame, player, "mill_top", [Action("yes"), Action("no")], n=params["n"])
    if answer is None:
        return False
    if answer.kind == "yes":
        cards = player_state.deck[:params["n"]]
        del player_state.deck[:params["n"]]
        player_state.archive.extend(cards)
        variables["paid"], variables["supports"] = True, sum(state.card(card_id).card_type == "support" for card_id in cards)
    return True


def op_reveal_hand_to_top(state, frame, params):
    """自分の手札の（條件）1枚を公開し、デッキの上に戻せる（費用）。付了 v['paid']=True。"""
    player = _player_of(frame)
    player_state = state.players[player]
    frame.data["v"]["paid"] = False
    names = _distinct(state, player_state.hand, lambda card: card_matches(card, params["filter"]))
    if not names:
        return True
    answer = _ask(state, frame, player, "pay_cost", [Action("pay", (number,)) for number in names] + [Action("skip")], what="reveal_hand_top")
    if answer is None:
        return False
    if answer.kind == "pay":
        card_id = _engine()._take_from_hand(state, player, answer.args[0])
        _engine().reveal(state, player, [card_id], "hand")
        _put_top(state, player, card_id)
        frame.data["v"]["paid"] = True
    return True


def op_archive_to_top(state, frame, params):
    """自分のアーカイブの（條件）合計 n 枚を好きな順でデッキの上に戻せる（費用；不夠 n 張不能付，Q772）。
    選哪幾張是公開的，順序只有自己知道（4.1.5.1），所以選完才排。舊紀錄是選一張放一張。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("n", 0)
    looked = op_memory.setdefault("looked", [])
    frame.data["v"]["paid"] = False
    if op_memory["n"] == 0 and sum(card_matches(state.card(card_id), params["filter"]) for card_id in player_state.archive) < params["n"]:
        return True
    while op_memory["n"] < params["n"]:
        opts = [Action("choose_card", (number,)) for number in _distinct(state, player_state.archive, lambda card: card_matches(card, params["filter"]))]
        if op_memory["n"] == 0:
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "archive_to_deck_top", opts, placed=op_memory["n"], total=params["n"])
        if answer is None:
            return False
        if answer.kind == "skip":
            return True
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        if state.old_record:
            _put_top(state, player, card_id, op_memory["n"])
        else:
            looked.append(card_id)
        op_memory["n"] += 1
    if not state.old_record and not _order_to_top(state, frame, looked, params["n"]):
        return False
    frame.data["v"]["paid"] = True
    return True


def op_hat_to_top(state, frame, params):
    """このホロメンに付いている〈ハトタウロス〉1枚をデッキの上に戻せる（費用）。"""
    player = _player_of(frame)
    me, card_id = _holder(state, frame), frame.data["src"]
    frame.data["v"]["paid"] = False
    if me is None or card_id not in me.attached:
        return True
    answer = _ask(state, frame, player, "pay_cost", [Action("yes"), Action("no")], what="hat_to_top", holder=me.uid)
    if answer is None:
        return False
    if answer.kind == "yes":
        me.attached.remove(card_id)
        _put_top(state, player, card_id)
        frame.data["v"]["paid"] = True
    return True


def op_choose_color_member(state, frame, params):
    """選一位成員，只為了決定顏色（hBP02-026）：顏色相同的選誰都一樣，所以每種顏色只列一位。"""
    player = _player_of(frame)
    by_color: dict = {}
    for member in core.holomems_matching(state, player, params["filter"], frame):
        by_color.setdefault(state.top_def(member).colors, member.uid)
    frame.data["v"][params["var"]] = None
    if by_color:
        answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (uid,)) for uid in by_color.values()])
        if answer is None:
            return False
        frame.data["v"][params["var"]] = answer.args[0]
    return True


def op_heal_all(state, frame, params):
    """自分のホロメン全員のHP n 回復。"""
    for member in state.players[_player_of(frame)].holomems():
        frame.data["v"]["heal"] = member.uid
        OPS["heal"](state, frame, {"var": "heal", "amount": params["amount"]})
    return True


def op_life_loss_minus(state, frame, params):
    """自分の減るライフ-n：記在正在處理的擊倒上（engine.handle_down）。"""
    for down_frame in reversed(state.stack):
        if down_frame.kind == "down" and down_frame.data["uid"] == frame.data["downed"]:
            down_frame.data["life_minus"] = down_frame.data.get("life_minus", 0) + params["n"]
            break
    return True


# ---------------- アキ・ローゼンタールの斧


def _axe_costs(state, player: int, target, number: str) -> list[Action]:
    """付給 target 時能付的費用：其他手牌 1 張，或舞台上的〈石の斧〉1 張。
    target 已經有ツール時，只有存檔他身上那把石の斧才付得上（Q475）。"""
    player_state = state.players[player]
    free = core.can_attach(state, target, number)
    out = []
    if free:
        mine = next(card_id for card_id in player_state.hand if state.card_number[card_id] == number)  # 要付上的這張自己不能當費用
        out = [Action("pay", (number,)) for number in _distinct(state, [card_id for card_id in player_state.hand if card_id != mine])]
    for member in player_state.holomems():
        for axe_number in _distinct(state, member.attached, lambda card: card.support_type == "tool" and card.has_name(STONE_AXE)):
            if not free:
                if member is not target:
                    continue
                card_id = next(card_id for card_id in member.attached if state.card_number[card_id] == axe_number)
                index = member.attached.index(card_id)
                member.attached.pop(index)
                attachable = core.can_attach(state, member, number)
                member.attached.insert(index, card_id)
                if not attachable:
                    continue
            out.append(Action("pay", (member.uid, axe_number)))
    return out


def op_axe_cost_and_attach(state, frame, params):
    """付費用，然後把手牌的這張付給選好的成員。付完之前這張還在手牌。"""
    player = _player_of(frame)
    player_state = state.players[player]
    target = _engine().find_member(state, frame.data["target"])
    number = params["number"]
    answer = _ask(state, frame, player, "pay_cost", _axe_costs(state, player, target, number), what="axe")
    if answer is None:
        return False
    axe = _engine()._take_from_hand(state, player, number)
    if len(answer.args) == 1:
        player_state.archive.append(_engine()._take_from_hand(state, player, answer.args[0]))
    else:
        member = _engine().find_member(state, answer.args[0])
        card_id = next(card_id for card_id in member.attached if state.card_number[card_id] == answer.args[1])
        member.attached.remove(card_id)
        player_state.archive.append(card_id)
    target.attached.append(axe)
    core.on_attached(state, player, target, axe)
    return True


OPS.update({
    "look_take": op_look_take, "hand_to_top": op_hand_to_top, "mill_top": op_mill_top,
    "reveal_hand_to_top": op_reveal_hand_to_top, "archive_to_top": op_archive_to_top, "hat_to_top": op_hat_to_top,
    "choose_color_member": op_choose_color_member, "heal_all": op_heal_all, "life_loss_minus": op_life_loss_minus,
    "axe_cost_and_attach": op_axe_cost_and_attach,
})


# ================================================================ 動作


def op_search_same_level(state, frame, params):
    """自分のデッキから、選んだホロメンと同じBloomレベルの〈X〉1枚をステージに出す（hBP09-001）。
    同時是 1st 和 2nd 的成員（hBP09-022）兩種都可以（Q705、Q706）；是直接放上舞台，不是 Bloom（Q765）。"""
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        _engine()._shuffle(state, state.players[_player_of(frame)].deck)
        return True
    levels = tuple(core.levels_of(state, _engine().find_member(state, uid)))
    return OPS["search_deck"](state, frame, {"filter": {**params["filter"], "levels": levels}, "to": "stage"})


def op_guard_from_first(state, frame, params):
    """把「下個對手回合，自分の〈大空スバル〉全員が1stから受けるアーツダメージ-N」記到 turn_effects。"""
    player = _player_of(frame)
    state.turn_effects.append({"kind": "arts_minus_from_first", "player": player, "amount": params["amount"],
                               "uids": [member.uid for member in state.players[player].holomems()], "until": "next_opp_turn",
                               "eid": frame.data.get("eid")})
    return True


def op_opp_center_cheers_to_bottom(state, frame, params):
    """相手は、自身のセンターホロメンのエールすべてを好きな順でエールデッキの下に戻す（順序由對手選）。
    全部同時離開成員，順序只有對手自己知道（4.1.5.1），所以先一起拿下來，再一張一張排。"""
    opponent = 1 - _player_of(frame)
    opponent_state = state.players[opponent]
    op_memory = _op_memory(frame)
    if "looked" not in op_memory:
        center = opponent_state.center
        op_memory["looked"] = _cheers(state, center) if center is not None else []
        for card_id in op_memory["looked"]:
            center.attached.remove(card_id)
        op_memory["look"], op_memory["look_player"], op_memory["look_stage"] = "cheer", opponent, True  # 只給畫面用（replay_view._looking）
    looked = op_memory["looked"]
    while looked:
        answer = _ask(state, frame, opponent, "to_cheer_deck_bottom", [Action("cheer_to_bottom", (number,)) for number in _distinct(state, looked)])
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        opponent_state.cheer_deck.append(card_id)
        _engine().remember_bottom(state, opponent, card_id)
    return True


def op_opp_back_swap_collab(state, frame, params):
    """相手のバックホロメン1人を選ぶ。選んだホロメンと相手のコラボホロメンを交代させる。
    相手のコラボホロメンがいないなら、かわりに、選んだホロメンをコラボポジションに移動させる（不算聯動，Q725）。"""
    player = _player_of(frame)
    opponent_state = state.players[1 - player]
    if not opponent_state.back:
        return True
    answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in opponent_state.back])
    if answer is None:
        return False
    member = _engine().find_member(state, answer.args[0])
    index = opponent_state.back.index(member)
    if opponent_state.collab is not None:
        opponent_state.back[index], opponent_state.collab = opponent_state.collab, member
    else:
        opponent_state.back.pop(index)
        opponent_state.collab = member
    return True


def op_archive_fan_attach(state, frame, params):
    """自分のアーカイブのファン1枚を自分のホロメンに付ける（強制）。付けたなら v['attached']=True。"""
    player = _player_of(frame)
    player_state = state.players[player]
    frame.data["v"]["attached"] = False
    fans = _distinct(state, player_state.archive, lambda card: card_matches(card, {"type": "support", "support_type": ("fan",)}))
    opts = [Action("attach", (number, member.uid)) for number in fans for member in player_state.holomems() if core.can_attach(state, member, number)]
    if not opts:
        return True
    answer = _ask(state, frame, player, "archive_attach", opts)
    if answer is None:
        return False
    card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
    member = _engine().find_member(state, answer.args[1])
    player_state.archive.remove(card_id)
    member.attached.append(card_id)
    core.on_attached(state, player, member, card_id)
    frame.data["v"]["attached"] = True
    return True


def op_archive_deck_top(state, frame, params):
    """自分のデッキの上から n 枚をアーカイブする（一定要做；不夠就能送幾張送幾張，1.3.2）。"""
    player_state = state.players[_player_of(frame)]
    cards = player_state.deck[:params["n"]]
    del player_state.deck[:params["n"]]
    player_state.archive.extend(cards)
    return True


OPS.update({
    "archive_deck_top": op_archive_deck_top,
    "search_same_level": op_search_same_level, "guard_from_first": op_guard_from_first,
    "opp_center_cheers_to_bottom": op_opp_center_cheers_to_bottom, "opp_back_swap_collab": op_opp_back_swap_collab,
    "archive_fan_attach": op_archive_fan_attach,
})


# ================================================================ 動作


def op_choose_mode(state, frame, params):
    """「以下の能力から1つを選んで使う」（10.7.2.2.1）：兩種都做得到時才問，選的結果（True＝第一種）存到 v['mode']。
    做不到的那種不列出來；ok 是兩種各自的 PLAYABLE 條件。"""
    player = _player_of(frame)
    opts = [Action("mode", (first,)) for first, cond in zip((True, False), params["ok"]) if core.PLAYABLE[cond](state, player)]
    if not opts:
        frame.data["stop"] = True
        return True
    answer = _ask(state, frame, player, "choose_mode", opts)
    if answer is None:
        return False
    frame.data["v"]["mode"] = answer.args[0]
    return True


def op_archive_opp_tool(state, frame, params):
    """相手のステージのツール1枚をアーカイブする（強制；選ぶのは使用者）。"""
    player = _player_of(frame)
    opts = [Action("choose_cheer_on", (member.uid, number)) for member in state.players[1 - player].holomems() for number in _distinct(state, tools(state, member))]
    if not opts:
        return True
    answer = _ask(state, frame, player, "opp_tool", opts)
    if answer is None:
        return False
    _archive_tool(state, 1 - player, answer)
    return True


def op_buff_per_cheer(state, frame, params):
    """このターンの間、選んだホロメンのエール1枚につきアーツ+each（最多算 max 張；張數在使用能力時決定，Q417）。"""
    uid = _target_uid(frame, params)
    if uid is not None and _engine().on_stage(state, uid):
        cheer_count = min(params["max"], len(_cheers(state, _engine().find_member(state, uid))))
        if cheer_count:
            state.turn_effects.append({"kind": "arts_plus", "uid": uid, "amount": params["each"] * cheer_count})
    return True


def op_search_oshi_name(state, frame, params):
    """自分の推しホロメンと同じカード名の（條件）1枚。"""
    names = state.card(state.players[_player_of(frame)].oshi).names
    return OPS["search_deck"](state, frame, {**params, "filter": {**params["filter"], "names": names}})


def op_rest_and_no_reset(state, frame, params):
    """選んだホロメンをお休みさせる。次の相手のリセットステップでアクティブにならない
    （engine.handle_turn 會跳過；之後移到中心也一樣，Q738；本來就休息的也可以選，Q760）。"""
    uid = frame.data["v"].get(params["var"])
    if uid is not None and _engine().on_stage(state, uid):
        _engine().find_member(state, uid).rested = True
        state.turn_effects.append({"kind": "no_reset", "player": _player_of(frame), "uid": uid, "until": "next_opp_turn",
                                   "eid": frame.data.get("eid")})
    return True


def op_look_cheer_send(state, frame, params):
    """自分のエールデッキの上から n 枚を見る。その中から、エール1枚を公開し、自分のホロメンに送る。
    そして残ったエールを好きな順でエールデッキの下に戻す。
    一定要送：應援牌組裡都是エール，不用卡片資訊就選得出來（10.7.2.3.1；沒有 Q&A，採用這個解釋）。
    to：只能送給符合條件的成員（hBP05-073）；rest="archive"：剩下的放進存檔區（hBP10-021）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if "looked" not in op_memory:
        op_memory["looked"] = player_state.cheer_deck[:params["n"]]
        op_memory["look"] = "cheer"  # 只給畫面用（replay_view._looking）
        del player_state.cheer_deck[:params["n"]]
    looked = op_memory["looked"]
    targets = holomems_matching(state, player, params["to"], frame) if "to" in params else player_state.holomems()
    if looked and targets and not op_memory.get("done_pick"):
        opts = [Action("cheer_to", (number, member.uid)) for number in _distinct(state, looked) for member in targets]
        answer = _ask(state, frame, player, "look_cheer", opts)
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        _engine().find_member(state, answer.args[1]).attached.append(card_id)
        op_memory["done_pick"] = True
    if params.get("rest") == "archive":
        player_state.archive.extend(looked)
        looked.clear()
    while looked:
        # 沒公開的吶喊：用另一種動作，對手的紀錄才會遮掉（view.SECRET_KINDS）
        answer = _ask(state, frame, player, "to_cheer_deck_bottom", [Action("cheer_to_bottom", (number,)) for number in _distinct(state, looked)])
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        player_state.cheer_deck.append(card_id)
        _engine().remember_bottom(state, player, card_id)
    return True


def op_ramduck(state, frame, params):
    """hBP06-096：自分の[A と B]1人ずつを選ぶ；アーカイブのエールを選んだホロメンに1枚ずつ送る；その後アーツ+20。
    同一位不能選兩次（Q535）；能選到兩位時一定要選兩位，所以先選的那位不能讓另一個名字沒人可選（10.7.2.3.1、10.7.2.3.3）。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    groups = [[member.uid for member in holomems_matching(state, player, {"name": name})] for name in params["names"]]
    if "got" not in op_memory:
        op_memory["got"], op_memory["i"] = [], 0
    both = any(uid != other_uid for uid in groups[0] for other_uid in groups[1])
    while op_memory["i"] < 2:
        cands = [uid for uid in groups[op_memory["i"]] if uid not in op_memory["got"]]
        if op_memory["i"] == 0 and both:
            cands = [uid for uid in cands if any(other_uid != uid for other_uid in groups[1])]
        if cands:
            answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (uid,)) for uid in cands], got=len(op_memory["got"]))
            if answer is None:
                return False
            op_memory["got"].append(answer.args[0])
        op_memory["i"] += 1
    if op_memory["got"]:
        picked_count = len(op_memory["got"])
        if not OPS["archive_cheers_to_each"](state, frame, {"to": {"uids": op_memory["got"]}, "min": picked_count, "max": picked_count}):
            return False
    for uid in op_memory["got"]:
        state.turn_effects.append({"kind": "arts_plus", "uid": uid, "amount": params["amount"]})
    return True


OPS.update({
    "choose_mode": op_choose_mode, "archive_opp_tool": op_archive_opp_tool, "buff_per_cheer": op_buff_per_cheer,
    "search_oshi_name": op_search_oshi_name, "rest_and_no_reset": op_rest_and_no_reset,
    "look_cheer_send": op_look_cheer_send, "ramduck": op_ramduck,
})


# ================================================================ 熱千めら、儒烏風亭らでん


def op_archive_holopower_up_to(state, frame, params):
    """自分のホロパワー1～max 枚をアーカイブできる。張數存到 var。
    ホロパワー不能看（Q288），所以要先決定張數才翻，不能看了第一張再決定要不要第二張。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    op_memory.setdefault("n", 0)
    have = len(state.players[player].holopower)
    while op_memory["n"] < min(params["max"], have):
        answer = _ask(state, frame, player, "pay_cost", [Action("yes"), Action("no")], what="holopower_up_to", n=op_memory["n"] + 1)
        if answer is None:
            return False
        if answer.kind == "no":
            break
        op_memory["n"] += 1
    _engine().archive_holopower(state, player, op_memory["n"])
    frame.data["v"][params["var"]] = op_memory["n"]
    return True


def op_paid_to_hand(state, frame, params):
    """この能力でホロパワーからアーカイブしたカードの中から1枚を手札に加える（強制）。卡文是「この能力で」，所以只有這次付的；
    Q778 的回答寫「この能力を使ったターンに」，見 docs/OPEN_QUESTIONS.md。"""
    player = _player_of(frame)
    player_state = state.players[player]
    pool = [card_id for card_id in frame.data.get("paid_cards", ()) if card_id in player_state.archive]
    if not pool:
        return True
    answer = _ask(state, frame, player, "archive_to_hand", [Action("choose_card", (number,)) for number in _distinct(state, pool)])
    if answer is None:
        return False
    card_id = next(card_id for card_id in pool if state.card_number[card_id] == answer.args[0])
    player_state.archive.remove(card_id)
    player_state.hand.append(card_id)
    return True


def op_self_archive_to_hand(state, frame, params):
    """hBP10-052：這張卡（src）從存檔區加入手牌；已經被別的效果拿走就沒事。"""
    player_state = state.players[_player_of(frame)]
    if frame.data["src"] in player_state.archive:
        player_state.archive.remove(frame.data["src"])
        player_state.hand.append(frame.data["src"])
    return True


def op_return_exactly(state, frame, params):
    """自分のアーカイブの（條件）n 枚をデッキに戻してシャッフルできる（費用；不夠 n 張不能付，Q815）。付了 v['paid']=True。
    超過 n 張時選「留下哪幾張」：結果和選 n 張放回去相同，要選的次數少很多。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    pool = [card_id for card_id in player_state.archive if card_matches(state.card(card_id), params["filter"]) and card_id not in op_memory.get("keep", ())]
    if "keep" not in op_memory:
        frame.data["v"]["paid"] = False
        if len(pool) < params["n"]:
            return True
        answer = _ask(state, frame, player, "pay_cost", [Action("yes"), Action("no")], what="return_archive", n=params["n"])
        if answer is None:
            return False
        if answer.kind == "no":
            return True
        op_memory["keep"] = []
    while len(pool) > params["n"]:
        answer = _ask(state, frame, player, "leave_in_archive", [Action("choose_card", (number,)) for number in _distinct(state, pool)],
                      remaining=len(pool) - params["n"])
        if answer is None:
            return False
        card_id = next(card_id for card_id in pool if state.card_number[card_id] == answer.args[0])
        pool.remove(card_id)
        op_memory["keep"].append(card_id)
    for card_id in pool:
        player_state.archive.remove(card_id)
        player_state.deck.append(card_id)
    _engine()._shuffle(state, player_state.deck)
    frame.data["v"]["paid"] = True
    return True


def op_reveal_two_take_one(state, frame, params):
    """hSD21-003：自分のデッキから（條件）2枚を公開する。その中から1枚を手札に加え、残ったカードをアーカイブする。
    そしてデッキをシャッフルする。從牌組找可以少選或不選（10.7.2.3.5）。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    looked = op_memory.setdefault("looked", [])
    _engine().remember_holopower(state, player)
    while not op_memory.get("done_pick") and len(looked) < 2:
        names = _distinct(state, player_state.deck, lambda card: card_matches(card, params["filter"]))
        if not names:
            break
        answer = _ask(state, frame, player, "search_deck", [Action("choose_card", (number,)) for number in names] + [Action("skip")], got=len(looked))
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.deck if state.card_number[card_id] == answer.args[0])
        player_state.deck.remove(card_id)
        looked.append(card_id)
    if not op_memory.get("done_pick"):
        op_memory["done_pick"] = True
        _engine().reveal(state, player, looked, "deck")
    if looked:
        answer = _ask(state, frame, player, "look_pick", [Action("choose_card", (number,)) for number in _distinct(state, looked)])
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        player_state.hand.append(card_id)
        player_state.archive.extend(looked)
        looked.clear()
    _engine()._shuffle(state, player_state.deck)
    return True


def op_archive_cheer_top(state, frame, params):
    """自分のエールデッキの上から1枚をアーカイブする。"""
    player_state = state.players[_player_of(frame)]
    if player_state.cheer_deck:
        player_state.archive.append(player_state.cheer_deck.pop(0))
    return True


def op_janken(state, frame, params):
    """相手と勝敗が決まるまでじゃんけんする：規則沒有另外定義，雙方都猜不到對方出什麼，各一半機率。贏了 v['won']=True。"""
    frame.data["v"]["won"] = state.rng.random() < 0.5
    return True


def op_blessing(state, frame, params):
    """hSD21-001：アーカイブのギフトを持つホロメン1枚につきアーツ+10；選んだのが〈熱千めら〉なら無色-1（0 張也減，Q768）。"""
    player = _player_of(frame)
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        return True
    gift_count = core.gifts_in_archive(state, player)
    if gift_count:
        state.turn_effects.append({"kind": "arts_plus", "uid": uid, "amount": 10 * gift_count})
    if state.top_def(_engine().find_member(state, uid)).has_name(params["name"]):
        state.turn_effects.append({"kind": "colorless_minus", "uid": uid, "player": player})
    return True


OPS.update({
    "archive_holopower_up_to": op_archive_holopower_up_to, "paid_to_hand": op_paid_to_hand,
    "self_archive_to_hand": op_self_archive_to_hand, "return_exactly": op_return_exactly,
    "archive_cheer_top": op_archive_cheer_top, "reveal_two_take_one": op_reveal_two_take_one, "janken": op_janken, "blessing": op_blessing,
})


# ================================================================ 天音かなた、獅白ぼたん


def op_set_remaining_hp(state, frame, params):
    """hBP01-001：相手のセンターホロメンの残りHPを n にする。不是傷害也不是回復（Q18～Q26），比 n 少的也變成 n（Q19）。"""
    member = state.players[1 - _player_of(frame)].center
    if member is not None and not core.passive.jacket_guard(state, 1 - _player_of(frame), member):  # Q536
        member.damage = max(0, _engine().max_hp_of(state, member) - params["n"])
    return True


def op_buff_if_color(state, frame, params):
    """「そのホロメンの色が白の時、さらに、そのアーツ+50」"""
    uid = _target_uid(frame, params)
    if uid is not None and params["color"] in state.top_def(_engine().find_member(state, uid)).colors:
        return OPS["buff_arts"](state, frame, params)
    return True


def one_colors(state, player: int) -> dict[str, int]:
    """自己舞台上只有 1 色的成員有哪些顏色（顏色 -> 其中一位的 uid）。無色不算（Q402、Q403）。"""
    out = {}
    for member in state.players[player].holomems():
        colors = [color for color in state.top_def(member).colors if color != "colorless"]
        if len(colors) == 1:
            out.setdefault(colors[0], member.uid)
    return out


def op_two_colors(state, frame, params):
    """hBP04-089：選色が1色で異なる色のホロメン2人。只看顏色，所以每種顏色列一位；剛好兩種就不用問。"""
    op_memory = _op_memory(frame)
    got = op_memory.setdefault("got", [])
    have = one_colors(state, _player_of(frame))
    if len(have) == 2:
        got[:] = list(have)
    while len(got) < 2:
        left = {color: uid for color, uid in have.items() if color not in got}
        if not left:
            break
        answer = _ask(state, frame, _player_of(frame), "choose_holomem", [Action("choose_holomem", (uid,)) for uid in left.values()], got=len(got))
        if answer is None:
            return False
        got.append(next(color for color, uid in left.items() if uid == answer.args[0]))
    frame.data["v"]["colors"] = list(got)
    return True


def op_search_color(state, frame, params):
    """自分のデッキから、選んだホロメンと同色の（條件）1枚（有一色相同就可以，Q404）。"""
    colors = frame.data["v"]["colors"]
    if params["i"] >= len(colors):
        return True
    return OPS["search_deck"](state, frame, {"filter": {**params["filter"], "colors": (colors[params["i"]],)}})


def op_rest_to_back(state, frame, params):
    """hBP10-010：このアーツの対象のホロメンをお休みさせてバックポジションに移動させる。次の相手のリセットステップでアクティブにならない。
    已經被擊倒就沒事（10.6.3：規則處理先做）。"""
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        return True
    owner, pos, member = state.find_holomem(uid)
    player_state = state.players[owner]
    if pos != "back":
        setattr(player_state, pos, None)
        player_state.back.append(member)
    return OPS["rest_and_no_reset"](state, frame, params)


def op_opp_swaps_center(state, frame, params):
    """hBP10-092：相手は、自身のバックホロメン1人を選ぶ。選んだホロメンと相手のセンターホロメンを交代させる。"""
    opponent = 1 - _player_of(frame)
    opponent_state = state.players[opponent]
    if not opponent_state.center or not opponent_state.back:
        return True
    answer = _ask(state, frame, opponent, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in opponent_state.back])
    if answer is None:
        return False
    index = next(index for index, member in enumerate(opponent_state.back) if member.uid == answer.args[0])
    opponent_state.back[index], opponent_state.center = opponent_state.center, opponent_state.back[index]
    return True


def op_down_bonus(state, frame, params):
    """hBP10-001：自分のライフが2以上なら、デッキを3枚引く。自分のライフが1なら、相手のライフ-1。"""
    player = _player_of(frame)
    if len(state.players[player].life) >= 2:
        _engine()._draw(state, player, 3)
    else:
        state.players[1 - player].life_damage += 1
    return True


def op_attached_to_hand(state, frame, params):
    """このツール（number）を手札に戻す：付著的成員正在被擊倒（hBP10-099）。"""
    member = _holder(state, frame)
    card_id = next((card_id for card_id in member.attached if state.card_number[card_id] == params["number"]), None) if member else None
    if card_id is not None:
        member.attached.remove(card_id)
        state.players[_player_of(frame)].hand.append(card_id)
        _engine().note_returned(state, _player_of(frame), card_id, member.uid)
    return True


OPS.update({
    "set_remaining_hp": op_set_remaining_hp, "buff_if_color": op_buff_if_color, "two_colors": op_two_colors,
    "search_color": op_search_color, "rest_to_back": op_rest_to_back, "opp_swaps_center": op_opp_swaps_center,
    "down_bonus": op_down_bonus, "attached_to_hand": op_attached_to_hand,
})


# ================================================================ 白銀ノエル

NOEL, GYUDON, GEN3 = "白銀ノエル", "牛丼", "#3期生"


def _gyudon_heal_bonus(state, member) -> int:
    """hBP09-031「[ターンに1回]このホロメンが〈牛丼〉の能力で回復するHP+100」。沒受傷就沒有回復，不算用掉。"""
    if state.card_number[member.top] != "hBP09-031" or member.damage <= 0 or _engine().used_this_turn(state, ("gyudon_heal", member.uid)):
        return 0
    _engine().mark_used(state, ("gyudon_heal", member.uid))
    return 100


def op_noel_cheers(state, frame, params):
    """hBP09-003 推しスキル：存檔區的吶喊 1 張；〈牛丼〉3 張以上時改成 1～2 張，割り振って送る。"""
    many = sum(state.card(card_id).has_name(GYUDON) for card_id in state.players[_player_of(frame)].archive) >= 3
    return OPS["archive_cheers_to_each"](state, frame, {"to": {"side": "self", "name": NOEL}, "max": 2 if many else 1, "repeat": True})


def op_down_to_hand(state, frame, params):
    """hBP07-022：正在處理擊倒的成員，重疊的成員卡全部回手牌（engine.handle_down 移走時處理；生命照扣，Q592）。
    對手的 hBP10-092 會先交換再做擊倒處理，換走後已經不是中心，就不回手牌（同 Q818、Q819）。"""
    center = state.players[_player_of(frame)].center
    if center is None or center.uid != frame.data["downed"]:
        return True
    for down_frame in reversed(state.stack):
        if down_frame.kind == "down" and down_frame.data["uid"] == frame.data["downed"]:
            down_frame.data["to_hand"] = True
            break
    return True


def op_noel_cost(state, frame, params):
    """hBP07-022：選んだホロメンのアーツに必要な無色-1；2ndホロメンの〈白銀ノエル〉なら、かわりに無色-2。"""
    uid = frame.data["v"].get(params["var"])
    if uid is None or not _engine().on_stage(state, uid):
        return True
    member = _engine().find_member(state, uid)
    for _ in range(2 if state.top_def(member).has_name(NOEL) and "second" in core.levels_of(state, member) else 1):
        state.turn_effects.append({"kind": "colorless_minus", "uid": uid, "player": _player_of(frame)})
    return True


def op_search_deck_n(state, frame, params):
    """「1枚につき、自分のデッキから、（條件）1枚」：最多找 v[n_var] 張。"""
    return OPS["search_deck"](state, frame, {"filter": params["filter"], "max": frame.data["v"].get(params["n_var"], 0)})


def op_look_top_oshi_name(state, frame, params):
    """デッキの上から n 枚を見る；その中から、自分の推しホロメンと同じカード名のホロメン。"""
    names = state.card(state.players[_player_of(frame)].oshi).names
    return OPS["look_top"](state, frame, {"n": params["n"], "max": params["max"], "filter": {"type": "holomem", "names": names}})


def op_big_gyudon(state, frame, params):
    """hBP09-100：選んだホロメンがBuzzホロメンか2ndホロメンなら、そのホロメンのHP50回復。"""
    uid = frame.data["v"].get(params["var"])
    if uid is not None and _engine().on_stage(state, uid):
        member = _engine().find_member(state, uid)
        if state.top_def(member).buzz or "second" in core.levels_of(state, member):
            return OPS["heal"](state, frame, {"var": params["var"], "amount": 50, "gyudon": True})
    return True


def op_rest_chosen_center(state, frame, params):
    """hBP10-095：自分のコラボホロメンがいるなら、選んだホロメンをお休みさせてバックポジションに移動させる。
    次の自分のリセットステップでアクティブにならない。看的是選到的那位，不管現在在哪個位置（Q809、Q810）。"""
    player, uid = _player_of(frame), frame.data.get("uid")
    player_state = state.players[player]
    if player_state.collab is None or uid is None or not _engine().on_stage(state, uid):  # Q808
        return True
    _, pos, member = state.find_holomem(uid)
    if pos != "back":
        setattr(player_state, pos, None)
        player_state.back.append(member)
    member.rested = True
    # 現在是對手的回合：player 記對手，效果才會留到自己下個回合（engine.handle_turn 的 no_reset）
    state.turn_effects.append({"kind": "no_reset", "player": 1 - player, "uid": uid, "until": "next_opp_turn", "eid": frame.data.get("eid")})
    return True


OPS.update({
    "noel_cheers": op_noel_cheers, "down_to_hand": op_down_to_hand, "noel_cost": op_noel_cost,
    "search_deck_n": op_search_deck_n, "look_top_oshi_name": op_look_top_oshi_name, "big_gyudon": op_big_gyudon,
    "rest_chosen_center": op_rest_chosen_center,
})


# ================================================================ アユンダ・リス

ID1, RISU = "#ID1期生", "アユンダ・リス"


def op_all_archive_cheers_to_center(state, frame, params):
    """hBP10-002：自分のアーカイブの（顏色）エールすべてを自分のセンターホロメンに送る。沒有中心就留在存檔區（1.3.2）。"""
    player_state = state.players[_player_of(frame)]
    if player_state.center is not None:
        move = [card_id for card_id in player_state.archive if state.card(card_id).card_type == "cheer" and set(params["colors"]) & set(state.card(card_id).colors)]
        player_state.archive[:] = [card_id for card_id in player_state.archive if card_id not in move]
        player_state.center.attached.extend(move)
    return True


def op_archive_all_self_cheers(state, frame, params):
    """hBP10-026：このホロメンのエールすべてをアーカイブする（強制）。"""
    me = _holder(state, frame)
    for card_id in _cheers(state, me) if me else ():
        me.attached.remove(card_id)
        state.players[_player_of(frame)].archive.append(card_id)
    return True


def op_opp_archive_to_deck_bottom(state, frame, params):
    """hBP10-086：相手のアーカイブのエール以外のカードを1枚選び、相手のデッキの下に戻す（強制；存檔區公開，雙方都知道是哪張）。"""
    player = _player_of(frame)
    opponent_state = state.players[1 - player]
    names = _distinct(state, opponent_state.archive, lambda card: card.card_type != "cheer")
    if not names:
        return True
    answer = _ask(state, frame, player, "opp_archive", [Action("choose_card", (number,)) for number in names])
    if answer is None:
        return False
    card_id = next(card_id for card_id in opponent_state.archive if state.card_number[card_id] == answer.args[0])
    opponent_state.archive.remove(card_id)
    opponent_state.deck.append(card_id)
    _engine().remember_bottom(state, 1 - player, card_id)
    return True


def op_opp_archives_tool(state, frame, params):
    """hBP10-086：相手は、自身のステージのツール1枚をアーカイブする（對手自己選）。"""
    opponent = 1 - _player_of(frame)
    opts = [Action("pay", (member.uid, number)) for member in state.players[opponent].holomems() for number in _distinct(state, tools(state, member))]
    if not opts:
        return True
    answer = _ask(state, frame, opponent, "archive_tool", opts)
    if answer is None:
        return False
    _archive_tool(state, opponent, answer)
    return True


OPS.update({
    "all_archive_cheers_to_center": op_all_archive_cheers_to_center,
    "archive_all_self_cheers": op_archive_all_self_cheers,
    "opp_archive_to_deck_bottom": op_opp_archive_to_deck_bottom,
    "opp_archives_tool": op_opp_archives_tool,
})

# ================================================================ 其他卡片


def maitake_targets(state, player: int) -> list:
    """hBP04-094 可以選的〈儒烏風亭らでん〉：已經有 3 張吶喊，或別人有吶喊可以移過來（不然場面不變，Q406、Q429）。"""
    return [member for member in holomems_matching(state, player, {"name": "儒烏風亭らでん"})
            if len(_cheers(state, member)) >= 3 or any(_cheers(state, other) for other in state.players[player].holomems() if other is not member)]


def op_maitake(state, frame, params):
    """hBP04-094：選 1 位らでん，移 1～2 張吶喊給她；之後有 3 張以上就藝能 +10（張數在使用時決定，Q424）。
    選的人本來不到 3 張時一定要移（Q429）。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    if "dst" not in op_memory:
        cands = maitake_targets(state, player)
        if not cands:
            return True
        answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in cands])
        if answer is None:
            return False
        op_memory["dst"] = answer.args[0]
        op_memory["least"] = 0 if len(_cheers(state, _engine().find_member(state, answer.args[0]))) >= 3 else 1
    if not op_move_cheers(state, frame, {"src": "stage", "dst": {"side": "self"}, "n": 2, "optional": True, "up_to": True, "min": op_memory["least"]}):
        return False
    if len(_cheers(state, _engine().find_member(state, op_memory["dst"]))) >= 3:
        state.turn_effects.append({"kind": "arts_plus", "uid": op_memory["dst"], "amount": 10})
    return True


def op_cheers_to_two_back(state, frame, params):
    """hBP04-025：このホロメンのエール2枚を、自分のバックホロメン2人に1枚ずつ付け替えられる。
    不夠 2 張或不到 2 位就不能做（Q383）。做了 v['paid']=True。"""
    player = _player_of(frame)
    op_memory = _op_memory(frame)
    me = _holder(state, frame)
    back = [member for member in state.players[player].back if member is not me]
    given = op_memory.setdefault("given", [])
    if me is None or not given and (len(_cheers(state, me)) < 2 or len(back) < 2):
        return True
    while len(given) < 2:
        opts = [Action("move_cheer", (me.uid, number, member.uid)) for number in _distinct(state, _cheers(state, me)) for member in back if member.uid not in given]
        answer = _ask(state, frame, player, "move_cheer", opts + ([] if given else [Action("skip")]), moved=len(given))
        if answer is None:
            return False
        if answer.kind == "skip":
            return True
        card_id = next(card_id for card_id in _cheers(state, me) if state.card_number[card_id] == answer.args[1])
        me.attached.remove(card_id)
        _engine().find_member(state, answer.args[2]).attached.append(card_id)
        given.append(answer.args[2])
    frame.data["v"]["paid"] = True
    return True


def op_archive_to_hand_up_to(state, frame, params):
    """自分のアーカイブの（條件）1～max 枚を手札に戻す（至少 1 張）。張數存到 var。"""
    player = _player_of(frame)
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("n", 0)
    while op_memory["n"] < params["max"]:
        names = _distinct(state, player_state.archive, lambda card: card_matches(card, params["filter"]))
        if not names:
            break
        opts = [Action("choose_card", (number,)) for number in names] + ([Action("skip")] if op_memory["n"] else [])
        answer = _ask(state, frame, player, "archive_to_hand", opts)
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        player_state.hand.append(card_id)
        op_memory["n"] += 1
    frame.data["v"][params["var"]] = op_memory["n"]
    return True


def op_draw_per(state, frame, params):
    """v[var] 每 each 張抽 1 張（「カード2枚につき」）。"""
    _engine()._draw(state, _player_of(frame), frame.data["v"].get(params["var"], 0) // params["each"])
    return True


def op_cheaper_in_collab(state, frame, params):
    """hBP10-014：このホロメンのアーツに必要な無色-1。在聯動位置的期間有效，離開就恢復（docs/OPEN_QUESTIONS.md）。"""
    uid = frame.data.get("uid")
    if uid is not None and _engine().on_stage(state, uid):
        state.turn_effects.append({"kind": "colorless_minus", "uid": uid, "player": _player_of(frame), "until": "collab", "eid": frame.data.get("eid")})
    return True


OPS.update({
    "maitake": op_maitake, "cheers_to_two_back": op_cheers_to_two_back, "archive_to_hand_up_to": op_archive_to_hand_up_to,
    "draw_per": op_draw_per, "cheaper_in_collab": op_cheaper_in_collab,
})


# ================================================================ 鈴鳴つづり


def op_cheer_to_opp(state, frame, params):
    """相手のエールデッキの上から n 枚を相手のホロメン1人に送る。選ぶのは使用者（Q779）。
    收的成員存到 var，實際送了幾張存到 v['sent']。optional：「送れる」可以不做；once：能力名每回合 1 次，做了才算用過。"""
    player = _player_of(frame)
    opponent_state = state.players[1 - player]
    variables = frame.data["v"]
    variables["sent"], variables[params["var"]] = 0, None
    key = ("once_name", player, frame.data["eid"])
    if params.get("once") and _engine().used_this_turn(state, key):
        return True
    if not opponent_state.cheer_deck or not opponent_state.holomems():
        return True
    opts = [Action("choose_holomem", (member.uid,)) for member in opponent_state.holomems()]
    answer = _ask(state, frame, player, "choose_holomem", opts + ([Action("skip")] if params.get("optional") else []))
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    if params.get("once"):
        _engine().mark_used(state, key)
    cards = opponent_state.cheer_deck[:params["n"]]
    del opponent_state.cheer_deck[:params["n"]]
    _engine().find_member(state, answer.args[0]).attached.extend(cards)
    variables["sent"], variables[params["var"]] = len(cards), answer.args[0]
    return True


def op_opp_archive_cheers_to_opp(state, frame, params):
    """hBP10-077：相手のアーカイブのエール1～3枚を相手のホロメン1人に送る（都由使用者選，至少 1 張）。"""
    player = _player_of(frame)
    opponent_state = state.players[1 - player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("sent", 0)
    if "to" not in op_memory:
        if not opponent_state.holomems() or not _distinct(state, opponent_state.archive, lambda card: card.card_type == "cheer"):
            return True
        answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in opponent_state.holomems()])
        if answer is None:
            return False
        op_memory["to"] = answer.args[0]
    while op_memory["sent"] < params["max"]:
        names = _distinct(state, opponent_state.archive, lambda card: card.card_type == "cheer")
        if not names:
            break
        opts = [Action("choose_card", (number,)) for number in names] + ([Action("skip")] if op_memory["sent"] else [])
        answer = _ask(state, frame, player, "choose_cheer", opts, sent=op_memory["sent"], source="opp_archive")
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in opponent_state.archive if state.card_number[card_id] == answer.args[0])
        opponent_state.archive.remove(card_id)
        _engine().find_member(state, op_memory["to"]).attached.append(card_id)
        op_memory["sent"] += 1
    return True


def op_check(state, frame, params):
    """把條件成不成立存到變數（給 when 分岔用），不會結束效果。"""
    frame.data["v"][params["var"]] = core.COND[params["cond"]](state, frame)
    return True


def op_roll_both(state, frame, params):
    """hBP07-095：お互いにサイコロを1回振る。自分の目が相手以上なら v['win']=True。"""
    mine, theirs = state.rng.randint(1, 6), state.rng.randint(1, 6)
    state.dice += [mine, theirs]
    frame.data["v"]["win"] = mine >= theirs
    return True


OPS.update({
    "cheer_to_opp": op_cheer_to_opp, "opp_archive_cheers_to_opp": op_opp_archive_cheers_to_opp, "check": op_check, "roll_both": op_roll_both,
})
