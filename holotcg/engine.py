"""規則引擎主體。

用法：
    state = new_game(deck0, deck1, seed=1)
    while not state.over:
        state.pending.player      # 輪到誰選
        legal_actions(state)      # 所有合法動作
        apply(state, action)      # 原地執行；要保留舊場面先 state.copy()

流程用 Frame 堆疊表示：每個 Frame 是一段可暫停的流程，需要玩家選擇時就停下來，
選擇送回來後從同一步繼續。整個場面（含流程堆疊與亂數）都在 GameState 裡，所以能複製和還原。

條號指總合規則 ver. 1.10.1。卡片效果的資料與動作在 effects.py。
"""

from __future__ import annotations

import itertools
import random
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from .cards import card_db
from .state import Action, Decision, Frame, GameState, Holomem, PlayerState

HAND_SIZE = 7
MAX_MULLIGANS = 6  # 6.2.1.9.1
STAGE_LIMIT = 6  # 4.6.2.1


@dataclass(frozen=True)
class GameDeck:
    oshi: str
    main: dict[str, int]
    cheer: dict[str, int]


# ---------------------------------------------------------------- 對外介面


# 人要自己動手的選擇：按「結束」、把吶喊送給成員、依喜歡的順序放回牌組（最後一張也要自己放）、開局放好後台後按「設定完成」
OLD_MANUAL_KINDS = ("main", "performance", "send_cheer")  # 紀錄裡沒寫 manual_kinds 時用這組，舊紀錄才重現得出來
MANUAL_KINDS = OLD_MANUAL_KINDS + ("to_deck_bottom", "to_deck_top", "archive_to_deck_bottom", "archive_to_deck_top", "setup_back", "*")
# "*"：其他選擇只剩一個選項時也讓人自己選，不然會沒注意到發生了什麼。
# 例外：只剩「不選」（沒有東西可選），和只有一個自動能力在排順序
AUTO_ALONE = ("skip", "no", "no_response", "setup_no_center")


def _must_ask_anyway(state: GameState, kind: str, player: int, only: Action) -> bool:
    """只有一個選項時，要不要停下來等人選。"""
    if kind == "mulligan":  # 強制重抽也要留在紀錄裡，不然對手和重播看不到有重抽（Q120 不公開的是手牌內容）
        return True
    if player not in state.manual_steps:
        return False
    return kind in state.manual_kinds or ("*" in state.manual_kinds and kind != "trigger_order" and only.kind not in AUTO_ALONE)


def new_game(deck0: GameDeck, deck1: GameDeck, seed: int, manual_steps=(), manual_kinds=MANUAL_KINDS,
             old_record: bool = False) -> GameState:
    state = GameState(seed=seed, rng=random.Random(seed), manual_steps=tuple(manual_steps), manual_kinds=tuple(manual_kinds),
                      old_record=old_record)
    for player, deck in enumerate((deck0, deck1)):
        player_state = state.players[player]
        player_state.oshi = _new_card(state, deck.oshi, player)
        player_state.deck = [_new_card(state, number, player) for number, count in deck.main.items() for _ in range(count)]
        player_state.cheer_deck = [_new_card(state, number, player) for number, count in deck.cheer.items() for _ in range(count)]
    state.stack.append(Frame("setup"))
    run(state)
    return state


def legal_actions(state: GameState) -> list[Action]:
    return list(state.pending.options) if state.pending else []


def apply(state: GameState, action: Action) -> None:
    decision = state.pending
    if decision is None:
        raise ValueError("現在不需要任何選擇")
    if action not in decision.options:
        action = recorded_action(state, action)
    if action not in decision.options:
        raise ValueError(f"不合法的動作：{action}")
    state.history.append((decision.player, action))
    state.pending = None
    if state.fired is not None:
        state.fired = []
        state.fired_dice0 = len(state.dice)
        state.shown, state.placed, state.redraws, state.shuffled, state.strikes = [], [], [], [], []
        state.blow = state.cut = None
    state.stack[-1].answer = action
    run(state)


def recorded_action(state: GameState, action: Action) -> Action:
    """舊紀錄（format 1）的動作換成現在的名字：hBP09-014 放回吶喊、hBP07-010 拿聯動能量，以前是公開的 choose_card。"""
    new = {"to_cheer_deck_bottom": "cheer_to_bottom", "holopower_pick": "take_card"}.get(state.pending.kind)
    return Action(new, action.args) if state.old_record and new and action.kind == "choose_card" else action


def record(state: GameState, deck0: GameDeck, deck1: GameDeck) -> dict:
    """對局紀錄：牌組、亂數種子和每個選擇。用 replay() 可以完整重現。"""
    rec = {
        "format": 1 if state.old_record else 2,
        "seed": state.seed,
        "decks": [vars(deck0), vars(deck1)],
        "actions": [[player, action.to_json()] for player, action in state.history],
        "result": list(state.result) if state.result else None,
    }
    if state.resigned is not None:
        rec["resigned"] = state.resigned
    if state.manual_steps:
        rec["manual_steps"] = list(state.manual_steps)
        rec["manual_kinds"] = list(state.manual_kinds)
    return rec


def start_of(rec: dict) -> GameState:
    """對局紀錄的開頭場面（還沒做任何選擇）。"""
    return new_game(GameDeck(**rec["decks"][0]), GameDeck(**rec["decks"][1]), rec["seed"], rec.get("manual_steps", ()),
                    rec.get("manual_kinds", OLD_MANUAL_KINDS), old_record=rec.get("format", 1) < 2)


def replay(rec: dict) -> GameState:
    state = start_of(rec)
    for player, action in rec["actions"]:
        if state.pending is None or state.pending.player != player:
            raise ValueError("紀錄和引擎不一致")
        apply(state, Action.from_json(action))
    if rec.get("resigned") is not None:
        resign(state, rec["resigned"])
    return state


def resign(state: GameState, player: int) -> None:
    """投降：對手獲勝。不是動作，不在 history 裡，紀錄另外寫 resigned。"""
    if state.over or player not in (0, 1):
        raise ValueError("現在不能投降")
    state.result, state.resigned, state.pending = ("win", 1 - player), player, None


# ---------------------------------------------------------------- 執行迴圈


def run(state: GameState) -> None:
    while state.pending is None and state.result is None and state.stack:
        frame = state.stack[-1]
        HANDLERS[frame.kind](state, frame)


def ask(state: GameState, frame: Frame, player: int, kind: str, options: list[Action], **info) -> Action | None:
    """取得這一步的選擇。已經收到就回傳；只有一個選項就直接採用（人的選擇例外，見 _must_ask_anyway）；否則停下來等。"""
    if frame.answer is not None:
        answer, frame.answer = frame.answer, None
        return answer
    if not options:
        raise RuntimeError(f"{kind} 沒有任何合法選項")
    if len(options) == 1 and not _must_ask_anyway(state, kind, player, options[0]):
        return options[0]
    state.pending = Decision(player, kind, options, info)
    return None


def push(state: GameState, frame_kind: str, **data) -> None:
    state.stack.append(Frame(frame_kind, data=data))


def pop(state: GameState) -> None:
    state.stack.pop()


# ---------------------------------------------------------------- 畫面用：哪張卡發動了效果


