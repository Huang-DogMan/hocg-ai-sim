"""把提示的模擬分給幾個 Worker 同時算（瀏覽器版用，web_worker.py）。

每份用同一串猜牌和亂數，只算其中幾個模擬，再照原本的順序合起來，所以分幾份答案都一樣
（分批不同會有小數最後幾位的誤差：完全同分的兩個選擇可能換成另一個）。
"""

from __future__ import annotations

import asyncio
import pickle
from functools import partial

from .advice import Job


def evaluate_share(job: Job, share: tuple) -> tuple[list, list | None]:
    """在 Worker 裡算其中一份：(每個選項的勝率, 走過的步驟)。"""
    paths = [] if job.extra_args.get("paths") is not None else None
    return Job(job.kind, job.state, job.player, job.seed, job.options, job.samples_per_option, {**job.extra_args, "paths": paths, "share": share}).run(), paths


def merge(parts: list, options: int, samples_per_option: int) -> tuple[list, list]:
    """把 evaluate_share 的每一份照模擬的順序合起來。"""
    rate_iters, path_iters = [[iter(rates) for rates in part_rates] for part_rates, _ in parts], [iter(paths or ()) for _, paths in parts]
    win_rates, paths = [[] for _ in range(options)], []
    for job_index in range(options * samples_per_option):
        part_index, option_index = job_index % len(parts), job_index % options
        win_rates[option_index].append(next(rate_iters[part_index][option_index]))
        if parts[part_index][1] is not None:
            paths.append(next(path_iters[part_index]))
    return win_rates, paths


async def finish(steps, run, share_count: int):
    """和 advice.finish 一樣，但每批模擬分成 share_count 份給 run（送出一段 bytes、等 bytes 回來）。不能分的（find_win）交給一個。"""
    async def call(work):
        return pickle.loads(await run(pickle.dumps(work)))

    try:
        job = next(steps)
        while True:
            if job.kind == "evaluate":
                parts = await asyncio.gather(*(call(partial(evaluate_share, job, (part_index, share_count))) for part_index in range(share_count)))
                got, paths = merge(parts, len(job.options), job.samples_per_option)
                if job.extra_args.get("paths") is not None:
                    job.extra_args["paths"] += paths
            else:
                got = await call(job.run)
            job = steps.send(got)
    except StopIteration as stop:
        return stop.value


def work(data: bytes) -> bytes:
    """在 Worker 裡做送來的工作。"""
    return pickle.dumps(pickle.loads(data)())
