"""Runs Awazey and Nazarey side by side on the same files and checks that only one of them works at a time. Needs the subtitles feature.
Run: python tests/turn.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["AWAZEY_DATA"] = tempfile.mkdtemp()
import engine  # a third one that looks on

PORTS = {"voice": 7891, "pictures": 7892}
SAMPLE = next(p.parent for p in (ROOT / "voices").glob("*/voice.json") if json.loads(p.read_text("utf-8"))["name"] == "Tony") / "sample.wav"


def begin(part):
    log = open(Path(os.environ["AWAZEY_DATA"]) / f"{part}.log", "ab")
    return subprocess.Popen([sys.executable, str(ROOT / "server.py")], cwd=ROOT, stdout=log, stderr=log, env={**os.environ, "PORT": str(PORTS[part]), "AWAZEY_APP": part, "PYTHONUTF8": "1"})


def ask(part, path, body=None, kind="application/json", method=None):
    """The status and what was said."""
    site = f"http://127.0.0.1:{PORTS[part]}"
    try:
        with urllib.request.urlopen(urllib.request.Request(site + path, body, {"Origin": site, "Content-Type": kind}, method=method), timeout=60) as r:
            said = r.read().decode("utf-8")
            return r.status, json.loads(said) if r.headers["content-type"].startswith("application/json") else said
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())["detail"]


def ready(part):
    began = time.time()
    while time.time() - began < 90 and apps[part].poll() is None:
        try:
            return ask(part, "/api/library")[1]
        except OSError:
            time.sleep(0.2)
    raise SystemExit(f"{part} did not start")


def first_start_together():
    """The first time, each app copies the team's voices. Several at once must not get in each other's way."""
    team = {p.parent.name: p.parent for p in (ROOT / "voices").glob("*/voice.json")}
    wait = "import sys, time, host; time.sleep(max(0, float(sys.argv[1]) - time.time())); host.share_voices()"
    for turn in range(12):
        data = Path(tempfile.mkdtemp())
        at = str(time.time() + 1.5)
        several = [subprocess.Popen([sys.executable, "-c", wait, at], cwd=ROOT, stderr=subprocess.PIPE, text=True, env={**os.environ, "AWAZEY_DATA": str(data)}) for _ in range(3)]
        for one in several:
            said = one.communicate(timeout=60)[1]
            assert one.returncode == 0, said[-1500:]
        for name, folder in team.items():
            for file in folder.iterdir():
                assert (data / "voices" / name / file.name).read_bytes() == file.read_bytes(), (turn, name, file.name)
        assert set(json.loads((data / "shared-voices.json").read_text("utf-8"))) == set(team)
        assert sorted(p.name for p in data.iterdir()) == ["shared-voices.json", "voices"] and len(list((data / "voices").iterdir())) == len(team), list(data.iterdir())
        gone = next(iter(team))  # a voice that was deleted stays away
        shutil.rmtree(data / "voices" / gone)
        subprocess.run([sys.executable, "-c", wait, "0"], cwd=ROOT, check=True, env={**os.environ, "AWAZEY_DATA": str(data)})
        assert not (data / "voices" / gone).exists(), "a deleted voice came back"
        shutil.rmtree(data, ignore_errors=True)
    print("ok     three at once copy the team's voices, 12 times")


def transcribe(part):
    edge = "awazeyturn"
    form = (f'--{edge}\r\nContent-Disposition: form-data; name="kind"\r\n\r\ntranscript\r\n--{edge}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n").encode() + SAMPLE.read_bytes() + f"\r\n--{edge}--\r\n".encode()
    return ask(part, "/api/projects", form, f"multipart/form-data; boundary={edge}")


def finish(part, job):
    while (now := ask(part, f"/api/jobs/{job['job']}")[1])["state"] == "running":
        time.sleep(0.2)
    assert now["state"] == "done", now


first_start_together()
apps = {part: begin(part) for part in PORTS}  # at the same moment, as when someone clicks both icons
try:
    voices = {part: len(ready(part)["voices"]) for part in PORTS}
    assert voices["voice"] == voices["pictures"] > 0, voices
    pages = {part: ask(part, "/")[1] for part in PORTS}
    assert "<title>Awazey</title>" in pages["voice"] and "<title>Nazarey</title>" in pages["pictures"]
    homes = {ask(part, "/api/home")[1]["home"] for part in PORTS}
    assert len(homes) == 2, "the two apps cannot be told apart"
    print("ok     both start together, each with its own page")

    for first, second, name in (("pictures", "voice", "Nazarey"), ("voice", "pictures", "Awazey")):
        engine.busy.taken()
        code, job = transcribe(first)
        assert code == 200, job
        code, said = transcribe(second)
        assert code == 409 and said.startswith(f"{name} is working"), (code, said)
        assert engine.busy.anywhere() and not engine.busy.acquire(), "the turn was free"
        assert engine.busy.taken(), "nobody noticed that another app works"
        assert ask(second, f"/api/voices/{SAMPLE.parent.name}", method="DELETE")[0] == 409, "a voice was deleted while the other app works"
        finish(first, job)
        assert not engine.busy.anywhere(), "the turn was not given back"
        code, job = transcribe(second)
        assert code == 200, job
        finish(second, job)
        print(f"ok     while {name} works the other one waits, and then has its turn")

    assert transcribe("pictures")[0] == 200
    apps["pictures"].kill()
    apps["pictures"].wait()
    code, job = transcribe("voice")
    assert code == 200, job
    finish("voice", job)
    print("ok     if one stops in the middle of its work, the other can go on")
finally:
    for app in apps.values():
        app.kill()
        app.wait()
    for log in Path(os.environ["AWAZEY_DATA"]).glob("*.log"):
        if "Traceback" in (said := log.read_text("utf-8", "replace")):
            print(log.name, said[-3000:])
