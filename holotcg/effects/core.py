"""卡片效果：資料（EFFECTS）＋共用動作（OPS）＋持續效果的查詢。

每個效果寫成一筆資料：
    card      卡號
    ability   能力種類（collab / bloom / gift / arts0 / support / oshi / sp …）
    jp        日文原文（準則）
    timing    時機（說明用）
    condition 條件（說明用；可執行的條件寫在 cond）
    target    對象（說明用）
    ops       動作清單：每個動作是 (名稱, 參數 dict)，名稱對應 OPS 裡的函式

動作會依序執行；需要玩家選擇時停下來，選擇送回後從同一個動作繼續。
動作的暫存資料放在 Frame.data 裡，所以整個場面隨時可以複製。

條號指總合規則 ver. 1.10.1；Q 編號指 data/all_qna.json 的官方 Q&A。
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

from ..cards import ANY_NUMBER, CardDef, card_db
from ..state import Action, Frame, GameState, Holomem


# engine 在最後才 import 這個模組，並把自己的工具函式放進來（避免循環 import）
engine = None  # type: ignore


# ================================================================ 篩選條件


def card_matches(card: CardDef, wanted: dict) -> bool:
    if "type" in wanted and card.card_type != wanted["type"]:
        return False
    if "levels" in wanted and card.bloom_level not in wanted["levels"]:
        return False
    if "tag" in wanted and wanted["tag"] not in card.tags:
        return False
    if "colors" in wanted and not set(wanted["colors"]) & set(card.colors):
        return False
    if wanted.get("not_buzz") and card.buzz:
        return False
    if wanted.get("buzz") and not card.buzz:
        return False
    if wanted.get("any_number") and card.extra != ANY_NUMBER:
        return False
    if wanted.get("has_extra") and not card.extra:  # 「エクストラを持つ」
        return False
    if "name" in wanted and not card.has_name(wanted["name"]):
        return False
    if "names" in wanted and not any(card.has_name(name) for name in wanted["names"]):
        return False
    if "keyword" in wanted and wanted["keyword"] not in card.keywords:
        return False
    if wanted.get("not_limited") and card.limited:
        return False
    if wanted.get("limited") and not card.limited:
        return False
    if "support_type" in wanted and card.support_type not in wanted["support_type"]:
        return False
    return True


def levels_of(state: GameState, member: Holomem) -> set:
    """Bloom 等級；hBP09-022 讓對手成員「このターンの間…2ndホロメンとしても扱う」（Q706、Q766）。"""
    out = {state.top_def(member).bloom_level}
    if any(turn_effect["kind"] == "also_second" and turn_effect["uid"] == member.uid for turn_effect in state.turn_effects):
        out.add("second")
    return out


def member_matches(state: GameState, me: int, owner: int, pos: str, member: Holomem, wanted: dict, frame: Frame | None = None) -> bool:
    side = wanted.get("side", "self")
    if (side == "self") != (owner == me):
        return False
    if "pos" in wanted and pos not in wanted["pos"]:
        return False
    card = state.top_def(member)
    if "tag" in wanted and wanted["tag"] not in card.tags:
        return False
    if wanted.get("not_debut") and card.bloom_level == "debut":
        return False
    if "levels" in wanted and not (levels_of(state, member) & set(wanted["levels"])):
        return False
    if "color" in wanted and wanted["color"] not in card.colors:
        return False
    if "name" in wanted and not card.has_name(wanted["name"]):
        return False
    if wanted.get("not_downed") and frame is not None and member.uid == frame.data.get("downed"):
        return False
    if wanted.get("entered_this_turn") and member.entered_turn != state.turn:
        return False
    if wanted.get("buzz") and not card.buzz:
        return False
    if wanted.get("buzz_or_2nd") and not (card.buzz or card.bloom_level == "second"):
        return False
    if wanted.get("has_stacked") and len(member.stack) < 2:
        return False
    if wanted.get("has_stacked_debut") and not any(state.card(card_id).bloom_level == "debut" for card_id in member.stack[:-1]):
        return False
    if wanted.get("no_mascot") and any(state.card(card_id).support_type == "mascot" for card_id in member.attached):
        return False
    if wanted.get("not_self") and frame is not None and member.uid == frame.data.get("uid"):
        return False
    if wanted.get("bloomed_from_debut_this_turn") and not (  # hBP06-090（Q 1st→1st 不算）
            card.bloom_level == "first" and member.bloom_log and member.bloom_log[-1] == (state.turn, "debut")):
        return False
    if "cheers_ge" in wanted and sum(state.card(card_id).card_type == "cheer" for card_id in member.attached) < wanted["cheers_ge"]:
        return False
    if "uids" in wanted and member.uid not in wanted["uids"]:
        return False
    return True


def holomems_matching(state: GameState, me: int, wanted: dict, frame: Frame | None = None) -> list[Holomem]:
    out = []
    for player in (me, 1 - me):
        player_state = state.players[player]
        for pos, member in (("center", player_state.center), ("collab", player_state.collab)):
            if member and member_matches(state, me, player, pos, member, wanted, frame):
                out.append(member)
        for member in player_state.back:
            if member_matches(state, me, player, "back", member, wanted, frame):
                out.append(member)
    return out


def all_stage_tag(state: GameState, player: int, tag: str) -> bool:
    hms = state.players[player].holomems()
    return bool(hms) and all(tag in state.top_def(member).tags for member in hms)


def stacked(member: Holomem) -> list[int]:
    """「重なっているホロメン」：最上面以外、下面的成員卡（4.4.8、Q573、Q577）。"""
    return member.stack[:-1]


def is_second_players_first_turn(state: GameState, player: int) -> bool:
    return player != state.first_player and state.players[player].turns_taken == 1 and state.turn_player == player


# ================================================================ 數量運算式


def effect_amount(state: GameState, frame: Frame, amount) -> int:
    if isinstance(amount, int):
        return amount
    name, *args = amount
    player = frame.data["player"]
    player_state, opponent_state = state.players[player], state.players[1 - player]
    if name == "per_archive_support":  # 自分のアーカイブのサポートカード1枚につき
        return args[0] * sum(1 for card_id in player_state.archive if state.card(card_id).card_type == "support")
    if name == "per_archive_advent_or_cheer":  # [#Adventを持つホロメンとエール]1枚につき
        return args[0] * sum(1 for card_id in player_state.archive
                             if state.card(card_id).card_type == "cheer"
                             or (state.card(card_id).is_holomem and "#Advent" in state.card(card_id).tags))
    if name == "per_archive_name":  # 自分のアーカイブの〈牛丼〉1枚につき
        return args[0] * sum(1 for card_id in player_state.archive if state.card(card_id).has_name(args[1]))
    if name == "per_stage_tag":  # 自分のステージの#Adventを持つホロメン1人につき
        return args[0] * sum(1 for member in player_state.holomems() if args[1] in state.top_def(member).tags)
    if name == "stage_cheers_both":  # お互いのステージのエール1枚につき
        return sum(1 for side_state in (player_state, opponent_state) for member in side_state.holomems() for card_id in member.attached if state.card(card_id).card_type == "cheer")
    if name == "per_target_cheer":  # そのホロメンのエール1枚につき（args[1]：選到的成員存在哪個變數）
        uid = frame.data["v"].get(args[1])
        return args[0] * sum(state.card(card_id).card_type == "cheer" for card_id in engine.find_member(state, uid).attached)
    if name == "per_holopower":  # 自分のホロパワー1枚につき
        return args[0] * len(player_state.holopower)
    if name == "var":
        return frame.data["v"].get(args[0], 0) * (args[1] if len(args) > 1 else 1)
    raise KeyError(name)


# ================================================================ 共用動作
#
# 每個動作：fn(state, frame, params) -> bool。回傳 True 代表做完、前進到下一個動作；
# 回傳 False 代表停下來等選擇或等子流程（之後會再呼叫同一個動作）。
# 動作自己的暫存放在 frame.data["os"]，前進時清空。


def _op_memory(frame: Frame) -> dict:
    return frame.data.setdefault("os", {})


def _ask(state, frame, player, kind, options, **info):
    # 告訴玩家是哪個效果在問（卡號:能力），這是公開資訊
    return engine.ask(state, frame, player, kind, options, effect=frame.data.get("eid"), **info)


def op_draw(state, frame, params):
    engine._draw(state, frame.data["player"], effect_amount(state, frame, params["n"]))
    return True


def op_require(state, frame, params):
    """條件不成立就結束整個效果。"""
    if not COND[params["cond"]](state, frame):
        frame.data["stop"] = True
    return True


def pointless_choice(state) -> bool:
    """正在選成員，但下一句的條件選誰都不成立，所以選了也沒有作用（hBP09-022：ホロパワー不到 10 張）。"""
    frame = state.stack[-1] if state.stack else None
    if state.pending is None or state.pending.kind != "choose_holomem" or frame.kind != "effect":
        return False
    (name, params), *after = frame.data["ops"][frame.data["pc"]:]
    if name != "choose_holomem" or not after or after[0][0] != "require":
        return False
    met = COND[after[0][1]["cond"]]
    chosen = [option.args[0] if option.args else None for option in state.pending.options]
    return not any(met(state, replace(frame, data={**frame.data, "v": {**frame.data["v"], params["var"]: uid}})) for uid in chosen)


def op_choose_holomem(state, frame, params):
    """選一位符合條件的成員存到變數；沒有就存 None（10.7.2.3.4）。"""
    player = frame.data["player"]
    cands = holomems_matching(state, player, params["filter"], frame)
    if not cands:
        frame.data["v"][params["var"]] = None
        return True
    opts = [Action("choose_holomem", (member.uid,)) for member in cands]
    if params.get("optional"):
        opts.append(Action("skip"))
    answer = _ask(state, frame, params.get("chooser_opp") and 1 - player or player, params.get("prompt", "choose_holomem"), opts)
    if answer is None:
        return False
    frame.data["v"][params["var"]] = answer.args[0] if answer.kind == "choose_holomem" else None
    return True


def _target_uid(frame, params):
    if "var" in params:
        return frame.data["v"].get(params["var"])
    if params.get("self"):
        return frame.data.get("uid")
    return None


def op_special_damage(state, frame, params):
    """特殊ダメージ（5.22、12.3.4.5.1 以外的傷害）。"""
    op_memory = _op_memory(frame)
    if op_memory.get("pushed"):
        return True
    uid = _target_uid(frame, params)
    if uid is None or not engine.on_stage(state, uid):
        return True
    amount = effect_amount(state, frame, params["amount"])
    op_memory["pushed"] = True
    engine.push(state, "damage", target=uid, amount=amount, kind="special", src_player=frame.data["player"],
                src_uid=frame.data.get("uid"))
    return False


def op_send_cheer(state, frame, params):
    """エールを送る（5.21）。source：cheer_deck_top / archive / cheer_deck_search。
    to：變數名、"self"（這位成員），或篩選條件（由玩家選）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if "card" not in op_memory:
        src = op_memory["source"] = params["source"]  # source 只給畫面用：翻開的吶喊放在哪一區旁邊
        if src == "cheer_deck_top":
            if not player_state.cheer_deck:
                return True
            op_memory["card"] = player_state.cheer_deck.pop(0)
        elif src in ("archive", "cheer_deck_search"):
            zone = player_state.archive if src == "archive" else player_state.cheer_deck
            colors = []
            for card_id in zone:
                number = state.card_number[card_id]
                if state.card(card_id).card_type == "cheer" and number not in colors:
                    colors.append(number)
            if not colors:
                return True
            opts = [Action("choose_card", (number,)) for number in colors]
            if src == "cheer_deck_search" or params.get("optional"):
                opts.append(Action("skip"))  # 10.7.2.3.5：非公開領域可以不選
            answer = _ask(state, frame, player, "choose_cheer", opts, source=src)
            if answer is None:
                return False
            if answer.kind == "skip":
                if src == "cheer_deck_search":
                    engine._shuffle(state, player_state.cheer_deck)
                return True
            card_id = next(card_id for card_id in zone if state.card_number[card_id] == answer.args[0])
            zone.remove(card_id)
            op_memory["card"] = card_id
            if src == "cheer_deck_search":
                engine._shuffle(state, player_state.cheer_deck)
        else:
            raise KeyError(src)
    to = params["to"]
    if to == "self":
        uid = frame.data.get("uid")
        target = uid if uid is not None and engine.on_stage(state, uid) else None
    elif isinstance(to, str):
        target = frame.data["v"].get(to)
        target = target if target is not None and engine.on_stage(state, target) else None
    else:
        cands = holomems_matching(state, player, to, frame)
        if not cands:
            target = None
        else:
            answer = _ask(state, frame, player, "send_cheer", [Action("send_cheer", (member.uid,)) for member in cands],
                          card=state.card_number[op_memory["card"]])
            if answer is None:
                return False
            target = answer.args[0]
    card_id = op_memory["card"]
    if target is None:  # 送不出去：從牌組來的放回原處，其餘留在存檔區（1.3.2）
        if params["source"] == "cheer_deck_top":
            player_state.cheer_deck.insert(0, card_id)
        elif params["source"] == "archive":
            player_state.archive.append(card_id)
        else:
            player_state.cheer_deck.append(card_id)
        return True
    engine.find_member(state, target).attached.append(card_id)
    return True


