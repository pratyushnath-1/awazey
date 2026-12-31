"""Images made larger or made from words, kept in DATA/images: one folder each, with what was given and what came out."""
import json
import os
import shutil
import subprocess
import sys
import textwrap
import threading
import time
import uuid
from pathlib import Path

import cv2

import apps
import engine
import timing
import upscale
from engine import UserError

IMAGES = engine.DATA / "images"
IMAGES.mkdir(parents=True, exist_ok=True)
VIEW = 2560  # longest side of the copy shown on the page
DRAWING = Path(os.environ.get("AWAZEY_DRAWING", engine.ROOT / "drawing"))  # the image model and what runs it: its own Python on a Mac, a program on Windows
WINDOWS = sys.platform == "win32"
SHAPES = {"square": (1, 1), "reel": (9, 16), "youtube": (16, 9)}
# How many pixels one part of the shape is, and how many steps are taken. Each side must divide by 16.
QUALITY = {"fast": ({"square": 768, "reel": 64, "youtube": 64}, 6), "good": ({"square": 1024, "reel": 80, "youtube": 80}, 6)}


def everything() -> list[dict]:
    return [json.loads(p.read_text()) for p in IMAGES.glob("*/image.json")]


def plan(width: int, height: int, size: int, mode: str) -> dict:
    units = upscale.work(width, height, size, mode) if width and height else None
    return timing.plan("image:" + mode, units, upscale.MODELS[mode])


def can_draw() -> bool:
    if WINDOWS:
        return (DRAWING / "program" / "sd-cli.exe").exists() and all(any((DRAWING / "model").glob(p)) for p in ("z_image*.gguf", "Qwen*.gguf", "vae/*.safetensors"))
    return (DRAWING / ".venv" / "bin" / "python").exists() and (DRAWING / "model").exists()


def drawer() -> list[str]:
    """The program that makes an image. It reads one line of JSON, and stops when its standard input is closed."""
    tools = engine.ROOT / "tools"
    if WINDOWS:
        return [sys.executable, str(tools / "draw_windows.py"), str(DRAWING)]
    return [str(DRAWING / ".venv" / "bin" / "python"), str(tools / "draw.py"), str(DRAWING / "model")]


def end(child: subprocess.Popen):
    """Closing its input lets it stop the program that it started in turn."""
    try:
        child.stdin.close()
        child.wait(5)
    except (OSError, subprocess.TimeoutExpired):
        child.kill()
        child.wait()


def canvas(shape: str, quality: str) -> tuple[int, int, int]:
    """Width, height and steps."""
    parts, steps = QUALITY[quality]
    return SHAPES[shape][0] * parts[shape], SHAPES[shape][1] * parts[shape], steps


def draw_plan(shape: str, quality: str) -> dict:
    width, height, steps = canvas(shape, quality)
    return timing.plan("draw", width * height * steps / 1e6)


def new_folder() -> Path:
    folder = IMAGES / uuid.uuid4().hex
    folder.mkdir()
    return folder


def save_jpg(path: Path, image, quality: int = 95):
    if image.shape[2] == 4:  # JPG cannot be see-through: put it on white
        share = image[:, :, 3:].astype("float32") / 255
        image = (image[:, :, :3] * share + 255 * (1 - share)).astype("uint8")
    if not cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, quality]):
        raise OSError(f"could not write {path.name}")


def fit(image, longest: int):
    height, width = image.shape[:2]
    share = min(1, longest / max(width, height))
    return upscale.resize(image, max(1, round(width * share)), max(1, round(height * share))) if share < 1 else image


