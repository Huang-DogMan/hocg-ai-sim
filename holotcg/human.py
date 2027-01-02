"""人和 AI 對打的一場對局（不含網頁，網頁在 app.py）。

- 人只看得到自己的資訊：送到畫面的場面先遮掉對手手牌、雙方生命和牌組內容、對手背面朝上的成員。
- 對局紀錄和 AI 對打用同一種格式（engine.record），每個選擇之後都自動存檔，打完也輸出重播畫面。
"""

from __future__ import annotations

import copy
import json
import time
from functools import partial
from pathlib import Path

from .advice import HIDDEN_KIND, about, advise_steps, explain, finish, keep_win, step_done
from .agents import make_ai
from .cards import training_decks
from .coach import near_end
from .cards import card_db
from .determinize import determinize
from .engine import GameDeck, apply, record, resign, start_of
from .play import deck
from .card_art import Faces, base, versions
from .replay_view import auto_choice, describe, human_sides, marks, picture, redraw_steps, snapshot, use_face, write_html
from .state import Action
from .view import SECRET_KINDS, observe

SECRET_TEXT = {"to_deck_bottom": "把一張牌放到牌組底", "to_deck_top": "把一張牌放回牌組頂", "take_card": "從看到的牌拿一張加入手牌",
               "to_holopower": "把一張手牌放進 Holo 能量", "cheer_to_bottom": "把一張吶喊放回應援牌組底",
               "setup_center": "中心放一位成員（背面朝上）",
               "setup_back": "後台放一位成員（背面朝上）"}


def _compare(state, me: int, option_a, option_b, seed: int, plans: tuple) -> dict:
    """why 的計算。寫成單獨的函式，瀏覽器版才能送到別的 Worker 算。"""
    from .advice import coach
    from .coach import compare
    return compare(coach(), lambda rng: determinize(state, me, rng, guess_deck=True), me, option_a, option_b, 128, seed, plans)


def redact(snap: dict, me: int) -> dict:
    """把 me 看不到的東西從場面拿掉（不只是不顯示，資料本身就不送出去）。"""
    for owner, player_state in enumerate(snap["players"]):
        player_state["life"] = ["?"] * len(player_state["life"])
        player_state["deck_top"] = []
        if owner != me:
            player_state["hand"] = ["?"] * len(player_state["hand"])
            for position in ("center", "collab"):
                if player_state[position] and player_state[position]["face_down"]:
                    player_state[position] = {"uid": player_state[position]["uid"], "face_down": True}
            player_state["back"] = [{"uid": member["uid"], "face_down": True} if member["face_down"] else member for member in player_state["back"]]
    look = snap["looking"]
    if look and look["player"] != me and not look["open"]:  # 對手看了幾張是公開的，看到什麼不是
        look["cards"] = ["?"] * len(look["cards"])
    if snap["pending"] and snap["pending"]["player"] != me:
        snap["pending"] = snap["acting"] = None  # 對手有幾個選項、在選什麼，會透露他的手牌
    for scene in filter(None, (snap["blow"], snap["cut"])):
        redact(scene, me)
    return snap