def log_effect_fired(state: GameState, player: int, eid: str, uid: int | None, idle: bool = False, before: list | None = None) -> None:
    """記下一個發動的效果，給畫面標出是哪張卡。idle：條件不符，什麼都沒發生。不影響對局。
    before：效果開始前舞台上每位成員受的傷 [[uid, 傷害], ...]，動畫靠它分出哪些傷害是效果造成的。"""
    if state.fired is not None and not eid.startswith("rule:"):
        state.fired.append({"player": player, "eid": eid, "uid": uid, "turn": state.turn, "idle": idle, "dice_at": len(state.dice), "before": before})


def reveal(state: GameState, player: int, cids, zone: str) -> None:
    """效果「公開し」：player 把這些卡給對手看（對手記住），畫面要在桌子中央展示。zone 是卡原本在哪（deck、hand、holo）。"""
    remember_seen(state, 1 - player, list(cids))
    if state.fired is not None:
        state.shown.append({"player": player, "cards": [state.card_number[card_id] for card_id in cids], "zone": zone, "after": len(state.fired)})


def _snapshot(state: GameState) -> str:
    """場面的內容，用來看效果有沒有改變什麼。"""
    return repr((state.players, state.turn_effects, state.dice, state.result, len(state.triggers)))


def _damage_list(state: GameState) -> list:
    return [[member.uid, member.damage] for player_state in state.players for member in (player_state.center, player_state.collab, *player_state.back) if member]


def _watch_effect(state: GameState, data: dict, waiting: bool, done: bool = False) -> None:
    """效果真的開始作用時記一次。可以選擇不用的效果（選項裡有「不選」），等真的用了才記。"""
    if "fx" not in data:
        ability = data["eid"].split(":")[1]
        played = state.history and state.history[-1][1].kind == "oshi_skill" and ability in ("oshi", "sp")
        data["fx"] = _snapshot(state)
        data["fx_hurt"] = _damage_list(state)
        if ability == "support" or played:  # 手動打出的：一定有發動
            log_effect_fired(state, data["player"], data["eid"], data["uid"])
            data["fx"] = None
        return
    if data["fx"] is None:
        return
    if waiting and effects.pointless_choice(state):  # 條件已經不成立，選完才標「沒有作用」
        return
    optional = waiting and state.pending and any(option.kind in ("skip", "no") for option in state.pending.options)
    if _snapshot(state) != data["fx"] or (waiting and not optional):
        log_effect_fired(state, data["player"], data["eid"], data["uid"], before=data["fx_hurt"])
        data["fx"] = None
    elif optional:
        data["fx_asked"] = True
    elif done and not data.get("fx_asked"):
        log_effect_fired(state, data["player"], data["eid"], data["uid"], idle=True)


# ---------------------------------------------------------------- 小工具


def _new_card(state: GameState, number: str, owner: int) -> int:
    if number not in card_db():
        raise KeyError(number)
    state.card_number.append(number)
    state.owner.append(owner)
    return len(state.card_number) - 1


def _shuffle(state: GameState, cards: list[int], show: bool = True) -> None:
    """show=False：照樣洗，但畫面不播（同一個效果還要再找一次，最後才洗；op_search_deck）。"""
    state.rng.shuffle(cards)  # 5.6
    if show and state.fired is not None and len(cards) > 1:  # 畫面要播洗牌動畫
        entry = next(({"player": player, "zone": zone} for player, player_state in enumerate(state.players)
                      for zone, pile in (("deck", player_state.deck), ("cheer", player_state.cheer_deck), ("holo", player_state.holopower)) if pile is cards), None)
        if entry and entry not in state.shuffled:
            state.shuffled.append(entry)
    for player_state in state.players:
        if player_state.known_deck_bottom:  # 洗牌後就不再知道位置；主牌組和吶喊牌組記在同一份清單，只忘掉洗的那一副
            if cards is player_state.deck:
                player_state.known_deck_bottom[:] = [card_id for card_id in player_state.known_deck_bottom if card_id in player_state.cheer_deck]
            elif cards is player_state.cheer_deck:
                player_state.known_deck_bottom[:] = [card_id for card_id in player_state.known_deck_bottom if card_id not in cards]


def _draw(state: GameState, player: int, count: int = 1) -> int:
    """抽 count 張，回傳實際抽到幾張。牌組空了就抽不到（1.3.2），不會判敗。"""
    player_state = state.players[player]
    got = 0
    for _ in range(count):
        if not player_state.deck:
            break
        player_state.hand.append(player_state.deck.pop(0))
        got += 1
    return got


def _take_from_hand(state: GameState, player: int, number: str) -> int:
    hand = state.players[player].hand
    for index, card_id in enumerate(hand):
        if state.card_number[card_id] == number:
            return hand.pop(index)
    raise KeyError(number)


def _distinct_hand(state: GameState, player: int, pred) -> list[str]:
    seen: list[str] = []
    for card_id in state.players[player].hand:
        number = state.card_number[card_id]
        if number not in seen and pred(state.card(card_id)):
            seen.append(number)
    return seen


def _new_holomem(state: GameState, card_id: int) -> Holomem:
    member = Holomem(uid=state.next_uid, stack=[card_id], entered_turn=state.turn)
    state.next_uid += 1
    return member


def _remove_holomem(player_state: PlayerState, member: Holomem) -> None:
    if player_state.center is member:
        player_state.center = None
    elif player_state.collab is member:
        player_state.collab = None
    else:
        player_state.back.remove(member)


def _cheer_colors(state: GameState, member: Holomem) -> list[str]:
    out = []
    for card_id in member.attached:
        card = state.card(card_id)
        if card.card_type == "cheer":
            out.extend(card.colors)
    return out


def _can_pay(cost: tuple[str, ...], colors: list[str]) -> bool:
    """10.5.2：色アイコン各要 1 張同色，無色可用任何顏色。"""
    if len(colors) < len(cost):
        return False
    have = colors[:]
    for color in cost:
        if color == "colorless":
            continue
        if color not in have:
            return False
        have.remove(color)
    return True  # 張數夠、指定的顏色都有，剩下的一定夠付無色


def _payments(cost: tuple[str, ...], colors: list[str]) -> list[tuple[str, ...]]:
    """所有能支付 cost 的顏色組合（同色エール可互換，所以只列顏色）。"""
    return _payments_of(tuple(cost), tuple(sorted(colors)))


@lru_cache(maxsize=4096)
def _payments_of(cost: tuple[str, ...], colors: tuple[str, ...]) -> list[tuple[str, ...]]:
    have = Counter(colors)
    fixed: list[str] = []
    for color in cost:
        if color != "colorless":
            if have[color] <= 0:
                return []
            have[color] -= 1
            fixed.append(color)
    colorless_count = sum(1 for color in cost if color == "colorless")
    rest = sorted(have.elements())
    if len(rest) < colorless_count:
        return []
    combos = sorted(set(itertools.combinations(rest, colorless_count)))
    return [tuple(sorted(fixed + list(combo))) for combo in combos]


def max_hp_of(state: GameState, member: Holomem) -> int:
    """目前的最大 HP（卡片 HP 加上效果修正）。"""
    return state.top_def(member).hp + effects.hp_bonus(state, member)


