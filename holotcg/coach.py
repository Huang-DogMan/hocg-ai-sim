"""出牌網路當 AI：替每個選項估勝率（對打時的提示和覆盤用）。

做法：依選擇的人看得到的資訊猜很多種可能的完整場面，每個選項都由網路替雙方打下去：
- 打到這個回合結束，再用網路估的勝率（evaluate）；
- 或一直打到分出勝負（to_end=True，覆盤用來確認失誤）。
網路接手時可能忘了做後面該做的事，所以 advise 會讓比較差的選項再照推薦的步驟試一次（plans）。
猜牌用 guess_deck=True：實戰不知道對手的牌組，只能從對手的推し和已經公開的卡去猜。
所有場面同時進行、疊成一批給網路算，比一場一場算快很多。
"""

from __future__ import annotations

import random
from collections import Counter

import numpy as np

from .engine import apply
from .outcome import score
from .play import MAX_TURNS
from .policy import SLOW_DOT, PolicyNet, encode, pack, pick
from .state import GameState
from .view import observe

MAX_STEPS = 5000  # 防呆
WIDTH = 256  # 一批最多幾個場面
BATCH = 64 if SLOW_DOT else WIDTH  # 瀏覽器裡一批太大反而慢。分幾批答案都一樣
WANDER = 2.0  # 找致勝走法時有多敢試（1 是照網路自己的機率）
TRIES = 96  # 找致勝走法時亂走幾次


def _forward(net: PolicyNet, states: list[GameState], wander: tuple | None = None):
    """wander=(玩家, {id(場面): numpy 亂數})：那位玩家不固定選最想選的，依機率抽，而且比平常更常抽到不想選的（找致勝走法用）。"""
    inputs = pack([encode(observe(sim_state, sim_state.pending.player, log=False)) for sim_state in states])
    logits, win_rates = net.forward(inputs)
    if wander:
        player, rngs = wander
        noise = np.concatenate([rngs[id(sim_state)].gumbel(size=count) for sim_state, count in zip(states, inputs["s_o"])])
        is_players_option = np.repeat([sim_state.pending.player == player for sim_state in states], inputs["s_o"])
        logits = np.where(is_players_option, logits / WANDER + noise, logits)
    return pick(logits, inputs["s_o"]), win_rates


def _planned(state: GameState, plan: list | None) -> int | None:
    """計畫裡最前面、現在做得到的那一步是第幾個選項，並從計畫拿掉；沒有就是 None。"""
    for step_index, (kind, action) in enumerate(plan or ()):
        if kind == state.pending.kind and action in state.pending.options:
            del plan[step_index]
            return state.pending.options.index(action)
    return None


def common_path(paths: list[list], share: float = 0.3) -> list:
    """很多次模擬裡最常見的走法：每一步都從前面都照走的模擬裡挑最常見的，不到 share 就停。
    用共同的走法、不用單一次模擬的，才不會用到那次猜牌才知道的事。"""
    common, matching = [], paths
    while next_steps := Counter(path[len(common)] for path in matching if len(path) > len(common)):
        step, count = next_steps.most_common(1)[0]
        if count / len(paths) < share:
            break
        matching = [path for path in matching if len(path) > len(common) and path[len(common)] == step]
        common.append(step)
    return common


def play_on(net: PolicyNet, states: list[GameState], to_end: bool = False, note=None, plans: dict | None = None,
            wander: tuple | None = None) -> None:
    """note(場面, 動作)：每次做選擇之前呼叫。
    plans：{id(場面): (玩家, [(選擇的種類, 動作), ...])}，那位玩家這個回合先照計畫走，做不到的步驟跳過，走完再由網路接手。
    雙方都由網路選最想選的，打到各自的回合結束（下一回合翻開的吶喊也送完）或分出勝負。會直接修改 states。"""
    start_turns = {id(sim_state): sim_state.turn for sim_state in states}

    def going(sim_state):
        if sim_state.over or sim_state.turn > MAX_TURNS:
            return False
        return to_end or sim_state.turn == start_turns[id(sim_state)] or sim_state.pending.kind == "send_cheer"

    active = [sim_state for sim_state in states if going(sim_state)]
    for _ in range(MAX_STEPS):
        if not active:
            return
        choices, _ = _forward(net, active, wander)
        for sim_state, choice in zip(active, choices):
            if (plans and id(sim_state) in plans and sim_state.turn == start_turns[id(sim_state)]
                    and sim_state.pending.player == plans[id(sim_state)][0]):
                planned_choice = _planned(sim_state, plans[id(sim_state)][1])
                choice = choice if planned_choice is None else planned_choice
            option = sim_state.pending.options[int(choice)]
            if note:
                note(sim_state, option)
            apply(sim_state, option)
        active = [sim_state for sim_state in active if going(sim_state)]
    raise RuntimeError("模擬停不下來")