def op_search_deck(state, frame, params):
    """從牌組找符合條件的卡公開，加入手牌、放上舞台（to=stage）或放進存檔區（to=archive），然後洗牌。
    非公開領域可以不選（10.7.2.3.5、Q97、Q639）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("got", 0)
    limit = params.get("max", 1)
    engine.remember_holopower(state, player)  # 舞台滿了放不下，照樣看得到牌組（Q492）
    while op_memory["got"] < limit:
        room = params.get("to") != "stage" or player_state.stage_count() < engine.STAGE_LIMIT
        names = []
        if room:
            for card_id in player_state.deck:
                number = state.card_number[card_id]
                if number not in names and card_matches(state.card(card_id), params["filter"]):
                    names.append(number)
        if not names:
            break
        answer = _ask(state, frame, player, "search_deck", [Action("choose_card", (number,)) for number in names] + [Action("skip")],
                      got=op_memory["got"])
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.deck if state.card_number[card_id] == answer.args[0])
        player_state.deck.remove(card_id)
        if params.get("to") == "stage":
            engine.enter_stage(state, player, card_id)
        elif params.get("to") == "archive":
            player_state.archive.append(card_id)
        else:
            engine.reveal(state, player, [card_id], "deck")
            player_state.hand.append(card_id)
        if "names_var" in params:
            frame.data["v"][params["names_var"]] = list(state.card(card_id).names)
        op_memory["got"] += 1
    frame.data["v"][params.get("var", "found")] = op_memory["got"]
    # 「A と B 1枚ずつ…そしてデッキをシャッフル」拆成兩次找（hBP09-048 等）：洗牌只有最後一次，畫面也只播最後一次。
    # 中間那次照樣用亂數洗：結果一樣隨機，以前的紀錄才重現得出來
    after = frame.data["ops"][frame.data["pc"] + 1:][:1]
    engine._shuffle(state, player_state.deck, show=not (after and after[0][0] in ("search_deck", "search_color", "search_same_name")))
    return True


def op_look_top(state, frame, params):
    """デッキの上から n 枚を見る；條件符合的公開加入手牌；剩下的依喜歡的順序放回牌組底。
    each：條件清單，「[A と B]1枚ずつ」每個條件最多拿 1 張（條件之間不重疊）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if "looked" not in op_memory:
        count = min(params["n"], len(player_state.deck))
        op_memory["looked"] = player_state.deck[:count]
        op_memory["look"] = "deck"  # 只給畫面用：正在看哪一副牌的上面幾張（replay_view._looking）
        del player_state.deck[:count]
        op_memory["taken"] = 0
        op_memory["left"] = list(range(len(params["each"]))) if "each" in params else None
        engine.remember_seen(state, player, op_memory["looked"])
    looked = op_memory["looked"]
    limit = params.get("max", 99)

    def fits(card):
        return [slot for slot in op_memory["left"] if card_matches(card, params["each"][slot])] if "each" in params else card_matches(card, params["filter"])

    while op_memory["taken"] < limit and not op_memory.get("done_pick"):
        names = []
        for card_id in looked:
            number = state.card_number[card_id]
            if number not in names and fits(state.card(card_id)):
                names.append(number)
        if not names:
            break
        answer = _ask(state, frame, player, "look_pick", [Action("choose_card", (number,)) for number in names] + [Action("skip")])
        if answer is None:
            return False
        if answer.kind == "skip":
            op_memory["done_pick"] = True
            break
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        if "each" in params:
            op_memory["left"].remove(fits(state.card(card_id))[0])
        looked.remove(card_id)
        engine.reveal(state, player, [card_id], "deck")
        player_state.hand.append(card_id)
        op_memory["taken"] += 1
    while looked:  # 好きな順でデッキの下に戻す
        names = []
        for card_id in looked:
            if state.card_number[card_id] not in names:
                names.append(state.card_number[card_id])
        answer = _ask(state, frame, player, "to_deck_bottom", [Action("to_deck_bottom", (number,)) for number in names])
        if answer is None:
            return False
        card_id = next(card_id for card_id in looked if state.card_number[card_id] == answer.args[0])
        looked.remove(card_id)
        player_state.deck.append(card_id)
        engine.remember_bottom(state, player, card_id)
    return True


