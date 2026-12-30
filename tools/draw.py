"""Makes one image from words with Z-Image Turbo. Runs in its own environment, because mflux needs older parts than Awazey does.
Usage: python draw.py <folder of the model>, with one line of JSON on standard input: prompt, width, height, steps, seed, out.
Says "step 1 of 6" and so on. It ends by itself when Awazey goes away, because standard input closes then."""
import fcntl
import json
import os
import sys
import threading
from pathlib import Path

ask = json.loads(sys.stdin.readline())
model = Path(sys.argv[1])


def watch():
    sys.stdin.read()
    os._exit(1)


def say(text: str):
    print(text, flush=True)


threading.Thread(target=watch, daemon=True).start()
# Awazey may run twice on one computer, as an app and as a team link. Two images at once would not fit in memory.
turn = open(model.parent / "turn", "w")
try:
    fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    say("wait")
    fcntl.flock(turn, fcntl.LOCK_EX)
say("load")
import mlx.core as mx
from mflux.models.z_image.variants.z_image import ZImage


class Steps:
    done = 0

    def call_before_loop(self, **_):
        say(f"step 0 of {ask['steps']}")

    def call_in_loop(self, **_):
        self.done += 1
        say(f"step {self.done} of {ask['steps']}")


mx.set_cache_limit(500_000_000)  # give freed memory back instead of hoarding it
maker = ZImage(model_path=str(model))
maker.callbacks.register(Steps())
made = maker.generate_image(seed=ask["seed"], prompt=ask["prompt"], num_inference_steps=ask["steps"], width=ask["width"], height=ask["height"])
made.image.save(ask["out"])
say("done")
