"""完整場面。所有東西都能 deepcopy，所以複製場面就是存檔，換回去就是還原。

約定：
- 每張實體卡有一個整數 id，`GameState.card_number[id]` 是它的卡號。
- 牌組、吶喊牌組、生命區、ホロパワー的 index 0 是「最上面」。
- 舞台上的一位成員是 `Holomem`，有自己的 uid；Bloom 只是往 stack 上疊卡，uid 不變（5.14.3）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from .cards import CardDef, card_db

_DB = card_db()  # 查卡是最常做的事，直接拿字典


@dataclass(frozen=True)
class Action:
    """玩家的一個選擇。kind 是種類，args 只放 int、str、bool、tuple，方便存成紀錄。"""

    kind: str
    args: tuple = ()

    def to_json(self) -> list:
        return [self.kind, *[list(value) if isinstance(value, tuple) else value for value in self.args]]

    @staticmethod
    def from_json(data: list) -> "Action":
        return Action(data[0], tuple(tuple(value) if isinstance(value, list) else value for value in data[1:]))


@dataclass
class Decision:
    """引擎停下來等某位玩家選擇。options 就是此刻所有合法動作。"""

    player: int
    kind: str
    options: list[Action]
    info: dict = field(default_factory=dict)


@dataclass
class Holomem:
    uid: int
    stack: list[int]  # 由下往上，最後一張是最上面的卡（4.4.2.1）
    attached: list[int] = field(default_factory=list)  # 付いているエールとサポート
    damage: int = 0
    rested: bool = False
    face_down: bool = False  # 開局配置時裏向き（6.2.1.10）
    entered_turn: int = 0  # 上舞台的全域回合數；開局配置是 0
    bloomed_turn: int = -1
    # 最近一次受到的傷害來自誰：(來源成員 uid 或 None, "arts"/"special", 藝能編號)。
    # 只在同一個檢查時機內有效，用來判斷「ダウンさせた時」。
    last_hit: tuple | None = None
    # Bloom 紀錄：(全域回合數, Bloom 前的等級)，判斷「このターンにDebutホロメンからBloomした」用
    bloom_log: list[tuple] = field(default_factory=list)

    @property
    def top(self) -> int:
        return self.stack[-1]

    def copy(self) -> "Holomem":
        return Holomem(self.uid, self.stack[:], self.attached[:], self.damage, self.rested, self.face_down,
                       self.entered_turn, self.bloomed_turn, self.last_hit, self.bloom_log[:])


@dataclass
class PlayerState:
    oshi: int = -1
    deck: list[int] = field(default_factory=list)
    cheer_deck: list[int] = field(default_factory=list)
    life: list[int] = field(default_factory=list)
    hand: list[int] = field(default_factory=list)
    archive: list[int] = field(default_factory=list)
    holopower: list[int] = field(default_factory=list)
    center: Holomem | None = None
    collab: Holomem | None = None
    back: list[Holomem] = field(default_factory=list)
    life_damage: int = 0  # 3.2
    mulligan_count: int = 0  # 引き直し回数（6.2.1.8）
    hand_resets: int = 0  # 手牌全部洗回牌組再抽的次數（重抽、hBP07-094 等；畫面播動畫用）
    turns_taken: int = 0
    # 本回合的使用紀錄（8.4.1、8.5.1.1、8.6.2、8.7.4）
    collab_done: bool = False
    baton_done: bool = False
    oshi_skill_done: bool = False
    limited_done: bool = False
    sp_skill_done: bool = False  # 整場（8.5.1.2）
    # 這位玩家知道位置的牌組卡（自己放回牌組底或牌組頂的牌）：卡片 id 的清單。牌組洗牌就清空。
    known_deck_bottom: list[int] = field(default_factory=list)
    # 這位玩家知道在自己ホロパワー裡的卡片 id（找過牌組，沒看到的就在這裡；不知道彼此的順序）
    known_holopower: list[int] = field(default_factory=list)
    # 這位玩家看過的卡片 id（看牌效果、公開等），之後推測對手手牌用。
    seen: list[int] = field(default_factory=list)
    # 自己的成員被擊倒的全域回合數（「前の相手のターンに自分のホロメンがダウンしていた」用）
    down_turns: list[int] = field(default_factory=list)
    down_cards: list[tuple] = field(default_factory=list)  # (全域回合數, 被擊倒時最上面的卡號)
    extra_turn: bool = False  # 5.26：這個回合結束後再進行一次自己的回合

    def copy(self) -> "PlayerState":
        new = PlayerState.__new__(PlayerState)
        fields = self.__dict__.copy()
        for key in ("deck", "cheer_deck", "life", "hand", "archive", "holopower", "back",
                    "known_deck_bottom", "known_holopower", "seen", "down_turns", "down_cards"):
            fields[key] = fields[key][:]
        fields["back"] = [member.copy() for member in self.back]
        fields["center"] = self.center.copy() if self.center else None
        fields["collab"] = self.collab.copy() if self.collab else None
        new.__dict__ = fields
        return new

    def holomems(self) -> list[Holomem]:
        center, collab = self.center, self.collab
        if center:
            return [center, collab, *self.back] if collab else [center, *self.back]
        return [collab, *self.back] if collab else self.back[:]

    def stage_count(self) -> int:
        return len(self.back) + (self.center is not None) + (self.collab is not None)


def copy_data(value):
    """Frame.data 的深複製：只有 dict、list 需要複製；tuple、Action、數字和字串都不會被修改。"""
    if isinstance(value, dict):
        return {key: copy_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [copy_data(item) for item in value]
    return value


@dataclass
class Frame:
    """進行中的一段流程。pc 是走到第幾步，answer 是剛收到的選擇。"""

    kind: str
    pc: int = 0
    data: dict[str, Any] = field(default_factory=dict)
    answer: Action | None = None


@dataclass
class GameState:
    seed: int
    rng: random.Random
    card_number: list[str] = field(default_factory=list)
    owner: list[int] = field(default_factory=list)
    # 雙方的主牌組內容（排序過的卡號），第一次用到時才算；整場不會變，複製的場面共用。用 deck_list() 讀
    deck_numbers: tuple | None = field(default=None, repr=False, compare=False)
    players: list[PlayerState] = field(default_factory=lambda: [PlayerState(), PlayerState()])
    first_player: int = -1
    turn_player: int = 0
    turn: int = 0  # 全域回合數，第一回合是 1
    step: str = "setup"
    next_uid: int = 1
    stack: list[Frame] = field(default_factory=list)
    pending: Decision | None = None
    result: tuple | None = None  # ("win", 玩家) 或 ("draw",)
    resigned: int | None = None  # 投降的玩家
    history: list[tuple[int, Action]] = field(default_factory=list)
    # 本次表演步驟用過藝能的成員與位置（9.2.1.3～9.2.1.5）
    arts_used_uids: list[int] = field(default_factory=list)
    arts_used_positions: list[str] = field(default_factory=list)
    # 「このターンの間」的效果；結束步驟清空（7.7.4）
    turn_effects: list[dict] = field(default_factory=list)
    # 有次數限制的能力用過的紀錄：(回合數, 鍵)
    once: list[tuple] = field(default_factory=list)
    # 待處理的自動能力（10.8.2）：dict(player, eid, src, uid, ctx)
    triggers: list[dict] = field(default_factory=list)
    # 每個全域回合是誰的回合（索引 = 回合數；0 是開局）
    turn_owners: list[int] = field(default_factory=lambda: [-1])
    manual_steps: tuple = ()  # 這些玩家（人）在 manual_kinds 的選擇只剩一個選項時也停下來等，不自動往下走
    manual_kinds: tuple = ()  # 見 engine.MANUAL_KINDS
    old_record: bool = False  # 正在重現舊紀錄（format 1）：沒有 Debut 時還能選「不重抽」，有兩種動作換過名字（engine.apply）
    dice: list[int] = field(default_factory=list)  # 擲過的骰子點數（覆盤顯示用）
    fired: list[dict] | None = None  # 上一個選擇之後發動的效果（畫面用，見 engine.log_effect_fired）；None 是不記，模擬時不記
    fired_dice0: int = 0  # 上一個選擇時已經擲過幾次骰子（畫面用）
    shown: list[dict] = field(default_factory=list)  # 上一個選擇之後公開給對手看的卡（畫面用，見 engine.reveal）
    placed: list[dict] = field(default_factory=list)  # 上一個選擇之後放回牌組頂或底、或從成員身上回手牌的卡（畫面用，見 engine.note_placed、note_returned）
    redraws: list[dict] = field(default_factory=list)  # 上一個選擇之後，因為沒有 Debut 而公開重抽的手牌（畫面用，6.2.1.9）
    strikes: list[dict] = field(default_factory=list)  # 上一個選擇之後造成的每一次傷害（畫面用，見 engine.handle_damage）
    shuffled: list[dict] = field(default_factory=list)  # 上一個選擇之後洗過的牌（畫面用，見 engine._shuffle）
    blow: "GameState | None" = None  # 上一個選擇之後打出了藝能：文字處理完、造成傷害之前的場面（畫面用，見 engine.scene）
    cut: "GameState | None" = None  # 上一個選擇之後回合就結束了：進入結束步驟之前的場面（畫面用，見 engine.scene）

    def copy(self) -> "GameState":
        """存檔用的複製，比 deepcopy 快。card_number、owner 開局後不會再變，所以共用同一份。"""
        new = GameState.__new__(GameState)
        fields = self.__dict__.copy()
        rng = random.Random()
        rng.setstate(self.rng.getstate())
        fields["rng"] = rng
        fields["players"] = [player_state.copy() for player_state in self.players]
        fields["fired"] = fields["blow"] = fields["cut"] = None
        fields["shown"], fields["placed"], fields["redraws"], fields["shuffled"], fields["strikes"] = [], [], [], [], []
        fields["stack"] = [Frame(frame.kind, frame.pc, copy_data(frame.data), frame.answer) for frame in self.stack]
        if self.pending is not None:
            decision = self.pending
            fields["pending"] = Decision(decision.player, decision.kind, list(decision.options), copy_data(decision.info))
        for key in ("history", "arts_used_uids", "arts_used_positions", "once", "turn_owners", "dice"):
            fields[key] = fields[key][:]
        fields["turn_effects"] = [dict(turn_effect) for turn_effect in self.turn_effects]
        fields["triggers"] = copy_data(self.triggers)
        new.__dict__ = fields
        return new

    def card(self, card_id: int) -> CardDef:
        return _DB[self.card_number[card_id]]

    def deck_list(self, player: int) -> list[str]:
        """這位玩家的主牌組內容（不含推し和吶喊），依卡號排序。模擬時每一步都會問，所以只算一次。"""
        if self.deck_numbers is None:
            card_number = self.card_number
            self.deck_numbers = tuple(
                tuple(sorted(card_number[card_id] for card_id, owner in enumerate(self.owner)
                             if owner == side and card_id != self.players[side].oshi and self.card(card_id).card_type != "cheer"))
                for side in (0, 1))
        return list(self.deck_numbers[player])

    def top_def(self, member: Holomem) -> CardDef:
        return _DB[self.card_number[member.stack[-1]]]

    def opponent(self, player: int) -> int:
        return 1 - player

    def find_holomem(self, uid: int) -> tuple[int, str, Holomem]:
        """回傳 (玩家, 位置, 成員)。位置是 center / collab / back。"""
        for player, player_state in enumerate(self.players):
            if player_state.center and player_state.center.uid == uid:
                return player, "center", player_state.center
            if player_state.collab and player_state.collab.uid == uid:
                return player, "collab", player_state.collab
            for member in player_state.back:
                if member.uid == uid:
                    return player, "back", member
        raise KeyError(uid)

    @property
    def over(self) -> bool:
        return self.result is not None