PROMPTS = {
    "choose_first": "猜拳贏了：要先攻還是後攻？", "mulligan": "要重抽手牌嗎？", "setup_center": "選一位 Debut 放在中心（背面朝上）",
    "setup_back": "後台要放成員嗎？可以放多位，也可以不放；放好了按「設定完成」", "to_deck_bottom": "選一張牌放到牌組底（先選的在上面）", "main": "主要步驟：要做什麼？",
    "performance": "表演步驟：要用哪個藝能？", "send_cheer": "這張吶喊要送給誰？", "refill_center": "中心空了：誰補上中心？",
    "damage_response": "你的成員要受到傷害：要回應嗎？", "trigger_order": "先處理哪個自動能力？",
    "choose_holomem": "選一位成員", "choose_cheer": "從存檔區選一張吶喊", "search_deck": "從牌組選一張",
    "look_pick": "從看到的牌選一張加入手牌", "pay_cost": "要支付費用嗎？", "archive_to_hand": "從存檔區選一張回手牌",
    "to_holopower": "選一張手牌放進 Holo 能量", "holopower_pick": "從 Holo 能量選一張加入手牌",
    "archive_to_deck_bottom": "從存檔區選要放回牌組底的成員（選完再排順序）", "archive_attach": "要從存檔區付上一張嗎？",
    "archive_hand": "選一張手牌存檔", "move_cheer": "選要換給誰的吶喊", "cheer_search": "從應援牌組選一張送出",
    "use_gift": "要使用贈禮的效果嗎？", "move_to_back": "要把這位成員移回後台嗎？", "roll_die": "要擲骰子嗎？",
    "use_oshi_skill": "可以使用推し技能，要用嗎？", "cheer_from_archive": "從存檔區選一張吶喊，送給一位成員",
    "effect_bloom": "要用手牌 Bloom 哪位成員？", "arts_again": "要再用一次藝能嗎？", "opp_cheer": "選對手的一張吶喊",
    "search_attach": "從牌組選一張付給成員", "confirm": "要使用這個效果嗎？",
    "archive_tool": "選一張要存檔的工具", "archive_to_deck": "從存檔區選成員洗回牌組（1～3 張）",
    "look_take": "從看到的牌選一張加入手牌（一定要拿）", "to_deck_top": "選一張放回牌組頂（先選的在上面）",
    "mill_top": "要把牌組最上面的牌放到存檔區嗎？", "archive_to_deck_top": "從存檔區選要放回牌組頂的牌（選完再排順序）",
    "choose_mode": "兩種能力選一種使用", "opp_tool": "選對手的一張工具存檔", "opp_archive": "從對手的存檔區選一張，放回對手的牌組底", "look_cheer": "從看到的吶喊選一張送出",
    "to_cheer_deck_bottom": "選一張吶喊放回應援牌組底（先選的在上面）",
    "leave_in_archive": "選一張留在存檔區（其他的洗回牌組）",
    "archive_to_stage": "從存檔區選一位成員上場", "return_stacked": "選一張重疊的成員回手牌",
}


def prompt_text(state, pending) -> str:
    text = PROMPTS.get(pending.kind, pending.kind)
    info = pending.info
    if pending.kind == "setup_back" and len(pending.options) == 1:
        text = "沒有能再放的 Debut 了。看好自己的場面，按「設定完成」開始對戰。"
    if info.get("what") == "stage_cheer_to_cheer_deck_bottom" and not any(action.kind == "skip" for action in pending.options):
        text = "選一張舞台上的吶喊，放回應援牌組底"  # 不是可以不付的費用
    if pending.kind == "choose_cheer":
        text = {"cheer_deck_search": "從應援牌組選一張吶喊", "opp_archive": "從對手的存檔區選一張吶喊"}.get(info.get("source"), text)
    if info.get("what") == "axe":
        text = "選一張要存檔的牌當費用"
    elif info.get("what") == "holopower":
        text = f"要把最上面 {info['n']} 張 Holo 能量存檔當費用嗎？"
    elif info.get("what") == "holopower_up_to":
        text = "要存檔 1 張 Holo 能量嗎？" if info["n"] == 1 else f"要存檔到 {info['n']} 張嗎？（選「否」就只存 {info['n'] - 1} 張）"
    elif info.get("what") == "return_archive":
        text = f"要把存檔區 {info['n']} 張有贈禮的成員洗回牌組，讓對手生命 -1 嗎？"
    elif info.get("what") == "hat_to_top":
        text = "要把這隻吉祥物放回牌組頂，換回一張成員嗎？"
    elif pending.kind == "mill_top":
        text = f"要把牌組最上面 {info['n']} 張放到存檔區嗎？"
    elif pending.kind == "to_deck_bottom" and state.turn == 0:  # 6.2.1.10.2：開局被強制重抽過
        count = state.players[pending.player].mulligan_count
        text = (f"手牌沒有 Debut，規則自動公開手牌重抽了 {count} 次（不是你按的重抽）。"
                f"所以要選 {count} 張手牌放到牌組底，還要選 {info.get('remaining', 1)} 張")
    extra = []
    if info.get("effect"):
        from .cards import card_db
        number = info["effect"].split(":")[0]
        if number in card_db():  # rule:… 是規則給的選擇（5.25 再用一次藝能），沒有卡
            extra.append(f"效果：{card_db()[number].name}")
    if "card" in info and info["card"]:
        from .cards import card_db
        extra.append(f"卡：{card_db()[info['card']].name}")
    if pending.kind == "damage_response":
        extra.append(f"傷害 {info.get('amount')}（{'藝能' if info.get('damage_kind') == 'arts' else '特殊'}傷害）")
    return text + (f"（{'，'.join(extra)}）" if extra else "")


