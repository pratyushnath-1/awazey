"""Checks the parts that differ between computers, without any large model. Run: python tests/smoke.py"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp())
os.environ["AWAZEY_DATA"] = str(work / "data")

import host

host.ready()
import cv2
import numpy as np

import cleanup, engine, media, samples, scripts, server, studio, upscale  # noqa: E401  all must load
import mlx_audio.sts.models.mossformer2_se.mossformer2_se_wrapper  # noqa: F401  written for Apple graphics
import mlx_audio.stt, mlx_audio.tts.utils, mlx_audio.music.utils, mlx_lm  # noqa: E401, F401

failed = []


def check(name, job):
    try:
        said = job()
        print("ok    ", name, said if said is not None else "")
    except Exception as e:
        failed.append(name)
        print("FAILED", name, f"{type(e).__name__}: {e}")


def sound():
    folder = next((ROOT / "voices").glob("*"))
    samples.to_wav(folder / "sample.wav", work / "a.wav")
    assert (work / "a.wav").stat().st_size > 100_000


def video():
    w = media.VideoWriter(work / "a.mp4", 640, 360, 25)
    w.add_sound()
    for i in range(25):
        w.picture(i / 25, np.full((360, 640, 3), i * 8, np.uint8))
    w.close(np.zeros(24000, np.float32))
    about = media.probe(work / "a.mp4")
    assert about["video"] and about["audio"], about


def image():
    cv2.imwrite(str(work / "a.jpg"), np.random.default_rng(0).integers(0, 255, (80, 90, 3), np.uint8))
    assert upscale.open_image(work / "a.jpg", work / "a.png").shape == (80, 90, 3)


def document():
    with zipfile.ZipFile(work / "a.docx", "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Safe payment stages</w:t></w:r></w:p></w:body></w:document>')
    if not host.MAC:
        assert "Safe payment" in scripts.read_file(work / "a.docx", "a.docx")


def styles():
    folder = studio.PROJECTS / "x"
    folder.mkdir(parents=True)
    (folder / "track.json").write_text('{"points":[[0,0.5,0.4,0.2]],"cuts":[]}')
    words = "Ghar banana ab bilkul easy hai".split()
    lines = [{"start": 0, "end": 3, "text": " ".join(words), "words": [{"text": w, "start": i * .45, "end": i * .45 + .4} for i, w in enumerate(words)]},
             {"start": 3, "end": 6, "text": "आपका घर सही दाम में"}]
    project = {"id": "x", "size": [720, 1280], "seconds": 6.0, "segments": lines, "language": "hi"}
    base = cv2.resize(cv2.imread(str(ROOT / "styles" / "clean.jpg")), (720, 1280))
    empty, tiles = [], []
    for style in studio.STYLES:
        for when in (1.6, 4.2):
            drawer = studio.Drawer(project, {"style": style, "subtitles": True}, near=when)
            try:
                made = drawer.draw(base.copy(), when, when)
            finally:
                drawer.close()
            if np.abs(made.astype(int) - base).mean() < .05:
                empty.append((style, when))
            tiles.append(cv2.resize(made, (180, 320)))
    tiles += [np.zeros((320, 180, 3), np.uint8)] * (-len(tiles) % 12)
    cv2.imwrite(os.environ.get("AWAZEY_SHEET", str(work / "styles.jpg")), np.vstack([np.hstack(tiles[i:i + 12]) for i in range(0, len(tiles), 12)]))
    assert not empty, empty
    return f"{len(studio.STYLES)} styles"


def voices():
    host.share_voices()
    names = {json.loads(p.read_text("utf-8"))["name"] for p in (work / "data" / "voices").glob("*/voice.json")}
    assert names, "no voices"
    return f"{len(names)} voices"


for name, job in (("read sound", sound), ("make video", video), ("open image", image), ("read document", document), ("subtitle styles", styles), ("team voices", voices)):
    check(name, job)
print("engine runs on", "graphics" if __import__("mlx.core").core.metal.is_available() else "processor")
sys.exit(bool(failed))