def on_stage(state: GameState, uid: int) -> bool:
    try:
        state.find_holomem(uid)
        return True
    except KeyError:
        return False


def find_member(state: GameState, uid: int) -> Holomem:
    return state.find_holomem(uid)[2]


def used_this_turn(state: GameState, key) -> bool:
    return (state.turn, key) in state.once


def mark_used(state: GameState, key) -> None:
    state.once.append((state.turn, key))


def remember_seen(state: GameState, player: int, cids) -> None:
    state.players[player].seen.extend(cids)


def note_placed(state: GameState, player: int, card_id: int, end: str) -> None:
    """卡放回牌組的頂（top）或底（bottom）：雙方都看得到這件事，畫面播動畫用。不記是哪張卡，不影響對局。"""
    if state.fired is not None:
        state.placed.append({"player": player, "zone": "cheer" if state.card(card_id).card_type == "cheer" else "deck", "at": end})


def scene(state: GameState) -> GameState:
    """現在的場面，留給畫面用。引擎做完一個選擇會一路走到下一個選擇，中間發生好幾件事時，動畫靠這份分段照順序演。"""
    snapshot = state.copy()
    snapshot.fired, snapshot.shown, snapshot.placed, snapshot.shuffled, snapshot.strikes = (list(entries) for entries in (state.fired, state.shown, state.placed, state.shuffled, state.strikes))
    return snapshot


def note_returned(state: GameState, player: int, card_id: int, uid: int) -> None:
    """成員（uid）身上的卡回到手牌：回了哪張是公開的，畫面播動畫用（成員同時離場時，比較前後場面看不出來）。不影響對局。"""
    if state.fired is not None:
        state.placed.append({"player": player, "zone": "hand", "at": "hand", "number": state.card_number[card_id], "uid": uid})


def remember_bottom(state: GameState, player: int, card_id: int) -> None:
    note_placed(state, player, card_id, "bottom")
    state.players[player].known_deck_bottom.append(card_id)


def remember_top(state: GameState, player: int, card_id: int) -> None:
    """自己放回牌組頂的牌：之後只會從上面抽走或往上下加牌，洗牌前位置都推算得出來，所以和牌組底記在同一份清單。"""
    note_placed(state, player, card_id, "top")
    state.players[player].known_deck_bottom.append(card_id)


def remember_holopower(state: GameState, player: int) -> None:
    """自己看過整個牌組（或整疊ホロパワー）之後：牌組減掉看得到的牌，就知道ホロパワー裡是哪幾張。"""
    player_state = state.players[player]
    player_state.known_holopower = player_state.holopower[:]


def deck_to_holopower(player_state) -> None:
    """牌組頂 1 張變成ホロパワー（8.4）。裏向き，自己也不知道是哪張；自己放回牌組頂的牌例外。"""
    card_id = player_state.deck.pop(0)
    player_state.holopower.insert(0, card_id)
    if card_id in player_state.known_deck_bottom:
        player_state.known_holopower.append(card_id)


def add_trigger(state: GameState, player: int, eid: str, uid: int | None, src: int | None, **ctx) -> None:
    """10.8.2：自動能力進入待機狀態，下一個檢查時機處理。"""
    state.triggers.append({"player": player, "eid": eid, "uid": uid, "src": src, "ctx": ctx})


def enter_stage(state: GameState, player: int, card_id: int) -> Holomem:
    """把成員卡放到後排（4.6.3），並觸發「ステージに出た時」。"""
    other_member = _new_holomem(state, card_id)
    player_state = state.players[player]
    player_state.back.append(other_member)
    card = state.card(card_id)
    if "#Justice" in card.tags and card.bloom_level in ("debut", "spot"):
        for member in (player_state.center, player_state.collab):  # hSD13-014：[センターポジション・コラボポジション限定]
            if member and state.card_number[member.top] == "hSD13-014" and not used_this_turn(state, ("cecilia", member.uid)):
                mark_used(state, ("cecilia", member.uid))  # [ターンに1回]
                add_trigger(state, player, "hSD13-014:gift", member.uid, member.top)
    return other_member


def archive_holopower(state: GameState, player: int, count: int) -> list[int]:
    """把ホロパワー最上面（最新放的，Q182）count 張放進存檔區，回傳是哪幾張。推しスキル的費用、能力的費用都走這裡。"""
    player_state = state.players[player]
    cards = player_state.holopower[:count]
    del player_state.holopower[:count]
    if player_state.known_holopower:
        player_state.known_holopower = [card_id for card_id in player_state.known_holopower if card_id not in cards]
    player_state.archive.extend(cards)
    effects.on_holopower_archived(state, player, cards)
    return cards


def _is_first_turn(state: GameState, player: int) -> bool:
    return state.players[player].turns_taken == 1


def _lose(state: GameState, losers: set[int]) -> None:
    if not losers or state.result:
        return
    if len(losers) == 2:
        state.result = ("draw",)  # 1.2.2
    else:
        state.result = ("win", 1 - next(iter(losers)))
    state.pending = None


# ---------------------------------------------------------------- 開局（6.2）