def option_card(state, action: Action) -> str | None:
    """選項講的是哪張卡（畫面在按鈕上放卡圖）：先看卡號，沒有就看第一個成員。"""
    for arg in action.args:
        if isinstance(arg, str) and arg in card_db():
            return arg
    for arg in action.args:
        if type(arg) is int and action.kind not in NO_CARD_KINDS:
            try:
                return state.card_number[state.find_holomem(arg)[2].top]
            except KeyError:
                return None
    return None


def copy_cards(state, pending, action: Action) -> list[int]:
    """選項講的那張卡，在正在選的那一區的每一張。同一種卡引擎只給一個選項（選哪張都一樣），畫面照實際張數擺。"""
    if not action.args or not isinstance(action.args[0], str):
        return []
    player_state = state.players[pending.player]
    op_memory = state.stack[-1].data.get("os", {})
    if pending.kind in ("search_deck", "search_attach"):  # hSD21-003 一邊找一邊把找到的放旁邊，要先看這個
        zone = player_state.deck
    elif op_memory.get("looked") and not pending.kind.startswith("archive_to"):  # 從存檔區選的時候，選好的先放旁邊
        zone = op_memory["looked"]
    elif pending.kind == "archive_to_hand" and state.stack[-1].data.get("eid", "").startswith("hBP10-004:"):  # 只能選這次付掉的
        zone = [card_id for card_id in state.stack[-1].data["paid_cards"] if card_id in player_state.archive]
    elif pending.kind == "leave_in_archive":
        zone = [card_id for card_id in player_state.archive if card_id not in op_memory["keep"]]
    elif pending.kind == "cheer_search" or pending.info.get("source") == "cheer_deck_search":
        zone = player_state.cheer_deck
    elif pending.kind == "holopower_pick":
        zone = player_state.holopower
    elif pending.info.get("source") == "opp_archive":  # hBP10-077
        zone = state.players[1 - pending.player].archive
    elif pending.kind.startswith("archive_to") or pending.kind in ("archive_attach", "cheer_from_archive", "choose_cheer"):
        zone = player_state.archive
    else:
        return []
    return [card_id for card_id in zone if state.card_number[card_id] == action.args[0]]


def copies(state, pending, action: Action) -> int:
    return max(1, len(copy_cards(state, pending, action)))


def left_to_put(pending) -> int | None:
    """照順序放回牌組時，還要選幾張（連這一張）。引擎沒說的是 None。"""
    if pending.kind not in ("to_deck_bottom", "to_deck_top", "to_cheer_deck_bottom"):
        return None
    if "total" in pending.info:
        return pending.info["total"] - pending.info.get("placed", 0)
    return pending.info.get("remaining")


SHOWN_KINDS = {"place", "bloom", "support"}  # 從手牌公開打出的卡，動畫要秀出來
NO_CARD_KINDS = {"go_first", "mulligan", "trigger"}


# 畫面上的對手名稱（和 play_template.html 的 LEVELS 相同）
AI_NAMES = {"policy": "AI", "rule": "規則", "random": "亂打"}


def shown_names(rec: dict) -> list[str]:
    """紀錄裡雙方的名稱。舊紀錄把 AI 寫成「教練」，畫面上一律顯示「AI」；紀錄檔不改。"""
    return [name.replace("敵方 教練（", "敵方 AI（") for name in rec["players"]]


def _deck_name(side) -> str:
    """牌組寫推し的名字；不是入賞牌組的（測試用）照原本的代號。"""
    key = side[0]
    deck_info = training_decks().get(key)
    return card_db()[deck_info["oshi_choices"][0]].name if deck_info else key


AUTO_NOTE = {"mulligan": "（手牌沒有 Debut，自動重抽）", "send_cheer": "（生命歸零，自動送出）", "choose_holomem": "（條件不符，選誰都沒有作用，自動選）"}  # 自動做的選擇（auto_choice），紀錄後面的說明


PUT_ASKS = ("to_deck_bottom", "to_deck_top", "to_cheer_deck_bottom")  # 照順序放回牌組：一次選一張


