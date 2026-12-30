"""Makes one image from words with Z-Image Turbo on Windows. The same questions and answers as draw.py on a Mac, but the work is done by
stable-diffusion.cpp, which runs on NVIDIA, AMD and Intel graphics cards.
Usage: python draw_windows.py <folder with program and model>, with one line of JSON on standard input: prompt, width, height, steps, seed, out.
When standard input closes, the work is stopped: that happens when Awazey goes away or the person presses Stop."""
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

ask = json.loads(sys.stdin.readline())
home = Path(sys.argv[1]).resolve()
model = home / "model"
STEP = re.compile(rb"\| *(\d+)/(\d+) - [\d.]+ *(?:s/it|it/s)")  # loading shows such a line too, but with a speed in bytes


def say(text: str):
    print(text, flush=True)


def one(pattern: str) -> str:
    return str(next(model.glob(pattern)))


say("load")
out = Path(ask["out"])
child = subprocess.Popen(
    [str(home / "program" / "sd-cli.exe"), "--diffusion-model", one("z_image*.gguf"), "--llm", one("Qwen*.gguf"), "--vae", one("vae/*.safetensors"),
     "-p", ask["prompt"], "--cfg-scale", "1.0", "--steps", str(ask["steps"]), "-W", str(ask["width"]), "-H", str(ask["height"]),
     "--seed", str(ask["seed"]), "--disable-image-metadata", "-o", out.name],
    cwd=out.parent, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def watch():
    sys.stdin.read()
    child.kill()
    os._exit(1)


threading.Thread(target=watch, daemon=True).start()
rest, last = b"", -1
while piece := child.stdout.read1(4096):
    sys.stderr.buffer.write(piece)  # kept by Awazey until the image is there, to say what went wrong
    sys.stderr.flush()
    rest = (rest + piece)[-2000:]
    if last < 0 and b"sampling started" in rest:
        last = 0
        say(f"step 0 of {ask['steps']}")
    for done, total in STEP.findall(rest):
        if int(total) == ask["steps"] and int(done) > last:
            last = int(done)
            say(f"step {last} of {ask['steps']}")
if child.wait() or not out.exists():
    sys.exit(1)
say("done")
sys.stdout.flush()
os._exit(0)