def values(net: PolicyNet, states: list[GameState], player: int) -> list[float]:
    """每個場面 player 的勝率。輪到對手選的場面，用對手的角度估再倒過來（猜了很多種手牌，平均起來就是 player 的勝率）。"""
    win_rates = [score(sim_state, player) if sim_state.over or sim_state.turn > MAX_TURNS else None for sim_state in states]
    unfinished = [state_index for state_index, win_rate in enumerate(win_rates) if win_rate is None]
    if unfinished:
        _, net_win_rates = _forward(net, [states[state_index] for state_index in unfinished])
        for state_index, win_rate in zip(unfinished, net_win_rates):
            win_rates[state_index] = float(win_rate if states[state_index].pending.player == player else 1 - win_rate)
    return win_rates


def evaluate(net: PolicyNet, sampler, player: int, options: list, samples_per_option: int, seed: int, to_end: bool = False,
             on_end=None, plans: list | None = None, paths: list | None = None, share: tuple | None = None) -> list[list[float]]:
    """每個選項各猜 samples_per_option 次的勝率。每個選項用同一串猜牌和亂數，比較才公平。
    on_end(選項, 場面)：每次模擬結束時呼叫。
    plans[選項]：選了之後先照這串步驟走（play_on）；None 是全部由網路走。
    paths：每次模擬會放進一筆 (選項, player 這回合主要步驟做的事)，格式和計畫相同，選項本身在最前面。
    share=(k, n)：只算第 k、k+n、k+2n…個模擬，猜牌和亂數不變；n 份用 parallel.merge 合起來就是全部。"""
    rng = random.Random(seed)
    jobs = []
    for sample_index in range(samples_per_option):
        guessed_state, sim_seed = sampler(rng), rng.getrandbits(64)
        for option_index, option in enumerate(options):
            if share and (sample_index * len(options) + option_index) % share[1] != share[0]:
                continue
            sim_state = guessed_state.copy()
            sim_state.rng = random.Random(sim_seed)
            jobs.append((option_index, option, sim_state))
    win_rates: list[list[float]] = [[] for _ in options]
    for batch_start in range(0, len(jobs), BATCH):
        batch = jobs[batch_start:batch_start + BATCH]
        sim_states = [sim_state for _, _, sim_state in batch]
        note = None
        if paths is not None:
            done_steps = {id(sim_state): (sim_state.turn, [(sim_state.pending.kind, option)]) for _, option, sim_state in batch}

            def note(sim_state, option):
                start_turn, path = done_steps[id(sim_state)]
                if sim_state.pending.player == player and sim_state.turn == start_turn:
                    path.append((sim_state.pending.kind, option))
        _start_and_play(net, batch, to_end, note, plans and [plans[option_index] for option_index, _, _ in batch])
        if paths is not None:
            paths += [(option_index, _main_part(done_steps[id(sim_state)][1])) for option_index, _, sim_state in batch]
        for (option_index, _, _), win_rate in zip(batch, values(net, sim_states, player)):
            win_rates[option_index].append(win_rate)
        if on_end:
            for option_index, _, sim_state in batch:
                on_end(option_index, sim_state)
    return win_rates


def near_end(state: GameState, player: int) -> bool:
    """player 的回合，而且對手快輸了（生命 3 以下，或舞台只剩 2 人以下）：這回合可能就能贏（1.2.2）。"""
    opponent = state.players[1 - player]
    return state.turn_player == player and (len(opponent.life) <= 3 or len(opponent.holomems()) <= 2)


def find_win(net: PolicyNet, state: GameState, sampler, player: int, seed: int) -> list | None:
    """找這回合就能贏的走法：[(選擇的種類, 動作), ...]，第一個是眼前的選項；沒找到是 None。
    網路每次只選最想選的，常漏掉要連續做好幾步才會贏的組合（驗收時，幾乎必勝的回合漏掉 20%）。
    所以讓 player 亂一點走 TRIES 次（winning_paths），把會贏的走法（candidates）各拿到幾個重新猜牌的場面照著走（check_args），
    留平均勝率最高的（best_path），才不會用到某一次猜牌才知道的事。瀏覽器版把前後兩段都分給幾個 Worker（parallel.finish）。"""
    paths = candidates(winning_paths(net, state, sampler, player, seed))
    if not paths:
        return None
    options, samples_per_path, check_seed, plans = check_args(paths, seed)
    return best_path(paths, evaluate(net, sampler, player, options, samples_per_path, check_seed, plans=plans))


