"""覆盤分析：每個選擇的勝率、勝率曲線。

- 選擇的勝率：在某一步，把每個選項都試一次，之後雙方由 AI（出牌網路）接手，各模擬 N 場。猜牌不用對手的牌組。
  猜牌依「做選擇的那位玩家」看得到的資訊，所以就是當下那位玩家能算出來的勝率。
  改選別的選項會怎樣（假設分析），看同一張表的其他列即可。
- 推薦：人和 AI 的對局，另外附上對打時畫面提示的推薦（數字和當時一樣）和接下來的順序；
  選得比推薦差時，附上兩種選法接下來的結果差在哪（diff，coach.compare）。
  自己選的那一步，也照自己這回合實際的打法估（advise 的 own）；還是比較差的，多打幾場到分出勝負複查（check）。
- 勝率曲線：每一步 P1 的勝率，雙方打完這回合、再多打 AHEAD 回合才由 AI 估。只打到這回合結束的話，
  還沒算到對手的反擊，一換回合就大跌。所以和選項表的「勝率」不是同一個數字。

沒有 AI（models/policy.npz）時不能分析。這些勝率都是「由 AI 接手打下去」的勝率，附 95% 信賴區間，不是絕對正解。
"""

from __future__ import annotations

import random

from statistics import fmean, pstdev

from .advice import Job, advise, coach, finish, plans_of, step_done
from .coach import compare, evaluate, find_win, near_end, play_on, values
from .determinize import determinize
from .engine import apply, recorded_action, resign, start_of
from .outcome import NOT_ANALYZED, wilson
from .replay_view import SIDES, auto_choice, describe, human_sides
from .state import Action, GameState


def state_at(rec: dict, index: int) -> GameState:
    """紀錄第 index 個選擇之前的場面（第 0 格是開局）。"""
    state = start_of(rec)
    for player, action in rec["actions"][:index]:
        apply(state, Action.from_json(action))
    if index == len(rec["actions"]) and rec.get("resigned") is not None:
        resign(state, rec["resigned"])
    return state


def chosen_at(rec: dict, index: int, state: GameState) -> list | None:
    """第 index 步實際選的動作（舊紀錄換成現在的名字，才對得上選項）。state 是那一步之前的場面。"""
    return recorded_action(state, Action.from_json(rec["actions"][index][1])).to_json() if index < len(rec["actions"]) else None


def worth_analyzing(state: GameState) -> bool:
    decision = state.pending
    return decision is not None and decision.kind not in NOT_ANALYZED and len(decision.options) > 1 and auto_choice(state) is None  # 不必問人的不分析


def analyze_decision(state: GameState, rollouts: int, seed: int = 0, sides=SIDES, plans: list | None = None) -> list[dict]:
    """眼前這個選擇的每個選項：AI 替雙方打到分出勝負，模擬 rollouts 場的勝率與 95% 信賴區間（對做選擇的玩家）。"""
    player = state.pending.player
    options = list(state.pending.options)
    win_rates = evaluate(coach(), lambda rng: determinize(state, player, rng, guess_deck=True), player, options, rollouts, seed, to_end=True,
                         plans=plans)
    stats = [[sum(option_rates), len(option_rates)] for option_rates in win_rates]
    rows = []
    for option, (wins, games) in zip(options, stats):
        low, high = wilson(wins, games)
        rows.append({"action": option.to_json(), "text": describe(state, player, option, sides), "wins": wins, "n": games,
                     "rate": wins / games if games else 0.0, "lo": low, "hi": high})
    return rows


RECHECK = 5  # 選得比推薦差時，複查的場數是一般選項的幾倍（32 → 160 場）


def own_line(rec: dict, index: int, state: GameState) -> list:
    """第 index 步起，做選擇的那個人這回合實際的打法：[(選擇的種類, 動作), ...]，第一個是第 index 步選的。"""
    replay_state, player, line = state.copy(), state.pending.player, []
    for actor, action in rec["actions"][index:]:
        if replay_state.over or replay_state.turn != state.turn:
            break
        action = Action.from_json(action)
        if actor == player:
            line.append((replay_state.pending.kind, recorded_action(replay_state, action)))
        apply(replay_state, action)
    return line


