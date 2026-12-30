"""Makes a picture through the running app, stops another one halfway, and checks that nothing keeps running.
Run: python tests/draw.py [file for the picture]. It is slow without a graphics card."""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = f"http://127.0.0.1:{os.environ.get('PORT', '7860')}"
IMAGES = Path(os.environ.get("AWAZEY_DATA", ROOT / "data")) / "images"


def ask(path, body=None):
    call = urllib.request.Request(APP + path, None if body is None else json.dumps(body).encode(), {"Origin": APP, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(call, timeout=60))


def workers() -> int:
    if sys.platform == "win32":
        return subprocess.run(["tasklist", "/FI", "IMAGENAME eq sd-cli.exe"], capture_output=True, text=True).stdout.count("sd-cli.exe")
    return subprocess.run(["pgrep", "-f", "tools/draw.py"], capture_output=True, text=True).stdout.count("\n")


def follow(job, stop_at=None):
    began, seen = time.time(), []
    while (now := ask(f"/api/jobs/{job['job']}"))["state"] == "running":
        said = ask("/api/status")["message"]
        if said and (not seen or seen[-1] != said):
            seen.append(said)
            print(f"  {time.time() - began:5.0f} s  {said}", flush=True)
        if stop_at and stop_at in said:
            ask("/api/stop", {})
            stop_at = None
        time.sleep(0.3)
    return now, seen


assert ask("/api/library")["can_draw"], "the tool is not installed"
before = workers()
folders = set(IMAGES.glob("*"))
print("Stopping a picture halfway")
now, _ = follow(ask("/api/drawings", {"prompt": "A red flower", "shape": "square", "quality": "fast"}), stop_at="Drawing")
assert now["state"] == "failed" and "Stopped" in now["error"], now
time.sleep(2)
assert workers() == before, "the program is still working after Stop"
assert set(IMAGES.glob("*")) == folders, "the stopped picture left a folder behind"
print("Making a picture")
now, seen = follow(ask("/api/drawings", {"prompt": 'नमस्ते. Modern two storey Indian house with a small garden, evening light, board that says "BUILD SMART", 100% real photo', "shape": "square", "quality": "fast"}))
assert now["state"] == "done", now
made = now["result"]
assert made["to"] == [768, 768] and sum("Drawing, step" in s for s in seen) >= 3, (made, seen)
if len(sys.argv) > 1:
    shutil.copy(IMAGES / made["id"] / "after.png", sys.argv[1])
assert sorted(p.name for p in (IMAGES / made["id"]).iterdir()) == ["after.jpg", "after.png", "image.json", "thumb.jpg", "view.jpg"]
assert workers() == before
print(f"Picture made in {made['took']} s")