def handle_setup(state: GameState, frame: Frame) -> None:
    data = frame.data
    if frame.pc == 0:
        for player_state in state.players:  # 6.2.1.2～6.2.1.3
            _shuffle(state, player_state.deck)
            _shuffle(state, player_state.cheer_deck)
        data["decider"] = state.rng.randrange(2)  # 6.2.1.5
        frame.pc = 1
    if frame.pc == 1:
        action = ask(state, frame, data["decider"], "choose_first", [Action("go_first", (True,)), Action("go_first", (False,))])
        if action is None:
            return
        state.first_player = data["decider"] if action.args[0] else 1 - data["decider"]
        state.turn_player = state.first_player  # 1.3.4：開局前也由先攻先選
        for player in range(2):
            _draw(state, player, HAND_SIZE)  # 6.2.1.6
        data["i"] = 0
        frame.pc = 2
    order = [state.first_player, 1 - state.first_player]
    if frame.pc == 2:  # 6.2.1.7：自願重抽，每人一次
        while data["i"] < 2:
            player = order[data["i"]]
            opts = [Action("mulligan", (False,)), Action("mulligan", (True,))]
            if not state.old_record and not _distinct_hand(state, player, lambda card: card.bloom_level == "debut"):
                del opts[0]  # Q120：第一手沒有 Debut 必ず引き直し（不公開、不算次數）
            action = ask(state, frame, player, "mulligan", opts)
            if action is None:
                return
            if action.args[0]:
                player_state = state.players[player]
                player_state.deck.extend(player_state.hand)
                player_state.hand.clear()
                player_state.hand_resets += 1
                _shuffle(state, player_state.deck)
                _draw(state, player, HAND_SIZE)
            data["i"] += 1
        frame.pc = 3
    if frame.pc == 3:  # 6.2.1.8～6.2.1.9：沒有 Debut 的強制重抽
        for player_state in state.players:
            player_state.mulligan_count = 0
        while True:
            revealed = [player for player in order if not _distinct_hand(state, player, lambda card: card.bloom_level == "debut")]
            if not revealed:
                break
            losers = {player for player in revealed if state.players[player].mulligan_count >= MAX_MULLIGANS}
            if losers:
                _lose(state, losers)
                return
            for player in revealed:
                player_state = state.players[player]
                if state.fired is not None:
                    state.redraws.append({"player": player, "hand": [state.card_number[card_id] for card_id in player_state.hand]})
                player_state.deck.extend(player_state.hand)
                player_state.hand.clear()
                player_state.hand_resets += 1
                _shuffle(state, player_state.deck)
                _draw(state, player, HAND_SIZE)
                player_state.mulligan_count += 1
        data.update(i=0, sub=0, bottomed=0)
        frame.pc = 4
    if frame.pc == 4:  # 6.2.1.10：依先後攻配置
        while data["i"] < 2:
            player = order[data["i"]]
            player_state = state.players[player]
            if data["sub"] == 0:  # 6.2.1.10.1：中心（可以不放）
                opts = [Action("setup_center", (number,)) for number in _distinct_hand(state, player, lambda card: card.bloom_level == "debut")]
                action = ask(state, frame, player, "setup_center", opts + [Action("setup_no_center")])
                if action is None:
                    return
                if action.kind == "setup_center":
                    member = _new_holomem(state, _take_from_hand(state, player, action.args[0]))
                    member.face_down = True
                    player_state.center = member
                data["sub"] = 1
            if data["sub"] == 1:  # 6.2.1.10.2：重抽幾次就放幾張到牌組底
                while data["bottomed"] < player_state.mulligan_count and player_state.hand:
                    opts = [Action("to_deck_bottom", (number,)) for number in _distinct_hand(state, player, lambda card: True)]
                    action = ask(state, frame, player, "to_deck_bottom", opts, remaining=player_state.mulligan_count - data["bottomed"])
                    if action is None:
                        return
                    card_id = _take_from_hand(state, player, action.args[0])
                    player_state.deck.append(card_id)
                    remember_bottom(state, player, card_id)
                    data["bottomed"] += 1
                data["sub"] = 2
            if data["sub"] == 2:  # 6.2.1.10.3：後排放任意張 Debut / Spot
                while True:
                    opts = []
                    if player_state.stage_count() < STAGE_LIMIT:
                        opts = [Action("setup_back", (number,)) for number in
                                _distinct_hand(state, player, lambda card: card.bloom_level in ("debut", "spot"))]
                    action = ask(state, frame, player, "setup_back", opts + [Action("setup_done")])
                    if action is None:
                        return
                    if action.kind == "setup_done":
                        break
                    member = _new_holomem(state, _take_from_hand(state, player, action.args[0]))
                    member.face_down = True
                    player_state.back.append(member)
            data.update(i=data["i"] + 1, sub=0, bottomed=0)
        frame.pc = 5
    if frame.pc == 5:
        for player_state in state.players:  # 6.2.1.11：生命
            life_count = state.card(player_state.oshi).life
            player_state.life, player_state.cheer_deck = player_state.cheer_deck[:life_count], player_state.cheer_deck[life_count:]
        for player in order:  # 6.2.1.12：「ゲーム開始前に」的能力，先攻先做
            effects.on_before_game(state, player)
        for player_state in state.players:  # 6.2.1.13：翻面
            for member in player_state.holomems():
                member.face_down = False
        pop(state)
        state.turn_player = state.first_player  # 6.2.1.14
        push(state, "turn")
        push(state, "check")  # 開局時就沒有成員的玩家在這裡判敗（11.2.2）


# ---------------------------------------------------------------- 回合（7）


def handle_turn(state: GameState, frame: Frame) -> None:
    turn_player = state.turn_player
    player_state = state.players[turn_player]
    if frame.pc == 0:  # 開始新回合
        state.turn += 1
        state.turn_owners.append(turn_player)
        player_state.turns_taken += 1
        player_state.collab_done = player_state.baton_done = player_state.oshi_skill_done = player_state.limited_done = False
        if _is_first_turn(state, turn_player):  # 7.2.1
            frame.pc = 3
        else:
            state.step = "reset"
            stay = {turn_effect["uid"] for turn_effect in state.turn_effects if turn_effect["kind"] == "no_reset" and turn_effect["player"] != turn_player}  # hBP09-094
            for member in player_state.holomems():  # 7.2.2
                if member.uid not in stay:
                    member.rested = False
            if player_state.collab:  # 7.2.3
                member, player_state.collab = player_state.collab, None
                member.rested = True
                player_state.back.append(member)
            frame.pc = 1
            push(state, "check")  # 7.2.5
            return
    if frame.pc == 1:
        frame.pc = 3
        push(state, "check")  # 7.2.7
        push(state, "refill_center", player=turn_player)  # 7.2.6
        return
    if frame.pc == 3:  # 7.3 手札ステップ
        state.step = "hand"
        if not player_state.deck:
            _lose(state, {turn_player})  # 7.3.2.1
            return
        _draw(state, turn_player)
        frame.pc = 4
        push(state, "check")
        return
    if frame.pc == 4:  # 7.4 エールステップ
        state.step = "cheer"
        frame.pc = 5
        push(state, "check")
        if player_state.cheer_deck:
            push(state, "send_cheer", player=turn_player, card=player_state.cheer_deck.pop(0), source="cheer_step")
        return
    if frame.pc == 5 and state.step == "cheer" and effects.second_cheer_step(state, turn_player):  # hBP10-002：再做一次 7.4
        push(state, "check")
        if player_state.cheer_deck:
            push(state, "send_cheer", player=turn_player, card=player_state.cheer_deck.pop(0), source="cheer_step")
        return
    if frame.pc == 5:  # 7.5 メインステップ
        state.step = "main"
        action = ask(state, frame, turn_player, "main", main_actions(state))
        if action is None:
            return
        if action.kind == "end_main":
            frame.pc = 6
        else:
            push(state, "check")  # 8.1.2
            do_main_action(state, action)
        return
    if frame.pc == 6:  # 7.6 パフォーマンスステップ
        state.step = "performance"
        state.arts_used_uids.clear()
        state.arts_used_positions.clear()
        if turn_player == state.first_player and _is_first_turn(state, turn_player):  # 7.6.1
            frame.pc = 8
        else:
            frame.pc = 7
            effects.on_performance_start(state, turn_player)  # 「パフォーマンスステップが開始する時」
            push(state, "check")
            return
    if frame.pc == 7:
        action = ask(state, frame, turn_player, "performance", performance_actions(state))
        if action is None:
            return
        if action.kind == "end_performance":
            frame.pc = 8
            if effects.on_performance_end(state, turn_player):  # 「パフォーマンスステップが終了する時」
                push(state, "check")
        else:
            push(state, "check")  # 9.1.2
            push(state, "arts", uid=action.args[0], art=action.args[1], target=action.args[2])
        return
    if frame.pc == 8:  # 7.7 エンドステップ
        if state.fired is not None and state.cut is None and state.history and (
                state.fired or state.history[-1][1].kind not in ("end_main", "end_performance")):  # 按下結束、什麼都沒發生：不用分段
            state.cut = scene(state)
        state.step = "end"
        frame.pc = 9
        push(state, "check")  # 7.7.2、7.7.4
        return
    if frame.pc == 9:
        # 7.7.4：「このターンの間」的效果消滅；「次の相手のターンの間」留到那個對手回合結束（中間可能有額外回合）
        state.turn_effects[:] = [turn_effect for turn_effect in state.turn_effects if turn_effect.get("until") == "next_opp_turn" and turn_effect["player"] == turn_player
                                 or turn_effect.get("until") == "collab"]  # hBP10-014：離開聯動位置才消失（在 handle_check）
        frame.pc = 10
        push(state, "check")
        push(state, "refill_center", player=turn_player)  # 7.7.5
        return
    if frame.pc == 10:  # 換對手的回合
        if player_state.extra_turn:  # 5.26、Q589：本來的下一個回合之前，再進行一次自己的回合
            player_state.extra_turn = False
        else:
            state.turn_player = 1 - turn_player
        frame.pc = 0


