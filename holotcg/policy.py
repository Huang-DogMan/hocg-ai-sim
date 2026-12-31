"""出牌網路：替每個合法選項打分數，同時估目前的勝率。

只讀 observe() 的結果，所以拿不到隱藏資訊。訓練在 tools/train_policy.py（PyTorch）；
這裡只用 numpy 計算，對打時不需要 PyTorch 和 GPU。

輸入分三種，都寫成「第幾格、數值」的清單（大多數格子是 0，這樣又小又快）：
- 整體（g）：手牌、存檔區、牌組還剩哪些卡、推し、張數、這回合用過什麼、現在在選什麼。
- 成員（m）：舞台上每位成員各一份，所有位置共用同一組權重，再依位置（自己和對手的中心、聯動、後台）相加。
- 選項（o）：動作種類、用到的卡，並直接接上它指到的成員（src、dst）。
每一格都有名字（*_NAMES）並存進權重檔，之後加新卡時依名字搬權重。
卡片只認卡號，沒練過的卡權重是 0。
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import effects
from .ai import art_cost, card, cheers, est_damage, missing, remaining, top

VOCAB: dict[str, int] = {number: index for index, number in enumerate(sorted(effects.PLAYABLE_CARDS))}
CHEER_COLORS = ("white", "green", "red", "blue", "purple", "yellow")
STEPS = ("reset", "hand", "cheer", "main", "performance", "end")
USED = ("collab", "baton", "oshi_skill", "sp_skill", "limited")
TOP_N = 3  # 牌組頂看幾張

MODELS = Path(__file__).resolve().parent.parent / "models"

# 引擎會問的選擇和動作種類。沒列到的歸到 other，不會當掉（tests/test_policy.py 會檢查常見的都有列）
DECISIONS = """archive_attach archive_hand archive_to_deck archive_to_deck_bottom archive_to_deck_top archive_to_hand
archive_to_stage archive_tool arts_again cheer_from_archive cheer_search choose_cheer choose_first choose_holomem choose_mode
confirm damage_response effect_bloom holopower_pick leave_in_archive look_cheer look_pick look_take main mill_top move_cheer move_to_back mulligan
opp_archive opp_cheer opp_tool pay_cost performance refill_center return_stacked search_attach search_deck send_cheer setup_back
setup_center to_cheer_deck_bottom to_deck_bottom to_deck_top to_holopower trigger_order use_oshi_skill other""".split()
ACTIONS = """activate arts attach baton bloom cheer_to choose_card choose_cheer_on choose_holomem cheer_to_bottom collab dodge end_main
end_performance go_first guard mode move_cheer mulligan no no_response oshi_skill pay pay_cheers place redirect send_cheer
setup_back setup_center setup_done setup_no_center skip support take_card to_center to_deck_bottom to_deck_top
to_holopower trigger yes other""".split()
POSITIONS = 6  # 自己的中心、聯動、後台，對手的中心、聯動、後台

# 選項裡的卡是「打出去」「上場或 Bloom」「拿到」還是「付掉」，同一張卡意思完全不同，分開記
PLAY, STAGE, TAKE, GIVE = range(4)
_ROLE = {"support": PLAY, "bloom": STAGE, "place": STAGE, "setup_center": STAGE, "setup_back": STAGE,
         "pay": GIVE, "pay_cheers": GIVE, "baton": GIVE, "guard": GIVE, "to_deck_bottom": GIVE, "to_holopower": GIVE}
_GIVE_DECISIONS = {"archive_hand", "archive_tool", "to_cheer_deck_bottom", "opp_cheer", "opp_tool"}

_cards = list(VOCAB)
_eids = sorted(effects.EFFECTS)


def _names(*blocks) -> list[str]:
    return ["bias"] + [f"{name}:{item}" for name, items in blocks for item in items]


SCALARS = [f"{who}_{field}" for who in ("me", "opp") for field in
           ("life", "holopower", "deck", "cheer_deck", "hand", *USED)] \
    + ["turn", "my_turn", "first", "downs", "oshi_stage", "remaining", "arts_used"]
G_NAMES = _names(("num", SCALARS), ("step", STEPS), ("decision", DECISIONS), ("effect", _eids), ("active", _eids),
                 ("hand", _cards), ("archive", _cards), ("opp_archive", _cards), ("left", _cards), ("oshi", _cards),
                 ("opp_oshi", _cards), ("info_card", _cards), *((f"top{position}", _cards) for position in range(TOP_N)))
MEMBER_NUM = ["face_down", "stacked", "hp", "damage", "remaining", "rested", "cheers", "others", "plus"] \
    + [f"pay{index}" for index in range(3)] + [f"short{index}" for index in range(3)] + [f"at{index}" for index in range(POSITIONS)]
M_NAMES = _names(("num", MEMBER_NUM), ("cheer", CHEER_COLORS), ("top", _cards), ("attached", _cards))
O_NAMES = _names(("action", ACTIONS), ("decision", DECISIONS), ("effect", _eids),
                 ("num", ["true", "false", "sp", "damage", "target_left", "kill", "cards"]),
                 *((role, _cards) for role in ("play", "stage", "take", "give")),
                 *((f"art{index}", _cards) for index in range(3)))
_g_index, _m_index, _o_index = ({name: index for index, name in enumerate(names)} for names in (G_NAMES, M_NAMES, O_NAMES))


def _block(table: dict, name: str, items) -> dict:
    return {item: table[f"{name}:{item}"] for item in items}


_g_cards = {block: _block(_g_index, block, _cards) for block in ("hand", "archive", "opp_archive", "left", "oshi", "opp_oshi", "info_card",
                                                                 *(f"top{position}" for position in range(TOP_N)))}
_g_num, _g_decision = _block(_g_index, "num", SCALARS), _block(_g_index, "decision", DECISIONS)
_g_effect, _g_active, _g_step = _block(_g_index, "effect", _eids), _block(_g_index, "active", _eids), _block(_g_index, "step", STEPS)
_m_num, _m_cheer = _block(_m_index, "num", MEMBER_NUM), _block(_m_index, "cheer", CHEER_COLORS)
_m_top, _m_attached = _block(_m_index, "top", _cards), _block(_m_index, "attached", _cards)
_o_action, _o_decision, _o_effect = _block(_o_index, "action", ACTIONS), _block(_o_index, "decision", DECISIONS), _block(_o_index, "effect", _eids)
_o_num = _block(_o_index, "num", ["true", "false", "sp", "damage", "target_left", "kill", "cards"])
_o_cards = [_block(_o_index, role, _cards) for role in ("play", "stage", "take", "give")]
_o_arts = [_block(_o_index, f"art{index}", _cards) for index in range(3)]


# ---------------------------------------------------------------- 場面 → 數字


@lru_cache(maxsize=200_000)
def _member_cached(top_number, attached, n_stack, hp, damage, rested, costs, pos, plus):
    features = {0: 1.0, _m_num[f"at{pos}"]: 1.0, _m_top[top_number]: 1.0, _m_num["stacked"]: (n_stack - 1) / 2, _m_num["hp"]: hp / 200,
                _m_num["damage"]: damage / 200, _m_num["remaining"]: (hp - damage) / 200}
    if rested:
        features[_m_num["rested"]] = 1.0
    if plus:
        features[_m_num["plus"]] = plus / 50
    member = {"stack": [top_number], "attached": attached}
    if costs is not None:
        member["costs"] = {"top": costs[0], "arts": costs[1]}
    colors = cheers(member)
    for color in colors:
        if color in _m_cheer:
            features[_m_cheer[color]] = features.get(_m_cheer[color], 0.0) + 0.5
    features[_m_num["cheers"]] = len(colors) / 3
    others = [number for number in attached if card(number).card_type != "cheer"]
    features[_m_num["others"]] = len(others) / 2
    for number in others:
        features[_m_attached[number]] = features.get(_m_attached[number], 0.0) + 1.0
    for art_index, art in enumerate(card(top_number).arts[:3]):
        short = missing(art_cost(member, art), colors)
        if short:
            features[_m_num[f"short{art_index}"]] = short / 2
        else:
            features[_m_num[f"pay{art_index}"]] = 1.0
    return list(features), list(features.values())


def _member(member: dict, pos: int, plus: int):
    if member.get("face_down") and "stack" not in member:
        return [0, _m_num["face_down"], _m_num[f"at{pos}"]], [1.0, 1.0, 1.0]
    costs = member.get("costs")
    return _member_cached(member["stack"][-1], tuple(member["attached"]), len(member["stack"]), member["hp"], member["damage"], member["rested"],
                          (costs["top"], tuple(map(tuple, costs["arts"]))) if costs else None, pos, plus)


def encode(obs: dict) -> tuple:
    """(整體的格子, 數值, 成員清單, 選項清單)。成員是 (格子, 數值, 位置)，選項是 (格子, 數值, src, dst)；
    src、dst 是成員清單裡的第幾位，-1 是沒有。
    開局「不放中心」不列（docs/OPEN_QUESTIONS.md：對打時一定要放）。它永遠是最後一個選項，拿掉不會影響其他選項的編號。"""
    me, opponent, decision = obs["you"], obs["opponent"], obs["decision"]
    player = obs["player"]
    info, kind = decision["info"], decision["kind"]
    features = {0: 1.0}
    for who, player_view, hand in (("me", me, len(me["hand"])), ("opp", opponent, opponent["hand_count"])):
        features[_g_num[f"{who}_life"]] = player_view["life_count"] / 5
        features[_g_num[f"{who}_holopower"]] = player_view["holopower_count"] / 5
        features[_g_num[f"{who}_deck"]] = player_view["deck_count"] / 40
        features[_g_num[f"{who}_cheer_deck"]] = player_view["cheer_deck_count"] / 20
        features[_g_num[f"{who}_hand"]] = hand / 7
        for used_key in USED:
            if player_view["used"][used_key]:
                features[_g_num[f"{who}_{used_key}"]] = 1.0
    features[_g_num["turn"]] = obs["turn"] / 10
    if obs["turn_player"] == player:
        features[_g_num["my_turn"]] = 1.0
    if obs["first_player"] == player:
        features[_g_num["first"]] = 1.0
    if me["downs_prev_opp_turn"]:
        features[_g_num["downs"]] = float(me["downs_prev_opp_turn"])
    if obs.get("arts_used"):
        features[_g_num["arts_used"]] = obs["arts_used"] / 3
    if me["used"]["oshi_stage"]:
        features[_g_num["oshi_stage"]] = 1.0
    if isinstance(info.get("remaining"), int):
        features[_g_num["remaining"]] = info["remaining"] / 3
    if obs["step"] in _g_step:
        features[_g_step[obs["step"]]] = 1.0
    features[_g_decision.get(kind, _g_decision["other"])] = 1.0
    eid = info.get("effect")
    if eid in _g_effect:
        features[_g_effect[eid]] = 1.0
    if info.get("card") in VOCAB:
        features[_g_cards["info_card"][info["card"]]] = 1.0
    features[_g_cards["oshi"][me["oshi"]]] = 1.0
    features[_g_cards["opp_oshi"][opponent["oshi"]]] = 1.0

    left: dict[str, float] = {}
    for number in me["deck_list"]:
        left[number] = left.get(number, 0.0) + 0.5
    for zone, block in ((me["hand"], "hand"), (me["archive"], "archive"), (opponent["archive"], "opp_archive")):
        table = _g_cards[block]
        for number in zone:
            features[table[number]] = features.get(table[number], 0.0) + 0.5
            if block != "opp_archive" and number in left:
                left[number] -= 0.5

    plus: dict[int, int] = {}
    for turn_effect in obs["turn_effects"]:
        for uid in turn_effect.get("uids") or ([turn_effect["uid"]] if turn_effect.get("uid") is not None else ()):
            if turn_effect["kind"].startswith("arts_plus"):
                plus[uid] = plus.get(uid, 0) + (turn_effect.get("amount") or 0)
        if turn_effect.get("eid") in _g_active:
            features[_g_active[turn_effect["eid"]]] = 1.0 if turn_effect.get("player") == player else -1.0

    members, member_index, by_uid = [], {}, {}
    for side, player_view in enumerate((me, opponent)):
        stage = player_view["stage"]
        for pos, member in ((0, stage["center"]), (1, stage["collab"]), *((2, member) for member in stage["back"])):
            if member is None:
                continue
            member_index[member["uid"]] = len(members)
            by_uid[member["uid"]] = member
            members.append((*_member(member, side * 3 + pos, plus.get(member["uid"], 0)), side * 3 + pos))
            if side == 0:
                for number in (*member["stack"], *member["attached"]):
                    if number in left:
                        left[number] -= 0.5
    for number in me["known_holopower"]:  # 知道在ホロパワー裡，就抽不到
        if number in left:
            left[number] -= 0.5
    table = _g_cards["left"]
    for number, amount in left.items():
        if amount > 0:
            features[table[number]] = amount
    for from_bottom, number in me["known_deck_positions"]:
        from_top = me["deck_count"] - 1 - from_bottom
        if from_top < TOP_N:
            features[_g_cards[f"top{from_top}"][number]] = 1.0

    base = [0, _o_decision.get(kind, _o_decision["other"])] + ([_o_effect[eid]] if eid in _o_effect else [])
    return list(features), list(features.values()), members, [_option(obs, option, kind, base, member_index, by_uid) for option in decision["options"] if option[0] != "setup_no_center"]


def _option(obs: dict, option: list, kind: str, base: list, member_index: dict, by_uid: dict) -> tuple:
    action_kind = option[0]
    indices = base + [_o_action.get(action_kind, _o_action["other"])]
    values = [1.0] * len(indices)
    if action_kind == "arts":
        member, target = by_uid[option[1]], by_uid.get(option[3])
        damage = est_damage(obs, member, option[2], target)
        indices += [_o_arts[option[2]][top(member).number], _o_num["damage"]]
        values += [1.0, damage / 100]
        if target is not None and "hp" in target:
            indices += [_o_num["target_left"], _o_num["kill"]]
            values += [remaining(target) / 100, 1.0 if damage >= remaining(target) else 0.0]
        return indices, values, member_index.get(option[1], -1), member_index.get(option[3], -1)
    if kind in _GIVE_DECISIONS:
        role = GIVE
    else:
        role = _ROLE.get(action_kind, TAKE)
    src = dst = -1
    n_cards = 0
    for arg in option[1:]:
        if isinstance(arg, bool):
            indices.append(_o_num["true" if arg else "false"])
            values.append(1.0)
        elif isinstance(arg, int):
            if arg in member_index:
                if src < 0 and action_kind in ("move_cheer", "choose_cheer_on", "activate", "guard"):
                    src = member_index[arg]
                else:
                    dst = member_index[arg]
        elif isinstance(arg, str):
            if arg in VOCAB:
                indices.append(_o_cards[role][arg])
                values.append(1.0)
                n_cards += 1
            elif arg in _o_effect:
                indices.append(_o_effect[arg])
                values.append(1.0)
            elif arg == "sp":
                indices.append(_o_num["sp"])
                values.append(1.0)
        else:
            for item in arg:  # 一次付好幾張吶喊
                item = item[-1] if isinstance(item, (list, tuple)) else item
                if item in VOCAB:
                    indices.append(_o_cards[role][item])
                    values.append(1.0)
                    n_cards += 1
    if n_cards > 1:
        indices.append(_o_num["cards"])
        values.append(n_cards / 2)
    return indices, values, src, dst


# ---------------------------------------------------------------- 很多場面疊在一起


def pack(encoded: list[tuple]) -> dict[str, np.ndarray]:
    """把一批 encode() 的結果接成幾條長陣列；*_n 是每一筆有幾個。"""
    g_indices, g_values, g_counts, m_indices, m_values, m_counts, m_positions, member_counts, o_indices, o_values, o_counts, src, dst, option_counts = ([] for _ in range(14))
    for features, feature_values, members, options in encoded:
        g_indices += features
        g_values += feature_values
        g_counts.append(len(features))
        for indices, values, pos in members:
            m_indices += indices
            m_values += values
            m_counts.append(len(indices))
            m_positions.append(pos)
        member_counts.append(len(members))
        for indices, values, src_index, dst_index in options:
            o_indices += indices
            o_values += values
            o_counts.append(len(indices))
            src.append(src_index)
            dst.append(dst_index)
        option_counts.append(len(options))
    i16, f32 = np.int16, np.float32
    return {"g_i": np.array(g_indices, i16), "g_v": np.array(g_values, f32), "g_n": np.array(g_counts, i16),
            "m_i": np.array(m_indices, i16), "m_v": np.array(m_values, f32), "m_n": np.array(m_counts, i16), "m_pos": np.array(m_positions, i16),
            "s_m": np.array(member_counts, i16), "o_i": np.array(o_indices, i16), "o_v": np.array(o_values, f32), "o_n": np.array(o_counts, i16),
            "o_src": np.array(src, i16), "o_dst": np.array(dst, i16), "s_o": np.array(option_counts, i16)}


def join(packs: list[dict]) -> dict[str, np.ndarray]:
    return {key: np.concatenate([part[key] for part in packs]) for key in packs[0]}


def group_starts(counts: np.ndarray) -> np.ndarray:
    """每一筆從第幾個開始。"""
    out = np.zeros(len(counts), dtype=np.int64)
    np.cumsum(counts[:-1], out=out[1:])
    return out


def _bag(weights: np.ndarray, indices: np.ndarray, values: np.ndarray, counts: np.ndarray) -> np.ndarray:
    if not len(counts):
        return np.zeros((0, weights.shape[1]), np.float32)
    return np.add.reduceat(weights[indices] * values[:, None], group_starts(counts).astype(np.intp), axis=0)  # 每筆都有 bias，不會有空的。瀏覽器裡是 32 位元，索引要用 intp


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(x, 0.0, out=x)


SLOW_DOT = sys.platform == "emscripten"  # 瀏覽器裡的 numpy 沒有矩陣函式庫，直接相乘很慢


def _dot(x: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """x @ weights。沒有矩陣函式庫時先拿掉整欄都是 0 的（relu 之後約一半），權重照欄排，記憶體才會連續讀：快約 8 倍。
    加的順序不變，所以結果每一位都一樣。有函式庫的電腦照舊。"""
    if not SLOW_DOT:
        return x @ weights
    live = np.flatnonzero(x.any(axis=0))
    return x[:, live] @ np.asfortranarray(weights[live])


SIZES = {"g": 256, "m": 128, "h1": 512, "h2": 256, "o": 128}


def id_rows(table: str) -> np.ndarray:
    """這張表裡屬於卡號或效果編號的列。"""
    ids = {*_cards, *_eids}
    return np.array([row for row, name in enumerate({"g": G_NAMES, "m": M_NAMES, "o": O_NAMES}[table]) if name.partition(":")[2] in ids])


def shapes(sizes: dict = SIZES) -> dict[str, tuple]:
    g, m, h1, h2, o = (sizes[k] for k in ("g", "m", "h1", "h2", "o"))
    return {"g": (len(G_NAMES), g), "m": (len(M_NAMES), m), "o": (len(O_NAMES), o),
            "l1": (g + POSITIONS * m, h1), "l1b": (h1,), "l2": (h1, h2), "l2b": (h2,), "v": (h2, 1), "vb": (1,),
            "src": (m, o), "dst": (m, o), "a": (h2, o), "b": (o, o), "ab": (o,), "c": (o, 1)}


class PolicyNet:
    def __init__(self, weights: dict[str, np.ndarray]):
        self.w = {name: np.asarray(array, dtype=np.float32) for name, array in weights.items()}

    @classmethod
    def load(cls, path: str | Path) -> "PolicyNet":
        path = Path(path)
        if not path.exists() and not path.suffix:
            path = MODELS / f"{path}.npz"
        with np.load(path) as file:
            weights = {table: file[table] for table in file.files if not table.startswith("names_")}
            for table, now in (("g", G_NAMES), ("m", M_NAMES), ("o", O_NAMES)):
                old = [str(name) for name in file[f"names_{table}"]]
                if old != now:  # 加了新卡：依名字搬，沒看過的是 0
                    old_row = {name: row for row, name in enumerate(old)}
                    new = np.zeros((len(now), *weights[table].shape[1:]), np.float32)
                    for row, name in enumerate(now):
                        if name in old_row:
                            new[row] = weights[table][old_row[name]]
                    weights[table] = new
        return cls(weights)

    def save(self, path: str | Path) -> None:
        names = {"names_g": G_NAMES, "names_m": M_NAMES, "names_o": O_NAMES}
        np.savez(path, **self.w, **{key: np.array(value) for key, value in names.items()})

    def forward(self, batch: dict[str, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
        """回傳 (每個選項的分數（全部接在一起）, 每個場面的勝率)。"""
        weights, size = self.w, len(batch["s_o"])
        member_out = _relu(_bag(weights["m"], batch["m_i"], batch["m_v"], batch["m_n"]))
        pooled = np.zeros((size * POSITIONS, member_out.shape[1]), np.float32)
        if len(member_out):
            key = np.repeat(np.arange(size), batch["s_m"]) * POSITIONS + batch["m_pos"]
            first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])  # 成員依位置排好，同位置的連在一起
            pooled[key[first]] = np.add.reduceat(member_out, first, axis=0)
        joined = np.concatenate([_relu(_bag(weights["g"], batch["g_i"], batch["g_v"], batch["g_n"])), pooled.reshape(size, -1)], axis=1)
        hidden = _relu(_dot(_relu(_dot(joined, weights["l1"]) + weights["l1b"]), weights["l2"]) + weights["l2b"])
        win = 1.0 / (1.0 + np.exp(-(_dot(hidden, weights["v"]) + weights["vb"])[:, 0]))
        state = np.repeat(np.arange(size), batch["s_o"])
        base = group_starts(batch["s_m"])[state]
        option_out = _bag(weights["o"], batch["o_i"], batch["o_v"], batch["o_n"])
        for end in ("src", "dst"):
            local = batch[f"o_{end}"]
            has = np.flatnonzero(local >= 0)
            if len(has):
                option_out[has] += _dot(member_out[base[has] + local[has]], weights[end])
        option_hidden = _relu(_dot(hidden, weights["a"])[state] + _dot(_relu(option_out), weights["b"]) + weights["ab"])
        return _dot(option_hidden, weights["c"])[:, 0], win


def log_softmax(logits: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """每個場面各自的選項做 log softmax。"""
    starts = group_starts(counts)
    shifted = logits - np.repeat(np.maximum.reduceat(logits, starts), counts)
    return shifted - np.repeat(np.log(np.add.reduceat(np.exp(shifted), starts)), counts)


def pick(scores: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """每個場面分數最高的是第幾個選項（同分取前面的）。"""
    return np.array([int(np.argmax(scores[start:start + count])) for start, count in zip(group_starts(counts), counts)], dtype=np.int64)


class PolicyAI:
    """直接選分數最高的選項，不搜尋。"""

    name = "policy"

    def __init__(self, net: PolicyNet):
        self.net = net

    def choose_index(self, obs: dict) -> int:
        return int(np.argmax(self.net.forward(pack([encode(obs)]))[0]))

    def choose(self, obs: dict) -> list:
        return obs["decision"]["options"][self.choose_index(obs)]
