"""Images made larger, kept in DATA/images: one folder each, with what was given and what came out."""
import json
import shutil
import time
import uuid
from pathlib import Path

import cv2

import engine
import timing
import upscale
from engine import UserError

IMAGES = engine.DATA / "images"
IMAGES.mkdir(parents=True, exist_ok=True)
VIEW = 2560  # longest side of the copy shown on the page


def everything() -> list[dict]:
    return [json.loads(p.read_text()) for p in IMAGES.glob("*/image.json")]


def plan(width: int, height: int, size: int, mode: str) -> dict:
    units = upscale.work(width, height, size, mode) if width and height else None
    return timing.plan("image:" + mode, units, upscale.MODELS[mode])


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
            raise UserError("That file is not an image Awazey can open. Use JPG, PNG, WebP, HEIC or TIFF.")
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
