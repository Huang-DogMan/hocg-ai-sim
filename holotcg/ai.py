"""AI 玩家。每個 AI 只拿得到 observe() 的結果（某位玩家看得到的場面），回傳一個 JSON 形式的選項。

- RandomAI：從合法選項隨機挑一個。
- RuleAI：規則式 AI。每個選項打分數，選最高分的；分數規則寫在各個 _score_* 函式裡。
  它不往下模擬，只看眼前的場面，所以是「看起來合理的打法」，不是最佳解。
"""

from __future__ import annotations

import random
from functools import lru_cache

from . import effects
from .cards import card_db

POOL_SUPPORTS = {"hBP01-113", "hBP03-084", "hBP03-085", "hBP04-090", "hBP02-076", "hBP01-105", "hBP03-087",
                 "hBP01-106", "hBP06-094", "hEB01-028", "hBP08-094", "hBP09-097", "hBP02-084", "hBP07-099", "hBP02-079",
                 "hBP05-079", "hBP08-091", "hSD17-010", "hBP06-086", "hBP07-092", "hBP07-098", "hBP09-093"}
MIO, AKI = "大神ミオ", "アキ・ローゼンタール"
MILL_BONUS = {"hBP07-024": (1, 30), "hBP07-028": (1, 50), "hBP09-035": (2, 30)}  # 藝能：翻幾張、每張支援卡加多少
MIO_OSHI = "hBP07-003"
DEBUT_SUPPORTS = {"hBP01-104", "hBP05-074", "hBP08-091"}  # 從牌組叫 Debut 上場：算起手時當成一張 Debut
KAELA, ARMS = "カエラ・コヴァルスキア", "#カエラ'sアームズ"
TOOL_VALUE = {"hBP09-107": 3, "hBP09-106": 2, "hBP04-098": 1}
LEVEL_RANK = {"spot": 0, "debut": 1, "first": 2, "second": 3}


class RandomAI:
    name = "random"

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def choose(self, obs: dict) -> list:
        return self.rng.choice(obs["decision"]["options"])


# ---------------------------------------------------------------- 讀場面的小工具


_DB = card_db()
card = _DB.__getitem__


def top(m: dict):
    return _DB[m["stack"][-1]]


def same_name(a, b) -> bool:
    """同名（含「〜としても扱う」的追加卡名，2.11.2.3）。"""
    return a.name == b.name or bool(set(a.names) & set(b.names))


def cheers(m: dict) -> list[str]:
    """這位成員身上吶喊的顏色（一張一個）。"""
    out = []
    for n in m["attached"]:
        c = card(n)
        if c.card_type == "cheer":
            out.append(c.colors[0])
    return out


def remaining(m: dict) -> int:
    return m["hp"] - m["damage"]


def missing(cost, colors) -> int:
    """還差幾張吶喊才付得起（先配有顏色的，無色用剩下的）。"""
    pool = list(colors)
    short = 0
    colorless = 0
    for c in cost:
        if c == "colorless":
            colorless += 1
        elif c in pool:
            pool.remove(c)
        else:
            short += 1
    return short + max(0, colorless - len(pool))


def members(stage: dict) -> list[tuple[str, dict]]:
    out = []
    if stage["center"]:
        out.append(("center", stage["center"]))
    if stage["collab"]:
        out.append(("collab", stage["collab"]))
    out.extend(("back", m) for m in stage["back"])
    return out


def find(obs: dict, uid: int) -> tuple[str, str, dict] | None:
    """回傳 (side, pos, member)；side 是 "me" 或 "opp"。"""
    for side, key in (("me", "you"), ("opp", "opponent")):
        stage = obs[key]["stage"]
        for pos in ("center", "collab"):
            m = stage[pos]
            if m and m["uid"] == uid:
                return side, pos, m
        for m in stage["back"]:
            if m["uid"] == uid:
                return side, "back", m
    return None


def known_top(obs: dict, n: int) -> list[str]:
    """牌組最上面 n 張裡自己知道的牌（自己放回去的），從最上面連續數；中間有不知道的就停。"""
    me = obs["you"]
    at = {i: x for i, x in me["known_deck_positions"]}
    out = []
    for i in range(me["deck_count"] - 1, max(-1, me["deck_count"] - 1 - n), -1):
        if i not in at:
            break
        out.append(at[i])
    return out


def is_support(n: str) -> bool:
    return card(n).card_type == "support"


def stacked_count(m: dict) -> int:
    return len(m["stack"]) - 1


def est_damage(obs: dict, m: dict, art_index: int, target: dict | None) -> int:
    """估計藝能傷害（12.3.4）。只用看得到的資訊；估不出來的效果當作 0。"""
    c = top(m)
    art = c.arts[art_index]
    dmg = art.power
    e = effects.EFFECTS.get(f"{c.number}:arts{art_index}") or {}
    kind = e.get("arts_text_bonus")
    if kind == "per_cheer_20":
        dmg += 20 * len(cheers(m))
    elif kind == "no_stacked_20" and stacked_count(m) == 0:
        dmg += 20
    elif kind == "no_stacked_90" and stacked_count(m) == 0:
        dmg += 90
    elif kind == "laura":
        # 中心和聯動都要是 #Justice、都有エール，而且兩邊有不同顏色（同 effects 的讀法）
        sides = [obs["you"]["stage"][key] for key in ("center", "collab")]
        if all(h and "#Justice" in top(h).tags and cheers(h) for h in sides):
            if any(a != b for a in set(cheers(sides[0])) for b in set(cheers(sides[1]))):
                dmg += 20
    dmg += _meta_bonus(obs, m, kind) + _pool_bonus(obs, m, c.number, art_index, kind) + _kaela_bonus(obs, m, kind)
    dmg += _mio_bonus(obs, m, c) + _subaru_bonus(obs, m, kind) + _buzz_bonus(obs, m, kind)
    if kind == "gifts_ge_3_50" and sum(card(n).is_holomem and "gift" in card(n).keywords for n in obs["you"]["archive"]) >= 3:
        dmg += 50
    dmg += _botan_bonus(obs, m, kind) + _noel_bonus(obs, m, kind) + _risu_bonus(obs, m, kind) + _tsuzuri_bonus(obs, m, kind)
    if "熱千めら" in c.names:
        dmg += 20 * m["attached"].count("hSD21-008")
    if target is not None and "#お酒" not in (top(target).tags if not target.get("face_down") else ()):
        dmg += 10 * target.get("attached", []).count("hBP02-086")
    # hBP10-026：應援牌組 0 張時，這位的藝能傷害不能減，也不能「受けない」（5.22.3.1、5.22.4）
    sure = c.number == "hBP10-026" and not obs["you"]["cheer_deck_count"]
    dmg -= 0 if sure else first_hit_guard(obs, target)
    if target is not None and not target.get("face_down") and art.advantage:
        if art.advantage[0] in top(target).colors:
            dmg += art.advantage[1]
    dmg += sum(e["amount"] for e in obs["turn_effects"] if e["kind"] == "arts_plus" and e["uid"] == m["uid"])
    if c.name == "ジジ・ムリン" and stacked_count(m) == 0:
        dmg += 20 * m["attached"].count("hSD13-018")
    if target is not None and not target.get("face_down") and not sure:  # 「このホロメンが受けるアーツダメージ-N」
        gift = effects.EFFECTS.get(f"{top(target).number}:gift") or {}
        dmg -= gift.get("arts_damage_minus", 0) + 10 * target.get("attached", []).count("hBP02-100") + _front_guard(obs, target)
        low, high = gift.get("arts_guard", (1, 0))
        if low <= dmg <= high and any((s["center"] or {}).get("uid") == target["uid"]
                                      for s in (obs["you"]["stage"], obs["opponent"]["stage"])):
            return 0  # hBP10-010：在中心時不受 30～50 的藝能傷害
    return dmg