def recheck(state: GameState, player: int, best: int, mine: int, games: int, seed: int, plans: list, own: list | None) -> dict:
    """推薦的和自己選的各打 games 場到分出勝負：worse 是自己選的真的比較差（少 5 個百分點以上，而且超過約 95% 的誤差）。
    自己選的有兩種打法（網路接手、照實際的打法），有一種不比較差就不算差。"""
    return finish(recheck_steps(state, player, best, mine, games, seed, plans, own))


def recheck_steps(state: GameState, player: int, best: int, mine: int, games: int, seed: int, plans: list, own: list | None):
    """recheck 的內容，模擬交給外面算（advice.finish 或 parallel.finish）。"""
    options = state.pending.options
    own_plans = [plans[mine]] + ([own[1:]] if own and len(own) > 1 else [])
    best_rates, *own_rates = yield Job("evaluate", state, player, seed, [options[best]] + [options[mine]] * len(own_plans), games, {"to_end": True, "plans": [plans[best], *own_plans]})

    def worse(rates):
        gaps = [best_rate - rate for best_rate, rate in zip(best_rates, rates)]
        return fmean(gaps) >= max(0.05, 1.96 * pstdev(gaps) / games ** 0.5)
    return {"i": mine, "n": games, "worse": all(worse(rates) for rates in own_rates)}


def win_known(rec: dict, index: int, state: GameState, me: int) -> list | None:
    """算第 index 步的提示時，這回合稍早找到、還沒做的致勝走法。對打時算過提示的照紀錄（數字才會一樣）；
    沒算過的（模擬賽、關掉提示）從這回合第一個主要步驟的選擇找，再扣掉之後做過的。"""
    if not near_end(state, me):
        return None
    if str(index) in rec.get("wins", {}):
        return [(kind, Action.from_json(raw_action)) for kind, raw_action in rec["wins"][str(index)]]
    replay_state, win = start_of(rec), None
    for action_index, (player, action) in enumerate(rec["actions"][:index]):
        if win is None and replay_state.turn == state.turn and player == me and replay_state.pending.kind == "main" and near_end(replay_state, me):
            search_state = replay_state.copy()
            win = find_win(coach(), search_state, lambda rng: determinize(search_state, me, rng, guess_deck=True), me, rec["seed"] * 1000 + action_index + 1) or []
        action = Action.from_json(action)
        if win and player == me:
            win = step_done(win, replay_state.pending.kind, action)
        apply(replay_state, action)
    return win


AHEAD = 2  # 勝率曲線：這回合打完後，再多打幾回合才估


def model_value(state: GameState, me: int, seed: int = 0, samples: int = 32) -> dict:
    """AI 估的 P1（玩家 0）勝率：雙方打完這回合，再多打 AHEAD 回合才估（從 me 的角度）。
    猜牌用旁觀者的（雙方手牌照實，只重發沒人看得到的牌）：輪到對手選時，選項是對手真正的手牌。"""
    if state.over:
        result = state.result
        win_rate = 0.5 if result[0] == "draw" else (1.0 if result[1] == 0 else 0.0)
        return {"rate": win_rate, "lo": win_rate, "hi": win_rate, "n": 0}
    rng = random.Random(seed)
    states = [determinize(state, None, rng) for _ in range(samples)]
    for sim_state in states:
        sim_state.rng = random.Random(rng.getrandbits(64))
    for _ in range(1 + AHEAD):
        play_on(coach(), [sim_state for sim_state in states if not sim_state.over])
    win_rates = values(coach(), states, me)
    win_rate, margin = fmean(win_rates), 1.96 * pstdev(win_rates) / len(win_rates) ** 0.5
    if me == 1:
        win_rate = 1 - win_rate
    return {"rate": win_rate, "lo": max(0.0, win_rate - margin), "hi": min(1.0, win_rate + margin), "n": samples, "model": True}