class HumanGame:
    back: dict | None = None  # 正在照順序放回牌組時，開始排之前的樣子（重選用）

    def __init__(self, human_seat: int, human_deck: tuple[str, int], ai_deck: tuple[str, int],
                 ai: str = "rule", seed: int | None = None, save_dir: str | Path = "replays", match: bool = False):
        """human_deck、ai_deck：(牌組代號, 第幾種推し)。match：模擬賽。全程沒有提示，看不到對手的牌組。"""
        self.match = match
        self.me = human_seat
        self.seed = int(time.time()) % 10**6 if seed is None else seed
        decks = [None, None]
        decks[human_seat], decks[1 - human_seat] = (deck(*deck_choice) for deck_choice in (human_deck, ai_deck))
        self.decks = decks
        self.ai_name = ai
        self.agent = make_ai(ai, self.seed + 1)
        from .engine import new_game
        self.st = new_game(decks[0], decks[1], self.seed, manual_steps=(human_seat,))  # 送吶喊、按「結束」一定等人動手
        self.st.fired = []  # 記下發動的效果，畫面要標出是哪張卡
        self.faces = Faces(self.st, decks)  # 每張卡用哪個版本的卡圖
        self.sides = human_sides(human_seat)
        names = [None, None]
        names[human_seat] = f"我方（{_deck_name(human_deck)}）"
        names[1 - human_seat] = f"敵方 {AI_NAMES.get(ai, ai)}（{_deck_name(ai_deck)}）"
        self.names = names
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.path = Path(save_dir) / f"human_{stamp}_seed{self.seed}.json"
        self.log: list[dict] = []
        self.first: list[dict] = []  # 先想再看：看答案前選的（存進紀錄的 first_picks）
        self.answer = None  # 最近一次算的答案：(第幾步, advise 的結果)
        self.win: tuple = (0, [])  # 提示找到的致勝走法：(哪個回合, 還沒做的步驟)
        self.searched = (-1, 0, frozenset())  # 手機上次找致勝走法：(第幾步, 哪個回合, 當時的手牌)
        self.asked = None  # 最近一次算提示時記得的致勝走法：(第幾步, 步驟)，出牌後才放進 wins
        self.wins: dict[str, list] = {}  # 算第幾步的提示時，手上還記得的致勝走法（存進紀錄，覆盤才算得出一樣的數字）
        self.hand: list[str] = []  # 自己手牌在畫面上的順序
        self.start = self._snap()  # 上一次輪到人時的場面
        self.frames: list[dict] = []  # 那之後每一步的場面，畫面照順序播動畫
        self.advance()

    @classmethod
    def resume(cls, path: str | Path) -> "HumanGame | None":
        """從自動存檔接著打（伺服器重開時用）。照紀錄重做一遍；打完的、舊版沒有這項設定的紀錄回傳 None。"""
        path = Path(path)
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("result") or not rec.get("manual_steps") or "ai" not in rec:
            return None
        game = cls.__new__(cls)
        game._load(rec, path, len(rec["actions"]))
        game.agent = make_ai(game.ai_name, game.seed + 1 + len(rec["actions"]))
        game.start, game.frames = game._snap(), []
        game.advance()
        return game

    def _load(self, rec: dict, path: Path, count: int) -> None:
        """照紀錄重做前 count 個選擇。"""
        self.me, self.seed, self.names, self.ai_name, self.path = rec["human_seat"], rec["seed"], shown_names(rec), rec["ai"], path
        self.decks = [GameDeck(**deck_info) for deck_info in rec["decks"]]
        self.sides = human_sides(self.me)
        self.match = bool(rec.get("match"))
        self.st = start_of(rec)
        self.st.fired = []
        self.faces = Faces(self.st, self.decks)
        self.log, self.frames, self.hand = [], [], []
        self.first, self.answer = rec.get("first_picks", []), None
        self.win, self.asked, self.wins = (0, []), None, rec.get("wins", {})
        self.searched = (-1, 0, frozenset())
        for player, action in rec["actions"][:count]:
            action = Action.from_json(action)
            self._apply(player, action, note=AUTO_NOTE[action.kind] if player == self.me and action == auto_choice(self.st) else "")

    # ---- 進行

    def _snap(self, full: dict | None = None) -> dict:
        """送到畫面的場面。手牌照畫面上的順序：打出第幾張就少第幾張，其他的不動，新拿到的接在後面。
        引擎只記打出哪個卡號，同一種卡永遠拿走第一張，直接照引擎的順序畫會像是別張被打出去。"""
        snap = redact(full or snapshot(self.st, self.faces), self.me)
        for scene in filter(None, (snap["blow"], snap["cut"], snap)):  # 照發生的順序排
            unplaced = list(scene["players"][self.me]["hand"])
            kept = []
            for face in self.hand:
                if face in unplaced:
                    unplaced.remove(face)
                    kept.append(face)
            self.hand = kept + unplaced
            scene["players"][self.me]["hand"] = list(self.hand)
        return snap

    def _apply(self, player: int, action: Action, spot: int | None = None, note: str = "", face: str | None = None) -> None:
        """spot：打出的是畫面上的第幾張手牌。face：點的是哪個版本的卡圖（同卡號混放時）。note：寫在紀錄後面的說明（自動做的選擇）。"""
        state = self.st
        before = snapshot(state, self.faces)
        if player != self.me and action.kind in SECRET_KINDS:
            text = SECRET_TEXT[action.kind]
            pic = {"do": text, "from": [], "to": None, "note": ""}  # 不說是哪張，連卡圖也不放
        else:
            text, pic = describe(state, player, action, self.sides), picture(state, player, action, self.sides, self.faces)
        if player == self.me and spot is None and action.kind in (*SHOWN_KINDS, "setup_center", "setup_back") and action.args[0] in map(base, self.hand):
            spot = [base(hand_face) for hand_face in self.hand].index(action.args[0])
        if spot is not None:
            face = self.hand.pop(spot)
        if player == self.me:
            self.win = (self.win[0], step_done(self.win[1], state.pending.kind, action))
        apply(state, action)
        self.faces.step(state)
        card = action.args[0] if action.args and isinstance(action.args[0], str) else None
        if card and face:
            self.faces.pick(state, player, card, face)
        card_id = self.faces.moved(state, player, card) if card else None
        if card_id is not None:
            use_face(pic, self.faces.of[card_id])
        after = snapshot(state, self.faces)
        redraws = redraw_steps(before, after, player, action.kind, action.args, self.sides) if after["turn"] == 0 else []
        for redraw in redraws:
            if redraw["snap"]:
                redraw["snap"] = redact(redraw["snap"], self.me)
            if redraw.pop("secret") and player != self.me:  # 對手自己選的重抽不公開手牌，也不說原因
                redraw.update(text="", cards=[])
            if redraw["player"] == self.me:
                self.hand = []  # 整手換過，照新的順序擺
        step_marks = marks(before, after, self.sides) if before["step"] != "setup" and after["step"] != "setup" else []
        self.log.append({"actor": player, "text": text + note, "pic": {**pic, "note": pic["note"] + note}, "marks": step_marks, "changes": [mark["say"] for mark in step_marks], "turn": before["turn"]})
        own_back = player == self.me and action.kind in ("to_deck_bottom", "to_deck_top", "cheer_to_bottom")  # 自己放回牌組的，自己看得到是哪張
        self.frames.append({"kind": action.kind, "card": (card if card_id is None else self.faces.of[card_id]) if action.kind in SHOWN_KINDS or own_back else None, "redraws": redraws,
                            "args": action.to_json()[1:] if action.kind in ("arts", "send_cheer", "oshi_skill") else None, "hand": spot,
                            "snap": self._snap(after)})

    def advance(self) -> None:
        """AI 一直下到輪到人或對局結束。不必問人的選擇（auto_choice）直接做掉。"""
        state = self.st
        while not self.st.over:
            player = state.pending.player
            if player == self.me:
                action = auto_choice(state)
                if action is None:
                    break
                self._apply(player, action, note=AUTO_NOTE[action.kind])
                continue
            self._apply(player, Action.from_json(self.agent.choose(observe(state, player))))
        self.save()

    def act(self, index: int, spot: int | None = None, first: int | None = None, face: str | None = None) -> None:
        """做第 index 個選項。spot：從手牌拿出來的是畫面上的第幾張（從 0 起算）。face：點的那張卡的寫法（卡號__版本）。first：看答案前選的是第幾個（先想再看）。"""
        state = self.st
        if self.st.over or state.pending.player != self.me:
            raise ValueError("現在不是你的選擇")
        options = state.pending.options
        if not 0 <= index < len(options):
            raise ValueError("沒有這個選項")
        if options[index].kind == HIDDEN_KIND:
            raise ValueError("開局要放一位 Debut 在中心")
        self.start, self.frames = self._snap(), []
        if type(first) is int and 0 <= first < len(options) and self.answer and self.answer[0] == len(self.log):
            advice = self.answer[1]
            self.first.append({"n": len(self.log), "first": options[first].to_json(), "best": options[advice["best"]].to_json(),
                               "rate": advice["rates"][first], "top": advice["rates"][advice["best"]]})
        if self.asked and self.asked[0] == len(self.log):
            self.wins[str(len(self.log))] = [[kind, step_action.to_json()] for kind, step_action in self.asked[1]]
        action, place = options[index], (state.stack[-1], state.stack[-1].data.get("pc"))
        if state.pending.kind not in PUT_ASKS:
            self.back = None
        elif not self.back:
            self.back = {"st": state.copy(), "log": len(self.log), "place": place,
                         **{name: copy.deepcopy(getattr(self, name)) for name in ("faces", "hand", "first", "wins", "win", "searched", "asked", "answer")}}
        if spot is not None and not (0 <= spot < len(self.hand) and action.args and base(self.hand[spot]) == action.args[0]):
            spot = None
        if not (isinstance(face, str) and action.args and base(face) == action.args[0]):
            face = None
        self._apply(self.me, action, spot, face=face)
        self.advance()
        if self.back and not self.can_redo():
            self.back = None

    def can_redo(self) -> bool:
        """還在排同一批：這之間只有自己選的順序，沒有洗牌、抽牌，也沒輪到對手，所以回到開始排之前不會多知道什麼。"""
        state = self.st
        return (bool(self.back) and not state.over and state.pending.player == self.me and state.pending.kind in PUT_ASKS
                and state.stack[-1] is self.back["place"][0] and state.stack[-1].data.get("pc") == self.back["place"][1])

    def redo(self) -> None:
        """重選：回到開始排順序之前。"""
        if not self.can_redo():
            raise ValueError("現在不能重選")
        back, self.back = self.back, None
        self.st, self.log = back["st"], self.log[:back["log"]]
        self.st.fired = []
        for name in ("faces", "hand", "first", "wins", "win", "searched", "asked", "answer"):
            setattr(self, name, back[name])
        self.start, self.frames = self._snap(), []
        self.save()

    def resign(self) -> None:
        """投降：這場算輸。"""
        if self.st.over:
            raise ValueError("這場已經打完了")
        before = self._snap()
        state = self.st = self.st.copy()  # copy 會清掉上一步發生的事，動畫才不會重演
        state.fired = []
        resign(state, self.me)
        self.back, self.start = None, before
        text = f"{self.sides[1 - self.me]} 獲勝"
        self.log.append({"actor": self.me, "text": "投降", "pic": {"do": "投降", "from": [], "to": None, "note": ""},
                         "marks": [{"kind": "result", "t": text, "say": text}], "changes": [text], "turn": state.turn})
        self.frames = [{"kind": "resign", "card": None, "redraws": [], "args": None, "hand": None, "snap": self._snap()}]
        self.save()

    def advise(self, samples: int = 256, search_again: bool = True) -> dict:
        """眼前每個選項的估計勝率。對打時只標勝率；理由留到覆盤再說明。"""
        return finish(self.advise_steps(samples, search_again))

    def moved_on(self):
        """回傳一個函式：從現在起，人是不是已經往下走了（出牌、投降、重選）。重選之後步數可能一樣，場面不同。"""
        step_count, live = len(self.log), self.st
        return lambda: len(self.log) != step_count or self.st is not live

    def advise_steps(self, samples: int = 256, search_again: bool = True):
        """advise 的內容，一步一步算（advice.advise_steps）。瀏覽器版算到一半可以先出牌，那樣就回傳 None，不記答案。
        search_again=False（手機）：同一回合手上多了新牌才重新找致勝走法，第 1 回合不找。
        量過 330 個有機會贏的回合：找的次數約剩三分之一，當回合贏的從 294 個變 293 個；完全不找是 282 個。"""
        if self.st.over or self.st.pending.player != self.me:
            raise ValueError("現在不是你的選擇")
        if self.match:
            raise ValueError("模擬賽沒有提示")
        state, step_count, win, moved_on = self.st.copy(), len(self.log), None, self.moved_on()
        if near_end(state, self.me):
            if not self.asked or self.asked[0] != step_count:  # 同一步再問一次，答案要相同
                self.asked = (step_count, self.win[1] if self.win[0] == state.turn else [])
            win = self.asked[1]
        hand, searched = frozenset(state.players[self.me].hand), self.searched

        def may_search() -> bool:
            nonlocal searched
            last_step, last_turn, last_hand = self.searched
            if state.turn == 1 or last_step != step_count and last_turn == state.turn and hand <= last_hand:  # 同一步再問一次，答案要相同
                return False
            searched = (step_count, state.turn, hand)
            return True
        advice = yield from advise_steps(state, self.me, self.seed * 1000 + step_count, samples, win=win,
                                         may_search=None if search_again else may_search)
        if moved_on():
            return None
        self.searched = searched
        self.answer = (step_count, advice)
        if win is not None:
            self.win = (state.turn, keep_win(state, advice, win))
        return advice

    def why(self, index: int, best: int, advice: dict | None = None):
        """選推薦的（best）和選第 index 個，接下來差在哪（coach.compare）。要算幾秒，所以先記下場面、回傳計算用的函式，算的時候可以繼續打。
        不是自己的回合就沒有（比到「自己下個回合結束」對不上）。advice 是這一步 advise 的結果。"""
        from .advice import plans_of
        if self.st.over or self.st.pending.player != self.me:
            raise ValueError("現在不是你的選擇")
        state, me, seed = self.st.copy(), self.me, self.seed * 1000 + len(self.log)
        best_option, chosen_option = state.pending.options[best], state.pending.options[index]
        plans = plans_of(advice or {}, len(state.pending.options))
        if index == best or state.turn_player != me:
            return lambda: None
        return partial(_compare, state, me, best_option, chosen_option, seed, (plans[best], plans[index]))

    # ---- 存檔與畫面

    def record(self) -> dict:
        rec = record(self.st, self.decks[0], self.decks[1])
        rec["players"] = self.names
        rec["human_seat"] = self.me
        rec["ai"] = self.ai_name
        if self.first:
            rec["first_picks"] = self.first
        if self.wins:
            rec["wins"] = self.wins
        if self.match:
            rec["match"] = True
        return rec

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.record(), ensure_ascii=False), encoding="utf-8")
        if self.st.over:
            write_html(self.record(), self.path.with_suffix(".html"), title=f"對局重播：{' 對 '.join(self.names)}")

    def _option_faces(self, decision, option: Action) -> list[str]:
        """選項的卡圖，用自己牌組的版本。"""
        if option.kind == "trigger":  # 先處理哪個自動能力
            return [self.faces.source(self.st, self.me, option.args[0].split(":")[0], option.args[1])]
        return [self.faces.of[card_id] for card_id in copy_cards(self.st, decision, option)]

    def view(self) -> dict:
        state = self.st
        decision = state.pending
        mine = decision is not None and decision.player == self.me and not self.st.over
        obs = observe(state, self.me) if mine else None
        return {
            "me": self.me,
            "names": self.names,
            "match": self.match,
            "snap": self._snap(),
            "decision": {"kind": decision.kind, "what": decision.info.get("what"), "prompt": prompt_text(state, decision), "options": [{"i": index, "text": describe(state, self.me, option, self.sides), "pic": picture(state, self.me, option, self.sides, self.faces), "card": option_card(state, option), "copies": copies(state, decision, option), "faces": self._option_faces(decision, option), "action": option.to_json(), "why": None if self.match else explain(obs, option.to_json())}
                                                     for index, option in enumerate(decision.options) if option.kind != HIDDEN_KIND], "about": about(obs), "left": left_to_put(decision)} if mine else None,
            "decks": [None if self.match and owner != self.me and not state.over else {"oshi": game_deck.oshi, "main": game_deck.main, "cheer": game_deck.cheer, "art": {number: [face for face, _ in face_counts if face != number] for number, face_counts in versions(game_deck).items()}}
                      for owner, game_deck in enumerate(self.decks)],  # 平常兩副牌都是人選的，不是秘密；模擬賽打完才看得到對手的
            "log": self.log,
            "start": self.start,
            "frames": self.frames,
            "result": list(state.result) if state.result else None,
            "resigned": state.resigned is not None,
            "redo": self.can_redo(),
            "record": self.path.name,
            "replay": self.path.with_suffix(".html").name if state.over else None,
        }