def stage_cheers(side: dict) -> int:
    return sum(len(cheers(x)) for _, x in members(side["stage"]))


def _tsuzuri_bonus(obs: dict, m: dict, kind) -> int:
    """鈴鳴つづり的藝能加成（同 effects/passive.py 的算法）。"""
    out = 10 * m["attached"].count("hBP10-102") if "鈴鳴つづり" in top(m).names else 0
    mine, theirs = stage_cheers(obs["you"]), stage_cheers(obs["opponent"])
    if top(m).number == "hBP10-077" and mine < theirs:  # 藝能先選一位 +30，選自己就算在這次
        out += 30
    if kind == "fewer_cheers_20":
        out += 20 if mine < theirs else 0
    elif kind == "opp_cheers_ge_5_30":
        out += 30 if theirs >= 5 else 0
    elif kind == "opp_cheers_50_80":
        out += 80 if theirs >= 7 else 50 if theirs >= 5 else 0
    return out


def _front_guard(obs: dict, target: dict) -> int:
    """在前排才有的減傷：hSD03-013、hBP10-078（同 passive.tsuzuri_guard）。"""
    for side, other in (("you", "opponent"), ("opponent", "you")):
        stage = obs[side]["stage"]
        for pos in ("center", "collab"):
            if (stage[pos] or {}).get("uid") == target["uid"]:
                out = 10 * target["attached"].count("hSD03-013")
                if pos == "center" and top(target).number == "hBP10-078" and stage_cheers(obs[side]) < stage_cheers(obs[other]):
                    out += 20
                return out
    return 0


def _risu_bonus(obs: dict, m: dict, kind) -> int:
    """アユンダ・リス的藝能加成（同 effects/passive.py 的算法）。"""
    if kind == "self_blue_20":
        return 20 if "blue" in cheers(m) else 0
    if kind == "self_gby_10_200":  # 用的時候會先從應援牌組送 1 張給自己（牌組的吶喊都是綠、藍、黃）
        return 200 if sum(c in ("green", "blue", "yellow") for c in cheers(m)) + bool(obs["you"]["cheer_deck_count"]) >= 10 else 0
    if kind == "risu_id1_cheers_10" and "アユンダ・リス" in card(obs["you"]["oshi"]).names:
        return 10 * min(10, sum(len(cheers(x)) for _, x in members(obs["you"]["stage"]) if "#ID1期生" in top(x).tags))
    return 0


def _noel_bonus(obs: dict, m: dict, kind) -> int:
    """白銀ノエル的藝能加成（同 effects/passive.py 的算法）。"""
    me, c = obs["you"], top(m)
    out = 0
    if m["attached"].count("hBP05-081"):
        out += 30 if "白銀ノエル" in c.names and c.bloom_level in ("first", "second") and len(cheers(m)) >= 3 else 10
    if kind in ("gyudon_used_30", "gyudon_used_60"):
        out += int(kind[-2:]) if me["used"].get("gyudon") else 0
    elif kind == "gyudon_archive_10":
        out += 10 * sum("牛丼" in card(n).names for n in me["archive"])
    elif kind == "gen3_names_10":
        out += 10 * len({top(x).name for _, x in members(me["stage"]) if "#3期生" in top(x).tags})
    elif kind == "noel_hp_200" and "白銀ノエル" in card(me["oshi"]).names and remaining(m) >= 200:
        out += 200
    return out


def _botan_bonus(obs: dict, m: dict, kind) -> int:
    """獅白ぼたん的藝能加成（同 effects/passive.py 的算法）：接下來用的是這回合第幾個藝能。"""
    nth = obs.get("arts_used", 0) + 1 if obs["step"] == "performance" and obs["turn_player"] == obs["player"] else 0
    out = {"third_arts_30": {3: 30}, "botan_turn": {3: 50, 4: 70}}.get(kind, {}).get(nth, 0)
    if "獅白ぼたん" in top(m).names:
        out += 20 * m["attached"].count("hBP10-099")
        if nth == 4 and obs["you"]["oshi"] == "hBP10-001":
            out += 30
    return out


def _meta_bonus(obs: dict, m: dict, kind) -> int:
    """ムーナ、わため、AZKi、クロニー的藝能加成（同 effects/passive.py 的算法，只用看得到的資訊）。"""
    me = obs["you"]
    found = find(obs, m["uid"])
    pos = found[1] if found else "back"
    c = top(m)
    oshi = card(me["oshi"])
    out = 0
    if kind == "center_20" and pos == "center":
        out += 20
    elif kind == "oshi_kronii_100" and "オーロ・クロニー" in oshi.names:
        out += 100
    elif kind == "holopower_ge_4_50" and me["holopower_count"] >= 4:
        out += 50
    elif kind == "center_azki_cheers_20":
        center = me["stage"]["center"]
        if center and "AZKi" in top(center).names:
            out += 20 * len(cheers(center))
    for e in obs["turn_effects"]:
        if e["kind"] == "arts_plus_once" and e["uid"] == m["uid"]:
            out += e["amount"]
        elif e["kind"] == "arts_plus_group" and m["uid"] in e["uids"]:
            if (e["name"] and e["name"] not in c.names) or (e["tag"] and e["tag"] not in c.tags) \
                    or (e["pos"] and pos not in e["pos"]):
                continue
            out += e["amount"]
    if me["oshi"] == "hBP07-006" and pos == "center" and "AZKi" in c.names:
        out += 20 * me["holopower_count"]
    if "hBP07-102" in m["attached"] and "角巻わため" in c.names:
        out += 20 + (30 if c.bloom_level == "second" and pos == "center" else 0)
    if "hBP07-107" in m["attached"] and "オーロ・クロニー" in c.names and me["oshi"] == "hBP07-005" \
            and me["used"]["sp_skill"]:
        out += 20
    return out


def first_hit_guard(obs: dict, target: dict | None) -> int:
    """hBP08-094：對手中心這回合第一次受到的藝能傷害會少多少。"""
    if target is None or obs["turn_player"] != obs["player"]:
        return 0
    center = obs["opponent"]["stage"]["center"]
    if not center or center["uid"] != target["uid"]:
        return 0
    return sum(e["amount"] for e in obs["turn_effects"] if e["kind"] == "first_arts_minus" and e["uid"] == target["uid"])


def _pool_bonus(obs: dict, m: dict, number: str, art_index: int, kind) -> int:
    """クロニー一副和通用卡的藝能加成（同 effects/passive.py 的算法，只用看得到的資訊）。"""
    me = obs["you"]
    out = 10 * m["attached"].count("hBP07-109") + 20 * m["attached"].count("hBP01-114")
    out += 20 * m["attached"].count("hBP02-086") + 10 * m["attached"].count("hBP04-102")
    if kind == "moona_4_cheers_60" and "ムーナ・ホシノヴァ" in card(me["oshi"]).names and len(cheers(m)) >= 4:
        out += 60
    tops = [top(x) for _, x in members(me["stage"])]
    if kind == "other_promise_10" and any("#Promise" in t.tags and "オーロ・クロニー" not in t.names for t in tops):
        out += 10
    elif kind == "per_promise_20":
        out += 20 * sum(1 for t in tops if "#Promise" in t.tags)
    elif number == "hBP01-020":
        out += 10 * len(me["stage"]["back"])
    elif number == "hBP02-054" and any(card(x).is_holomem for x in me["archive"]):
        out += 10
    elif number == "hBP06-045" and art_index == 0:
        out += 10 * min(5, sum(1 for x in me["archive"] if card(x).is_holomem))
    return out