def op_cost(state, frame, params):
    """「〜できる:」的費用。玩家可以選擇不付；付了就把 v['paid'] 設成 True。
    what：stage_cheer / hand_support / self_nonpurple_cheer / stacked_self / stacked_debut_self /
          stacked_gigi / back_debut_to_deck_bottom / stage_cheer_to_cheer_deck_bottom
    filter：stage_cheer 限定哪些成員身上的エール"""
    player = frame.data["player"]
    player_state = state.players[player]
    what = params["what"]
    choices: list[tuple[Action, tuple]] = []
    if what in ("stage_cheer", "stage_cheer_to_cheer_deck_bottom"):
        for member in holomems_matching(state, player, params.get("filter", {}), frame):
            seen = set()
            for card_id in member.attached:
                number = state.card_number[card_id]
                if state.card(card_id).card_type == "cheer" and number not in seen:
                    seen.add(number)
                    choices.append((Action("pay", (member.uid, number)), ("attached", member.uid, number)))
    elif what == "self_nonpurple_cheer":
        member = engine.find_member(state, frame.data["uid"])
        seen = set()
        for card_id in member.attached:
            card = state.card(card_id)
            if card.card_type == "cheer" and "purple" not in card.colors and card.number not in seen:
                seen.add(card.number)
                choices.append((Action("pay", (member.uid, card.number)), ("attached", member.uid, card.number)))
    elif what == "hand_support":
        seen = set()
        for card_id in player_state.hand:
            number = state.card_number[card_id]
            if state.card(card_id).card_type == "support" and number not in seen:
                seen.add(number)
                choices.append((Action("pay", (number,)), ("hand", number)))
    elif what in ("stacked_self", "stacked_debut_self", "stacked_gigi"):
        members = [engine.find_member(state, frame.data["uid"])] if what != "stacked_gigi" else \
            holomems_matching(state, player, {"name": "ジジ・ムリン"})
        for member in members:
            seen = set()
            for card_id in stacked(member):
                number = state.card_number[card_id]
                if what == "stacked_debut_self" and state.card(card_id).bloom_level != "debut":
                    continue
                if number not in seen:
                    seen.add(number)
                    choices.append((Action("pay", (member.uid, number)), ("stacked", member.uid, number)))
    elif what == "back_debut_to_deck_bottom":
        for member in player_state.back:
            if state.top_def(member).bloom_level == "debut":
                choices.append((Action("pay", (member.uid,)), ("back_debut", member.uid)))
    else:
        raise KeyError(what)
    frame.data["v"]["paid"] = False
    if not choices:
        return True
    opts = [choice[0] for choice in choices]
    if not params.get("mandatory"):
        opts.append(Action("skip"))
    answer = _ask(state, frame, player, "pay_cost", opts, what=what)
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    spec = next(choice[1] for choice in choices if choice[0] == answer)
    if spec[0] == "attached":
        member = engine.find_member(state, spec[1])
        card_id = next(card_id for card_id in member.attached if state.card_number[card_id] == spec[2])
        member.attached.remove(card_id)
        if what == "stage_cheer_to_cheer_deck_bottom":
            player_state.cheer_deck.append(card_id)
            engine.note_placed(state, player, card_id, "bottom")
        else:
            player_state.archive.append(card_id)
    elif spec[0] == "hand":
        player_state.archive.append(engine._take_from_hand(state, player, spec[1]))
    elif spec[0] == "stacked":
        member = engine.find_member(state, spec[1])
        card_id = next(card_id for card_id in stacked(member) if state.card_number[card_id] == spec[2])
        member.stack.remove(card_id)
        player_state.archive.append(card_id)
    elif spec[0] == "back_debut":  # Q562、Q563：付いているカードはアーカイブ
        member = engine.find_member(state, spec[1])
        player_state.back.remove(member)
        player_state.deck.extend(member.stack)
        player_state.archive.extend(member.attached)
        for card_id in member.stack:
            engine.remember_bottom(state, player, card_id)
    frame.data["v"]["paid"] = True
    return True


