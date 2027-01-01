"""把對局紀錄轉成重播資料，並寫成可以直接用瀏覽器開的 HTML。

重播資料是「每一步之後的完整場面」：第 0 格是開局前，第 i 格是第 i 個選擇之後。
每一格附上這一步的動作說明，以及和上一格相比的變化（傷害、擊倒、生命、吶喊）。
有下載卡圖時附上縮小的卡圖（只給本機的畫面用）。
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from html import escape
from pathlib import Path

from . import card_images, effects
from .card_art import Faces, base
from .cards import card_db
from .effects import arts_other_bonus, arts_text_bonus
from .engine import GameDeck, apply, max_hp_of, resign, start_of
from .state import Action, GameState, Holomem

COLOR_ZH = {"white": "白", "green": "綠", "red": "紅", "blue": "藍", "purple": "紫", "yellow": "黃", "colorless": "無色"}
TEMPLATE = Path(__file__).resolve().parent / "replay_template.html"
WEB = Path(__file__).resolve().parent / "web"


def page(template: Path, images: bool = True, **values: str) -> str:
    """把共用的場面畫法（web/board.css、web/board.js、選項對應到桌上的位置 web/gesture.js、動畫 web/animate.js）和資料放進頁面範本。"""
    html = template.read_text(encoding="utf-8")
    html = html.replace("__BOARD_CSS__", (WEB / "board.css").read_text(encoding="utf-8"))
    # 外觀，要放在頁面自己的樣式後面；art 是官方的卡背和卡桌（有下載的話）
    html = html.replace("__THEME_CSS__", (WEB / "theme.css").read_text(encoding="utf-8") + (card_images.table_css() if images else ""))
    js = "\n".join((WEB / name).read_text(encoding="utf-8") for name in ("board.js", "gesture.js", "animate.js"))
    html = html.replace("__BOARD_JS__", js)
    html = html.replace("__MOUSE_JS__", (WEB / "mouse.js").read_text(encoding="utf-8"))  # 只有對打畫面用
    html = html.replace("__PHONE_CSS__", (WEB / "phone.css").read_text(encoding="utf-8")).replace("__PHONE_JS__", (WEB / "phone.js").read_text(encoding="utf-8"))
    for placeholder, value in values.items():
        html = html.replace(f"__{placeholder}__", value)
    return html

POS_NAMES = {"center": "中心", "collab": "聯動", "back": "後台"}
LEVEL_NAMES = {"debut": "Debut", "first": "1st", "second": "2nd", "spot": "Spot"}


# ---------------------------------------------------------------- 場面


def _member(state: GameState, member: Holomem, card_number) -> dict:
    return {
        "uid": member.uid,
        "stack": [card_number[card_id] for card_id in member.stack],
        "attached": [card_number[card_id] for card_id in member.attached],
        "damage": member.damage,
        "hp": max_hp_of(state, member),
        "arts_plus": arts_other_bonus(state, member),  # 目前所有「アーツ+X」的合計（12.3.4.4），不含藝能自己文字的加成和特攻
        "text_plus": [arts_text_bonus(state, member, art_index) for art_index in range(len(state.top_def(member).arts))],  # 各藝能自己文字的加成（12.3.4.2）
        "rested": member.rested,
        "face_down": member.face_down,
    }


ABILITY_LABELS = {"oshi": "推し技能", "sp": "SP 推し技能", "stage": "舞台技能", "bloom": "Bloom 效果", "collab": "聯動效果",
                  "gift": "贈禮", "arts_used": "用藝能時的效果", "healed": "回復時的效果", "attach": "付上時的效果",
                  "attached_collab": "聯動時的效果"}
RAW_KINDS = {"oshi": None, "sp": "special", "stage": "stage"}


def effect_source(effect_id: str) -> dict:
    """效果的來源：{card 卡號, label 能力種類, name 能力名稱}。"""
    number, ability = effect_id.split(":")
    card = card_db()[number]
    name = ""
    if ability in RAW_KINDS:
        name = next((skill["name"]["jp"] for skill in card.raw.get("oshi_skills", []) if skill.get("kind") == RAW_KINDS[ability]), "")
    elif ability in KEYWORD_LABELS:
        name = next((keyword["name"]["jp"] for keyword in card.raw.get("keywords", []) if keyword["type"] == ability), "")
    elif ability.startswith("arts") and ability[4:].isdigit():
        return {"card": number, "label": "藝能的效果", "name": card.arts[int(ability[4:])].name}
    return {"card": number, "label": ABILITY_LABELS.get(ability, "效果"), "name": name}


def _acting(state: GameState) -> dict | None:
    """正在等人選擇的是哪張卡的效果。"""
    decision = state.pending
    if decision is None or not decision.info.get("effect") or decision.info["effect"].startswith("rule:"):
        return None
    frame = next((frame for frame in reversed(state.stack) if frame.kind == "effect"), None)
    return frame and {"player": frame.data["player"], "uid": frame.data["uid"], **effect_source(decision.info["effect"])}


def _fired(state: GameState) -> list[dict]:
    """上一個選擇之後依序發動的效果。擲骰子的效果附上點數：骰子算給擲完之後第一個發動的效果，
    之後才擲的（例如先問要不要擲）算給最後一個。"""
    effects = [{**{key: fired_effect[key] for key in ("player", "uid", "turn", "idle", "before")}, **effect_source(fired_effect["eid"]), "dice": []} for fired_effect in state.fired or []]
    for dice_index in range(state.fired_dice0 if state.fired is not None else len(state.dice), len(state.dice)):
        effect_index = next((index for index, fired_effect in enumerate(state.fired) if fired_effect["dice_at"] > dice_index), len(effects) - 1)
        if effect_index >= 0:
            effects[effect_index]["dice"].append(state.dice[dice_index])
    return effects


def _looking(state: GameState, card_number) -> dict | None:
    """正在看的牌組上面幾張（「デッキの上から N 枚を見る」），還沒決定去哪裡的那些。open：公開的，雙方都看得到。"""
    for frame in reversed(state.stack):
        op_memory = frame.data.get("os") or {}
        if op_memory.get("look") and op_memory.get("looked"):
            # stage：不是從牌組看的，是從成員身上拿下來、要排順序放回去的吶喊（hBP09-014）
            return {"player": op_memory.get("look_player", frame.data["player"]), "zone": op_memory["look"], "open": bool(op_memory.get("open")), "stage": bool(op_memory.get("look_stage")), "cards": [card_number[card_id] for card_id in op_memory["looked"]]}
    return None


def snapshot(state: GameState, faces: Faces | None = None) -> dict:
    """完整場面（覆盤用，雙方的祕密都看得到）。faces：卡號後面加上卡圖的版本（card_art），沒給就只有卡號。"""
    card_number = faces.of if faces else state.card_number
    players = []
    for player_state in state.players:
        numbers = lambda zone: [card_number[card_id] for card_id in zone]  # noqa: E731
        players.append({
            "oshi": card_number[player_state.oshi] if player_state.oshi >= 0 else None,
            "hand": numbers(player_state.hand),
            "deck": len(player_state.deck),
            "deck_top": numbers(player_state.deck[:3]),
            "cheer_deck": len(player_state.cheer_deck),
            "life": numbers(player_state.life),
            "holopower": len(player_state.holopower),
            "archive": numbers(player_state.archive),
            "center": _member(state, player_state.center, card_number) if player_state.center else None,
            "collab": _member(state, player_state.collab, card_number) if player_state.collab else None,
            "back": [_member(state, member, card_number) for member in player_state.back],
            "mulligans": player_state.mulligan_count,
            "hand_resets": player_state.hand_resets,  # 手牌全部洗回牌組的次數：比上一格多，動畫就把手牌全部飛回牌組再抽  # 開局手牌沒有 Debut、強制重抽的次數（6.2.1.9）
            "used": {"collab": player_state.collab_done, "baton": player_state.baton_done, "oshi_skill": player_state.oshi_skill_done,
                     "sp_skill": player_state.sp_skill_done, "limited": player_state.limited_done},
        })
    decision = state.pending
    return {
        "turn": state.turn,
        "turn_player": state.turn_player,
        "first_player": state.first_player,
        "step": state.step,
        "players": players,
        "turn_effects": [dict(turn_effect) for turn_effect in state.turn_effects],
        # 翻開了、還沒決定送給誰的吶喊（7.4.2、11.5.1：公開，雙方都看得到）
        "held": {"player": decision.player, "card": faces.find(state, decision.player, decision.info["card"], away=True) if faces else decision.info["card"],
                 "source": decision.info.get("source") or state.stack[-1].data.get("os", {}).get("source")} if decision and decision.kind == "send_cheer" and decision.info.get("card") else None,
        # 打出去、效果還沒處理完的支援卡：處理完才進存檔區（10.7.2.5.1.1）
        "resolving": [{"player": frame.data["player"], "card": card_number[frame.data["archive_after"]]}
                      for frame in state.stack if frame.kind == "effect" and frame.data.get("archive_after") is not None],
        # 上一個選擇之後依序發動的效果（動畫標出是哪張卡）
        "fired": [{**fired_effect, "face": faces.find(state, fired_effect["player"], fired_effect["card"])} for fired_effect in _fired(state)] if faces else _fired(state),
        # 上一個選擇之後公開的卡（「公開し」，雙方都看得到）：after 是在第幾個發動的效果之後
        "shown": [{**event, "cards": faces.several(state, event["player"], event["cards"]) if faces else event["cards"]} for event in state.shown] if state.fired is not None else [],
        # 上一個選擇之後放回牌組頂或底的卡（只說哪一副、頂還是底，不說是哪張）
        "placed": [dict(event) for event in state.placed] if state.fired is not None else [],
        "shuffled": [dict(event) for event in state.shuffled] if state.fired is not None else [],
        # 上一個選擇之後造成的每一次傷害：amount 是增減之後的實際數字，kind 是 arts（藝能傷害）或 special（特殊傷害）
        "strikes": [dict(event) for event in state.strikes] if state.fired is not None else [],
        "looking": _looking(state, card_number),
        # 上一個選擇之後，因為沒有 Debut 而公開重抽的手牌（6.2.1.9：公開，雙方都看得到）
        "redraws": [{**event, "hand": faces.several(state, event["player"], event["hand"]) if faces else event["hand"]} for event in state.redraws] if state.fired is not None else [],
        # 已經觸發、還在等著處理的自動能力（例如成員被擊倒時的贈禮，要等送完生命吶喊才處理）：動畫在擊倒之前先標出來
        "waiting": [{**effect_source(trigger["eid"]), "player": trigger["player"], "uid": trigger["uid"], "turn": state.turn, "idle": False, "dice": [],
                     **({"face": faces.source(state, trigger["player"], trigger["eid"].split(":")[0], trigger["uid"])} if faces else {})}
                    for trigger in state.triggers if not trigger["eid"].startswith("rule:") and ":" in trigger["eid"]],
        # 上一個選擇之後回合就結束了：進結束步驟之前的場面。動畫先演到這裡，再換回合
        "aiming": any(frame.kind == "arts" and frame.pc == 1 for frame in state.stack),  # 宣告了藝能，文字還在處理，還沒打出去（雙方都看得到）
        "cut": snapshot(state.cut, faces) if state.cut else None,
        # 上一個選擇之後打出了有文字的藝能：文字處理完、造成傷害之前的場面
        "blow": snapshot(state.blow, faces) if state.blow else None,
        "dice": list(state.dice),  # 這場擲過的骰子點數；比上一格多的就是這一步擲的
        "acting": _acting(state),
        "result": list(state.result) if state.result else None,
        "pending": None if decision is None else {
            "player": decision.player, "kind": decision.kind,
        },
    }


# ---------------------------------------------------------------- 文字說明


def _name(number: str) -> str:
    number = base(number)
    card = card_db()[number]
    if card.is_holomem:
        return f"{card.name}（{LEVEL_NAMES.get(card.bloom_level, '')}・{number}）"  # 同名同等級的卡靠卡號分辨
    return card.name


SIDES = ("P1", "P2")


def human_sides(me: int) -> list[str]:
    """人和 AI 的對局：用「我方、敵方」稱呼兩邊。"""
    return ["我方", "敵方"] if me == 0 else ["敵方", "我方"]


def _who(state: GameState, uid: int, sides=SIDES) -> str:
    try:
        player, position, member = state.find_holomem(uid)
    except KeyError:
        return f"成員#{uid}"
    side = sides[player]
    nth = f"第 {state.players[player].back.index(member) + 1} 個" if position == "back" else ""  # 同名時分得出是哪一個（由左數）
    return f"{side} {POS_NAMES[position]}{nth}的 {_name(state.card_number[member.top])}"


def describe(state: GameState, player: int, action: Action, sides=SIDES) -> str:
    """動作說明。state 是做這個動作之前的場面。"""
    kind, args = action.kind, action.args

    def who(uid: int) -> str:
        return _who(state, uid, sides)

    if kind == "go_first":
        return "選擇先攻" if args[0] else "選擇後攻"
    if kind == "mulligan":
        return "重抽手牌" if args[0] else "不重抽"
    if kind == "setup_center":
        return f"中心放 {_name(args[0])}（背面朝上）"
    if kind == "setup_no_center":
        return "不放中心成員"
    if kind == "setup_back":
        return f"後台放 {_name(args[0])}（背面朝上）"
    if kind == "setup_done":
        return "後台放好了，開始對戰" if state.players[player].back else "後台先不放成員，開始對戰"
    if kind == "to_deck_bottom":
        return f"把 {_name(args[0])} 放到牌組底"
    if kind == "cheer_to_bottom":
        return f"把 {_name(args[0])} 放回應援牌組底"
    if kind == "to_deck_top":
        return f"把 {_name(args[0])} 放回牌組頂"
    if kind == "take_card":
        return f"把 {_name(args[0])} 加入手牌"
    if kind == "to_holopower":
        return f"把 {_name(args[0])} 放進 Holo 能量"
    if kind == "place":
        return f"讓 {_name(args[0])} 上場"
    if kind == "bloom":
        return f"Bloom：{_name(args[0])} 疊到 {who(args[1])}"
    if kind == "collab":
        return f"聯動：{who(args[0])}"
    if kind == "baton":
        cost = "、".join(COLOR_ZH.get(color, color) for color in args[1]) if args[1] else "不用"
        return f"交棒：{who(args[0])} 換到中心（付吶喊：{cost}）"
    if kind == "support":
        target_text = f"，付給 {who(args[1])}" if len(args) > 1 else ""
        return f"使用支援卡 {_name(args[0])}{target_text}"
    if kind == "oshi_skill":
        oshi = state.card_number[state.players[player].oshi]
        skill_kind = "special" if args[0] == "sp" else None  # 一般推し技能沒有 kind；ステージスキル不是起動能力
        label = "SP 推し技能" if args[0] == "sp" else "推し技能"
        for skill in card_db()[oshi].raw.get("oshi_skills", []):
            if skill.get("kind") == skill_kind:
                return f"{label}「{skill['name']['jp']}」"
        return label
    if kind == "activate":
        return f"起動 {who(args[0])} 的贈禮"
    if kind == "end_main":
        return "結束主要步驟"
    if kind == "arts":
        try:
            member = state.find_holomem(args[0])[2]
            art = state.top_def(member).arts[args[1]].name
        except (KeyError, IndexError):
            art = f"藝能{args[1]}"
        return f"藝能「{art}」：{who(args[0])} → {who(args[2])}"
    if kind == "end_performance":
        return "結束表演步驟"
    if kind == "to_center":
        return f"補中心：{who(args[0])}"
    if kind == "send_cheer":
        return f"吶喊送給 {who(args[0])}"
    if kind == "redirect":
        return f"推し技能：傷害改由 {who(args[0])} 承受"
    if kind == "guard":
        return f"贈禮：把 {who(args[0])} 重疊的 {_name(args[1])} 存檔，後台不受特殊傷害"
    if kind == "dodge":
        return f"贈禮：{who(args[0])} 擲骰，奇數就不受這次傷害"
    if kind == "no_response":
        return "不回應"
    if kind == "choose_holomem":
        return f"選擇 {who(args[0])}"
    if kind == "choose_card":
        return f"選擇 {_name(args[0])}"
    if kind == "skip":
        return "不選"
    if kind == "pay":
        if len(args) == 2 and isinstance(args[0], int):
            if state.pending is not None and state.pending.kind == "archive_tool":
                return f"存檔：{who(args[0])} 的 {_name(args[1])}"
            return f"支付：{who(args[0])} 的 {_name(args[1])}"
        if isinstance(args[0], int):
            return f"支付：{who(args[0])}"
        return f"支付：{_name(args[0])}"
    if kind == "trigger":
        return f"處理自動能力 {args[0]}"
    # 其他選擇
    if kind == "yes":
        return "是"
    if kind == "no":
        return "否"
    if kind == "mode" and state.pending is not None and state.pending.info.get("effect") == "hBP10-086:support":  # アユンダモード
        return "把對手存檔區 1 張吶喊以外的牌放回他的牌組底" if args[0] else "對手自己選 1 張工具存檔"
    if kind == "mode":  # hBP08-099 HOLOTORI
        return "存檔 #トリ 成員的 1 張吶喊：抽 2 張，再把 1 張手牌放到牌組底" if args[0] else "從存檔區送 1 張吶喊給 #トリ 成員"
    if kind == "cheer_to":
        return f"{_name(args[0])} 送給 {who(args[1])}"
    if kind == "move_cheer":
        return f"把 {who(args[0])} 的 {_name(args[1])} 換給 {who(args[2])}"
    if kind == "choose_cheer_on":
        return f"選擇 {who(args[0])} 的 {_name(args[1])}"
    if kind == "attach":
        return f"把 {_name(args[0])} 付給 {who(args[1])}"
    if kind == "pay_cheers":
        return "支付吶喊：" + "、".join(_name(number) for number in args[0])
    return f"{kind} {list(args)}"


# ---------------------------------------------------------------- 變化


def _all_members(snap: dict, player: int) -> dict[int, tuple[str, dict]]:
    player_state = snap["players"][player]
    found = {}
    for position in ("center", "collab"):
        if player_state[position]:
            found[player_state[position]["uid"]] = (position, player_state[position])
    for member in player_state["back"]:
        found[member["uid"]] = ("back", member)
    return found


def _taken_off(before: dict, after: dict, player: int, uid: int) -> list[str]:
    """這位成員身上被拿掉、放回應援牌組的吶喊（進存檔區、換給別人的不算）。"""
    side_before, side_after = before["players"][player], after["players"][player]
    if side_after["cheer_deck"] <= side_before["cheer_deck"]:
        return []
    members_before, members_after = _all_members(before, player), _all_members(after, player)
    taken = Counter(members_before[uid][1]["attached"]) - Counter(members_after[uid][1]["attached"])
    taken -= Counter(side_after["archive"]) - Counter(side_before["archive"])
    for other_uid, (_, member) in members_after.items():
        if other_uid != uid:
            taken -= Counter(member["attached"]) - Counter(members_before[other_uid][1]["attached"] if other_uid in members_before else [])
    return [number for number in taken.elements() if card_db()[base(number)].card_type == "cheer"]


def marks(before: dict, after: dict, sides=SIDES) -> list[dict]:
    """兩格之間看得出來的變化，給覆盤的人快速掃過。say 是整句文字；其他給畫面標在卡圖上：
    t 短字，p 哪一方，uid、n 是哪位成員，kind 是哪一種變化。"""
    found = []
    for player in (0, 1):
        side_name = sides[player]
        members_before, members_after = _all_members(before, player), _all_members(after, player)
        for uid, (position, member) in members_before.items():
            name, member_mark = _name(member["stack"][-1]), {"p": player, "uid": uid, "n": member["stack"][-1]}
            if uid not in members_after:
                if after["players"][player]["archive"] != before["players"][player]["archive"]:
                    found.append({**member_mark, "kind": "down", "t": "離場", "say": f"{side_name} 的 {name} 離開舞台"})
                continue
            member_after = members_after[uid][1]
            if member_after["damage"] > member["damage"]:
                lost, left = member_after["damage"] - member["damage"], member_after["hp"] - member_after["damage"]
                found.append({**member_mark, "kind": "hit", "t": f"−{lost}", "left": left, "say": f"{side_name} 的 {name} 受到 {lost} 傷害（剩 {left}）"})
            taken = _taken_off(before, after, player, uid)
            if taken:
                found.append({**member_mark, "kind": "off", "t": f"吶喊 −{len(taken)}", "say": f"{side_name} 的 {name} 身上的 {'、'.join(_name(number) for number in taken)} 放回牌組"})
        for uid, (position, member) in members_after.items():
            if uid not in members_before:
                found.append({"p": player, "uid": uid, "n": member["stack"][-1], "kind": "enter", "t": "上場",
                              "say": f"{side_name} 的 {_name(member['stack'][-1])} 上場（{POS_NAMES[position]}）"})
        life_before, life_after = len(before["players"][player]["life"]), len(after["players"][player]["life"])
        if life_after < life_before:
            found.append({"p": player, "kind": "life", "t": f"生命 −{life_before - life_after}（剩 {life_after}）", "say": f"{side_name} 生命 -{life_before - life_after}（剩 {life_after}）"})
        hand_before, hand_after = len(before["players"][player]["hand"]), len(after["players"][player]["hand"])
        deck_before, deck_after = before["players"][player]["deck"], after["players"][player]["deck"]
        if deck_after < deck_before and hand_after > hand_before:
            drawn = min(deck_before - deck_after, hand_after - hand_before)
            found.append({"p": player, "kind": "draw", "t": f"抽 {drawn} 張", "say": f"{side_name} 抽了 {drawn} 張"})
    for player in (0, 1):
        mulligans_before, mulligans_after = before["players"][player].get("mulligans", 0), after["players"][player].get("mulligans", 0)
        if mulligans_after > mulligans_before:
            found.append({"p": player, "kind": "redraw", "t": f"沒有 Debut，重抽 {mulligans_after - mulligans_before} 次",
                          "say": f"{sides[player]} 手牌沒有 Debut，自動公開手牌重抽 {mulligans_after - mulligans_before} 次"})
    rolled = after.get("dice", [])[len(before.get("dice", [])):]
    if rolled:
        text = f"擲骰子：{'、'.join(map(str, rolled))}"
        found.insert(0, {"kind": "dice", "t": text, "say": text})
    if after["result"] and not before["result"]:
        result = after["result"]
        text = "平手" if result[0] == "draw" else f"{sides[result[1]]} 獲勝"
        found.append({"kind": "result", "t": text, "say": text})
    return found


def changes(before: dict, after: dict, sides=SIDES) -> list[str]:
    return [mark["say"] for mark in marks(before, after, sides)]


# ---------------------------------------------------------------- 用卡圖表示一個動作（比文字好讀）


CARD_DO = {"setup_center": "中心", "setup_back": "後台", "place": "上場", "take_card": "加入手牌", "choose_card": "選", "to_deck_bottom": "放到牌組底",
           "to_deck_top": "放回牌組頂", "cheer_to_bottom": "放回應援牌組底", "to_holopower": "放進 Holo 能量"}  # 一張卡
MEMBER_DO = {"collab": "聯動", "baton": "交棒", "to_center": "補中心", "activate": "起動贈禮", "redirect": "改由這位承受", "choose_holomem": "選"}  # 一位成員
GIVE_DO = {"cheer_to": "送吶喊", "attach": "付給"}  # 一張卡給一位成員


def picture(state: GameState, player: int, action: Action, sides=SIDES, faces: Faces | None = None) -> dict:
    """一個動作怎麼用卡圖畫：{do 做什麼, from [用哪張], to 對誰, note}。state 是做這個動作之前的場面。
    卡是 {n 卡號（有 faces 時帶版本）}，場上的成員另有 uid、p 哪一方、at 位置。沒有卡可畫的，do 就是 describe 的整句。"""
    kind, args = action.kind, action.args
    card_number = faces.of if faces else state.card_number

    def card(number: str, **more) -> dict:
        return {"n": faces.find(state, player, number) if faces else number, **more}

    def member(uid: int) -> dict:
        owner, position, member = state.find_holomem(uid)
        nth = f" {state.players[owner].back.index(member) + 1}" if position == "back" else ""
        return {"n": card_number[member.top], "uid": uid, "p": owner, "at": POS_NAMES[position] + nth}

    def on(uid: int, number: str) -> dict:  # 成員身上的卡：標出是誰身上的，不當成那位成員
        holder = member(uid)
        return card(number, p=holder["p"], at=holder["at"])

    def out(do: str, *cards, to: dict | None = None, note: str = "") -> dict:
        return {"do": do, "from": list(cards), "to": to, "note": note}

    text = describe(state, player, action, sides)
    try:
        if kind in CARD_DO:
            return out(CARD_DO[kind], card(args[0]))
        if kind in MEMBER_DO:
            return out(MEMBER_DO[kind], member(args[0]))
        if kind in GIVE_DO:
            return out(GIVE_DO[kind], card(args[0]), to=member(args[1]))
        if kind == "bloom":
            return out("Bloom", member(args[1]), to=card(args[0]))
        if kind == "support":
            return out("使用", card(args[0]), to=member(args[1]) if len(args) > 1 else None)
        if kind == "oshi_skill":
            return out("SP 推し技能" if args[0] == "sp" else "推し技能", {"n": card_number[state.players[player].oshi]})
        if kind == "arts":
            return out("攻擊", member(args[0]), to=member(args[2]), note=text.split("」")[0].split("「")[-1])
        if kind == "send_cheer":
            held_number = state.pending.info.get("card") if state.pending else None
            held = [{"n": faces.find(state, player, held_number, away=True) if faces else held_number}] if held_number else []
            return out("送吶喊", *held, to=member(args[0]))
        if kind == "guard":
            return out("存檔擋特殊傷害", on(args[0], args[1]))
        if kind == "dodge":
            return out("擲骰擋傷害", member(args[0]))
        if kind == "move_cheer":
            return out("移動吶喊", on(args[0], args[1]), to=member(args[2]))
        if kind == "choose_cheer_on":
            return out("選", on(args[0], args[1]))
        if kind == "pay":
            do = "存檔" if state.pending is not None and state.pending.kind == "archive_tool" else "支付"
            return out(do, on(args[0], args[1]) if len(args) == 2 and isinstance(args[0], int) else member(args[0]) if isinstance(args[0], int) else card(args[0]))
        if kind == "pay_cheers":
            return out("支付", *(card(number) for number in args[0]))
    except (KeyError, IndexError):  # 找不到那張卡：照原本寫字
        pass
    return out(text)


# ---------------------------------------------------------------- 組合


KEYWORD_LABELS = {"bloom": ("Bloom 效果", "ブルームエフェクト"), "collab": ("聯動效果", "コラボエフェクト"),
                  "gift": ("贈禮", "ギフト")}
OSHI_LABELS = {None: ("推し技能", "推しスキル"), "special": ("SP 推し技能", "SP推しスキル"),
               "stage": ("舞台技能", "ステージスキル")}


def abilities(number: str) -> list[dict]:
    """卡片上的每一段能力，照卡面順序，各自標明種類：{type, label, jp 種類原文, name, text}；藝能另有 cheers、power、advantage。"""
    card = card_db()[number]
    sections = []
    for skill in card.raw.get("oshi_skills", []):
        label, jp = OSHI_LABELS[skill.get("kind")]
        if "holo_power" in skill:
            label += f"・Holo 能量 {skill['holo_power']}"
        sections.append({"type": "oshi", "label": label, "jp": jp, "name": skill["name"]["jp"], "text": skill["text"]["jp"]})
    for keyword in card.raw.get("keywords", []):
        label, jp = KEYWORD_LABELS[keyword["type"]]
        sections.append({"type": keyword["type"], "label": label, "jp": jp, "name": keyword["name"]["jp"], "text": keyword["text"]["jp"]})
    for art in card.arts:
        sections.append({"type": "arts", "label": "藝能", "jp": "アーツ", "name": art.name, "text": art.text, "cheers": list(art.cheers),
                         "power": f"{art.power}{'+' if art.power_plus else ''}", "advantage": list(art.advantage) if art.advantage else None})
    if card.text:
        sections.append({"type": "text", "label": "效果", "jp": "", "name": "", "text": card.text})
    if card.extra:
        sections.append({"type": "extra", "label": "特殊規則", "jp": "エクストラ", "name": "", "text": card.extra})
    return sections


def card_table(numbers, images: bool = True) -> dict:
    """畫面用的卡片資料。images=True 而且有下載卡圖時，附上縮小的卡圖（data URI，只給本機畫面用）。"""
    db = card_db()
    table = {}
    for number in sorted(numbers):
        card = db[number]
        img = card_images.data_uri(number) if images else None
        table[number] = {
            "img": img,
            "name": card.name, "type": card.card_type, "support": card.support_type, "colors": list(card.colors),
            "hp": card.hp, "life": card.life, "level": card.bloom_level, "buzz": card.buzz, "limited": card.limited,
            "baton": list(card.baton_pass),
            "abilities": abilities(number),
        }
    return table


def has_debut(numbers) -> bool:
    return any(card_db()[base(number)].bloom_level == "debut" for number in numbers)


def auto_choice(state: GameState) -> Action | None:
    """對戰時不必問人的選擇：起手沒有 Debut 就重抽（Q120：必ず引き直し；不重抽也會被 6.2.1.9 強制重抽，
    還要多放一張到牌組底）；生命已經歸零，最後的吶喊送給誰都一樣（11.2.1）；
    條件不成立，選哪位成員都沒有作用（hBP09-022）。要問的回傳 None。"""
    decision = state.pending
    if decision is None:
        return None
    player_state = state.players[decision.player]
    if decision.kind == "mulligan" and not has_debut(state.card_number[card_id] for card_id in player_state.hand):
        return Action("mulligan", (True,))
    if decision.kind == "send_cheer" and decision.info.get("source") == "life" and len(player_state.life) <= player_state.life_damage:
        return decision.options[0]
    if decision.kind == "choose_holomem" and effects.pointless_choice(state):
        return decision.options[0]
    return None


def redraw_steps(before: dict, after: dict, actor: int, kind: str, args, sides=SIDES) -> list[dict]:
    """開局的重抽一次一次拆開，畫面才能每次都跳提示、播重抽動畫。before、after 是完整場面。
    每一步：{player, text 提示（自己選的重抽沒有）, note, cards 公開的手牌, snap 重抽之後的場面（最後一步是 None，就是 after）}。"""
    steps = []
    if kind == "mulligan" and args[0]:
        hand = before["players"][actor]["hand"]
        no_debut = not has_debut(hand)
        steps.append({"player": actor, "secret": True, "text": f"{sides[actor]}的手牌沒有 Debut，自動重抽" if no_debut else "", "note": "", "cards": hand if no_debut else []})
    redraw_counts = [0, 0]
    for redraw in after["redraws"]:
        player = redraw["player"]
        redraw_counts[player] += 1
        # 上一手是公開重抽掉的才能說「還是」；自己選的重抽，上一手可能有 Debut，對手的也不公開
        if before["players"][player]["mulligans"] or any(step["player"] == player and step["text"] for step in steps):
            hand = "手牌還是"
        else:
            hand = "重抽後的手牌" if before["players"][player]["hand_resets"] or any(step["player"] == player for step in steps) else "手牌"
        steps.append({"player": player, "secret": False, "text": f"{sides[player]}{'' if hand.startswith('重抽') else '的'}{hand}沒有 Debut，自動重抽",
                      "note": f"公開手牌後重抽。因為這次重抽，配置時要放 {redraw_counts[player]} 張手牌到牌組底。", "cards": redraw["hand"]})
    current = copy.deepcopy(after)
    current.update(pending=None, acting=None, redraws=[], fired=[], shown=[], placed=[], shuffled=[], result=None)
    for player in (0, 1):
        for key in ("hand", "hand_resets", "mulligans"):
            current["players"][player][key] = copy.deepcopy(before["players"][player][key])
    for step_index, step in enumerate(steps):
        player = step["player"]
        player_state = current["players"][player]
        player_state["hand"] = next((list(later_step["cards"]) for later_step in steps[step_index + 1:] if later_step["player"] == player), list(after["players"][player]["hand"]))
        player_state["hand_resets"] += 1
        player_state["mulligans"] += not step["secret"]
        step["snap"] = copy.deepcopy(current) if step_index < len(steps) - 1 else None
    return steps


def use_face(pic: dict, face: str) -> None:
    """做完才知道實際動到哪一張：換成那張的版本。場上的成員本來就知道是哪張，不用換。"""
    for card in (*pic["from"], pic["to"]):
        if card and "uid" not in card and base(card["n"]) == base(face):
            card["n"] = face
            return


def build_replay(rec: dict, images: bool = True, analysis: dict | None = None) -> dict:
    decisions, pics = {int(index): decision for index, decision in ((analysis or {}).get("decisions") or {}).items()}, {}  # pics：分析過的選擇，每個選項的 picture
    state = start_of(rec)
    state.fired = []
    faces = Faces(state, [GameDeck(**deck) for deck in rec["decks"]] if images else (None, None))
    sides = human_sides(rec["human_seat"]) if "human_seat" in rec else SIDES
    frames = [{"snap": snapshot(state, faces), "actor": None, "action": "開始", "raw": None, "changes": []}]
    for index, (player, raw_action) in enumerate(rec["actions"]):
        action = Action.from_json(raw_action)
        text, pic = describe(state, player, action, sides), picture(state, player, action, sides, faces)
        if index in decisions:
            pics[index] = [picture(state, decisions[index]["player"], Action.from_json(option["action"]), sides, faces) for option in decisions[index]["options"]]
        apply(state, action)
        faces.step(state)
        snap = snapshot(state, faces)
        used_number = action.args[0] if action.args and isinstance(action.args[0], str) else None  # 這一步用的卡：畫面要知道是哪個版本
        card_id = faces.moved(state, player, used_number) if used_number else None
        if card_id is not None:
            use_face(pic, faces.of[card_id])
        step_marks = marks(frames[-1]["snap"], snap, sides)
        frames.append({"snap": snap, "actor": player, "action": text, "raw": raw_action, "card": used_number if card_id is None else faces.of[card_id],
                       "pic": pic, "marks": step_marks, "changes": [mark["say"] for mark in step_marks],
                       "redraws": redraw_steps(frames[-1]["snap"], snap, player, action.kind, action.args, sides) if snap["turn"] == 0 else []})
    if rec.get("resigned") is not None:  # 投降不是動作，接在最後一格（格數要和分析的曲線一樣）
        resign(state, rec["resigned"])
        last_frame, resign_text = frames[-1], f"{sides[rec['resigned']]} 投降"
        last_frame["snap"].update(result=list(state.result), pending=None, acting=None)
        last_frame["marks"] = [*last_frame.get("marks", []), {"kind": "result", "t": resign_text, "say": resign_text}]
        last_frame["changes"] = [*last_frame["changes"], resign_text]
    numbers = set(state.card_number)
    cards, art = card_table(numbers, images), {}
    for face in sorted(set(faces.of) - numbers):
        art[face] = card_images.art_uri(face)
        card = cards[base(face)]
        if "face" not in card:  # 只知道卡號的地方（說明欄、效果來源）用這副牌的圖，不另外放一張
            card.update(face=face, img=None)
    return {
        "players": rec.get("players") or ["P1", "P2"],
        "sides": list(sides),
        "me": rec.get("human_seat"),  # 人坐哪一邊；AI 互打是 None
        "result": rec.get("result"),
        "cards": cards,
        "art": art,  # {卡號__版本: 卡圖}
        "frames": frames,
        "pics": pics,
    }


def write_html(rec: dict, path: str | Path, title: str = "對局重播", analysis: dict | None = None,
               images: bool = True) -> Path:
    """analysis 是 holotcg.analysis.analyze_record 的結果；有的話畫面會顯示勝率曲線和每個選項的勝率。"""
    data = build_replay(rec, images, analysis)
    data["analysis"] = analysis
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = page(TEMPLATE, images, TITLE=escape(title), REPLAY_DATA=payload)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