def arms_count(m: dict) -> int:
    """付著幾張 #カエラ'sアームズ 的ツール。"""
    return sum(1 for n in m["attached"] if ARMS in card(n).tags)


def sword_works(m: dict) -> bool:
    """ホロソード、ホロシールド有效的成員：Buzz 或 2nd 的カエラ。"""
    c = top(m)
    return KAELA in c.names and (c.buzz or c.bloom_level == "second")


def _kaela_bonus(obs: dict, m: dict, kind) -> int:
    """カエラ和通用卡的藝能加成（同 effects/passive.py 的算法）。"""
    c = top(m)
    out = m["attached"].count("hBP04-098") * (20 if "#ID3期生" in c.tags and c.bloom_level in ("first", "second") else 10)
    if sword_works(m):
        out += 40 * m["attached"].count("hBP09-107")
    if kind == "self_arms_60" and arms_count(m):
        out += 60
    elif kind == "arms_on_buzz_or_2nd_20" and any(
            arms_count(x) and (top(x).buzz or top(x).bloom_level == "second") for _, x in members(obs["you"]["stage"])):
        out += 20
    return out


def _mio_bonus(obs: dict, m: dict, c) -> int:
    """第三批卡的藝能加成。翻牌組的加成只算自己知道的支援卡；藝能正在結算、已經翻完的算在 turn_effects。"""
    out = m["attached"].count("hBP05-082") * (50 if AKI in c.names and c.bloom_level == "second" else 10)
    if c.number in MILL_BONUS and obs["you"]["known_deck_positions"]:
        n, each = MILL_BONUS[c.number]
        top_cards = known_top(obs, n)
        if len(top_cards) == n:
            out += each * sum(is_support(x) for x in top_cards)
    return out


def _subaru_bonus(obs: dict, m: dict, kind) -> int:
    """大空スバル的藝能加成（同 effects/passive.py 的算法）。"""
    me = obs["you"]
    downs = me.get("downs_prev_opp_turn", 0)
    subarus = sum(1 for _, x in members(me["stage"]) if "大空スバル" in top(x).names)
    return {"prev_down_50": 50 if downs else 0, "per_prev_down_40": 40 * downs, "per_subaru_20": 20 * subarus,
            "stage_subaru_20": 20 if subarus else 0, "per_subatomo_20": 20 * m["attached"].count("hBP06-104"),
            "cheers_ge_2_20": 20 if len(cheers(m)) >= 2 else 0, "subaru_ge_4_70": 70 if subarus >= 4 else 0}.get(kind, 0)


def _buzz_bonus(obs: dict, m: dict, kind) -> int:
    """hBP07-045、hBP01-027、hBP08-102 的藝能加成（同 effects/passive.py 的算法）。"""
    me = obs["you"]
    out = 10 * m["attached"].count("hBP08-102")
    if kind == "per_hand_20":
        out += 20 * len(me["hand"])
    elif kind == "center_id_50" and me["stage"]["center"] and "#ID" in top(me["stage"]["center"]).tags:
        out += 50
    return out


def art_cost(m: dict, art) -> tuple:
    """藝能現在要的吶喊：observe 帶著引擎算好的費用（推しステージスキル、hBP09-041 付有武器時紅 -1 等）。"""
    arts = top(m).arts
    if "costs" in m and m["costs"]["top"] == top(m).number and art in arts:
        return tuple(m["costs"]["arts"][arts.index(art)])
    if "costs" in m and m["costs"]["top"] != top(m).number:  # 模擬 Bloom 後：原本那張被減了白，同名的升級後一樣減
        old = card(m["costs"]["top"])
        if "white" in art.cheers and same_name(old, top(m)) and any(
                raw.cheers.count("white") > list(c).count("white") for raw, c in zip(old.arts, m["costs"]["arts"])):
            cost = list(art.cheers)
            cost.remove("white")
            return tuple(cost)
    if top(m).number == "hBP09-041" and arms_count(m):
        return tuple(x for x in art.cheers if x != "red")
    return art.cheers


SUBARU_OSHI = "hBP09-001"  # 推しステージスキル：自分の〈大空スバル〉全員のアーツに必要な白-1


def _cost_after_bloom(m: dict, art, oshi: str | None = None) -> tuple:
    """手上能 Bloom 上去的卡的藝能費用：推し是スバル時同名的一樣少 1 張白（現在這張的費用沒有白也算）；
    其他情況看現在這張有沒有被減了白。"""
    cost = list(art.cheers)
    now = top(m)
    if oshi == SUBARU_OSHI and "大空スバル" in now.names:
        if "white" in cost:
            cost.remove("white")
    elif "costs" in m and m["costs"]["top"] == now.number and any(
            raw.cheers.count("white") > c.count("white") for raw, c in zip(now.arts, m["costs"]["arts"])) and "white" in cost:
        cost.remove("white")
    return tuple(cost)


def best_art_cost(m: dict, hand: list[str], oshi: str | None = None) -> tuple:
    """這位成員（含手上能 Bloom 上去的卡）最想用的藝能的費用。"""
    c = top(m)
    cands = [c] + [card(n) for n in hand if card(n).is_holomem and same_name(card(n), c)
                   and LEVEL_RANK[card(n).bloom_level] > LEVEL_RANK[c.bloom_level]]
    best, best_power = (), -1
    for cd in cands:
        for art in cd.arts:
            if art.power > best_power:
                best, best_power = art_cost(m, art) if cd is c else _cost_after_bloom(m, art, oshi), art.power
    return best


def worth(c, oshi: str) -> float:
    """同等級的成員卡哪張比較好：看最強的藝能（含推し條件的加成）、Bloom 效果和 HP。"""
    return _worth(c.number, oshi)


@lru_cache(maxsize=None)
def _worth(number: str, oshi: str) -> float:
    c = card(number)
    power = 0
    for i, a in enumerate(c.arts):
        kind = (effects.EFFECTS.get(f"{c.number}:arts{i}") or {}).get("arts_text_bonus")
        extra = 100 if kind == "oshi_kronii_100" and "オーロ・クロニー" in card(oshi).names else 0
        power = max(power, a.power + extra - 10 * max(0, len(a.cheers) - 2))  # 費用高的晚一點才打得出來
    return power / 25 + c.hp / 100 + (2 if f"{c.number}:bloom" in effects.EFFECTS else 0)


def can_attack(m: dict) -> bool:
    return any(missing(art_cost(m, a), cheers(m)) == 0 for a in top(m).arts)


DRAW_CARDS = {"hSD01-016", "hSD14-010", "hBP05-080", "hBP09-097", "hBP02-084", "hBP07-099", "hBP05-079"}  # 抽 2～3 張的 LIMITED
DECK_RESERVE = 8  # 防呆：牌組剩不到這麼多張時，不做主要是為了抽牌的事（牌組抽完會輸，7.3.2.1）


@lru_cache(maxsize=None)
def deck_cost(number: str, ability: str) -> int:
    """這個能力會從自己牌組拿走幾張（抽牌、送存檔區），從效果資料讀。"""
    eff = effects.EFFECTS.get(f"{number}:{ability}")
    if not eff:
        return 0
    return sum(a["n"] for op, a in eff["ops"] if op in ("draw", "archive_deck_top") and isinstance(a.get("n"), int))


def deck_tight(obs: dict, cost: int) -> bool:
    """拿走 cost 張之後，牌組剩不到 DECK_RESERVE 張。"""
    return obs["you"]["deck_count"] - cost < DECK_RESERVE


def best_hit(obs: dict, m: dict) -> int:
    """這位成員現在打得出的最大傷害（不算特攻）。"""
    best = 0
    for i, a in enumerate(top(m).arts):
        if missing(art_cost(m, a), cheers(m)) == 0:
            best = max(best, est_damage(obs, m, i, None))
    return best


