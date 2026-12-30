"""Puts subtitles on a Hindi and an English video through the running app, and says how long it took. Run: python tests/film.py"""
import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cv2
import numpy as np

import host

host.ready()
import media

APP = f"http://localhost:{os.environ.get('PORT', '7860')}"
work = Path(tempfile.mkdtemp())


def ask(path, body=None, kind="application/json"):
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    call = urllib.request.Request(APP + path, data, {"Origin": APP, "Content-Type": kind})
    return json.load(urllib.request.urlopen(call, timeout=60))


def finish(job):
    began = time.time()
    while True:
        now = ask(f"/api/jobs/{job['job']}")
        if now["state"] != "running":
            assert now["state"] == "done", now
            return now["result"], round(time.time() - began)
        time.sleep(0.5)


picture = cv2.resize(cv2.imread(str(ROOT / "styles" / "clean.jpg")), (720, 1280))
sheet = []
for name, style in (("Dishika", "highlight"), ("Tony", "cutout")):
    folder = next(p.parent for p in (ROOT / "voices").glob("*/voice.json") if json.loads(p.read_text("utf-8"))["name"] == name)
    sound = media.read_audio(folder / "sample.wav")
    film = work / f"{name}.mp4"
    w = media.VideoWriter(film, 720, 1280, 25)
    w.add_sound()
    for i in range(int(len(sound) / 24000 * 25)):
        w.picture(i / 25, picture)
    w.close(sound)
    edge = "awazeyfilm"
    form = (f'--{edge}\r\nContent-Disposition: form-data; name="kind"\r\n\r\nvideo\r\n--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}.mp4"\r\n'
            "Content-Type: video/mp4\r\n\r\n").encode() + film.read_bytes() + f"\r\n--{edge}--\r\n".encode()
    project, read = finish(ask("/api/projects", form, f"multipart/form-data; boundary={edge}"))
    assert project["segments"], "no words were found"
    done, made = finish(ask(f"/api/projects/{project['id']}/video", {"style": style}))
    out = work / f"{name}-out.mp4"
    out.write_bytes(urllib.request.urlopen(f"{APP}/api/projects/{project['id']}/output").read())
    about = media.probe(out)
    assert about["video"] and about["audio"], about
    print(f"ok     {name}: {len(sound) / 24000:.0f} s of video, words in {read} s, video in {made} s")
    print("      ", project["language"], "|", " ".join(s["text"] for s in project["segments"]))
    print("      ", " ".join(s.get("translation") or "" for s in project["segments"]))
    film = cv2.VideoCapture(str(out))
    for t in (2, 5, 8):
        film.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        sheet.append(cv2.resize(film.read()[1], (360, 640)))
if os.environ.get("AWAZEY_FILM"):
    cv2.imwrite(os.environ["AWAZEY_FILM"], np.hstack(sheet))