def handle_refill_center(state: GameState, frame: Frame) -> None:
    """7.2.6、7.7.5：中心空著就從後排補；有沒休息的優先。後排沒人就維持空的。"""
    player = frame.data["player"]
    player_state = state.players[player]
    if player_state.center is not None or not player_state.back:
        pop(state)
        return
    cands = [member for member in player_state.back if not member.rested] or list(player_state.back)
    action = ask(state, frame, player, "refill_center", [Action("to_center", (member.uid,)) for member in cands])
    if action is None:
        return
    _, _, member = state.find_holomem(action.args[0])
    player_state.back.remove(member)
    player_state.center = member
    if state.step == "end" and state.fired is not None and (state.cut is None or state.cut.turn == state.turn):  # 接著就換回合：先演完補中心
        state.cut = scene(state)
    pop(state)


def handle_send_cheer(state: GameState, frame: Frame) -> None:
    """5.21：把指定的エール送給自己的一位成員。"""
    player, card_id = frame.data["player"], frame.data["card"]
    player_state = state.players[player]
    targets = player_state.holomems()
    if not targets:  # 1.3.2：做不到就不做，エール放進存檔區
        player_state.archive.append(card_id)
        pop(state)
        return
    action = ask(state, frame, player, "send_cheer", [Action("send_cheer", (member.uid,)) for member in targets],
                 card=state.card_number[card_id], source=frame.data.get("source"))
    if action is None:
        return
    _, _, member = state.find_holomem(action.args[0])
    member.attached.append(card_id)
    pop(state)


# ---------------------------------------------------------------- 主要步驟（8）


def main_actions(state: GameState) -> list[Action]:
    turn_player = state.turn_player
    player_state = state.players[turn_player]
    all_cards = card_db()
    out: list[Action] = []
    # 8.2 出成員
    base, blooms, supports = [], [], []  # 手牌的種類，照手牌順序
    for number in dict.fromkeys([state.card_number[card_id] for card_id in player_state.hand]):
        card_def = all_cards[number]
        if card_def.card_type == "support":
            supports.append(number)
        elif card_def.card_type == "holomem":
            (base if card_def.bloom_level in ("debut", "spot") else blooms).append(number)
    stage = player_state.holomems()
    if len(stage) < STAGE_LIMIT:
        for number in base:
            out.append(Action("place", (number,)))
    # 8.3 Bloom（5.14.1）
    if not _is_first_turn(state, turn_player):
        for number in blooms:
            card = all_cards[number]
            for member in stage:
                if can_bloom(state, member, card):
                    out.append(Action("bloom", (number, member.uid)))
    # 8.4 聯動
    if player_state.collab is None and not player_state.collab_done:
        for member in player_state.back:
            if not member.rested:
                out.append(Action("collab", (member.uid,)))
    # 8.7 交棒
    if not player_state.baton_done and player_state.center and not player_state.center.rested:
        cost = effects.baton_cost(state, player_state.center)
        pays = _payments(cost, _cheer_colors(state, player_state.center))
        for member in player_state.back:
            if not member.rested:
                for pay in pays:
                    out.append(Action("baton", (member.uid, pay)))
    # 8.6 支援卡
    for number in supports:
        out.extend(_support_actions(state, turn_player, number))
    # 8.5 推し技能
    oshi = state.card_number[player_state.oshi]
    for kind in ("oshi", "sp"):
        ability = effects.EFFECTS.get(f"{oshi}:{kind}")
        if not ability or ability.get("replacement") or ability.get("trigger"):  # 置換型、「〜した時に使える」不是起動能力
            continue
        if kind == "oshi" and player_state.oshi_skill_done:  # 8.5.1.1
            continue
        if kind == "sp" and player_state.sp_skill_done:  # 8.5.1.2
            continue
        if len(player_state.holopower) < ability["cost"]:  # 12.1.3
            continue
        if ability.get("usable") and not effects.USABLE[ability["usable"]](state, turn_player):  # 8.1.3
            continue
        out.append(Action("oshi_skill", (kind,)))
    # 起動能力（hSD13-013 ギフト）
    for member in stage:
        if effects._static_field(state.card_number[member.top], "gift", "activated") == "gigi_has_stacked" and not used_this_turn(state, ("activated", member.uid)):
            if effects.holomems_matching(state, turn_player, {"name": "ジジ・ムリン", "has_stacked": True}):
                out.append(Action("activate", (member.uid,)))
    out.append(Action("end_main"))
    return out


def _support_actions(state: GameState, player: int, number: str) -> list[Action]:
    player_state = state.players[player]
    card = card_db()[number]
    if card.limited and (player_state.limited_done or (player == state.first_player and _is_first_turn(state, player))):  # 8.6.2
        return []
    if effects._static_field(number, "support", "attach_cost"):
        return [Action("support", (number, uid)) for uid in effects.axe_targets(state, player, number)]
    if card.support_type in ("mascot", "tool", "fan"):  # 5.17.3、10.7.2.3.7：付けられない成員不選
        return [Action("support", (number, member.uid)) for member in player_state.holomems() if effects.can_attach(state, member, number)]
    ability = effects.EFFECTS.get(f"{number}:support")
    if ability is None:
        return []
    if ability.get("once_per_turn_name") and used_this_turn(state, ("support_name", number)):
        return []
    if ability.get("once_per_turn_tag") and used_this_turn(state, ("support_tag", ability["once_per_turn_tag"])):
        return []
    if ability.get("playable") and not effects.PLAYABLE[ability["playable"]](state, player):  # 10.7.2.3.7、10.7.2.4.1
        return []
    return [Action("support", (number,))]


def can_bloom(state: GameState, member: Holomem, card, ignore_turn_limits: bool = False) -> bool:
    """5.14.1 的 Bloom 條件。ignore_turn_limits：效果允許「這回合出場／Bloom 過也能 Bloom」。"""
    top = state.top_def(member)
    if not top.can_be_bloomed:
        return False
    if not ignore_turn_limits and (member.entered_turn == state.turn or member.bloomed_turn == state.turn):
        return False
    if card.name != top.name and not set(card.names) & set(top.names):  # 同名（含追加卡名，2.11.2.3）
        return False
    if card.bloom_level == "first" and top.bloom_level not in ("debut", "first"):
        return False
    if card.bloom_level == "second" and top.bloom_level not in ("first", "second") \
            and not effects.overwrite(state, member, card):
        return False
    return card.hp > member.damage