def winning_paths(net: PolicyNet, state: GameState, sampler, player: int, seed: int, share: tuple = (0, 1)) -> list[tuple]:
    """player 亂一點走，這回合就贏的那幾次各走了什麼。share=(k, n)：只走第 k、k+n、k+2n…次。
    每次的猜牌和亂數只看是第幾次，所以分幾份走出來的都一樣。"""
    rng = random.Random(seed)
    seeds = [rng.getrandbits(64) for _ in range(TRIES)][share[0]::share[1]]
    sim_states = [sampler(random.Random(sim_seed)) for sim_seed in seeds]
    rngs = {id(sim_state): np.random.default_rng(sim_seed) for sim_state, sim_seed in zip(sim_states, seeds)}
    paths: dict[int, list] = {id(sim_state): [] for sim_state in sim_states}

    def note(sim_state, option):
        if sim_state.pending.player == player and sim_state.turn == state.turn:
            paths[id(sim_state)].append((sim_state.pending.kind, option))
    for batch_start in range(0, len(sim_states), BATCH):
        play_on(net, sim_states[batch_start:batch_start + BATCH], note=note, wander=(player, rngs))
    return [tuple(paths[id(sim_state)]) for sim_state in sim_states
            if sim_state.over and sim_state.turn == state.turn and sim_state.result and tuple(sim_state.result) == ("win", player)]


def candidates(paths: list[tuple], keep: int = 8) -> list[tuple]:
    """要驗證的走法：不重複，步驟少的先，最多 keep 種。"""
    return sorted(set(paths), key=lambda path: (len(path), repr(path)))[:keep]


def check_args(paths: list[tuple], seed: int) -> tuple[list, int, int, list]:
    """驗證這些走法時給 evaluate 的 (options, samples_per_option, seed, plans)。"""
    return [path[0][1] for path in paths], 16, seed + 1, [list(path[1:]) for path in paths]


def best_path(paths: list[tuple], win_rates: list[list[float]]) -> list:
    """驗證完勝率最高的走法（同分取前面的）。"""
    return list(paths[max(range(len(paths)), key=lambda path_index: sum(win_rates[path_index]))])


def _main_part(path: list) -> list:
    """結束主要步驟之前做的事。"""
    end = next((step_index for step_index, (_, option) in enumerate(path) if option.kind in ("end_main", "arts", "end_performance")), len(path))
    return path[:end]


def _start_and_play(net: PolicyNet, batch: list, to_end: bool, note=None, plans: list | None = None) -> None:
    """先做選項本身，再打下去。選項做完就換回合的（例如結束表演），不用再打一整個回合。"""
    same_turn, turn_passed = [], []
    plans_by_state = {id(sim_state): (sim_state.pending.player, list(plan)) for (_, _, sim_state), plan in zip(batch, plans or ()) if plan}
    for _, option, sim_state in batch:
        start_turn = sim_state.turn
        apply(sim_state, option)
        (same_turn if to_end or sim_state.over or sim_state.turn == start_turn else turn_passed).append(sim_state)
    play_on(net, same_turn, to_end, note, plans_by_state)
    sending_cheer = [sim_state for sim_state in turn_passed if not sim_state.over and sim_state.pending.kind == "send_cheer"]
    while sending_cheer:
        choices, _ = _forward(net, sending_cheer)
        for sim_state, choice in zip(sending_cheer, choices):
            apply(sim_state, sim_state.pending.options[int(choice)])
        sending_cheer = [sim_state for sim_state in sending_cheer if not sim_state.over and sim_state.pending.kind == "send_cheer"]


def _tally(state: GameState, player: int) -> list[int]:
    me, opponent = state.players[player], state.players[1 - player]
    stage = [member for member in (me.center, me.collab, *me.back) if member]
    return [-len(opponent.life), -len(me.life), len(me.hand), len(stage),
            sum(state.card_number[card_id].startswith("hY") for member in stage for card_id in member.attached)]


TALLY = ("took", "lost", "hand", "stage", "cheer")


ACTS = {"arts": "用{}出招", "collab": "讓{}聯動", "bloom": " Bloom 成{}", "place": "讓{}上場", "support": "使用{}",
        "oshi_skill": "用推し技能", "baton": "交棒給{}"}


def _action_text(state: GameState, action) -> str | None:
    """自己的一個動作，寫出是哪張卡（做之前的場面）。吶喊、效果裡選的卡不寫。"""
    from .advice import title
    if action.kind not in ACTS or state.pending.kind not in ("main", "performance"):
        return None
    if action.kind == "oshi_skill":
        return "用 SP 推し技能" if action.args[0] == "sp" else ACTS[action.kind]
    target = action.args[0]  # 卡號，或舞台上成員的 uid
    return ACTS[action.kind].format(title(target if isinstance(target, str) else state.card_number[state.find_holomem(target)[2].top]))


def _stage_names(state: GameState, player: int) -> dict[int, str]:
    """選擇當時雙方舞台上的每一位：{uid: 位置和名字}。"""
    from .advice import title
    return {member.uid: f"{who}{position}的{title(state.card_number[member.top])}" for who, player_state in (("你", state.players[player]), ("對手", state.players[1 - player]))
            for position, member in (("中心", player_state.center), ("聯動", player_state.collab), *(("後台", member) for member in player_state.back)) if member}