def card_value(n: str) -> int:
    """手牌大概有多重要；放回牌組底時挑最低的。"""
    c = card(n)
    if c.card_type == "support":
        return 3
    if not c.is_holomem:
        return 1
    return {"spot": 1, "debut": 2, "first": 3, "second": 4}[c.bloom_level]


# ---------------------------------------------------------------- 規則式 AI


class RuleAI:
    name = "rule"
    deck_guard = True  # 牌組快見底時不做主要是為了抽牌的事（比較勝率時可以關掉）

    def choose(self, obs: dict) -> list:
        return obs["decision"]["options"][self.choose_index(obs)]

    def choose_index(self, obs: dict) -> int:
        """選第幾個選項（模擬時直接拿場面上的選項，不用再轉換）。"""
        d = obs["decision"]
        opts = d["options"]
        scorer = getattr(self, f"_score_{d['kind']}", None)
        if scorer is None:
            return 0
        scores = [scorer(obs, o, d["info"]) for o in opts]
        return max(range(len(opts)), key=lambda i: (scores[i], -i))

    # ---- 開局

    def _score_choose_first(self, obs, o, info):
        return 1 if o[1] is True else 0  # 先攻：同一種 AI 對打時先攻約贏 6 成

    def _score_mulligan(self, obs, o, info):
        """Debut（含能叫 Debut 的支援卡）太少就重抽：大神ミオ 3 張，其他牌組 2 張。"""
        me = obs["you"]
        debuts = sum(1 for n in me["hand"] if n in DEBUT_SUPPORTS or card(n).bloom_level in ("debut", "spot"))
        return int(o[1] is (debuts < (3 if me["oshi"] == MIO_OSHI else 2)))

    def _score_setup_center(self, obs, o, info):
        if o[0] == "setup_no_center":
            return -1000
        c = card(o[1])
        bloomable = sum(1 for n in obs["you"]["hand"] if card(n).is_holomem and same_name(card(n), c)
                        and card(n).bloom_level in ("first", "second"))
        return c.hp + (0 if c.bloom_level == "spot" else 50) + 20 * bloomable

    def _score_setup_back(self, obs, o, info):
        return 1 if o[0] == "setup_back" else 0

    def _score_to_deck_bottom(self, obs, o, info):
        n = o[1]
        if n not in obs["you"]["hand"]:
            return 0  # 看過的牌放回牌組底：順序不重要
        return -card_value(n) + obs["you"]["hand"].count(n) * 0.5

    # ---- 主要步驟

    def _score_main(self, obs, o, info):
        me = obs["you"]
        kind = o[0]
        first_turn_first = obs["turn"] == 1
        if kind == "end_main":
            return 0
        if kind == "place":
            # 舞台塞滿 Debut 反而擋住之後的成員：有 Bloom 卡可接、或場上人少才出
            n = len(members(me["stage"]))
            c = card(o[1])
            follow = any(card(x).is_holomem and same_name(card(x), c) and card(x).bloom_level == "first"
                         for x in me["hand"])
            if n < 4 or follow:
                return 70
            return 20 if n < 5 else -1
        if kind == "bloom":
            c = card(o[1])
            found = find(obs, o[2])
            pos = found[1] if found else "back"
            score = 80 + 10 * (c.bloom_level == "second") + {"center": 5, "collab": 3, "back": 0}[pos]
            if found and top(found[2]).bloom_level == c.bloom_level and \
                    worth(c, me["oshi"]) <= worth(top(found[2]), me["oshi"]):
                return -1  # 同等級再疊一張比較弱的，只會變弱
            score += min(worth(c, me["oshi"]), 15) / 10
            if found and found[2]["attached"] and not first_turn_first:
                # Bloom 後吶喊不夠、這回合反而打不出藝能：前排先不 Bloom，後排等聯動完再說
                m = found[2]
                if best_hit(obs, m) > 0 and best_hit(obs, {**m, "stack": m["stack"] + [o[1]]}) == 0:
                    if pos != "back":
                        return -1
                    if me["stage"]["collab"] is None and not me["used"]["collab"] and not m["rested"]:
                        return 60
            return score
        if kind == "collab":
            _, _, m = find(obs, o[1])
            cost = deck_cost(top(m).number, "collab")
            if self.deck_guard and cost and deck_tight(obs, 1 + cost):  # 聯動先放 1 張到ホロパワー，再抽
                return -1
            score = 65 + best_hit(obs, m) / 10
            if not can_attack(m) and not first_turn_first:
                score -= 10
            return score
        if kind == "support":
            score = self._score_support(obs, o)
            return score if score >= 0 else self._score_later(obs, o[1])
        if kind == "oshi_skill":
            return self._score_oshi(obs, o[1])
        if kind == "activate":
            return 70
        if kind == "baton":
            if first_turn_first:
                return -1
            center = me["stage"]["center"]
            _, _, m = find(obs, o[1])
            if not can_attack(center) and can_attack(m):
                return 50
            if remaining(center) <= 40 and remaining(m) > remaining(center) and can_attack(m):
                return 45
            return -1
        return -1

    def _score_later(self, obs, n) -> float:
        """現在不急著用的抽牌卡：其他事都做完了再用（分數只比結束主要步驟高），不要整回合都不用。"""
        deck_left = obs["you"]["deck_count"]
        if self.deck_guard and deck_tight(obs, 4):
            return -1
        if n == "hBP09-098" and deck_left >= 10:  # 抽 4 再放回 4：打不出去的手牌換成新的
            return 12
        if n in DRAW_CARDS and deck_left >= 12 and len(obs["you"]["hand"]) > 6:
            return 13
        return -1

    def _score_support(self, obs, o):
        me, opp = obs["you"], obs["opponent"]
        n = o[1]
        if card(n).support_type in ("mascot", "tool", "fan"):
            _, pos, m = find(obs, o[2])
            score = {"center": 40, "collab": 35, "back": 20}[pos]
            if card(n).support_type == "fan":  # 開拓者：被擊倒時把吶喊留下來，付給前排的 AZKi
                score = {"center": 30, "collab": 25, "back": 5}[pos]
            if n in TOOL_VALUE:
                if KAELA in top(m).names and me["oshi"] == "hBP09-004" and me["deck_count"] >= 6:
                    score += 45  # 推し舞台技能抽 2
                if n == "hBP04-098" or sword_works(m):
                    return score + 5
                return score - 15 if KAELA in top(m).names else -1  # ソード、シールド要等 Buzz 或 2nd 才有用
            if n == "hBP05-082":  # アキの斧：要丟 1 張手牌，アキ 2nd 以外只有 +10
                if AKI in top(m).names and top(m).bloom_level == "second":
                    return score + 5
                return 10 if len(me["hand"]) >= 7 and pos != "back" else -1
            if n == "hBP02-101" and top(m).number == "hBP07-024":  # ミオファ：付上就抽 1
                return 79 if me["deck_count"] >= 6 else score
            if n == "hBP01-114" and remaining(m) <= 20:  # 石の斧：每次用藝能自己受 10 傷害
                return -1
            if n == "hSD12-016" and top(m).name == "古石ビジュー":
                score += 5
            if n == "hSD13-018" and top(m).name == "ジジ・ムリン":
                score += 5
            return score
        deck_left, hand_size = me["deck_count"], len(me["hand"])
        stage_n = len(members(me["stage"]))
        if n in ("hBP01-104", "hBP05-074"):  # 牌組的 Debut 上場
            return 92 if stage_n < 4 else -1
        if n in ("hSD13-016", "hBP04-096"):  # 看 4 張拿成員
            return 91 if deck_left >= 8 and hand_size <= 7 else -1
        if n == "hSD01-016":  # 抽 3
            return 90 if deck_left >= 10 and hand_size <= 6 else -1
        if n == "hSD01-019":  # 付一張吶喊找 1st/2nd
            total = sum(len(cheers(m)) for _, m in members(me["stage"]))
            return 60 if total >= 3 else -1
        if n == "hBP02-077":
            return 85
        if n == "hSD12-015":  # 中心特殊傷害 20 + 回收吶喊
            return 75
        if n == "hSD13-017":  # 退掉重疊的成員換藝能 +20
            front = [m for k in ("center", "collab") if (m := me["stage"][k]) and stacked_count(m)]
            return 30 if front and any(can_attack(m) for m in front) else -1
        if n == "hBP01-108":  # 把對手後排的人換到中心
            hit = max((best_hit(obs, m) for _, m in members(me["stage"])[:2]), default=0)
            if hit and any(not m.get("face_down") and remaining(m) <= hit for m in opp["stage"]["back"]):
                return 35
            return -1
        if n == "hBP03-088":
            hit = max((best_hit(obs, m) for _, m in members(me["stage"])[:2]), default=0)
            if hit and any(remaining(m) <= hit for m in opp["stage"]["back"]):
                return 35
            return -1
        if n in POOL_SUPPORTS:
            return self._score_pool_support(obs, n, deck_left, hand_size)
        return self._score_meta_support(obs, n, deck_left, hand_size, stage_n)

    def _score_pool_support(self, obs, n, deck_left, hand_size):
        """クロニー一副和通用卡的支援卡。"""
        me = obs["you"]
        stage = members(me["stage"])
        front = [m for k in ("center", "collab") if (m := me["stage"][k])]
        # クロニー的 SP（額外回合）要 4 張ホロパワー：還沒用過就先留著
        spare = me["holopower_count"] - 1 >= (4 if me["oshi"] == "hBP07-005" and not me["used"]["sp_skill"] else 1)
        if n in ("hBP01-113", "hBP03-085", "hBP04-090"):  # 看 4 張
            return {"hBP01-113": 91, "hBP03-085": 86, "hBP04-090": 84}[n] if deck_left >= 8 and hand_size <= 7 else -1
        if n == "hBP03-084":  # 付 1 張ホロパワー找 1st
            return 83 if spare and deck_left >= 8 else -1
        if n == "hBP02-076":  # 手牌的 Debut 換成同名 1st：舞台有人可以接、手上又沒有 1st 才換
            firsts = [card(x) for x in me["hand"] if card(x).bloom_level == "first"]
            for x in me["hand"]:
                c = card(x)
                if c.bloom_level == "debut" and not any(same_name(f, c) for f in firsts) \
                        and any(top(m).bloom_level == "debut" and same_name(top(m), c) for _, m in stage):
                    return 75
            return -1
        if n == "hBP01-105":  # 付 1 張ホロパワー送吶喊
            short = any(missing(best_art_cost(m, me["hand"], me["oshi"]), cheers(m)) for m in front)
            return 78 if spare and short else -1
        if n == "hBP03-087":  # 換 1 張吶喊：能讓前排少缺一張才用
            best = max((self._score_move_cheer(obs, ["move_cheer", a["uid"], x, b["uid"]], {})
                        for _, a in stage for x in set(a["attached"]) if card(x).card_type == "cheer"
                        for _, b in stage if a["uid"] != b["uid"]), default=0)
            return 46 if best >= 20 else -1
        if n == "hBP01-106":  # 和交棒一樣的判斷，但不用付吶喊
            center = me["stage"]["center"]
            backs = [m for m in me["stage"]["back"] if not m["rested"] and can_attack(m)]
            if backs and not can_attack(center):
                return 52
            if remaining(center) <= 40 and any(remaining(m) > remaining(center) for m in backs):
                return 47
            return -1
        if n == "hBP06-094":
            return 30 if any(can_attack(m) for m in front) else -1
        if n == "hEB01-028":
            return 31 if any(can_attack(m) and top(m).bloom_level == "second" for m in front) else -1
        if n in ("hBP09-097", "hBP02-084", "hBP07-099"):  # 抽 2 再加別的
            return {"hBP09-097": 87, "hBP02-084": 88, "hBP07-099": 86}[n] if deck_left >= 10 and hand_size <= 6 else -1
        if n == "hBP02-079":  # 中心或聯動 20 特殊傷害，沒有代價
            return 74
        if n == "hBP05-079":  # 抽 2（落後時再回收 1 張吶喊）
            return 88 if deck_left >= 10 and hand_size <= 6 else -1
        if n == "hBP08-091":  # 牌組、存檔區的 Debut 各 1 張上場
            return 92 if len(stage) < 4 else -1
        if n == "hSD17-010":  # 後排 20 特殊傷害，沒有代價
            return 74
        if n == "hBP06-086":  # 抽 1、回復 100：傷得夠重才用
            return 71 if max(m["damage"] for _, m in stage) >= 70 else -1
        if n == "hBP07-092":  # 成員洗回牌組、抽 2
            return 85 if deck_left >= 4 and hand_size <= 6 else -1
        if n == "hBP07-098":  # 公開 3 張，每張支援卡全員 +20：能出招才用
            if not any(can_attack(m) for m in front):
                return -1
            return 62 if sum(map(is_support, known_top(obs, 3))) >= 2 else 32
        if n == "hBP09-093":  # 換 1～2 張吶喊：能讓前排少缺一張才用
            best = max((self._score_move_cheer(obs, ["move_cheer", a["uid"], x, b["uid"]], {})
                        for _, a in stage for x in set(a["attached"]) if card(x).card_type == "cheer"
                        for _, b in stage if a["uid"] != b["uid"]), default=0)
            return 46 if best >= 20 else -1
        if n == "hBP08-094":  # 這回合沒有別的 LIMITED 好用時，保護中心
            return 25
        raise KeyError(n)

    def _score_meta_support(self, obs, n, deck_left, hand_size, stage_n):
        """ムーナ、わため、AZKi、クロニー的支援卡。"""
        me, opp = obs["you"], obs["opponent"]
        draw_ok = deck_left >= 10 and hand_size <= 6
        if n == "hSD14-010":  # 抽 3
            return 90 if draw_ok else -1
        if n == "hBP05-080":  # 抽 2 再找 1st
            return 88 if draw_ok else -1
        if n == "hSD01-018":  # 看 5 張找 LIMITED
            return 80 if deck_left >= 8 and not me["used"]["limited"] else -1
        if n in ("hBP06-095", "hBP07-097"):  # 找 2 張成員
            return 89 if deck_left >= 8 else -1
        if n == "hBP06-090":  # 抽 2（生命 ≤ 4 還能再 Bloom）
            return 70 if deck_left >= 10 and hand_size <= 6 else -1
        if n == "hBP09-091":  # 直接出 1st AZKi 和 1st いろは
            return 93 if stage_n <= 4 else -1
        if n == "hBP07-100":  # 回收 AZKi、補吶喊
            return 80
        # 手牌重抽：分數壓得比其他出牌低，先把能出的都出完才用（玩家攻略：マネちゃん要在大量用掉手牌後用）。
        # 剩下的手牌不多於抽的張數就用（A/B 測試過）。
        if n == "hSD01-017":  # 手牌重抽 5
            return 8 if hand_size - 1 <= 5 and deck_left >= 10 else -1
        if n == "hBP07-094":  # 手牌重抽 4（生命 ≤ 3 時雙方）
            if me["life_count"] <= 3 and opp["hand_count"] >= 5:
                return 70 if hand_size - 1 <= 6 else -1
            return 7 if hand_size - 1 <= 4 and deck_left >= 10 else -1
        if n == "hBP07-091":  # ライブスタッフ：丟 1 張吶喊，存檔區的粉絲付回去、撿回 1 位成員
            fan = any(card(x).support_type == "fan" for x in me["archive"])
            member = any(card(x).is_holomem and card(x).bloom_level in ("first", "second") for x in me["archive"])
            return 30 if fan and member else -1
        if n == "hBP09-098":  # 抽 4；存檔區有 LIMITED 時再放回 4 張
            limited = any(card(x).card_type == "support" and card(x).limited for x in me["archive"])
            if not limited:
                return 85 if deck_left >= 10 else -1
            return 40 if hand_size <= 2 and deck_left >= 10 else -1
        return 10

    def _score_oshi(self, obs, kind):
        me, opp = obs["you"], obs["opponent"]
        oshi = me["oshi"]
        if oshi == "hSD12-001":
            if kind == "oshi":
                return 75 if len(me["hand"]) <= 7 else -1
            supports = sum(1 for n in me["archive"] if card(n).card_type == "support")
            ok = any(not m.get("face_down") and top(m).bloom_level != "debut" and remaining(m) <= 10 * supports
                     for m in opp["stage"]["back"])
            return 72 if ok else -1
        if oshi == "hSD12-002":
            if kind == "oshi":
                ok = me["holopower_count"] >= 4 or me["used"]["sp_skill"]
                return 55 if ok and me["deck_count"] >= 10 and len(me["hand"]) <= 6 else -1
            n = sum(1 for x in me["archive"]
                    if card(x).card_type == "cheer" or (card(x).is_holomem and "#Advent" in card(x).tags))
            c = opp["stage"]["center"]
            return 72 if c and remaining(c) <= 10 * n else -1
        if oshi == "hSD13-001":
            if kind == "oshi":
                return -1  # 這個是對手回合的置換效果，不會出現在這裡
            room = len(members(me["stage"])) < 6
            has = any(card(x).is_holomem and "#Justice" in card(x).tags and card(x).bloom_level != "debut"
                      for x in me["archive"])
            return 60 if room and has else -1
        if oshi == "hSD13-002":
            if kind == "oshi":
                return -1
            seen = sum(1 for _, m in members(me["stage"]) for x in m["stack"] if x == "hSD13-013")
            seen += me["hand"].count("hSD13-013") + me["archive"].count("hSD13-013")
            room = 6 - len(members(me["stage"]))
            return 60 if room >= 1 and 3 - seen >= 1 else -1
        front = [m for k in ("center", "collab") if (m := me["stage"][k])]
        if oshi == "hBP09-004":  # 存檔 2 張武器換 100 傷害：打得倒才用
            if sum(arms_count(m) for _, m in members(me["stage"])) < 2:
                return -1
            left = [remaining(t) for k in ("center", "collab") if (t := opp["stage"][k])
                    and not t.get("face_down") and top(t).bloom_level != "debut"]
            if any(r <= 100 for r in left):
                return 72
            # 加上接下來的藝能才打得倒：最後再用，武器的抽牌和加成先拿
            hit = max((best_hit(obs, m) for m in front), default=0)
            return 11 if any(hit < r <= hit + 100 for r in left) else -1
        if oshi == "hBP07-003":  # 看 2 拿 1；SP：看 6 拿 3，全員回復 50
            # SP 越早用越好（第 2 回合就能用），所以先留 2 張ホロパワー給它
            if kind == "oshi":
                spare = me["used"]["sp_skill"] or me["holopower_count"] >= 3
                return 78 if spare and me["deck_count"] >= 6 else -1
            return 79 if me["deck_count"] >= 10 and len(me["hand"]) <= 8 else -1
        if oshi == "hBP06-006":  # SP：從吶喊牌組送 1～3 張
            return 70
        if oshi == "hBP07-001":  # 角巻わため全員 +100
            if kind == "oshi":
                # 其他事做完才用（分數只比結束主要步驟高），而且 +100 要能多打倒一隻才值得花 6 張ホロパワー
                hits = [best_hit(obs, m) for m in front if "角巻わため" in top(m).names and can_attack(m)]
                targets = [remaining(t) for k in ("center", "collab") if (t := opp["stage"][k])]
                if any(h < r <= h + 100 for h in hits for r in targets):
                    return 15
                return -1
        if oshi == "hBP07-005":
            if kind == "oshi":  # 從牌組底抽 2 再丟 1；SP 還沒用時，留 4 張ホロパワー給額外回合
                spare = me["used"]["sp_skill"] or me["holopower_count"] - 2 >= 4
                return 60 if spare and len(me["hand"]) <= 6 and me["deck_count"] >= 6 else -1
            return 95  # 額外回合
        if oshi == "hBP07-006":  # 找活動卡
            return 70
        if oshi == "hBP09-001":  # 叫一張和對手成員同等級的スバル直接上場：有空位就用，等級越高越值得
            if kind != "oshi" or len(members(me["stage"])) >= 6 or me["deck_count"] < 3:
                return -1
            levels = {top(m).bloom_level for _, m in members(opp["stage"]) if not m.get("face_down")}
            return 80 if levels & {"first", "second"} else (40 if len(members(me["stage"])) <= 3 else -1)
        if oshi == "hBP01-008":  # SP：存檔區的吶喊 1～5 張送給 #ID 成員，多一點再用
            n = sum(1 for x in me["archive"] if card(x).card_type == "cheer")
            return 70 if n >= 3 and any("#ID" in top(m).tags for _, m in members(me["stage"])) else -1
        return -1

    # ---- 吶喊

    def _score_send_cheer(self, obs, o, info):
        """這張吶喊實際能讓誰少缺一張；前排優先。都不缺就給中心（Liz 2nd 每張吶喊 +20）。"""
        found = find(obs, o[1])
        if not found:
            return 0
        side, pos, m = found
        color = card(info["card"]).colors[0] if info.get("card") else None
        cost = best_art_cost(m, obs["you"]["hand"], obs["you"]["oshi"])
        have = cheers(m)
        gain = missing(cost, have) - missing(cost, have + [color]) if color else 0
        if obs["you"]["oshi"] == MIO_OSHI and side == "me" and pos == "back" and color == "green" \
                and self._mio_build_up(obs, m, info["card"]):
            return 35 + len(have)
        weight = {"center": 3, "collab": 2, "back": 1}[pos]
        score = gain * weight * 10 + LEVEL_RANK[top(m).bloom_level]
        if gain == 0:
            score += {"center": 2, "collab": 1, "back": -5}[pos]
        return score

    def _mio_build_up(self, obs, m, cheer) -> bool:
        """這張吶喊沒辦法讓前排馬上打得出藝能時，集中養同一位後台的 1st／2nd，湊 4 張給 hBP09-035。"""
        if top(m).bloom_level not in ("first", "second") or MIO not in top(m).names or len(cheers(m)) >= 4:
            return False
        front = [x for k in ("center", "collab") if (x := obs["you"]["stage"][k])]
        return not any(not can_attack(x) and can_attack({**x, "attached": x["attached"] + [cheer]}) for x in front)

    def _score_refill_center(self, obs, o, info):
        _, _, m = find(obs, o[1])
        return (1000 if can_attack(m) else 0) + remaining(m)

    def _score_choose_cheer(self, obs, o, info):
        if o[0] == "skip":
            return -1
        color = card(o[1]).colors[0]
        want = 0.0
        for pos, m in members(obs["you"]["stage"]):
            cost = best_art_cost(m, obs["you"]["hand"], obs["you"]["oshi"])
            if color in cost and missing(cost, cheers(m)) > 0:
                want += {"center": 3, "collab": 2, "back": 1}[pos]
        return want

    # ---- 表演

    def _score_performance(self, obs, o, info):
        if o[0] == "end_performance":
            return 0
        _, _, m = find(obs, o[1])
        found = find(obs, o[3])
        if not found:
            return 1
        _, tpos, t = found
        dmg = est_damage(obs, m, o[2], t)
        r = remaining(t)
        cost = deck_cost(top(m).number, f"arts{o[2]}")
        tight = 1 if self.deck_guard and cost and deck_tight(obs, cost) else 0  # 效果一樣時，選不抽牌的藝能
        if dmg >= r:
            lives = 2 if top(t).buzz else 1
            return 10000 + 1000 * lives + r - tight
        return 100 + dmg - r / 10 + (5 if tpos == "center" else 0) - tight

    # ---- 對手回合的回應

    def _score_damage_response(self, obs, o, info):
        if o[0] in ("guard", "dodge"):
            return 10
        if o[0] == "redirect":
            target = find(obs, info["target"])
            if not target:
                return -1
            amount = info["amount"]
            _, _, t = target
            _, _, r = find(obs, o[1])
            if amount >= remaining(t) and amount < remaining(r):
                return 5 + remaining(r) / 1000
            return -1
        return 0

    # ---- 效果裡的選擇

    def _score_choose_holomem(self, obs, o, info):
        if o[0] == "skip":
            return -1000
        found = find(obs, o[1])
        if not found:
            return 0
        side, pos, m = found
        eff = info.get("effect") or ""
        if side == "opp":
            if m.get("face_down"):
                return 0
            if eff in ("hBP10-006:oshi", "hBP10-073:collab", "hBP10-077:collab"):  # 送吶喊給對手：放在最用不到的後排
                return (1000 if pos == "back" else 0) - best_hit(obs, m)
            if eff.startswith("hBP09-001"):  # 大空警察出動：選等級最高的，叫出最強的スバル
                return 100 * LEVEL_RANK.get(top(m).bloom_level, 0) - remaining(m) / 1000
            return 1000 - remaining(m) + (5 if pos == "center" else 0)
        if eff.startswith("hBP03-088"):  # 對手叫我把後排的人移到聯動：挑最耐打的
            return remaining(m)
        if eff.startswith("hBP07-102"):  # ハンマー：自己的成員受 50 特殊傷害，挑打不倒、最不重要的
            return (1000 if remaining(m) > 50 else 0) + remaining(m) - 100 * (pos != "back")
        if eff.startswith("hBP07-066") and m["damage"]:  # 回復 30
            return 100 + min(m["damage"], 30) + {"center": 3, "collab": 2, "back": 0}[pos]
        if eff.startswith(("hBP06-086", "hBP09-034")):  # 回復 100
            return min(m["damage"], 100) + {"center": 3, "collab": 2, "back": 0}[pos]
        # 自己的成員：給增益時挑最能打的前排
        score = {"center": 30, "collab": 20, "back": 0}[pos] + best_hit(obs, m) / 10
        score += 10 * stacked_count(m) if eff.startswith("hSD13-017") else 0
        return score

    def _score_search_deck(self, obs, o, info):
        if o[0] == "skip":
            return -1000
        if obs["you"]["oshi"] == MIO_OSHI and (info.get("effect") or "").startswith(("hBP01-104", "hBP05-074")):
            return self._mio_debut(obs, o[1])
        return self._pick_value(obs, o[1])

    def _mio_debut(self, obs, n) -> int:
        """パソコン拿哪張ミオ（攻略的順序）。"""
        me = obs["you"]
        first = obs["first_player"] == obs["player"]
        order = ["hBP07-023", "hBP09-032", "hBP07-024", "hBP02-024"]
        if first and "角巻わため" in card(obs["opponent"]["oshi"]).names:
            order.insert(0, "hBP07-024")  # 對手後攻第一回合就能打 120：要 HP 130
        elif "hBP07-106" in me["hand"] and (first or obs["turn"] > 2):
            order.insert(0, "hBP09-032")  # 公開ハトタウロス就能加 1 張吶喊
        return 100 - order.index(n) if n in order else 0

    def _score_look_pick(self, obs, o, info):
        if o[0] == "skip":
            return -1000
        return self._pick_value(obs, o[1])

    def _score_archive_to_hand(self, obs, o, info):
        if o[0] == "skip":
            return -1000
        return self._pick_value(obs, o[1])

    def _score_archive_to_stage(self, obs, o, info):
        c = card(o[1])
        return LEVEL_RANK[c.bloom_level] * 1000 + c.hp

    def _pick_value(self, obs, n) -> float:
        """從牌組或存檔區拿哪張：能接著 Bloom 的最好。"""
        c = card(n)
        me = obs["you"]
        if c.card_type == "support":
            return 50 + (10 if n == "hSD01-016" else 0) + TOOL_VALUE.get(n, 0)
        if not c.is_holomem:
            return 0
        on_stage = [top(m) for _, m in members(me["stage"])]
        score = worth(c, me["oshi"])
        for t in on_stage:
            if same_name(t, c) and LEVEL_RANK[c.bloom_level] == LEVEL_RANK[t.bloom_level] + 1:
                score += 100
            elif same_name(t, c) and c.bloom_level == "second" and t.bloom_level == "second":
                score += 20
        if c.bloom_level in ("debut", "spot"):
            score += 30 if len(on_stage) < 6 else -50
            score += 20 * sum(1 for x in me["hand"] if card(x).is_holomem and same_name(card(x), c)
                              and card(x).bloom_level == "first")
        score -= 10 * me["hand"].count(n)
        return score

    def _score_pay_cost(self, obs, o, info):
        eff = info.get("effect") or ""
        what = info.get("what")
        if o[0] in ("skip", "no"):
            return 0
        if eff.split(":")[0] in ("hSD12-016", "hSD13-015", "hSD12-011", "hSD12-010"):
            return -1  # 換來的東西不值得
        if eff.split(":")[0] in ("hSD12-013", "hSD12-014"):
            if len(obs["you"]["stage"]["back"]) < 3:
                return -1
        if what in ("stage_cheer", "stage_cheer_to_cheer_deck_bottom"):
            # 丟了這張之後還缺幾張：優先丟多出來的吶喊，不要讓剛好夠打的成員變得打不出來
            _, pos, m = find(obs, o[1])
            left = cheers(m)
            paid = card(o[2]).colors[0] if len(o) > 2 and isinstance(o[2], str) and o[2] in card_db() else None
            if left:
                left.remove(paid if paid in left else left[0])
            short = missing(best_art_cost(m, obs["you"]["hand"], obs["you"]["oshi"]), left)
            weight = {"center": 3, "collab": 2, "back": 1}[pos]
            return 5 - short * weight - 0.1 * LEVEL_RANK[top(m).bloom_level] + len(left) / 10
        if what == "hand_support":
            return 5 - card_value(o[1]) / 10
        if what == "hat_to_top":  # ハトタウロス放回牌組頂（HP -20），換存檔區的成員：不會因此倒下才換
            m = find(obs, info["holder"])[2]
            return 1 if remaining(m) > 60 and any(card(x).is_holomem for x in obs["you"]["archive"]) else -1
        if what == "axe":
            return 3 if len(o) == 3 and o[2] == "hBP01-114" else 2 - card_value(o[-1]) / 10
        me, opp = obs["you"], obs["opponent"]
        if what == "self_cheers":
            if eff.startswith("hBP09-062"):  # 青エール 5 張換 #ID1期生 每人 +20：要能多打倒才付
                n = sum(1 for _, m in members(me["stage"]) if "#ID1期生" in top(m).tags)
                c = opp["stage"]["center"]
                return 1 if c and not c.get("face_down") and 120 < remaining(c) <= 120 + 20 * n else -1
            if eff.startswith("hBP01-091"):  # 1 張吶喊換後排 30：打得倒，或推し是こぼ（再 +20）才付
                backs = [m for m in opp["stage"]["back"] if not m.get("face_down")]
                kobo = me["oshi"] == "hBP01-008" and me["holopower_count"] >= 1 and not me["used"]["oshi_skill"]
                return 1 if backs and (kobo or min(remaining(m) for m in backs) <= 30) else -1
            if eff.startswith("hBP08-054"):  # エール 3 張換抽 3
                return 1 if len(me["hand"]) <= 2 and me["deck_count"] >= 10 else -1
            return -1
        if what == "holopower":  # hBP07-069：ホロパワー 4 張換對手生命 -1
            n = me["archive"].count("hBP07-100")
            return 10 if n >= 4 else (1 if n == 3 else -1)
        if eff.startswith("hBP02-076"):  # 放回哪張 Debut：舞台有同名 Debut 等著 Bloom 的
            c = card(o[1])
            return sum(1 for _, m in members(me["stage"]) if top(m).bloom_level == "debut" and same_name(top(m), c))
        if what == "reveal_hand":  # ラムダック：スバル放回牌組底，從存檔區拿回わため／スバル
            return 3 if any(card(x).is_holomem and ({"角巻わため", "大空スバル"} & set(card(x).names))
                            for x in me["archive"]) else -1
        return 5

    def _score_return_stacked(self, obs, o, info):
        return 1 if o[0] != "skip" else 0

    # ---- クロニー一副和通用卡的選擇

    def _score_to_holopower(self, obs, o, info):
        return -card_value(o[1]) + obs["you"]["hand"].count(o[1]) * 0.5

    def _score_archive_to_deck_bottom(self, obs, o, info):
        return 0 if o[0] == "skip" else 1 + card_value(o[1])  # 每張 +10，而且牌組多一張

    def _score_archive_attach(self, obs, o, info):
        return 0 if o[0] == "skip" else 1 + TOOL_VALUE.get(o[1], 0)

    # ---- カエラ、ミオ、スバル等卡的選擇

    def _score_archive_tool(self, obs, o, info):
        """存檔哪張武器：先丟後排、沒發揮作用、比較不重要的。"""
        _, pos, m = find(obs, o[1])
        works = o[2] == "hBP04-098" or sword_works(m)
        return -{"center": 6, "collab": 4, "back": 0}[pos] - (TOOL_VALUE.get(o[2], 0) if works else 0)

    def _score_archive_to_deck(self, obs, o, info):
        return 0 if o[0] == "skip" else 1 + card_value(o[1])

    # ---- 第三批卡的選擇

    def _score_look_take(self, obs, o, info):
        return self._pick_value(obs, o[1])

    def _score_to_deck_top(self, obs, o, info):
        """先選的在上面。這回合還有人能翻牌組頂：支援卡放上面；不然把想抽到的放上面，手牌則放不重要的。"""
        n = o[1]
        mill = any(top(m).number in MILL_BONUS and can_attack(m) for k in ("center", "collab")
                   if (m := obs["you"]["stage"][k]))
        value = self._pick_value(obs, n) / 100
        if obs["you"]["hand"] and n in obs["you"]["hand"] and (info.get("effect") or "").startswith("hBP09-035:bloom"):
            return (10 if is_support(n) else 0) - value  # 2nd ミオ的藝能要翻 2 張支援卡
        return (10 if mill and is_support(n) else 0) + value

    def _score_mill_top(self, obs, o, info):
        """知道牌組頂是什麼：有支援卡才翻；不知道：牌組夠多就翻。"""
        if o[0] == "no":
            return 0
        known = known_top(obs, info["n"])
        if len(known) == info["n"]:
            return 1 if any(map(is_support, known)) else -1
        return 1 if obs["you"]["deck_count"] >= 8 else -1

    def _score_archive_to_deck_top(self, obs, o, info):
        """2 張應援卡放回牌組頂，回復 100：有人傷得夠重，或牌組快沒了才做。"""
        if o[0] == "skip":
            return 0
        hurt = max((m["damage"] for _, m in members(obs["you"]["stage"])), default=0)
        return 1 if info.get("placed") or hurt >= 50 or obs["you"]["deck_count"] <= 5 else -1

    # ---- ムーナ、わため、AZKi、クロニー的選擇

    def _score_effect_bloom(self, obs, o, info):
        if o[0] == "skip":
            return 0
        return 10 + LEVEL_RANK[card(o[1]).bloom_level]

    def _score_cheer_search(self, obs, o, info):
        """從吶喊牌組挑一張送給誰：和平常送吶喊一樣算。"""
        if o[0] == "skip":
            return -1000
        return self._score_send_cheer(obs, ["send_cheer", o[2]], {"card": o[1]})

    def _score_cheer_from_archive(self, obs, o, info):
        if o[0] == "skip":
            return -1
        return self._score_send_cheer(obs, ["send_cheer", o[2]], {"card": o[1]})

    _score_look_cheer = _score_cheer_search

    def _score_choose_mode(self, obs, o, info):
        """HOLOTORI：手牌少時抽牌，不然補吶喊。"""
        return 1 if o[1] == (len(obs["you"]["hand"]) <= 3) else 0

    def _score_move_cheer(self, obs, o, info):
        """付け替え：收的人變得能打、給的人沒變弱比較好。"""
        if o[0] == "skip":
            return 0
        _, src, n, dst = o
        gain = self._score_send_cheer(obs, ["send_cheer", dst], {"card": n})
        found = find(obs, src)
        if found:
            _, pos, m = found
            colors = cheers(m)
            c = card(n).colors[0]
            if c in colors:
                colors = list(colors)
                colors.remove(c)
            cost = best_art_cost(m, obs["you"]["hand"], obs["you"]["oshi"])
            loss = missing(cost, colors) - missing(cost, cheers(m))
            gain -= loss * {"center": 3, "collab": 2, "back": 1}[pos] * 10
        return gain

    def _score_holopower_pick(self, obs, o, info):
        if o[0] == "skip":
            return -1000
        return self._pick_value(obs, o[1])

    def _score_archive_hand(self, obs, o, info):
        """丟一張手牌：丟最不重要的；可以不丟時（付費）只丟不重要的。"""
        if o[0] == "skip":
            return 0
        return 2.5 - card_value(o[1]) - 0.3 * (obs["you"]["hand"].count(o[1]) == 1)

    def _score_opp_cheer(self, obs, o, info):
        found = find(obs, o[1])
        if not found:
            return 0
        _, pos, m = found
        return {"center": 3, "collab": 2, "back": 1}[pos]

    def _score_opp_tool(self, obs, o, info):
        return self._score_opp_cheer(obs, o, info) + TOOL_VALUE.get(o[2], 0)

    def _score_search_attach(self, obs, o, info):
        if o[0] == "skip":
            return 0
        _, pos, _ = find(obs, o[2])
        return 10 + {"center": 3, "collab": 2, "back": 1}[pos]

    def _score_arts_again(self, obs, o, info):
        if o[0] == "skip":
            return 0
        return self._score_performance(obs, ["arts", o[1], o[2], o[3]], info)

    def _score_use_oshi_skill(self, obs, o, info):
        return 1 if o[0] == "yes" else 0

    def _score_use_gift(self, obs, o, info):
        return 1 if o[0] == "yes" else 0

    def _score_move_to_back(self, obs, o, info):
        """hSD01-009 擲到 1：聯動的這位打不出藝能才躲回後排。"""
        m = obs["you"]["stage"]["collab"]
        stay = m is not None and can_attack(m)
        return int((o[0] == "yes") != stay)

    def _score_roll_die(self, obs, o, info):
        return 1 if o[0] == "yes" else 0