def do_bloom(state: GameState, player: int, member: Holomem, card_id: int) -> None:
    """5.14：把 card_id 疊到 member 上面。ブルームエフェクト（13.3.2）進入待機。"""
    member.bloom_log.append((state.turn, state.top_def(member).bloom_level))
    member.stack.append(card_id)
    member.bloomed_turn = state.turn
    number = state.card_number[card_id]
    if f"{number}:bloom" in effects.EFFECTS:
        add_trigger(state, player, f"{number}:bloom", member.uid, member.top)


def do_main_action(state: GameState, action: Action) -> None:
    turn_player = state.turn_player
    player_state = state.players[turn_player]
    if action.kind == "place":  # 8.2
        enter_stage(state, turn_player, _take_from_hand(state, turn_player, action.args[0]))
    elif action.kind == "bloom":  # 8.3、5.14
        _, _, member = state.find_holomem(action.args[1])
        do_bloom(state, turn_player, member, _take_from_hand(state, turn_player, action.args[0]))
    elif action.kind == "collab":  # 8.4
        _, _, member = state.find_holomem(action.args[0])
        if player_state.deck:
            deck_to_holopower(player_state)
        player_state.back.remove(member)
        player_state.collab = member
        player_state.collab_done = True
        eid = f"{state.card_number[member.top]}:collab"
        if eid in effects.EFFECTS:  # 13.2.2 コラボエフェクト
            add_trigger(state, turn_player, eid, member.uid, member.top)
        effects.on_collab(state, turn_player, member)
    elif action.kind == "support" and effects._static_field(action.args[0], "support", "attach_cost"):  # 付費用才付得上（hBP05-082）
        eid = f"{action.args[0]}:support"
        push(state, "effect", eid=eid, player=turn_player, uid=None, src=None, target=action.args[1], ops=list(effects.EFFECTS[eid]["ops"]))
    elif action.kind == "support":  # 8.6、10.7.2.5.1
        number = action.args[0]
        card = card_db()[number]
        card_id = _take_from_hand(state, turn_player, number)
        if card.limited:
            player_state.limited_done = True
        if card.support_type in ("mascot", "tool", "fan"):  # 10.7.2.5.1.2
            member = find_member(state, action.args[1])
            member.attached.append(card_id)
            effects.on_attached(state, turn_player, member, card_id)
            top = state.top_def(member)
            if (number == "hSD12-016" and top.name == "古石ビジュー"
                    and top.bloom_level in ("first", "second")):  # 「手札から1st以上の〈古石ビジュー〉に付けた時」
                add_trigger(state, turn_player, "hSD12-016:attach", member.uid, card_id)
        else:
            ability = effects.EFFECTS[f"{number}:support"]
            if ability.get("once_per_turn_name"):
                mark_used(state, ("support_name", number))
            if card.support_type == "event":  # 「このターンに自分が#きのこを持つイベントを使っていたなら」（hBP06-033）
                for tag in card.tags:
                    mark_used(state, ("event_tag", turn_player, tag))
                effects.on_event_used(state, turn_player, card)
            if ability.get("once_per_turn_tag"):  # 「自分の#魔法を持つイベントはターンに1回しか使えない」
                mark_used(state, ("support_tag", ability["once_per_turn_tag"]))
            push(state, "effect", eid=f"{number}:support", player=turn_player, uid=None, src=card_id,
                 ops=list(ability["ops"]), archive_after=card_id)
    elif action.kind == "oshi_skill":  # 8.5、12.1.3
        kind = action.args[0]
        ability = effects.EFFECTS[f"{state.card_number[player_state.oshi]}:{kind}"]
        paid = archive_holopower(state, turn_player, ability["cost"])
        if kind == "oshi":
            player_state.oshi_skill_done = True
        else:
            player_state.sp_skill_done = True
            effects.on_sp_used(state, turn_player)
        push(state, "effect", eid=f"{state.card_number[player_state.oshi]}:{kind}", player=turn_player, uid=None, src=player_state.oshi,
             ops=list(ability["ops"]), paid_cards=paid)
    elif action.kind == "activate":
        member = find_member(state, action.args[0])
        mark_used(state, ("activated", member.uid))
        eid = f"{state.card_number[member.top]}:gift"
        push(state, "effect", eid=eid, player=turn_player, uid=member.uid, src=member.top, ops=list(effects.EFFECTS[eid]["ops"]))
    elif action.kind == "baton":  # 8.7
        _, _, member = state.find_holomem(action.args[0])
        center = player_state.center
        for color in action.args[1]:
            for card_id in center.attached:
                card_def = state.card(card_id)
                if card_def.card_type == "cheer" and color in card_def.colors:
                    center.attached.remove(card_id)
                    player_state.archive.append(card_id)
                    break
        index = player_state.back.index(member)
        player_state.back[index], player_state.center = center, member  # 5.18
        player_state.baton_done = True
    else:
        raise ValueError(action)


# ---------------------------------------------------------------- 表演步驟（9）


def performance_actions(state: GameState) -> list[Action]:
    turn_player = state.turn_player
    player_state = state.players[turn_player]
    out: list[Action] = []
    for pos in ("center", "collab"):
        member = getattr(player_state, pos)
        if member is None or member.rested:  # 9.2.1.2
            continue
        if member.uid in state.arts_used_uids or pos in state.arts_used_positions:  # 9.2.1.3～9.2.1.5
            continue
        colors = _cheer_colors(state, member)
        for art_index, art in enumerate(state.top_def(member).arts):
            if not _can_pay(effects.arts_cost(state, member, art_index), colors):  # 12.3.3.1
                continue
            for target in effects.arts_targets(state, turn_player, member, art_index):
                out.append(Action("arts", (member.uid, art_index, target.uid)))
    out.append(Action("end_performance"))
    return out


def handle_arts(state: GameState, frame: Frame) -> None:
    """12.3.4：基本值 → 藝能文字（效果與修正）→ 特攻 → 其他增減 → 造成藝能傷害。"""
    data = frame.data
    if frame.pc == 0:
        player, pos, member = state.find_holomem(data["uid"])
        state.arts_used_uids.append(member.uid)
        state.arts_used_positions.append(pos)
        data["player"] = player
        frame.pc = 1
        effects.on_arts_used(state, player, member, data["art"], data.get("again", False))  # 「アーツを使った時」
        ops = effects.arts_ops(state, member, data["art"])
        if ops:  # 12.3.4.2：藝能文字當作效果解決
            push(state, "effect", eid=f"{state.card_number[member.top]}:arts{data['art']}", player=player, uid=member.uid,
                 src=member.top, ops=ops, target=data["target"])
            return
    if frame.pc == 1:
        frame.pc = 2
        if not (on_stage(state, data["uid"]) and on_stage(state, data["target"])):
            pop(state)
            return
        member, target = find_member(state, data["uid"]), find_member(state, data["target"])
        art = state.top_def(member).arts[data["art"]]
        dmg = art.power  # 12.3.4.1
        dmg += effects.arts_text_bonus(state, member, data["art"])  # 12.3.4.2
        if art.advantage and art.advantage[0] in state.top_def(target).colors:  # 12.3.4.3
            dmg += art.advantage[1]
        dmg += effects.arts_other_bonus(state, member)  # 12.3.4.4
        if state.fired is not None and state.blow is None and effects.arts_ops(state, member, data["art"]):
            state.blow = scene(state)
        push(state, "damage", target=target.uid, amount=dmg, kind="arts", src_player=data["player"],
             src_uid=member.uid, art=data["art"])
        return
    state.turn_effects[:] = [turn_effect for turn_effect in state.turn_effects
                             if not (turn_effect["kind"] == "arts_plus_once" and turn_effect["uid"] == data["uid"])]
    pop(state)