def upscale_job(folder: Path, name: str, size: int, mode: str) -> dict:
    """Reads folder/upload. The folder goes away again if this fails or is stopped."""
    started = time.time()
    try:
        engine.step("Opening the image")
        image = upscale.open_image(folder / "upload", folder / "source.png")
        if image is None:
            raise UserError(f"That file is not an image {apps.NAME} can open. Use JPG, PNG, WebP, HEIC or TIFF.")
        height, width = image.shape[:2]
        longest = max(width, height)
        if min(width, height) < 16:
            raise UserError("That image is too small. Each side needs at least 16 pixels.")
        if longest / min(width, height) > 20:
            raise UserError("That image is too long and thin to enlarge.")
        # Drawn from an image that was enlarged before, every blurred or square pixel would be kept as if it were meant.
        times = upscale.real_size(image)
        start = image if times < 1.2 else upscale.resize(image, round(width / times), round(height / times))
        if start is image and (longest > size or longest == size and mode == "faithful") or max(start.shape[:2]) > size:
            raise UserError(f"This image is already {longest:,} pixels on its longest side. Choose a larger size.")
        total = upscale.work(start.shape[1], start.shape[0], size, mode)
        timing.size(total)
        model = engine.get_model(upscale.MODELS[mode])
        done = 0

        def tick():
            nonlocal done
            if engine.stopped():
                raise UserError("Stopped.")
            engine.step(f"Working on part {done + 1} of {total}", done / total)
            done += 1

        made = upscale.enlarge(model, start, size, mode, tick)
        engine.step("Saving the image", 1.0)
        if not cv2.imwrite(str(folder / "after.png"), made, [cv2.IMWRITE_PNG_COMPRESSION, 3]):
            raise OSError("could not write after.png")
        save_jpg(folder / "after.jpg", made)
        save_jpg(folder / "view.jpg", fit(made, VIEW), 90)
        save_jpg(folder / "thumb.jpg", fit(made, 240), 85)
        save_jpg(folder / "before.jpg", image)
        for spare in ("upload", "source.png"):
            (folder / spare).unlink(missing_ok=True)
        about = {"id": folder.name, "name": name, "created": time.time(), "mode": mode, "from": [width, height], "real": [start.shape[1], start.shape[0]],
                 "to": [made.shape[1], made.shape[0]], "took": round(time.time() - started, 1),
                 "png": (folder / "after.png").stat().st_size, "jpg": (folder / "after.jpg").stat().st_size}
        (folder / "image.json").write_text(json.dumps(about))
        return about
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def draw_job(folder: Path, prompt: str, shape: str, quality: str, seed: int) -> dict:
    """The folder goes away again if this fails or is stopped."""
    started, child = time.time(), None
    try:
        engine.step("Getting ready")
        engine.unload()  # the image model needs the memory
        width, height, steps = canvas(shape, quality)
        ask = {"prompt": prompt, "width": width, "height": height, "steps": steps, "seed": seed, "out": str(folder / "drawn.png")}
        lines = []
        with open(folder / "log", "w+") as log:
            child = subprocess.Popen(drawer(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True, env={**os.environ, "HF_HUB_OFFLINE": "1"})
            reader = threading.Thread(target=lambda: lines.extend(iter(child.stdout.readline, "")), daemon=True)
            reader.start()
            child.stdin.write(json.dumps(ask) + "\n")
            child.stdin.flush()
            while child.poll() is None:
                if engine.stopped():
                    raise UserError("Stopped.")
                now = lines[-1].split() if lines else [""]
                if now[0] == "step":
                    done = int(now[1])
                    engine.step(f"Drawing, step {done + 1} of {steps}" if done < steps else "Finishing the image", done / steps)
                elif now[0] in ("wait", "load"):
                    engine.step("Waiting for another image to finish" if now[0] == "wait" else "Loading the image model")
                time.sleep(0.2)
            if child.returncode:
                log.seek(0)
                print("Drawing:", log.read()[-1500:], flush=True)
                raise UserError("The image could not be made. Try again.")
        made = cv2.imread(str(folder / "drawn.png"))
        if made is None:
            raise OSError("no image came out")
        engine.step("Saving the image", 1.0)
        if not cv2.imwrite(str(folder / "after.png"), made, [cv2.IMWRITE_PNG_COMPRESSION, 6]):
            raise OSError("could not write after.png")
        save_jpg(folder / "after.jpg", made)
        save_jpg(folder / "view.jpg", made, 92)
        save_jpg(folder / "thumb.jpg", fit(made, 240), 85)
        for spare in ("drawn.png", "log"):
            (folder / spare).unlink(missing_ok=True)
        about = {"id": folder.name, "kind": "drawn", "name": textwrap.shorten(prompt, 80, placeholder="") or prompt[:80], "prompt": prompt, "created": time.time(), "shape": shape, "quality": quality, "seed": seed,
                 "to": [made.shape[1], made.shape[0]], "took": round(time.time() - started, 1),
                 "png": (folder / "after.png").stat().st_size, "jpg": (folder / "after.jpg").stat().st_size}
        (folder / "image.json").write_text(json.dumps(about))
        return about
    except BaseException:
        if child and child.poll() is None:
            end(child)
        shutil.rmtree(folder, ignore_errors=True)
        raise
