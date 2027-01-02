"""AI選擇：每個選項的估計勝率（advise），和覆盤用的AI選擇接下來的順序（Outcomes）。

- explain()、about()：對打時選單上的小說明，只看 observe() 的結果，講得出來的事實（打不打得倒、還差幾張吶喊……）。
- 覆盤是圍棋 AI 的形式，只列數字和接下來的順序，不寫理由。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from statistics import fmean, pstdev

from .ai import LEVEL_RANK, _cost_after_bloom, art_cost, best_art_cost, best_hit, card, cheers, est_damage, find, known_top, members, missing, remaining, same_name, top
from .cards import card_db
from .determinize import determinize
from .replay_view import COLOR_ZH
from .state import Action

HINT_MODEL = Path(__file__).resolve().parent.parent / "models" / "policy.npz"  # AI，也是對手 policy
# 沒有這個檔時，對打網頁不給勝率提示、也不能分析覆盤。
# 開局不放中心：總合規則 6.2.1.10.1 寫「可以放」，但官方快速手冊 ⑦、規則書 p.10 都寫要放（docs/OPEN_QUESTIONS.md）。
# 引擎保留這個動作（舊紀錄才能重現），對打時不給人選，也不推薦。
HIDDEN_KIND = "setup_no_center"
SURE = 0.95  # 推薦的勝率到這裡就不再找致勝走法


def has_model() -> bool:
    return HINT_MODEL.exists()


@lru_cache(maxsize=1)
def coach():
    """AI（出牌網路）。沒有檔案時不能呼叫，先用 has_model() 確認。"""
    from .policy import PolicyNet
    return PolicyNet.load(HINT_MODEL)


@dataclass
class Job:
    """advise 要人算的一批模擬：evaluate（每個選項的勝率）、find_win（找致勝走法）或 winning_paths（find_win 的前半，分開算時用）。"""
    kind: str
    state: object
    player: int
    seed: int
    options: list = field(default_factory=list)
    samples_per_option: int = 0
    extra_args: dict = field(default_factory=dict)  # 用名稱傳給 evaluate 的其他參數

    def run(self):
        from . import coach as coach_module
        sampler = lambda rng: determinize(self.state, self.player, rng, guess_deck=True)  # noqa: E731
        if self.kind == "find_win":
            return coach_module.find_win(coach(), self.state, sampler, self.player, self.seed)
        if self.kind == "winning_paths":
            return coach_module.winning_paths(coach(), self.state, sampler, self.player, self.seed, self.extra_args["share"])
        return coach_module.evaluate(coach(), sampler, self.player, self.options, self.samples_per_option, self.seed, **self.extra_args)


def finish(steps):
    """把 advise_steps 這種一步一步的計算在這裡做完。瀏覽器版改用 parallel.finish，分給幾個 Worker 算。"""
    try:
        job = next(steps)
        while True:
            job = steps.send(job.run())
    except StopIteration as stop:
        return stop.value


def advise(state, player: int, seed: int, samples: int = 256, reasons: bool = False, win: list | None = None,
           own: list | None = None) -> dict:
    """player 眼前每個選項的估計勝率（AI）：{rates, best, close}。猜牌只依 player 看得到的資訊；同一個 seed 結果相同。
    plan：先照這些步驟走才有這個勝率的選項（plans_of 給 evaluate、compare 用），沒有就不附。
    win：這回合稍早找到的致勝走法還沒做的步驟（keep_win），先試它，免得走到一半忘記。
    own（覆盤用）：那個人這回合實際的打法，第一個是眼前選的。選的比推薦差時照它再估一次，比較高就採用（out["own"]）：
    網路接手想不到後面的組合，會把第一步估低。
    reasons=True（覆盤用）另外附上 line：每個選項模擬裡最常見的接下來的走法。"""
    return finish(advise_steps(state, player, seed, samples, reasons, win, own))


def advise_steps(state, player: int, seed: int, samples: int = 256, reasons: bool = False, win: list | None = None, own: list | None = None,
                 may_search=None):
    """advise 的內容。要模擬時 yield 一個 Job，外面算好再送回來。
    may_search()：要重新找致勝走法時先問，False 就不找（手機用，HumanGame.advise_steps）。"""
    from .coach import common_path, near_end
    options = list(state.pending.options)
    samples_per_option = max(4, samples // len(options))  # 不淘汰選項，每個都估一樣多次
    outcomes = Outcomes(state, player, len(options)) if reasons else None
    paths: list = []
    win_rates = yield Job("evaluate", state, player, seed, options, samples_per_option, {"on_end": outcomes.add if reasons else None, "paths": paths})
    shown = [option_index for option_index, option in enumerate(options) if option.kind != HIDDEN_KIND]

    def compared():
        """推薦哪個，以及各選項是不是差不多：差距小於 5 個百分點，或在模擬誤差（約 95%）以內。"""
        best = max(shown, key=lambda option_index: fmean(win_rates[option_index]))
        gaps = [[best_rate - rate for best_rate, rate in zip(win_rates[best], option_rates)] for option_rates in win_rates]
        return best, [fmean(gap) < max(0.05, 1.96 * pstdev(gap) / len(gap) ** 0.5) for gap in gaps]

    plan: list = [None] * len(options)

    def follow(again, path):
        """again 這些選項再試一次「選了之後，把 path 剩下的步驟做完」，比較高就採用。"""
        rest = [step_done(path, state.pending.kind, options[option_index]) for option_index in again]
        retry_outcomes = Outcomes(state, player, len(again)) if reasons else None
        tried = yield Job("evaluate", state, player, seed, [options[option_index] for option_index in again], samples_per_option, {"on_end": retry_outcomes.add if reasons else None, "plans": rest})
        for again_index, option_index in enumerate(again):
            if fmean(tried[again_index]) > fmean(win_rates[option_index]):
                win_rates[option_index], plan[option_index] = tried[again_index], rest[again_index]
                if reasons:
                    outcomes.steps[option_index] = retry_outcomes.steps[again_index]

    best, close = compared()
    # 對手快輸了，網路卻沒看到穩贏的走法：另外找這回合就能贏的
    if near_end(state, player):
        for again in (False, True):  # 先試記得的，再重新找
            if fmean(win_rates[best]) >= SURE:
                break
            if again and may_search and not may_search():
                break
            steps = (yield Job("find_win", state, player, seed + 1)) if again else win
            if steps:
                yield from follow(shown, steps)
                best, close = compared()
    # 比較差的選項，再試一次「選了之後把AI選擇剩下的步驟做完」，取比較高的：只是順序不同就不算差
    path = plan[best] and [(state.pending.kind, options[best]), *plan[best]] or common_path([sim_path for option_index, sim_path in paths if option_index == best])
    again = [option_index for option_index in shown if not close[option_index] and options[option_index].kind not in ("end_main", "arts", "end_performance")]
    if len(path) > 1 and again and state.turn_player == player:
        yield from follow(again, path)
        best, close = compared()
    mine = options.index(own[0][1]) if own and own[0][1] in options else None
    used = False
    if mine is not None and not close[mine] and len(own) > 1:
        rates_before = win_rates[mine]
        yield from follow([mine], own)
        used = win_rates[mine] is not rates_before
        best, close = compared()
    result = {"rates": [fmean(option_rates) for option_rates in win_rates], "best": best, "close": close}
    if used:
        result["own"] = True
    if any(plan):
        result["plan"] = [option_plan and [[kind, action.to_json()] for kind, action in option_plan] for option_plan in plan]
    if not reasons:
        return result
    return {**result, "line": [outcomes.line(option_index) for option_index in range(len(options))]}


def keep_win(state, advice: dict, win: list | None) -> list:
    """算完提示後要記住的致勝走法：推薦的選項有計畫就換成它，沒有就留著原本的 win。"""
    plan = plans_of(advice, len(state.pending.options))[advice["best"]]
    return [(state.pending.kind, state.pending.options[advice["best"]]), *plan] if plan else list(win or [])


def step_done(win: list, kind: str, action) -> list:
    """做了一步之後還沒做的步驟：只扣掉一次。"""
    undone = list(win)
    if (kind, action) in undone:
        undone.remove((kind, action))
    return undone


def plans_of(advice: dict, count: int) -> list:
    """advise 結果裡每個選項要先照著走的步驟，換回 evaluate、compare 的格式。"""
    return [option_plan and [(kind, Action.from_json(action)) for kind, action in option_plan] for option_plan in advice.get("plan") or [None] * count]


POS = {"center": "中心", "collab": "聯動", "back": "後台"}


def about(obs: dict) -> str | None:
    """這個選擇是哪張卡的效果要求的：那段能力的日文原文。"""
    ability = _effects().get(":".join((obs["decision"]["info"].get("effect") or "").split(":")[:2]))
    return ability["jp"].strip() if ability else None


def explain(obs: dict, option: list) -> str | None:
    explainer = globals().get(f"_{obs['decision']['kind']}")
    return explainer(obs, option, obs["decision"]["info"]) if explainer else None


# ---------------------------------------------------------------- 各種選擇


def _choose_first(obs, option, info):
    return "先行動，但第一個回合不能表演" if option[1] else "對手先行動；自己的第一個回合就能表演"


def _mulligan(obs, option, info):
    hand = [card(number) for number in obs["you"]["hand"]]
    debut_count = sum(card_def.bloom_level == "debut" for card_def in hand)
    bloomable_count = sum(card_def.bloom_level in ("first", "second") for card_def in hand)
    return f"目前手牌有 {debut_count} 張 Debut、{bloomable_count} 張可 Bloom 的成員" + ("；重抽會全部換掉" if option[1] else "")


def _followers(obs, number):
    return [hand_number for hand_number in obs["you"]["hand"] if card(hand_number).is_holomem and same_name(card(hand_number), number) and card(hand_number).bloom_level == "first"]


def _setup_center(obs, option, info):
    if len(option) < 2:
        return None
    card_def = card(option[1])
    return f"HP {card_def.hp}" + ("；手上有同名 1st，之後可以 Bloom" if _followers(obs, card_def) and card_def.bloom_level == "debut" else "")


_setup_back = _setup_center


def _main(obs, option, info):
    me = obs["you"]
    kind = option[0]
    if kind == "end_main":
        kinds_left = {other_option[0] for other_option in obs["decision"]["options"]}
        names = [text for action_kind, text in (("place", "出場"), ("bloom", "Bloom"), ("collab", "聯動"), ("support", "用支援卡"),
                                  ("oshi_skill", "用推し技能"), ("activate", "用成員的能力"), ("baton", "交棒")) if action_kind in kinds_left]
        return "還可以" + "、".join(names) if names else "沒有其他能做的動作"
    if kind == "place":
        card_def = card(option[1])
        return f"後台多 1 人（HP {card_def.hp}）"
    if kind == "bloom":
        member, card_def = find(obs, option[2])[2], card(option[1])
        bloomed = {**member, "stack": member["stack"] + [option[1]]}
        hit_now, hit_after = best_hit(obs, member), best_hit(obs, bloomed)
        lines = [f"基本 HP {top(member).hp} → {card_def.hp}"]
        lines.append(f"現在打得出的傷害約 {hit_now} → {hit_after}" if hit_now != hit_after else f"現在打得出的傷害不變（約 {hit_now}）" if hit_now else "吶喊還不夠出招")
        if hit_after < hit_now:
            lines.append("新的藝能要更多吶喊")
        return "；".join(lines)
    if kind == "collab":
        member = find(obs, option[1])[2]
        hit = best_hit(obs, member)
        lines = ["多存 1 張 Holo 能量"] if me["deck_count"] else []
        lines.append(f"表演時多 1 人能出招（約 {hit}）" if hit else "吶喊不夠，這回合還不能出招")
        return "；".join(lines)
    if kind == "support":
        return "LIMITED：每回合只能用 1 張" if card(option[1]).limited else None
    if kind == "baton":
        member, center = find(obs, option[1])[2], me["stage"]["center"]
        return f"換上的成員剩 HP {remaining(member)}、{_hit(obs, member)}；目前中心剩 HP {remaining(center)}、{_hit(obs, center)}"
    return None


def _hit(obs, member) -> str:
    hit = best_hit(obs, member)
    return f"能打約 {hit}" if hit else "還不能出招"


def _effects():
    from .effects import EFFECTS
    return EFFECTS


def _performance(obs, option, info):
    if option[0] == "end_performance":
        return "還有成員可以出招" if len(obs["decision"]["options"]) > 1 else "沒有能出招的成員了"
    if option[0] != "arts":
        return None
    member, found = find(obs, option[1])[2], find(obs, option[3])
    target = found[2]
    damage, hp_left = est_damage(obs, member, option[2], target), remaining(target)
    if damage >= hp_left:
        loss = 2 if top(target).buzz else 1
        won = obs["opponent"]["life_count"] <= loss or len(members(obs["opponent"]["stage"])) == 1  # 11.2
        return f"預估 {damage} 傷害，對方剩 {hp_left}：打得倒，對手生命 −{loss}" + ("，直接獲勝" if won else "")
    return f"預估 {damage} 傷害，對方剩 {hp_left}：打不倒，會剩 {hp_left - damage}"


_arts_again = _performance


def _cheer_to(obs, uid, number):
    found = find(obs, uid)
    if not found or found[0] != "me":
        return None
    _, position, member = found
    attached_colors, color = cheers(member), card(number).colors[0]
    # 費用用引擎算好的（推しステージスキル等減費後），不是卡面
    newly_ready = [art for art in top(member).arts if missing(art_cost(member, art), attached_colors) and not missing(art_cost(member, art), attached_colors + [color])]
    if newly_ready:
        best_art = max(newly_ready, key=lambda art: art.power)
        return f"{POS[position]}：付上後就能用「{best_art.name}」（{best_art.power} 傷害）"
    cost = best_art_cost(member, obs["you"]["hand"], obs["you"]["oshi"])
    missing_now, missing_after = missing(cost, attached_colors), missing(cost, attached_colors + [color])
    if not missing_now:
        return f"{POS[position]}：吶喊已經夠用傷害最高的藝能"
    goal_number = next((hand_number for hand_number in obs["you"]["hand"] if card(hand_number).is_holomem and same_name(card(hand_number), top(member))
                        and any(_cost_after_bloom(member, art, obs["you"]["oshi"]) == cost for art in card(hand_number).arts)), None)
    goal_text = "傷害最高的藝能" if any(art_cost(member, art) == cost for art in top(member).arts) or not goal_number else f"手上{title(goal_number)}的藝能"
    if not missing_after:
        return f"{POS[position]}：付上後，吶喊就夠用{goal_text}"
    return f"{POS[position]}：離{goal_text}還差 {missing_now} 張，" + (f"付上後剩 {missing_after} 張" if missing_after < missing_now else f"但用不到{COLOR_ZH[color]}色")


def _send_cheer(obs, option, info):
    return _cheer_to(obs, option[1], info["card"]) if option[0] == "send_cheer" and info.get("card") else None


def _cheer_search(obs, option, info):
    return _cheer_to(obs, option[2], option[1]) if option[0] == "cheer_to" else None


_cheer_from_archive = _look_cheer = _cheer_search


def _move_cheer(obs, option, info):
    return _cheer_to(obs, option[3], option[2]) if option[0] == "move_cheer" else None


def _refill_center(obs, option, info):
    found = find(obs, option[1])
    member = found[2]
    hit = best_hit(obs, member)
    return f"剩 HP {remaining(member)}；" + (f"吶喊夠，能打約 {hit}" if hit else "吶喊還不夠出招")


def _pick(obs, option, info):
    """從牌組、存檔區等地方拿一張。"""
    if len(option) < 2 or option[1] not in card_db():
        return None
    card_def = card(option[1])
    if not card_def.is_holomem:
        return None
    on_stage = [top(member) for _, member in members(obs["you"]["stage"]) if not member.get("face_down")]
    if any(same_name(stage_card, card_def) and LEVEL_RANK[card_def.bloom_level] == LEVEL_RANK[stage_card.bloom_level] + 1 for stage_card in on_stage):
        return "場上有能 Bloom 成這張的成員。"
    have = obs["you"]["hand"].count(option[1])
    return f"手上已有 {have} 張。" if have else None


def _give_up(obs, option, info):
    """放掉一張手牌（丟棄、放回牌組底、變成 Holo 能量）。"""
    if len(option) < 2 or option[1] not in card_db():
        return None
    count = obs["you"]["hand"].count(option[1])
    return f"手上有 {count} 張一樣的。" if count > 1 else None


_to_deck_bottom = _to_deck_top = _archive_hand = _to_holopower = _give_up
_search_deck = _look_pick = _look_take = _archive_to_deck_top = _archive_to_hand = _holopower_pick = _archive_to_stage = _pick


def _mill_top(obs, option, info):
    """牌組頂是自己放回去的牌時，講出是什麼。"""
    if option[0] != "yes":
        return "牌組頂維持不變"
    names = known_top(obs, info["n"])
    if not names:
        return "不知道牌組頂是什麼"
    return "、".join(f"第 {index + 1} 張是你放回去的「{card(number).name}」（{'應援卡' if card(number).card_type == 'support' else '成員'}）"
                    for index, number in enumerate(names))


def _choose_holomem(obs, option, info):
    found = find(obs, option[1]) if len(option) > 1 and type(option[1]) is int else None
    if not found or found[2].get("face_down"):
        return None
    side, position, member = found
    return f"{POS[position]}，剩 HP {remaining(member)}／{member['hp']}" + (f"；{_hit(obs, member)}" if side == "me" else "")


def _damage_response(obs, option, info):
    found = find(obs, info["target"]) if info.get("target") is not None else None
    if not found or found[0] != "me":
        return None
    hp_left, amount = remaining(found[2]), info["amount"]
    if option[0] == "redirect":
        new_hp_left = remaining(find(obs, option[1])[2])
        return f"改由這位承受：剩 {new_hp_left}，" + ("會被擊倒" if amount >= new_hp_left else f"受傷後剩 {new_hp_left - amount}")
    if option[0] == "guard":
        return None
    if option[0] == "dodge":
        return "奇數不受傷；偶數照樣受到傷害，這回合也不能再擲"
    return f"原本的成員剩 {hp_left}，" + ("會被擊倒" if amount >= hp_left else f"受傷後剩 {hp_left - amount}")


# ---------------------------------------------------------------- 配合：和場上、手上哪張卡


def title(number: str) -> str:
    card_def = card(number)
    level = {"debut": "Debut ", "first": "1st ", "second": "2nd ", "spot": "Spot "}.get(card_def.bloom_level, "") if card_def.is_holomem else ""
    return f"「{level}{card_def.name}（{number}）」" if card_def.is_holomem else f"「{card_def.name}」"  # 同一副牌的成員幾乎都同名，要靠卡號分



class Outcomes:
    """AI 算估計勝率時本來就會把每個選項模擬到回合結束（coach.evaluate），這裡順便記下每次模擬做了什麼，
    整理成AI選擇接下來的順序（line）。"""
    def __init__(self, state, player: int, option_count: int):
        self.p = player
        self.start = state
        self.steps: list[list[list[str]]] = [[] for _ in range(option_count)]  # 每次模擬裡，選了這個之後自己做的事（藝能寫出打誰）

    def add(self, option_index: int, state) -> None:
        done = state.history[len(self.start.history):]
        self.steps[option_index].append(list(dict.fromkeys(filter(None, self._steps(state, done)))))

    def line(self, option_index: int, share: float = 0.3, longest: int = 15) -> list[list]:
        """選了第 option_index 個選項之後，自己這回合最常見的打法（像圍棋 AI 的預測變化）：[[動作, 這樣做的模擬比例], ...]。
        每一步都從「前面都照這樣做」的模擬裡挑最常見的下一步；不到 share 的模擬這樣做就停。
        要列到攻擊為止，不然看不出前面那些步驟是為了什麼。"""
        runs, common = self.steps[option_index], []
        matching = list(range(len(runs)))
        while len(common) < longest and runs:
            step_index = len(common)
            next_steps = Counter(runs[run_index][step_index] for run_index in matching if len(runs[run_index]) > step_index)
            if not next_steps:
                break
            step, count = next_steps.most_common(1)[0]
            if count / len(runs) < share:
                break
            matching = [run_index for run_index in matching if len(runs[run_index]) > step_index and runs[run_index][step_index] == step]
            common.append([step, round(count / len(runs), 2)])
        return common

    def _steps(self, state, done) -> list[str | None]:
        """AI選擇的每一步，寫清楚是場上哪一位（位置、等級、卡號）。模擬只打到回合結束。
        位置從選擇當時的場面算起，聯動、交棒、Bloom 會跟著更新；done[0] 是選項本身，只用來更新位置。"""
        where: dict[int, str] = {}
        top_numbers: dict[int, str] = {}
        for seen_state in (state, self.start):  # 選擇當時的場面優先；之後才上場的看模擬結束時的
            for owner, player_state in enumerate(seen_state.players):
                for position, member in (("中心", player_state.center), ("聯動", player_state.collab), *((f"後台第 {back_index + 1} 位", member) for back_index, member in enumerate(player_state.back))):
                    if member is not None:
                        where[member.uid] = ("" if owner == self.p else "對手") + position
                        top_numbers[member.uid] = seen_state.card_number[member.top]

        back = [member.uid for member in self.start.players[self.p].back]  # 自己的後台，離開的成員要讓後面的往前補
        old_uids = {member.uid for member in self.start.players[self.p].holomems()}
        placed: set[int] = set()

        def renumber():
            for back_index, uid in enumerate(back):
                where[uid] = f"後台第 {back_index + 1} 位"

        def who(uid):
            return uid in where and f"{where[uid]}的{title(top_numbers[uid])}"

        lines = []
        for step_index, (actor, action) in enumerate(done):
            if actor != self.p:
                continue
            kind, args = action.kind, action.args
            line = None
            if kind == "bloom" and who(args[1]):
                line = f"{who(args[1])} Bloom 成{title(args[0])}"
                top_numbers[args[1]] = args[0]
            elif kind == "support" and len(args) > 1 and isinstance(args[1], int) and who(args[1]):
                line = f"把{title(args[0])}付給{who(args[1])}"
            elif kind == "collab" and who(args[0]) and where[args[0]] != "聯動":  # 這回合才上場的只知道最後的位置，寫名字就好
                line = f"讓{who(args[0])}聯動"
                where[args[0]] = "聯動"
                if args[0] in back:
                    back.remove(args[0])
                    renumber()
            elif kind == "baton" and who(args[0]):
                line = f"交棒給{who(args[0])}"
                old_center = next((uid for uid, position_text in where.items() if position_text == "中心"), None)
                if args[0] in back:
                    back[back.index(args[0])] = old_center  # 原本的中心換到後台同一個位置
                where[args[0]] = "中心"
                if old_center is not None:
                    renumber()
            elif kind == "place":  # 新上場的成員排在後台最後
                line = self._label(state, action)
                new_uid = next((member.uid for member in state.players[self.p].holomems() if member.uid not in old_uids and member.uid not in back
                                and member.uid not in placed and state.card_number[member.stack[0]] == args[0]), None)
                if new_uid is not None:
                    placed.add(new_uid)
                    back.append(new_uid)
                    top_numbers[new_uid] = args[0]
                    renumber()
            elif kind == "arts" and who(args[0]):
                line = f"{who(args[0])}攻擊{who(args[2]) or '對手'}" if len(args) > 2 else f"用{who(args[0])}的藝能攻擊"
            else:
                line = self._label(state, action)
            if step_index:
                lines.append(line)
        return lines

    def _label(self, state, action) -> str | None:
        """動作的簡短說明。成員的名字看選擇當時的場面，之後才上場的看模擬結束時的。"""
        def who(uid):
            for seen_state in (self.start, state):
                try:
                    return title(seen_state.card_number[seen_state.find_holomem(uid)[2].top])
                except KeyError:
                    pass
            return None

        kind, args = action.kind, action.args
        if kind in ("place", "bloom", "support"):
            return {"place": "讓{}上場", "bloom": "Bloom 成{}", "support": "用{}"}[kind].format(title(args[0]))
        if kind == "oshi_skill":
            return "用 SP 推し技能" if args[0] == "sp" else "用推し技能"
        if kind in ("collab", "baton", "arts"):
            name = who(args[0])
            return name and {"collab": "讓{}聯動", "baton": "交棒給{}", "arts": "用{}的藝能攻擊"}[kind].format(name)
        return None
