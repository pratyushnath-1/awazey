"""Uses tools through the running app, with small inputs. Run: python tests/tools.py noise upscale translate writer design voices hindi"""
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np

import engine
import media

APP = f"http://127.0.0.1:{os.environ.get('PORT', '7860')}"
work = Path(tempfile.mkdtemp())
TEAM = {json.loads(p.read_text("utf-8"))["name"]: p.parent for p in (ROOT / "voices").glob("*/voice.json")}


def ask(path, body=None, kind="application/json"):
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(APP + path, data, {"Origin": APP, "Content-Type": kind}), timeout=3000))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read().decode('utf-8', 'replace')[:300]}")


def send(path, file, **fields):
    edge = "awazeytools"
    form = "".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    form += f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
    return finish(ask(path, form.encode() + file.read_bytes() + f"\r\n--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"))


def finish(job):
    while (now := ask(f"/api/jobs/{job['job']}"))["state"] == "running":
        time.sleep(0.5)
    if now["state"] != "done":
        raise RuntimeError(now["error"])
    return now["result"]


def noise():
    sound = media.read_audio(TEAM["Tony"] / "sample.wav")[:5 * engine.RATE]
    engine.write_wav(work / "noisy.wav", sound + np.random.default_rng(0).normal(0, .02, len(sound)).astype(np.float32))
    for better in ("false", "true"):
        made = send("/api/projects", work / "noisy.wav", kind="clean", enhance=better)
        assert made["id"]


def upscale():
    cv2.imwrite(str(work / "small.jpg"), cv2.resize(cv2.imread(str(ROOT / "styles" / "clean.jpg")), (144, 256), interpolation=cv2.INTER_AREA))
    for mode in ("faithful", "detail"):
        began = time.time()
        made = send("/api/images", work / "small.jpg", mode=mode, size=512)
        assert max(made["to"]) == 512, made
        print(f"       {mode}: {time.time() - began:.0f} s for {made['from']} to {made['to']}", flush=True)


def translate():
    made = send("/api/projects", TEAM["Tony"] / "sample.wav", kind="dub", target="hindi")
    print("      ", " ".join(s.get("translation") or "" for s in made["segments"]))
    assert any(s.get("translation") for s in made["segments"]), made


def writer():
    print("      ", ask("/api/enhance", {"kind": "design", "text": "old wise storyteller"})["text"])


def design():
    made = finish(ask("/api/designs", {"about": "A calm Indian man with a deep warm voice", "text": "Hello, and welcome. I am glad you are here today. Let me tell you a short story."}))
    assert made


def voices():
    for voice in ("ryan", TEAM["Tony"].name):
        made = ask("/api/speak", {"text": "Hello, welcome home.", "voice": voice, "language": "english", "model": "qwen"})
        print("      ", {k: made[k] for k in ("id", "seconds", "took") if k in made}, flush=True)


def hindi():
    made = ask("/api/speak", {"text": "नमस्ते, आपका घर तैयार है।", "voice": TEAM["Dishika"].name, "language": "auto"})
    print("      ", {k: made[k] for k in ("id", "seconds", "took") if k in made})


failed = False
for name in sys.argv[1:]:
    began = time.time()
    try:
        globals()[name]()
        print(f"ok     {name}, {time.time() - began:.0f} s", flush=True)
    except Exception as e:
        failed = True
        print(f"FAILED {name}, {time.time() - began:.0f} s: {type(e).__name__}: {e}", flush=True)
sys.exit(failed)