def op_if_paid(state, frame, params):
    if not frame.data["v"].get("paid"):
        frame.data["stop"] = True
    return True


def op_buff_arts(state, frame, params):
    """このターンの間、選んだホロメンのアーツ+X。"""
    uid = _target_uid(frame, params)
    amount = effect_amount(state, frame, params["amount"])
    if uid is not None and amount:
        state.turn_effects.append({"kind": "arts_plus", "uid": uid, "amount": amount})
    return True


def op_archive_to_hand(state, frame, params):
    """自分のアーカイブの（條件）1枚を手札に戻す。optional：「戻せる」可以不做。
    paid_tag：「戻したカードが#Xを持つ時」，後面接 if_paid（hBP01-074）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    names = []
    for card_id in player_state.archive:
        number = state.card_number[card_id]
        if number not in names and card_matches(state.card(card_id), params["filter"]):
            names.append(number)
    if not names:
        return True
    opts = [Action("choose_card", (number,)) for number in names] + ([Action("skip")] if params.get("optional") else [])
    answer = _ask(state, frame, player, "archive_to_hand", opts)
    if answer is None:
        return False
    if answer.kind == "skip":
        return True
    card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
    player_state.archive.remove(card_id)
    player_state.hand.append(card_id)
    if "paid_tag" in params:
        frame.data["v"]["paid"] = params["paid_tag"] in state.card(card_id).tags
    return True


def op_archive_to_stage(state, frame, params):
    """自分のアーカイブの（條件）ホロメン1枚をステージに出す（Liz SP，Q566）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    if player_state.stage_count() >= engine.STAGE_LIMIT:
        return True
    names = []
    for card_id in player_state.archive:
        number = state.card_number[card_id]
        if number not in names and card_matches(state.card(card_id), params["filter"]):
            names.append(number)
    if not names:
        return True
    answer = _ask(state, frame, player, "archive_to_stage", [Action("choose_card", (number,)) for number in names])
    if answer is None:
        return False
    card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
    player_state.archive.remove(card_id)
    frame.data["v"][params["var"]] = engine.enter_stage(state, player, card_id).uid
    return True


