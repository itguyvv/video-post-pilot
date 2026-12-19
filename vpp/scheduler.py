"""Durable, revision-bound scheduled submissions for installed recipes."""

import hashlib
import json
import threading
import time
from datetime import datetime

from . import core as c
from . import engine, recipe

GRACE = 900


def fingerprint(job, spec):
    data = json.dumps(
        [job["target"], job["body"], job["title"], job["sha"], spec], sort_keys=True
    )
    return hashlib.sha256(data.encode()).hexdigest()


def plan(id, rev, when):
    instant = datetime.fromisoformat(when)
    c.require(instant.tzinfo is not None, "Time needs a UTC offset")
    due = instant.timestamp()
    c.require(due > time.time(), "请选择未来时间")
    with c.db() as conn:
        j = c.get(conn, id)
        c.require(
            j.get("rev") == rev and j.get("state") == "reviewed", "必须先完成 AI 审核"
        )
        spec = recipe.load(j)
        c.require(
            spec.get("cover") or spec.get("useDefaultCover") is True, "缺少封面规则"
        )
        j.update(
            due=due,
            approval=fingerprint(j, spec),
            coverHash=c.digest(j["cover"]) if spec.get("cover") else None,
            state="scheduled",
            rev=rev + 1,
            note="已排期 · "
            + instant.astimezone().isoformat(timespec="minutes")
            + " · "
            + spec["visibilityText"],
        )
        return c.save(conn, j)


def cancel(id, rev):
    with c.db() as conn:
        j = c.get(conn, id)
        c.require(
            j.get("rev") == rev and j.get("state") == "scheduled", "任务已启动或已变更"
        )
        j.update(state="reviewed", rev=rev + 1, note="已取消排期")
        for k in ("approval", "due", "coverHash"):
            j.pop(k, None)
        return c.save(conn, j)


def claim(j):
    spec = recipe.load(j)
    c.require(fingerprint(j, spec) == j["approval"], "网页规则变更，请重新审核")
    c.require(c.digest(j["video"]) == j["sha"], "视频已变更")
    if spec.get("cover"):
        c.require(c.digest(j["cover"]) == j["coverHash"], "封面已变更")
    with c.db() as conn:
        current = c.get(conn, j["id"])
        c.require(
            current["state"] == "scheduled" and current["rev"] == j["rev"], "排期已变更"
        )
        c.require(j["due"] <= time.time() <= j["due"] + GRACE, "已错过执行窗口")
        c.require(
            any(
                p["id"] == j["profile"] and j["target"] in p["targets"]
                for p in c.get(conn)["profiles"]
            ),
            "账号或组合发生变化",
        )
        for other in c.jobs(conn):
            if c.identity(other)[1:] != c.identity(j)[1:]:
                continue
            if other["state"] in ("unknown", "handoff"):
                raise ValueError("该账号有提交结果待确认")
            if other["state"] == "running":
                return None
        current.update(rev=j["rev"] + 1, state="running", note="正在执行定时任务")
        return c.save(conn, current), spec


def tick():
    with c.db() as conn:
        batch = [
            j
            for j in c.jobs(conn)
            if j["state"] == "scheduled" and j["due"] <= time.time()
        ]
    for j in sorted(batch, key=lambda j: j["due"]):
        try:
            pair = claim(j)
        except Exception as err:
            try:
                c.change(j["id"], j["rev"], "blocked", note=str(err))
            except ValueError:
                pass  # Another worker already claimed or cancelled it.
            continue
        if pair:
            job, spec = pair
            try:
                engine.worker(job, spec=spec)
            except Exception as err:
                try:
                    c.change(job["id"], job["rev"], "unknown", note=type(err).__name__)
                except ValueError:
                    pass


def listen(stop=None):
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            tick()
        except Exception as err:
            print("Scheduler:", type(err).__name__, flush=True)
        stop.wait(5)