WON = ("你贏了", "對手贏了")


def _events(sides: tuple, seen: dict, stage: dict[int, str], skip: set, player: int) -> list[list]:
    """兩邊發生的比例差很多的事：[[說明, 選 a 的比例, 選 b 的比例], ...]。結果（分出勝負在最前，再來是離場、出招）最多三項，其他動作最多兩項。"""
    side_events = []  # 選 a、選 b 各一份：每次模擬發生的事
    for side in sides:
        sim_events = []
        for _, sim_state in side:
            still_on_stage = {member.uid for player_state in sim_state.players for member in player_state.holomems()}
            events = {(0, f"{name}離場") for uid, name in stage.items() if uid not in still_on_stage} | (seen[id(sim_state)] - skip)
            if sim_state.result and sim_state.result[0] == "win":
                events.add((0, WON[sim_state.result[1] != player]))
            sim_events.append(events)
        side_events.append(sim_events)
    found = []
    for event in sorted(set().union(*side_events[0], *side_events[1])):
        happened_a, happened_b = (np.array([event in events for events in sim_events], float) for sim_events in side_events)
        diff = happened_a - happened_b
        if abs(diff.mean()) >= 0.2 and abs(diff.mean()) > 3 * diff.std() / len(diff) ** 0.5:  # 一次比很多項，標準訂得比 95% 嚴
            found.append((event[0], event[1] not in WON, -abs(diff.mean()), event[1], round(float(happened_a.mean()), 2), round(float(happened_b.mean()), 2)))
    found.sort()
    return [[text, rate_a, rate_b] for group, limit in ((0, 3), (1, 2)) for *_, text, rate_a, rate_b in [row for row in found if row[0] == group][:limit]]


def compare(net: PolicyNet, sampler, player: int, option_a, option_b, games: int, seed: int, plans: tuple = (None, None)) -> dict:
    """選 a（option_a）和選 b（option_b），打到自己的下個回合結束，結果差在哪（覆盤用）。兩邊用同一串猜牌和亂數。
    took、lost 是這段時間拿到、被拿的生命；hand、stage、cheer 是最後的手牌、舞台成員、舞台上的吶喊張數。
    每項是 [選 a 的平均, 選 b 的平均, 差距超過誤差（約 95%）]。這是量出來的差別，不是網路的理由。
    plans 是選 a、選 b 之後先照著走的步驟（evaluate）。
    events 是發生的比例差很多的事（_events）；a、b 這一步本身不列。"""
    rng, sides = random.Random(seed), ([], [])
    for _ in range(games):
        guessed_state, sim_seed = sampler(rng), rng.getrandbits(64)
        for side, option in zip(sides, (option_a, option_b)):
            sim_state = guessed_state.copy()
            sim_state.rng = random.Random(sim_seed)
            side.append((option, sim_state))
    first_state = sides[0][0][1]
    start_tally, stage, start_turn = _tally(first_state, player), _stage_names(first_state, player), first_state.turn
    skip = {(group, f"這回合{_action_text(first_state, option)}") for option in (option_a, option_b) for group in (0, 1)}
    seen = {id(sim_state): set() for side in sides for _, sim_state in side}

    def note(sim_state, option):
        if sim_state.pending.player == player and (text := _action_text(sim_state, option)):
            seen[id(sim_state)].add((0 if option.kind == "arts" else 1, ("這回合" if sim_state.turn == start_turn else "下個回合") + text))

    jobs = [(sample_index, option, sim_state) for side in sides for sample_index, (option, sim_state) in enumerate(side)]
    for batch_start in range(0, len(jobs), BATCH):
        batch = jobs[batch_start:batch_start + BATCH]
        _start_and_play(net, batch, False, note, [plans[job_index // games] for job_index in range(batch_start, batch_start + len(batch))])
        for _ in range(2):  # 對手的回合、自己的下個回合
            play_on(net, [sim_state for _, _, sim_state in batch if not sim_state.over], note=note)
    tally_a, tally_b = (np.array([_tally(sim_state, player) for _, sim_state in side], float) for side in sides)
    diff = tally_a - tally_b
    significant = np.abs(diff.mean(0)) > 1.96 * diff.std(0) / games ** 0.5
    baseline = np.array([start_tally[0], start_tally[1], 0, 0, 0])  # 生命看變化，其他看最後的張數
    return {**{key: [round(float(mean_a), 2), round(float(mean_b), 2), bool(is_significant)]
               for key, mean_a, mean_b, is_significant in zip(TALLY, (tally_a - baseline).mean(0), (tally_b - baseline).mean(0), significant)},
            "events": _events(sides, seen, stage, skip, player)}