def op_send_archive_cheers(state, frame, params):
    """自分のアーカイブのエール min～max 枚をそのホロメンに送る（一次一張，可在達到 min 後停）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    op_memory.setdefault("sent", 0)
    uid = frame.data["v"].get(params["var"])
    if uid is None or not engine.on_stage(state, uid):
        return True
    member = engine.find_member(state, uid)
    while op_memory["sent"] < params["max"]:
        names = []
        for card_id in player_state.archive:
            number = state.card_number[card_id]
            if state.card(card_id).card_type == "cheer" and number not in names:
                names.append(number)
        if not names:
            break
        opts = [Action("choose_card", (number,)) for number in names]
        if op_memory["sent"] >= params["min"]:
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "choose_cheer", opts, sent=op_memory["sent"])
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        member.attached.append(card_id)
        op_memory["sent"] += 1
    return True


def op_archive_cheer_to_each(state, frame, params):
    """自分のアーカイブのエールを自分のホロメン全員に1枚ずつ送る（GiGi SP）。"""
    player = frame.data["player"]
    player_state = state.players[player]
    op_memory = _op_memory(frame)
    if "todo" not in op_memory:
        op_memory["todo"] = [member.uid for member in player_state.holomems()]
    while op_memory["todo"]:
        uid = op_memory["todo"][0]
        names = []
        for card_id in player_state.archive:
            number = state.card_number[card_id]
            if state.card(card_id).card_type == "cheer" and number not in names:
                names.append(number)
        if not names:
            break
        answer = _ask(state, frame, player, "choose_cheer", [Action("choose_card", (number,)) for number in names], to=uid)
        if answer is None:
            return False
        card_id = next(card_id for card_id in player_state.archive if state.card_number[card_id] == answer.args[0])
        player_state.archive.remove(card_id)
        if engine.on_stage(state, uid):
            engine.find_member(state, uid).attached.append(card_id)
        else:
            player_state.archive.append(card_id)
        op_memory["todo"].pop(0)
    return True


def op_swap_opp_center_back(state, frame, params):
    """相手のセンターホロメンとバックホロメン1人を交代させる。選ぶのは使用者（Q117），休息中也可（Q201）。"""
    player = frame.data["player"]
    opponent_state = state.players[1 - player]
    if not opponent_state.center or not opponent_state.back:
        return True
    answer = _ask(state, frame, player, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in opponent_state.back])
    if answer is None:
        return False
    member = engine.find_member(state, answer.args[0])
    index = opponent_state.back.index(member)
    opponent_state.back[index], opponent_state.center = opponent_state.center, member
    return True


def op_swap_opp_center_collab(state, frame, params):
    """相手のセンターポジションとコラボポジションのホロメンを入れ替える（Q567、Q568）。"""
    opponent_state = state.players[1 - frame.data["player"]]
    if opponent_state.center and opponent_state.collab:
        opponent_state.center, opponent_state.collab = opponent_state.collab, opponent_state.center
    return True


def op_opp_back_to_collab(state, frame, params):
    """相手のコラボがいない時、相手が自分のバックホロメン1人をコラボポジションに移動（Q346、Q349、Q369）。"""
    opponent = 1 - frame.data["player"]
    opponent_state = state.players[opponent]
    if opponent_state.collab or not opponent_state.back:
        return True
    answer = _ask(state, frame, opponent, "choose_holomem", [Action("choose_holomem", (member.uid,)) for member in opponent_state.back])
    if answer is None:
        return False
    member = engine.find_member(state, answer.args[0])
    opponent_state.back.remove(member)
    opponent_state.collab = member
    return True


def op_biboo_tax(state, frame, params):
    """お互いのエールデッキの上から1枚をアーカイブする。アーカイブしたエール1色につき、自分のデッキを1枚引く。"""
    player = frame.data["player"]
    colors = set()
    for side in (player, 1 - player):
        side_state = state.players[side]
        if side_state.cheer_deck:
            card_id = side_state.cheer_deck.pop(0)
            side_state.archive.append(card_id)
            colors.update(state.card(card_id).colors)
    engine._draw(state, player, len(colors))
    return True


def op_return_stacked_to_hand(state, frame, params):
    """選んだホロメンに重なっているホロメン1～2枚を手札に戻す（Q577：最上面不行）。"""
    player = frame.data["player"]
    op_memory = _op_memory(frame)
    op_memory.setdefault("n", 0)
    uid = frame.data["v"].get(params["var"])
    if uid is None:
        return True
    member = engine.find_member(state, uid)
    while op_memory["n"] < params["max"] and stacked(member):
        names = []
        for card_id in stacked(member):
            if state.card_number[card_id] not in names:
                names.append(state.card_number[card_id])
        opts = [Action("choose_card", (number,)) for number in names]
        if op_memory["n"] >= params["min"]:
            opts.append(Action("skip"))
        answer = _ask(state, frame, player, "return_stacked", opts)
        if answer is None:
            return False
        if answer.kind == "skip":
            break
        card_id = next(card_id for card_id in stacked(member) if state.card_number[card_id] == answer.args[0])
        member.stack.remove(card_id)
        state.players[player].hand.append(card_id)
        op_memory["n"] += 1
    frame.data["v"]["returned"] = op_memory["n"]
    return True


def op_hand_to_deck_bottom(state, frame, params):
    player = frame.data["player"]
    player_state = state.players[player]
    if frame.data["v"].get(params.get("if_var", ""), params.get("if_min", 0)) < params.get("if_min", 0) or not player_state.hand:
        return True
    names = []
    for card_id in player_state.hand:
        if state.card_number[card_id] not in names:
            names.append(state.card_number[card_id])
    answer = _ask(state, frame, player, "to_deck_bottom", [Action("to_deck_bottom", (number,)) for number in names])
    if answer is None:
        return False
    card_id = engine._take_from_hand(state, player, answer.args[0])
    player_state.deck.append(card_id)
    engine.remember_bottom(state, player, card_id)
    return True


OPS = {
    "draw": op_draw,
    "require": op_require,
    "choose_holomem": op_choose_holomem,
    "special_damage": op_special_damage,
    "send_cheer": op_send_cheer,
    "search_deck": op_search_deck,
    "look_top": op_look_top,
    "cost": op_cost,
    "if_paid": op_if_paid,
    "buff_arts": op_buff_arts,
    "archive_to_hand": op_archive_to_hand,
    "archive_to_stage": op_archive_to_stage,
    "send_archive_cheers": op_send_archive_cheers,
    "archive_cheer_to_each": op_archive_cheer_to_each,
    "swap_opp_center_back": op_swap_opp_center_back,
    "swap_opp_center_collab": op_swap_opp_center_collab,
    "opp_back_to_collab": op_opp_back_to_collab,
    "biboo_tax": op_biboo_tax,
    "return_stacked_to_hand": op_return_stacked_to_hand,
    "hand_to_deck_bottom": op_hand_to_deck_bottom,
}


# ================================================================ 條件


def _player_of(frame):
    return frame.data["player"]


COND = {
    "second_players_first_turn": lambda state, frame: is_second_players_first_turn(state, _player_of(frame)),
    "all_advent": lambda state, frame: all_stage_tag(state, _player_of(frame), "#Advent"),
    "archive_support_ge_4": lambda state, frame: sum(1 for card_id in state.players[_player_of(frame)].archive
                                                     if state.card(card_id).card_type == "support") >= 4,
}


# ================================================================ 效果資料

ADVENT, JUSTICE = "#Advent", "#Justice"


OPP_BACK = {"side": "opp", "pos": ("back",)}


OPP_ANY = {"side": "opp"}


EFFECTS: dict[str, dict] = {}


def effect(card, ability, jp, timing, condition, target, ops, **extra):
    EFFECTS[f"{card}:{ability}"] = dict(card=card, ability=ability, jp=jp, timing=timing, condition=condition,
                                         target=target, ops=ops, **extra)


# ================================================================ 共用掛鉤（engine 呼叫）


def _oshi_ability(state, player, kind):
    return EFFECTS.get(f"{state.card_number[state.players[player].oshi]}:{kind}")


def can_attach(state: GameState, member: Holomem, number: str) -> bool:
    """5.17.3：マスコット、ツール各 1 張；卡片自己限定付給誰（例如「自分の〈AZKi〉だけに付けられ」）。"""
    card = card_db()[number]
    rule = EFFECTS.get(f"{number}:static") or {}
    if rule.get("attach_name") and not state.top_def(member).has_name(rule["attach_name"]):
        return False
    if card.support_type == "tool":
        return passive.can_attach_tool(state, member, number)
    if card.support_type == "mascot":
        return not any(state.card(card_id).support_type == card.support_type for card_id in member.attached)
    if card.support_type == "fan":
        return rule.get("attach_unlimited", False) or not any(state.card_number[card_id] == number for card_id in member.attached)
    return False


def on_attached(state: GameState, player: int, member: Holomem, card_id: int) -> None:
    """支援卡付到成員身上之後（從手牌、牌組、存檔區都算）：「〜が付いた時」「〜に付けた時」。"""
    passive.on_tool_attached(state, player, member, card_id)
    passive.on_miofa_attached(state, player, member, card_id)


@lru_cache(maxsize=None)
def _static_field(number: str, ability: str, key: str):
    """效果資料的某一欄。EFFECTS 載入後就不會再變，所以可以記起來（每個檢查時機都要查很多次）。"""
    return (EFFECTS.get(f"{number}:{ability}") or {}).get(key)


def still_attachable(state: GameState, member: Holomem, card_id: int) -> bool:
    name = _static_field(state.card_number[card_id], "static", "attach_name")
    return not name or state.top_def(member).has_name(name)


def on_arts_used(state: GameState, player: int, member: Holomem, art: int, again: bool) -> None:
    """「アーツを使った時」的自動能力進入待機（10.8.2），藝能結束後的檢查時機處理。"""
    ability = _oshi_ability(state, player, "stage")
    if ability and ability.get("on_arts_used_name") and state.top_def(member).has_name(ability["on_arts_used_name"]) \
            and ability.get("on_arts_used_number") in (None, passive.arts_number(state, member)):
        engine.add_trigger(state, player, f"{state.card_number[state.players[player].oshi]}:stage", member.uid, state.players[player].oshi)
    pos = state.find_holomem(member.uid)[1]
    for card_id in member.attached:
        ability = EFFECTS.get(f"{state.card_number[card_id]}:static")
        cond = ability and ability.get("on_arts_used_attached")
        if cond and pos in cond.get("pos", (pos,)) and state.top_def(member).bloom_level in cond.get("levels", ("debut", "first", "second", "spot")) \
                and ("name" not in cond or state.top_def(member).has_name(cond["name"])):
            engine.add_trigger(state, player, f"{state.card_number[card_id]}:arts_used", member.uid, card_id)
    if not again and any(turn_effect["kind"] == "arts_again" and turn_effect["uid"] == member.uid for turn_effect in state.turn_effects):
        engine.add_trigger(state, player, "rule:arts_again", member.uid, None, art=art)  # 5.25.1
    passive.on_repeatable_arts(state, player, member, art, pos)


def on_performance_start(state: GameState, player: int) -> None:
    passive.on_opp_performance_start(state, 1 - player)
    for pos in ("center", "collab"):
        member = getattr(state.players[player], pos)
        if not member:
            continue
        ability = EFFECTS.get(f"{state.card_number[member.top]}:gift")
        if ability and ability.get("on_performance_start") and pos in ability["on_performance_start"]:
            engine.add_trigger(state, player, f"{state.card_number[member.top]}:gift", member.uid, member.top)


def on_effect_done(state: GameState, data: dict) -> None:
    """推しスキル「相手のホロメン1人に特殊ダメージを与えた時に使える」（12.1.5.3、Q752：只打到 1 人時）。"""
    hits = data.get("special_hits") or []
    player = data["player"]
    if len(hits) != 1:
        return
    ability = _oshi_ability(state, player, "oshi")
    player_state = state.players[player]
    if ability and ability.get("trigger") == "single_special_hit" and not player_state.oshi_skill_done and len(player_state.holopower) >= ability["cost"]:
        engine.add_trigger(state, player, f"{state.card_number[player_state.oshi]}:oshi", None, player_state.oshi)


def more_down_abilities(state: GameState, player: int, other_member: Holomem) -> list[dict]:
    """11.3.1.1：卡片的「ダウンした時」「ダウンさせた時」。player 是被擊倒成員的主人。"""
    out = []
    player_state = state.players[player]
    opp_turn = state.turn_player != player
    for member in player_state.holomems():
        number = state.card_number[member.top]
        ability = EFFECTS.get(f"{number}:gift")
        if ability and ability.get("on_down") == "own_name_opp_turn" and opp_turn and state.top_def(other_member).has_name(ability["down_name"]):
            key = ("gift_name", player, number)
            if not engine.used_this_turn(state, key) and not any(entry.get("key") == key for entry in out):
                out.append({"player": player, "eid": f"{number}:gift", "uid": member.uid, "ops": ability["ops"], "key": key})
        if ability and ability.get("on_down") == "center_tag_from_collab" and opp_turn and member is player_state.collab and other_member is player_state.center \
                and ability["down_tag"] in state.top_def(other_member).tags:  # hBP07-022
            out.append({"player": player, "eid": f"{number}:gift", "uid": member.uid, "ops": ability["ops"]})
    for card_id in other_member.attached:  # ファン：「相手のターンで、このファンが付いているホロメンがダウンした時」
        ability = EFFECTS.get(f"{state.card_number[card_id]}:static")
        if ability and ability.get("on_down_attached") == "opp_turn" and opp_turn:
            out.append({"player": player, "eid": f"{state.card_number[card_id]}:static", "uid": other_member.uid, "ops": ability["ops"]})
    if other_member.last_hit and other_member.last_hit[0] is not None and engine.on_stage(state, other_member.last_hit[0]):
        owner, _, src = state.find_holomem(other_member.last_hit[0])
        if owner != player:
            for card_id in src.attached:  # ツール「◆1st以上の〈X〉に付いていたら…相手のホロメンをダウンさせた時」（hSD21-008）
                eid = f"{state.card_number[card_id]}:downed"
                ability = EFFECTS.get(eid)
                if not ability:
                    continue
                if ability.get("holder_buzz"):  # 「◆Buzzホロメンに付いていたら…[ターンに1回]」（hBP08-102）
                    key = ("tool_downed", card_id)
                    if state.top_def(src).buzz and not engine.used_this_turn(state, key):
                        out.append({"player": owner, "eid": eid, "uid": src.uid, "ops": ability["ops"], "key": key})
                elif state.top_def(src).has_name(ability["holder_name"]) and levels_of(state, src) & {"first", "second"}:
                    out.append({"player": owner, "eid": eid, "uid": src.uid, "ops": ability["ops"]})
            number = state.card_number[src.top]
            ability = EFFECTS.get(f"{number}:gift")
            if ability and ability.get("on_down") == "downed_by_self_repeat":  # Q773：可以再次發動
                out.append({"player": owner, "eid": f"{number}:gift", "uid": src.uid, "ops": ability["ops"]})
            pos = state.find_holomem(other_member.uid)[1]
            for turn_effect in state.turn_effects:  # hBP06-095「…相手のセンターホロメンをダウンさせた時、相手のライフ-1」
                if (turn_effect["kind"] == "down_center_life" and turn_effect["player"] == owner and pos == "center"
                        and turn_effect["tag"] in state.top_def(src).tags):
                    out.append({"player": owner, "eid": turn_effect["eid"], "uid": src.uid, "ops": [("life_damage", {"side": "opp"})]})
                if (turn_effect["kind"] == "down_center_swap" and turn_effect["player"] == owner and pos == "center" and other_member.last_hit[1] == "arts"
                        and state.top_def(src).has_name(turn_effect["name"])):  # hBP10-092（Q806：特殊傷害不算；Q818、Q819：擊倒處理前交換）
                    out.append({"player": owner, "eid": turn_effect["eid"], "uid": src.uid, "ops": [("opp_swaps_center", {})]})
                if turn_effect["kind"] == "down_draw" and turn_effect["uid"] == src.uid and other_member.last_hit[1] == "arts":  # hEB01-028
                    out.append({"player": owner, "eid": turn_effect["eid"], "uid": src.uid, "ops": [("draw", {"n": turn_effect["amount"]})]})
            out += passive.oshi_down_abilities(state, owner, src, other_member)
    return out


def reduce_damage(state: GameState, owner: int, data: dict) -> None:
    """軽減（5.22.3）：hBP08-094「次の相手のターンの間、選んだホロメンがセンターポジションで最初に受けるアーツダメージ-300」。
    真的要受到藝能傷害時才用掉（Q680）；特殊傷害不算（Q678）。"""
    passive.more_damage_taken(state, data)
    if passive.arts_not_reduced(state, data):  # 5.22.3.1、5.22.4：不能減，也不能「受けない」（hBP10-026）
        return
    passive.back_guard(state, owner, data)
    passive.fan_guard(state, data)
    passive.tsuzuri_guard(state, owner, data)
    passive.reduce_damage_from_first(state, owner, data)
    if data["kind"] == "arts" and data["amount"] > 0:  # 「このホロメンが受けるアーツダメージ-N」（hSD21-002、004）
        minus = _static_field(state.card_number[engine.find_member(state, data["target"]).top], "gift", "arts_damage_minus")
        if minus:
            data["amount"] = max(0, data["amount"] - minus)
        passive.guard_range(state, owner, data)
    if data["kind"] != "arts" or data["amount"] <= 0 or state.turn_player == owner:
        return
    if state.find_holomem(data["target"])[1] != "center":
        return
    for turn_effect in state.turn_effects:
        if turn_effect["kind"] == "first_arts_minus" and turn_effect["uid"] == data["target"]:
            data["amount"] = max(0, data["amount"] - turn_effect["amount"])
            engine.log_effect_fired(state, owner, turn_effect["eid"], data["target"])
            state.turn_effects.remove(turn_effect)
            passive.guard_range(state, owner, data)  # 減完才落在範圍內也算（10.11.2.3：順序由受傷的一方決定）
            return


# ================================================================ 能不能用


def _hand_without(state, player):
    return len(state.players[player].hand) - 1


PLAYABLE = {
    "stage_not_full": lambda state, player: state.players[player].stage_count() < engine.STAGE_LIMIT,
    "opp_center_and_back": lambda state, player: bool(state.players[1 - player].center and state.players[1 - player].back),
    "retro_pc": lambda state, player: len(state.players[player].life) <= 3 and any(state.card(card_id).is_holomem for card_id in state.players[player].archive),
    "totsumachi": lambda state, player: (len(state.players[player].life) < len(state.players[1 - player].life)
                                         and state.players[1 - player].collab is None and bool(state.players[1 - player].back)),
    "hand_le_6": lambda state, player: _hand_without(state, player) <= 6 and bool(state.players[player].deck),
    "deck_not_empty": lambda state, player: bool(state.players[player].deck),
    "stage_has_cheer": lambda state, player: any(state.card(card_id).card_type == "cheer"
                                                 for member in state.players[player].holomems() for card_id in member.attached),
    "jailbreak": lambda state, player: all_stage_tag(state, player, ADVENT) and (
        state.players[1 - player].center is not None or any(state.card(card_id).card_type == "cheer" for card_id in state.players[player].archive)),
    "jjlt": lambda state, player: all_stage_tag(state, player, JUSTICE) and any(len(member.stack) > 1 for member in state.players[player].holomems()),
}


USABLE = {
    "deck_not_empty": lambda state, player: bool(state.players[player].deck),
    "opp_nondebut_back": lambda state, player: any(state.top_def(member).bloom_level != "debut" for member in state.players[1 - player].back),
    "any_cheer_deck": lambda state, player: bool(state.players[player].cheer_deck or state.players[1 - player].cheer_deck),
    "opp_center": lambda state, player: state.players[1 - player].center is not None,
    "opp_center_and_collab": lambda state, player: bool(state.players[1 - player].center and state.players[1 - player].collab),
    "liz_sp": lambda state, player: state.players[player].stage_count() < engine.STAGE_LIMIT and any(
        state.card(card_id).is_holomem and JUSTICE in state.card(card_id).tags for card_id in state.players[player].archive),
}


# ================================================================ 持續效果的查詢


HP_BONUS: dict = {}  # kind -> fn(st, hm) -> int（passive.py 註冊）


ARTS_TEXT_BONUS: dict = {}  # kind -> fn(st, hm, p) -> int


ARTS_COST: dict = {}  # kind -> fn(st, hm, p, cost:list) -> list


ATTACHED_HP_BONUS: dict = {}  # kind -> fn(st, hm) -> int：付著的卡給的 HP


OTHER_BONUS: list = []  # fn(st, hm) -> int


# fn(state, member, cost:tuple) -> tuple：推しステージスキル這類改藝能費用的效果（不要改傳進來的 cost）。
# 結果只能由「成員最上面的卡」和「這位成員主人的推し」決定，observe 會記住算過的結果。
# 例外是 colorless_minus（這回合、指定的成員），observed_costs 會另外處理。
COST_MODS: list = []


COST_MOD_OSHI: set = set()  # 有 COST_MODS 的推し卡號：雙方的推し都不在這裡時，費用不會被 COST_MODS 改


_OWN_COST_KIND: dict = {}  # 卡號 -> 這張卡的藝能有沒有自己的費用修正


_MOD_COSTS: dict = {}  # (最上面的卡號, 主人的推し卡號) -> 各藝能的費用（只用在沒有自己費用修正的卡）


def hp_bonus(state: GameState, member: Holomem) -> int:
    bonus = 0
    num = state.card_number
    kind = _static_field(num[member.stack[-1]], "gift", "hp_bonus")
    if kind in HP_BONUS:
        bonus += HP_BONUS[kind](state, member)
    elif kind == "per_cheer_10":
        bonus += 10 * sum(1 for card_id in member.attached if state.card(card_id).card_type == "cheer")
    for card_id in member.attached:  # マスコット HP+20（10.3.4.2：在舞台上才有效）
        kind = _static_field(num[card_id], "static", "hp_bonus")
        if kind is None:
            continue
        if kind == "mascot_20":
            bonus += 20
        elif kind in ATTACHED_HP_BONUS:
            bonus += ATTACHED_HP_BONUS[kind](state, member)
    return bonus


def arts_text_bonus(state: GameState, other_member: Holomem, art_index: int) -> int:
    """12.3.4.2：藝能文字對傷害的修正。"""
    ability = EFFECTS.get(f"{state.card_number[other_member.top]}:arts{art_index}")
    kind = ability and ability.get("arts_text_bonus")
    if not kind:
        return 0
    player = state.find_holomem(other_member.uid)[0]
    if kind == "per_cheer_20":
        return 20 * sum(1 for card_id in other_member.attached if state.card(card_id).card_type == "cheer")
    if kind == "no_stacked_20":
        return 20 if not stacked(other_member) else 0
    if kind == "no_stacked_90":
        return 90 if not stacked(other_member) else 0
    if kind in ARTS_TEXT_BONUS:
        return ARTS_TEXT_BONUS[kind](state, other_member, player)
    if kind == "laura":
        # 中心和聯動都要是 #Justice、都要有エール，而且兩邊有不同顏色的エール（OPEN_QUESTIONS）
        player_state = state.players[player]
        sides = []
        for member in (player_state.center, player_state.collab):
            if not member or JUSTICE not in state.top_def(member).tags:
                return 0
            colors = {color for card_id in member.attached if state.card(card_id).card_type == "cheer" for color in state.card(card_id).colors}
            if not colors:
                return 0
            sides.append(colors)
        return 20 if any(color != other_color for color in sides[0] for other_color in sides[1]) else 0
    raise KeyError(kind)


def arts_other_bonus(state: GameState, member: Holomem) -> int:
    """12.3.4.4：其他效果的增減（這回合的 buff、Popo）。"""
    bonus = sum(turn_effect["amount"] for turn_effect in state.turn_effects if turn_effect["kind"] == "arts_plus" and turn_effect["uid"] == member.uid)
    if state.top_def(member).name == "ジジ・ムリン" and not stacked(member):
        bonus += 20 * sum(1 for card_id in member.attached if state.card_number[card_id] == "hSD13-018")
    bonus += sum(turn_effect["amount"] for turn_effect in state.turn_effects if turn_effect["kind"] == "arts_plus_once" and turn_effect["uid"] == member.uid)
    for modifier in OTHER_BONUS:
        bonus += modifier(state, member)
    return bonus


def arts_cost(state: GameState, member: Holomem, art_index: int) -> tuple[str, ...]:
    art = state.top_def(member).arts[art_index]
    ability = EFFECTS.get(f"{state.card_number[member.top]}:arts{art_index}")
    kind = ability and ability.get("arts_cost")
    if not kind:  # 大部分的卡：卡面費用，只看其他卡的修正
        cost = art.cheers
        for modifier in COST_MODS:
            cost = modifier(state, member, cost)
        return cost
    minus = 0
    if kind == "biboo_colors":
        colors = set()
        for player_state in state.players:
            for card_id in player_state.archive:
                if state.card(card_id).card_type == "cheer":
                    colors.update(state.card(card_id).colors)
        minus = len(colors)
    elif kind == "life_le_3":
        player = state.find_holomem(member.uid)[0]
        minus = 2 if len(state.players[player].life) <= 3 else 0
    if kind in ARTS_COST:
        cost = ARTS_COST[kind](state, member, state.find_holomem(member.uid)[0], list(art.cheers))
    else:
        cost = list(art.cheers)
        for _ in range(minus):
            if "colorless" in cost:
                cost.remove("colorless")
    cost = tuple(cost)
    for modifier in COST_MODS:  # 推しステージスキル這類「自分の〈X〉全員のアーツに必要な」
        cost = modifier(state, member, cost)
    return cost


def cost_mods_on(state: GameState) -> bool:
    """這場有沒有會改費用的推し（推し整場不會換，observe 每次只問一次）。"""
    return any(state.card_number[player_state.oshi] in COST_MOD_OSHI for player_state in state.players)


def has_own_cost(number: str) -> bool:
    own = _OWN_COST_KIND.get(number)
    if own is None:
        own = _OWN_COST_KIND[number] = any(
            (EFFECTS.get(f"{number}:arts{art_index}") or {}).get("arts_cost") for art_index in range(len(card_db()[number].arts)))
    return own


def observed_costs(state: GameState, member: Holomem, player: int, mods_on: bool):
    """observe 用：這位成員（主人是 player）各藝能的費用；一定和卡面相同時回傳 None。"""
    number = state.card_number[member.top]
    if (has_own_cost(number) or passive.on_buzz(state, member, passive.MIC)
            or any(turn_effect["kind"] == "colorless_minus" and turn_effect["uid"] == member.uid for turn_effect in state.turn_effects)):
        return tuple(arts_cost(state, member, art_index) for art_index in range(len(card_db()[number].arts)))
    if not mods_on:
        return None
    key = (number, state.card_number[state.players[player].oshi])
    if key not in _MOD_COSTS:
        got = tuple(arts_cost(state, member, art_index) for art_index in range(len(card_db()[number].arts)))
        _MOD_COSTS[key] = None if got == tuple(art.cheers for art in card_db()[number].arts) else got
    return _MOD_COSTS[key]


def arts_can_target_back(state: GameState, member: Holomem, art_index: int) -> bool:
    ability = EFFECTS.get(f"{state.card_number[member.top]}:arts{art_index}")
    return bool(ability and ability.get("arts_can_target_back"))


def arts_targets(state: GameState, player: int, member: Holomem, art_index: int) -> list:
    """12.3.3.2：player 的這位成員用這個藝能時，可以選的對象。"""
    opponent_state = state.players[1 - player]
    center_only = EFFECTS.get(f"{state.card_number[member.top]}:arts{art_index}", {}).get("center_only")  # hBP01-009
    if passive.only_collab_targeted(state, 1 - player):
        return [] if center_only else [opponent_state.collab]  # Q44
    if center_only:
        return [opponent_state.center] if opponent_state.center else []
    front = [member for member in (opponent_state.center, opponent_state.collab) if member]
    return front + (list(opponent_state.back) if arts_can_target_back(state, member, art_index) else [])


def arts_ops(state: GameState, member: Holomem, art_index: int) -> list:
    ability = EFFECTS.get(f"{state.card_number[member.top]}:arts{art_index}")
    return list(ability["ops"]) if ability else []


effect("rule", "arts_again", "同じアーツをもう1回使える。", "5.25：用完藝能後馬上（其他成員不能先用，Q590）",
       "仍在中心／聯動、沒休息、費用夠（不看 9.2.1.5）", "重新選對象",
       [("arts_again", {})])


from . import ops, passive  # noqa: E402,F401  放在最後，避免循環 import