# ---------------------------------------------------------------- 傷害（5.22、10.11）


def handle_damage(state: GameState, frame: Frame) -> None:
    """造成傷害前，先讓受傷的一方決定要不要用「受ける時」的選擇型置換效果（10.11.2）。
    Liz 的推し技能（arts 傷害改由別人承受）、hSD13-012 GiGi 的ギフト（後排不受特殊傷害）和
    hBP01-027 ゼータ的ギフト（擲骰奇數就不受傷）都在這裡。"""
    data = frame.data
    if not on_stage(state, data["target"]):
        pop(state)
        return
    owner = state.find_holomem(data["target"])[0]
    player_state = state.players[owner]
    data.setdefault("done", [])
    while True:
        _, pos, target = state.find_holomem(data["target"])
        if (data["kind"] == "special" and pos == "back"
                and any(turn_effect["kind"] == "no_special_back" and turn_effect["player"] == owner for turn_effect in state.turn_effects)):
            data["amount"] = 0  # 5.22.4：受けない = 全部軽減
        if data["amount"] > 0 and data["src_player"] != owner and effects.jacket_guard(state, owner, target):
            data["amount"] = 0
        opts: list[Action] = []
        if data["amount"] > 0 and data["src_player"] != owner:
            # hSD13-001 推しスキル「秩序の先駆者」
            ability = effects.EFFECTS.get(f"{state.card_number[player_state.oshi]}:oshi")
            if (ability and ability.get("replacement") == "liz_redirect" and "liz" not in data["done"] and data["kind"] == "arts"
                    and len(player_state.holopower) >= ability["cost"] and not used_this_turn(state, ("oshi_skill", owner))):
                for member in player_state.holomems():
                    card_def = state.top_def(member)
                    if member.uid != target.uid and "red" in card_def.colors and (card_def.buzz or card_def.bloom_level == "second"):
                        opts.append(Action("redirect", (member.uid,)))
            # hSD13-012 ギフト「ご苦労さん！」
            if (data["kind"] == "special" and pos == "back" and state.turn_player != owner and "gigi" not in data["done"]):
                for member in player_state.holomems():
                    if state.card_number[member.top] == "hSD13-012":
                        seen = set()
                        for card_id in effects.stacked(member):
                            if state.card_number[card_id] not in seen:
                                seen.add(state.card_number[card_id])
                                opts.append(Action("guard", (member.uid, state.card_number[card_id])))
            # hBP01-027 ギフト「V.7」
            v7_member = effects.v7_holder(state, owner, data)
            if v7_member:
                opts.append(Action("dodge", (v7_member.uid,)))
        if not opts:
            break
        action = ask(state, frame, owner, "damage_response", opts + [Action("no_response")],
                     target=target.uid, amount=data["amount"], damage_kind=data["kind"])
        if action is None:
            return
        if action.kind == "no_response":
            break
        if action.kind == "redirect":
            archive_holopower(state, owner, effects.EFFECTS[f"{state.card_number[player_state.oshi]}:oshi"]["cost"])
            mark_used(state, ("oshi_skill", owner))
            log_effect_fired(state, owner, f"{state.card_number[player_state.oshi]}:oshi", None)
            data["done"].append("liz")
            data["target"] = action.args[0]
        elif action.kind == "guard":
            member = find_member(state, action.args[0])
            card_id = next(card_id for card_id in effects.stacked(member) if state.card_number[card_id] == action.args[1])
            member.stack.remove(card_id)
            player_state.archive.append(card_id)
            state.turn_effects.append({"kind": "no_special_back", "player": owner})
            log_effect_fired(state, owner, "hSD13-012:gift", member.uid)
            data["done"].append("gigi")
        elif action.kind == "dodge":
            mark_used(state, ("v7", action.args[0]))
            log_effect_fired(state, owner, "hBP01-027:gift", action.args[0])
            die = state.rng.randint(1, 6)
            state.dice.append(die)
            if die % 2:
                data["amount"] = 0
    effects.reduce_damage(state, owner, data)
    if state.fired is not None and state.blow is None and data["kind"] == "special" and state.step == "main" and data["amount"] > 0:
        state.blow = scene(state)  # 主要步驟的特殊傷害：前面的動作（送吶喊、抽牌）先演完，再扣血
    if state.fired is not None:  # 畫面用：這一擊實際多少、是藝能傷害還是特殊傷害
        state.strikes.append({"src": data.get("src_uid"), "target": data["target"], "amount": max(0, data["amount"]), "kind": data["kind"]})
    if data["amount"] > 0:
        target = find_member(state, data["target"])
        target.damage += data["amount"]  # 5.22.1
        target.last_hit = (data.get("src_uid"), data["kind"], data.get("art"), data.get("no_life", False))
        if data["kind"] == "arts" and data["src_player"] != owner:
            effects.on_dealt_arts_damage(state, data.get("src_uid"), target.uid)
            effects.on_took_arts_damage(state, owner, target, data["amount"])
        if data["kind"] == "special" and data["src_player"] != owner:
            for outer_frame in reversed(state.stack[:-1]):  # 記在造成傷害的效果上
                if outer_frame.kind == "effect":
                    outer_frame.data.setdefault("special_hits", [])
                    if target.uid not in outer_frame.data["special_hits"]:
                        outer_frame.data["special_hits"].append(target.uid)
                    break
    pop(state)


# ---------------------------------------------------------------- 效果執行


def handle_effect(state: GameState, frame: Frame) -> None:
    """依序執行效果的動作清單。"""
    data = frame.data
    data.setdefault("pc", 0)
    data.setdefault("v", {})
    ops = data["ops"]
    watch = effects.watches_archived_cheers(state, data)
    if state.fired is not None and "fx" not in data:
        _watch_effect(state, data, False)
    while data["pc"] < len(ops) and not data.get("stop"):
        name, args = ops[data["pc"]]
        before = effects.archived_cheers(state) if watch else None
        done = effects.OPS[name](state, frame, args)
        if watch and effects.archived_cheers(state) - before:
            effects.on_cheers_archived(state, data["player"])
        if state.fired is not None:
            _watch_effect(state, data, not done)
        if not done:
            return
        data["pc"] += 1
        data.pop("os", None)
    if state.fired is not None:
        _watch_effect(state, data, False, done=True)
    if data.get("archive_after") is not None:  # 10.7.2.5.1.1：使用完的支援卡送存檔區
        state.players[data["player"]].archive.append(data["archive_after"])
    effects.on_effect_done(state, data)
    pop(state)


# ---------------------------------------------------------------- 檢查時機與規則處理（10.6、11）