def analyze_frame(rec: dict, index: int, decision_rollouts: int, curve_rollouts: int, players, seed: int = 0, quick: bool = False) -> dict:
    """第 index 格的分析（給平行處理用）：勝率曲線上的一點，以及（如果值得）這一步的選項勝率。
    quick（瀏覽器版）：有提示的選擇不把每個選項打到分出勝負，省約 64% 的計算。那只用來標「沒選的選項」旁邊的「?」；自己選的有 recheck，
    那個最花時間，不在這裡算：放在 todo，給外面分給幾個 Worker（recheck_steps 的參數）。"""
    state = state_at(rec, index)
    frame = {"i": index}
    me = rec.get("human_seat")
    if curve_rollouts:
        frame["value"] = model_value(state, me or 0, rec["seed"] * 1000 + index, curve_rollouts)
    if decision_rollouts and worth_analyzing(state) and state.pending.player in players:
        advice, option_count = {}, len(state.pending.options)
        frame["chosen"] = chosen_at(rec, index, state)
        first_choice = next((pick["first"] for pick in rec.get("first_picks", ()) if pick["n"] == index), None)
        if first_choice is not None and first_choice != frame["chosen"]:  # 先想再看：看了答案才改的，覆盤看原本選的
            frame["chosen"], frame["played"] = first_choice, frame["chosen"]
        own = own_line(rec, index, state) if state.pending.player == me and "played" not in frame and index < len(rec["actions"]) else None  # 改選過的，後面不是照原本選的打
        if state.pending.player == me:
            # 種子和 HumanGame.advise 相同：除了自己選的那個，數字和對打時一樣
            frame["advice"] = advice = advise(state, me, rec["seed"] * 1000 + index, reasons=True, win=win_known(rec, index, state, me), own=own)
        sides = SIDES if me is None else human_sides(me)
        if quick and advice:
            frame["options"] = [{"action": option.to_json(), "text": describe(state, me, option, sides), "wins": 0, "n": 0, "rate": rate, "lo": rate, "hi": rate}
                                for option, rate in zip(state.pending.options, advice["rates"])]
        else:
            frame["options"] = analyze_decision(state, decision_rollouts, seed + 7919 * index, sides, plans_of(advice, option_count))
        frame["player"] = state.pending.player
        if state.pending.player == me:
            mine = next((option_index for option_index, row in enumerate(frame["options"]) if row["action"] == frame["chosen"]), None)
            if mine is not None and not advice["close"][mine]:
                recheck_args = (state, me, advice["best"], mine, RECHECK * decision_rollouts, seed + 7919 * index + 1, plans_of(advice, option_count), own)
                if quick:
                    frame["todo"] = recheck_args
                else:
                    frame["check"] = recheck(*recheck_args)
            if mine is not None and not advice["close"][mine] and state.turn_player == me:
                options = state.pending.options
                frame["diff"] = compare(coach(), lambda rng: determinize(state, me, rng, guess_deck=True), me, options[advice["best"]], options[mine],
                                        128, rec["seed"] * 1000 + index, tuple(plans_of(advice, option_count)[option_index] for option_index in (advice["best"], mine)))
        frame["kind"] = state.pending.kind
    return frame


def analyze_record(rec: dict, decision_rollouts: int = 32, curve_rollouts: int = 48, players=(0, 1),
                   jobs: int = 1, seed: int = 0, progress=None) -> dict:
    """整場的分析。回傳 {"curve": [[i, rate, lo, hi], ...], "decisions": {i: {...}}}。"""
    frame_count = len(rec["actions"]) + 1
    tasks = [(rec, index, decision_rollouts, curve_rollouts, tuple(players), seed) for index in range(frame_count)]
    if jobs > 1:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(jobs) as executor:
            results = []
            for task_index, result in enumerate(executor.map(_frame_task, tasks, chunksize=1)):
                results.append(result)
                if progress:
                    progress(task_index + 1, frame_count)
    else:
        results = []
        for task_index, task in enumerate(tasks):
            results.append(_frame_task(task))
            if progress:
                progress(task_index + 1, frame_count)
    return assemble(results, decision_rollouts, curve_rollouts)


def assemble(results: list[dict], decision_rollouts: int, curve_rollouts: int) -> dict:
    """把每一格（analyze_frame，照順序）合成整場的分析。"""
    curve = [[frame["i"], frame["value"]["rate"], frame["value"]["lo"], frame["value"]["hi"]] for frame in results if "value" in frame]
    decisions = {}
    for frame in results:
        if "options" in frame:
            decisions[str(frame["i"])] = {"player": frame["player"], "kind": frame["kind"], "options": frame["options"],
                                          "chosen": frame["chosen"], "advice": frame.get("advice"), "diff": frame.get("diff"), "check": frame.get("check"),
                                          **({"played": frame["played"]} if "played" in frame else {})}
    return {"decision_rollouts": decision_rollouts, "curve_rollouts": curve_rollouts,
            "curve_model": True, "curve_ahead": AHEAD, "curve": curve, "decisions": decisions}


def _frame_task(args):
    return analyze_frame(*args)
