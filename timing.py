"""Guesses how long a job will take, and learns this Mac's real speed from every job that finishes."""
import json
import time

import engine

FILE = engine.DATA / "timings.json"
# Seconds of work per unit, measured on an M3 Pro. Units are listed in plan().
RATES = {"speech:" + engine.SPEECH: 0.55, "speech:" + engine.CLONE: 0.6, "speech:" + engine.HINDI: 0.8, "acted": 1.6, "directed": 1.1,
         "sound": 0.06, "music": 0.04, "design": 0.6, "sample": 1.0, "transcript": 0.15, "dub_start": 0.3,
         "translate": 0.5, "dub": 1.0, "clean": 0.3, "video": 0.5, "video_into": 0.9, "video_make": 0.35, "image:faithful": 1.0, "image:detail": 12.0, "draw": 14.0, "script": 0.05, "script_change": 0.03}
LOAD = 3.0
current: dict = {}


def known() -> dict:
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return {}


def plan(key: str, units: float | None, *models: str) -> dict:
    """units: seconds of speech or media, versions for sounds, lines for a translation, tokens for a script, millions of pixels times steps for a drawing. None if not known yet."""
    return {"key": key, "units": units, "models": models}


def expect(p: dict) -> float | None:
    if not p["units"]:
        return None
    seen = known()
    loads = sum(seen.get("load:" + m, LOAD) for m in p["models"] if m != engine.loaded["name"])
    return loads + p["units"] * seen.get(p["key"], RATES[p["key"]])


def begin(p: dict):
    current.clear()
    current.update(p, started=time.time(), total=expect(p))
    engine.loads.clear()


def size(units: float):
    """Called by a job once it has read its file."""
    if current and not current["units"]:
        current["units"] = units
        current["total"] = expect(current)
        if current["total"]:
            current["total"] += time.time() - current["started"]


def again(units: float):
    """Called by a job once it knows that its work is larger or smaller than it looked."""
    if current:
        current["units"] = None
        size(units)


def left() -> int | None:
    """Seconds to go. 0 means it is running late."""
    now = dict(current)
    return max(0, round(now["started"] + now["total"] - time.time())) if now.get("total") else None


def end(finished: bool):
    if finished and current.get("units"):
        seen = known()
        for name, seconds in engine.loads.items():
            seen["load:" + name] = seconds
        rate = max(0.0, time.time() - current["started"] - sum(engine.loads.values())) / current["units"]
        # The first real run replaces the built-in guess. Later ones move it, mostly when they are
        # faster: a slow run is often just a cold start or a busy Mac.
        old = seen.get(current["key"], rate)
        share = 0.8 if rate < old else 0.3
        seen[current["key"]] = round(old + share * (rate - old), 4)
        FILE.write_text(json.dumps(seen))
    current.clear()