def handle_check(state: GameState, frame: Frame) -> None:
    """10.6.3：規則處理全部做完；再由回合玩家、然後非回合玩家處理待機中的自動能力。"""
    turn_player = state.turn_player
    order = [turn_player, 1 - turn_player]
    # 11.2 敗北
    losers = {player for player, player_state in enumerate(state.players) if not player_state.life or player_state.stage_count() == 0}
    if losers:
        _lose(state, losers)
        return
    if any(turn_effect.get("until") == "collab" for turn_effect in state.turn_effects):  # hBP10-014：離開聯動位置就消失
        here = {player_state.collab.uid for player_state in state.players if player_state.collab}
        state.turn_effects[:] = [turn_effect for turn_effect in state.turn_effects if turn_effect.get("until") != "collab" or turn_effect["uid"] in here]
    # 付いている條件不再符合的ツール／ファン（例如 Bloom 成別的名字，Q116、Q543）送存檔區
    for player_state in state.players:
        for member in player_state.holomems():
            for card_id in [card_id for card_id in member.attached if not effects.still_attachable(state, member, card_id)]:
                member.attached.remove(card_id)
                player_state.archive.append(card_id)
    if not effects.archive_extra_tools(state, frame):  # 11.4.2
        return
    # 11.3 ダウン：回合玩家的成員先處理，一次一人（11.3.2）
    for player in order:
        for member in state.players[player].holomems():
            if member.damage and member.damage >= max_hp_of(state, member):
                push(state, "down", uid=member.uid, player=player)
                return
    # 11.5 ライフダメージ：沒有其他規則處理時才做，回合玩家優先
    for player in order:
        player_state = state.players[player]
        if player_state.life_damage > 0:
            player_state.life_damage -= 1
            push(state, "send_cheer", player=player, card=player_state.life.pop(0), source="life")
            return
    # 10.6.3.2～10.6.3.3 自動能力。「もう1回使う」要等其他自動能力都處理完（5.25.1）
    waiting = [trigger for trigger in state.triggers if trigger["eid"] != "rule:arts_again"] or state.triggers
    for player in order:
        mine = [trigger for trigger in waiting if trigger["player"] == player]
        if mine:
            opts = []
            for trigger in mine:
                action = Action("trigger", (trigger["eid"], trigger["uid"] if trigger["uid"] is not None else -1))
                if action not in opts:
                    opts.append(action)
            action = ask(state, frame, player, "trigger_order", opts)
            if action is None:
                return
            trigger = next(trigger for trigger in mine if (trigger["eid"], trigger["uid"] if trigger["uid"] is not None else -1) == action.args)
            state.triggers.remove(trigger)
            ability = effects.EFFECTS[trigger["eid"]]
            push(state, "effect", eid=trigger["eid"], player=player, uid=trigger["uid"], src=trigger["src"],
                 ops=list(ability.get("dealt_ops", ability["ops"])), **trigger["ctx"])
            return
    for player_state in state.players:
        for member in player_state.holomems():
            member.last_hit = None
    pop(state)


def _down_abilities(state: GameState, player: int, other_member: Holomem) -> list[dict]:
    """11.3.1.1：「ダウンした時」「ダウンさせた時」的能力（不是自動能力，10.1.1.2.3）。"""
    out = []
    player_state = state.players[player]
    opp_turn = state.turn_player != player
    top = state.top_def(other_member)
    for member in player_state.holomems():
        ability = effects.EFFECTS.get(f"{state.card_number[member.top]}:gift")
        kind = ability and ability.get("on_down")
        if kind == "self_opp_turn" and member is other_member and opp_turn:
            out.append({"player": player, "eid": f"{state.card_number[member.top]}:gift", "uid": member.uid, "ops": ability["ops"]})
        elif kind == "self" and member is other_member:  # 「このホロメンがダウンした時」：沒有限定誰的回合
            out.append({"player": player, "eid": f"{state.card_number[member.top]}:gift", "uid": member.uid, "ops": ability["ops"]})
        elif kind == "own_justice_opp_turn" and opp_turn and "#Justice" in top.tags:
            if not used_this_turn(state, ("erb", player)) and not any(entry.get("key") == ("erb", player) for entry in out):
                out.append({"player": player, "eid": f"{state.card_number[member.top]}:gift", "uid": member.uid, "ops": ability["ops"],
                            "key": ("erb", player)})
    if other_member.last_hit and other_member.last_hit[0] is not None and on_stage(state, other_member.last_hit[0]):
        owner, _, src = state.find_holomem(other_member.last_hit[0])
        if owner != player:
            number = state.card_number[src.top]
            ability = effects.EFFECTS.get(f"{number}:gift")
            if ability and ability.get("on_down") == "downed_by_self" and not used_this_turn(state, ("gift", src.uid)):
                out.append({"player": owner, "eid": f"{number}:gift", "uid": src.uid, "ops": ability["ops"], "key": ("gift", src.uid)})
            if other_member.last_hit[1] == "arts":
                ability = effects.EFFECTS.get(f"{number}:arts{other_member.last_hit[2]}")
                if ability and ability.get("on_down") == "downed_by_this_arts":
                    out.append({"player": owner, "eid": f"{number}:arts{other_member.last_hit[2]}", "uid": src.uid,
                                "ops": ability["down_ops"]})
    out += effects.more_down_abilities(state, player, other_member)
    turn_player = state.turn_player
    return [entry for entry in out if entry["player"] == turn_player] + [entry for entry in out if entry["player"] != turn_player]  # 11.3.1.1.1


def handle_down(state: GameState, frame: Frame) -> None:
    data = frame.data
    player = data["player"]
    if frame.pc == 0:
        member = find_member(state, data["uid"])
        data["abilities"] = _down_abilities(state, player, member)
        frame.pc = 1
    if frame.pc == 1:
        if data["abilities"]:
            ability = data["abilities"].pop(0)
            if ability.get("key"):
                mark_used(state, ability["key"])
            push(state, "effect", eid=ability["eid"], player=ability["player"], uid=ability["uid"], src=None, ops=list(ability["ops"]),
                 downed=data["uid"], **ability.get("ctx", {}))
            return
        frame.pc = 2
    player_state = state.players[player]
    if on_stage(state, data["uid"]):
        member = find_member(state, data["uid"])
        player_state.down_turns.append(state.turn)
        player_state.down_cards.append((state.turn, state.card_number[member.top]))
        no_life = bool(member.last_hit and len(member.last_hit) > 3 and member.last_hit[3])
        if not no_life:  # hBP01-088：「ダウンしても相手のライフは減らない」
            player_state.life_damage += max(0, state.top_def(member).life_loss_on_down - data.get("life_minus", 0))  # 11.3.1.2、2.11.2.2
        _remove_holomem(player_state, member)
        (player_state.hand if data.get("to_hand") else player_state.archive).extend(member.stack)  # hBP07-022：重疊的成員卡回手牌
        player_state.archive.extend(member.attached)  # 11.4.1
    pop(state)


HANDLERS = {
    "setup": handle_setup,
    "turn": handle_turn,
    "refill_center": handle_refill_center,
    "send_cheer": handle_send_cheer,
    "arts": handle_arts,
    "damage": handle_damage,
    "effect": handle_effect,
    "check": handle_check,
    "down": handle_down,
}

from . import effects  # noqa: E402  放在最後，避免循環 import

effects.core.engine = __import__(__name__, fromlist=["*"])
