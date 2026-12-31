"""Awazey: speech, voices, dubbing and transcripts. Runs only on this computer."""
import asyncio
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Annotated

import engine  # first: it keeps the model libraries offline
import apps
import expression
import pictures
import projects
import scripts
import studio
import timing
import upscale
from engine import (CLIPS, DATA, HINDI_PRESETS, LANGUAGES, MAX_TEXT, PENDING, PRESETS, PREVIEWS, PROJECTS, ROOT,
                    VOICES, UserError, busy, cancel, status, worker)
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

PORT = int(os.environ.get("PORT", "7860"))
OWN_WINDOW = bool(os.environ.get("AWAZEY_WINDOW"))  # started by window.py, and gone when that window is
last_seen = [time.monotonic(), False]  # the last request, and whether the page has said goodbye since
jobs: dict[str, dict] = {}  # finished work waits here for the page to collect it


def check_id(value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise HTTPException(404, "Not found")
    return value


def claim():
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "Another job is still running. Wait for it or stop it." if busy.locked() else f"{apps.OTHER} is working on something. One job runs at a time, so wait for it or stop it there.")
    cancel.clear()


def perform(plan, job, *args):
    finished = False
    timing.begin(plan)
    try:
        result = job(*args)
        finished = True
        return result
    finally:
        timing.end(finished)
        engine.last_used = time.time()
        engine.step("")
        status.pop("job", None)
        busy.release()


async def run(plan, job, *args):
    """Runs a job and answers when it is done."""
    claim()
    try:
        return await asyncio.get_running_loop().run_in_executor(worker, perform, plan, job, *args)
    except UserError as e:
        raise HTTPException(400, str(e))


def start(plan, job, *args) -> dict:
    """Runs a job that may take many minutes. The page asks for its result later. Call claim() first."""
    key = uuid.uuid4().hex
    for old in list(jobs)[:-20]:
        jobs.pop(old)
    jobs[key] = {"state": "running"}
    status["job"] = key

    def work():
        try:
            jobs[key] = {"state": "done", "result": perform(plan, job, *args)}
        except UserError as e:
            jobs[key] = {"state": "failed", "error": str(e)}
        except Exception:
            traceback.print_exc()
            jobs[key] = {"state": "failed", "error": "Something went wrong on this one. Try again."}

    worker.submit(work)
    return {"job": key}


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def same_origin(request: Request, call_next):
    """Stop other websites open in the browser from driving this app."""
    last_seen[:] = time.monotonic(), request.url.path == "/api/closed"
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin:
        if origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return JSONResponse({"detail": "Blocked"}, 403)
    return await call_next(request)


class Speak(BaseModel):
    text: str
    voice: str
    language: str = "auto"
    style: str = ""
    model: str = Field("auto", pattern="^(auto|qwen|maya)$")
    stability: float = Field(0.5, ge=0, le=1)
    speed: float = Field(1.0, ge=0.7, le=1.3)
    pitch: float = Field(0, ge=-6, le=6)
    strength: str = Field("natural", pattern="^(subtle|natural|strong)$")


@app.get("/")
def index():
    return Response(apps.page(ROOT / "index.html"), media_type="text/html", headers={"Cache-Control": "no-store"})


@app.get("/api/home")
def home():
    """Lets window.py tell this app from another one."""
    return {"home": apps.COPY}


@app.post("/api/closed")
def closed():
    """The page is going away. If it was not only reloaded, nothing is heard from it any more: see watch_window."""
    return {"ok": True}


@app.get("/api/library")
def library():
    voices = [json.loads(p.read_text()) for p in VOICES.glob("*/voice.json")]
    clips = [json.loads(p.read_text()) for p in CLIPS.glob("*.json")]
    newest = lambda x: -x["created"]
    return {
        "presets": [dict(zip(("id", "name", "about", "language"), p)) for p in PRESETS],
        "hindi_presets": [dict(zip(("id", "name", "about", "language"), p)) for p in HINDI_PRESETS],
        "best": [json.loads(p.read_text()) for p in sorted(engine.BEST.glob("*/voice.json"), key=lambda p: p.stat().st_mtime)],
        "languages": LANGUAGES,
        "voices": sorted(voices, key=newest),
        "clips": sorted(clips, key=newest),
        "projects": projects.everything(),
        "images": sorted(pictures.everything(), key=newest),
        "scripts": sorted(scripts.everything(), key=newest),
        "brands": studio.brands(),
        "fonts": studio.my_fonts(),
        "font_families": [{"name": n, "hindi": f == "poppins", "fonts": {k: v[0] for k, v in studio.BUNDLED.items() if k.startswith(f + "-")}} for f, n in studio.FAMILIES.items()],
        "font_choices": {"latin": {k: f[0] for k, f in studio.LATIN.items()}, "hindi": {k: f[0] for k, f in studio.DEVANAGARI.items()}},
        "video_styles": {k: {**{n: s[n] for n in ("name", "about", "colour")}, "premium": "group" in s, "fixed": bool(s.get("at") or s.get("band"))} for k, s in studio.STYLES.items()},
        "sop": [{"id": s["id"], "name": s["name"], "words": len(s["text"].split())} for s in scripts.sop_files()],
        "script_kinds": {k: name for k, (name, _) in scripts.KINDS.items()},
        "script_languages": scripts.LANGUAGES,
        "script_sure": scripts.SURE,
        "tags": expression.CHIPS,
        "can_draw": pictures.can_draw(),
        "targets": list(projects.CODES),
        "max_text": MAX_TEXT,
    }


@app.get("/api/status")
def get_status():
    return {"busy": busy.locked(), "message": status["message"], "progress": status["progress"], "left": timing.left(), "job": status.get("job")}


@app.post("/api/stop")
def stop():
    cancel.set()
    if busy.locked():
        status["message"] = "Stopping after this part"
    return {"ok": True}


def speech_plan(text: str, voice: str, language: str, model: str, style: str = "", strength: str = "natural") -> dict:
    words = expression.CUE.sub("", text)
    seconds = engine.usual_seconds(words)
    try:
        wanted = engine.choose(voice, language, words, model)[1]
        if any(mood for _, mood, _ in expression.parse(text, style)):
            if wanted == engine.HINDI:
                new = expression.learning(voice, text, style, strength)
                return timing.plan("acted", seconds + 18 * new, *([engine.SPEECH] if new else []), wanted)
            return timing.plan("directed", seconds, engine.SPEECH)
    except (UserError, HTTPException):  # the job itself explains what is wrong
        wanted = engine.SPEECH
    return timing.plan("speech:" + wanted, seconds, wanted)


def design_plan(text: str) -> dict:
    return timing.plan("design", 3 * engine.usual_seconds(text), engine.DESIGN)


def file_plan(kind: str, seconds: float | None = None) -> dict:
    models = {"transcript": (engine.WHISPER,), "dub_start": (engine.WHISPER, engine.TRANSLATOR),
              "clean": (engine.CLEAN,), "video": (engine.WHISPER, engine.WRITER), "video_into": (engine.WHISPER, engine.WRITER, engine.TRANSLATOR), "video_make": ()}
    return timing.plan(kind, seconds, *models[kind])


class Estimate(BaseModel):
    kind: str = Field(pattern="^(speech|design|transcript|dub_start|clean|video|video_into|video_make|dub|translate|image|draw|script)$")
    text: str = Field("", max_length=20000)
    voice: str = "ryan"
    language: str = "auto"
    model: str = "auto"
    style: str = Field("", max_length=300)
    strength: str = Field("natural", pattern="^(subtle|natural|strong)$")
    seconds: float = Field(0, ge=0)
    versions: int = Field(1, ge=1, le=4)
    project: str = ""
    width: int = Field(0, ge=0, le=100000)
    height: int = Field(0, ge=0, le=100000)
    size: int = Field(3840, ge=256, le=upscale.LARGEST)
    mode: str = Field("detail", pattern="^(faithful|detail)$")
    script: str = Field("reel", pattern="^(meta_ad|reel|youtube|post)$")
    shape: str = Field("square", pattern="^(square|reel|youtube)$")
    quality: str = Field("good", pattern="^(fast|good)$")


@app.post("/api/estimate")
def estimate(body: Estimate):
    if body.kind == "speech":
        plan = speech_plan(body.text, body.voice, body.language, body.model, body.style, body.strength)
    elif body.kind == "design":
        plan = design_plan(body.text)
    elif body.kind == "image":
        plan = pictures.plan(body.width, body.height, body.size, body.mode)
    elif body.kind == "draw":
        plan = pictures.draw_plan(body.shape, body.quality)
    elif body.kind == "script":
        plan = scripts.plan(body.script, int(body.seconds), body.language)
    elif body.kind == "dub":
        plan = projects.dub_plan(open_project(body.project), body.voice)
    elif body.kind == "translate":
        plan = timing.plan("translate", len(open_project(body.project)["segments"]), engine.TRANSLATOR)
    else:
        plan = file_plan(body.kind, body.seconds)
    return {"seconds": timing.expect(plan)}


@app.post("/api/speak")
async def speak(body: Speak):
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Type some words to speak first.")
    if len(text) > MAX_TEXT:
        raise HTTPException(400, f"Keep the text under {MAX_TEXT} characters.")
    if body.language not in LANGUAGES:
        raise HTTPException(400, "Unknown language.")
    style = body.style.strip()[:300]
    return await run(speech_plan(text, body.voice, body.language, body.model, style, body.strength), engine.speak_job, text, body.voice, body.language, style,
                     body.model, body.stability, body.speed, body.pitch, body.strength)


@app.get("/api/jobs/{key}")
def get_job(key: str):
    if key not in jobs:
        raise HTTPException(404, "That job is gone. Its result is saved if it finished.")
    return jobs[key]


async def keep_upload(upload: UploadFile, target: Path):
    def store():
        with open(target, "wb") as f:
            shutil.copyfileobj(upload.file, f, 1024 * 1024)

    await asyncio.to_thread(store)


def room_for(*uploads):
    size = sum(u.size or 0 for u in uploads if u)
    if shutil.disk_usage(DATA).free < size * 4 + 2 * 1024 ** 3:
        raise HTTPException(400, "There is not enough free disk space for that file.")


@app.post("/api/projects")
async def new_project(file: UploadFile = File(...), kind: str = Form(pattern="^(transcript|dub|clean|video)$"),
                      spoken: str = Form(""), target: str = Form("hindi"), enhance: bool = Form(False), into: str = Form("")):
    if spoken and spoken not in projects.NAMES or target not in projects.CODES or into and into not in studio.INTO:
        raise HTTPException(400, "Unknown language.")
    room_for(file)
    claim()
    try:
        name = Path(file.filename or "Untitled").stem[:80] or "Untitled"
        project = projects.create(kind, name, **({"target": target} if kind == "dub" else {}))
        await keep_upload(file, PROJECTS / project["id"] / "source")
    except BaseException:
        busy.release()
        raise
    if kind == "clean":
        return start(file_plan("clean"), projects.clean_job, project, enhance)
    if kind == "video":
        return start(file_plan("video_into" if into else "video"), studio.read_job, project, spoken, into)
    if kind == "dub":
        return start(file_plan("dub_start"), projects.dub_start_job, project, spoken)
    return start(file_plan("transcript"), projects.transcript_job, project, spoken)


@app.post("/api/images")
async def new_image(file: UploadFile = File(...), size: int = Form(3840, ge=256, le=upscale.LARGEST),
                    mode: str = Form("detail", pattern="^(faithful|detail)$")):
    room_for(file)
    claim()
    try:
        folder = pictures.new_folder()
        await keep_upload(file, folder / "upload")
    except BaseException:
        busy.release()
        raise
    name = Path(file.filename or "Image").stem[:80] or "Image"
    return start(pictures.plan(0, 0, size, mode), pictures.upscale_job, folder, name, size, mode)


class Drawing(BaseModel):
    prompt: str = Field(max_length=2000)
    shape: str = Field("square", pattern="^(square|reel|youtube)$")
    quality: str = Field("good", pattern="^(fast|good)$")


@app.post("/api/drawings")
def new_drawing(body: Drawing):
    prompt = body.prompt.strip()
    if not re.search(r"\w", prompt):
        raise HTTPException(400, "Describe the image first.")
    if not pictures.can_draw():
        raise HTTPException(400, "This feature is not installed on this computer yet.")
    claim()
    try:
        folder = pictures.new_folder()
    except BaseException:
        busy.release()
        raise
    return start(pictures.draw_plan(body.shape, body.quality), pictures.draw_job, folder, prompt, body.shape, body.quality, secrets.randbelow(2 ** 31))


class NewScript(BaseModel):
    idea: str = Field("", max_length=6000)
    own: str = Field("", max_length=60000)  # the user's own script to make better. The idea then says what they want from it, if anything
    kind: str = Field("reel", pattern="^(meta_ad|reel|youtube|post)$")
    language: str = "Hinglish"  # empty with own: the same as in that script
    seconds: int = Field(30, ge=0, le=900)  # 0 with own: about as long as that script
    change: str = Field("", pattern="^([0-9a-f]{32})?$")  # the script to change, when the idea says what to change


class SavedScript(BaseModel):
    text: str = Field(min_length=1, max_length=60000)
    kind: str = Field("reel", pattern="^(meta_ad|reel|youtube|post)$")
    language: str = Field("", max_length=40)
    idea: str = Field("", max_length=6000)


def problem(work, *args):
    try:
        return work(*args)
    except UserError as e:
        raise HTTPException(400, str(e))


@app.get("/api/scripts/brief", response_class=PlainTextResponse)
def script_brief(kind: str = "reel", language: str = "Hinglish"):
    """What Claude reads before it writes a script itself."""
    if kind not in scripts.KINDS:
        raise HTTPException(400, "Unknown kind of script.")
    return scripts.brief(kind, language[:40])


@app.post("/api/scripts")
def new_script(body: NewScript):
    idea, own = body.idea.strip(), "" if body.change else body.own.strip()
    if own and len(own) > scripts.MAX_OWN:
        raise HTTPException(400, f"That script is too long: {len(own):,} characters, and {scripts.MAX_OWN:,} is the most. Send it in parts.")
    if own and len(re.findall(r"\w+", own)) < 5:
        raise HTTPException(400, "Paste a script of at least a few lines.")
    if not own and not re.search(r"\w", idea):
        raise HTTPException(400, "Say what should change first." if body.change else "Type your idea first.")
    old = problem(scripts.find, body.change) if body.change else None
    kind, language, seconds = (old["kind"], old["language"], old.get("seconds") or 30) if old else (body.kind, body.language, body.seconds)
    if not old and language not in scripts.LANGUAGES and not (own and not language):
        raise HTTPException(400, "Unknown language.")
    if not own and not old:
        seconds = max(seconds, 5)
    claim()
    return start(scripts.plan(kind, seconds or scripts.length_of(own), language, bool(old)), scripts.write_job, idea, kind, language, seconds, old, own)


@app.post("/api/scripts/saved")
def save_script(body: SavedScript):
    """A script that Claude wrote."""
    return scripts.shown(scripts.save(body.text, body.kind, body.language, body.idea, "Claude"))


@app.put("/api/scripts/{sid}")
def edit_script(sid: str, body: SavedScript):
    return scripts.shown(scripts.store(problem(scripts.find, sid) | {"text": body.text}))


@app.delete("/api/scripts/{sid}")
def delete_script(sid: str):
    (scripts.SCRIPTS / f"{check_id(sid)}.json").unlink(missing_ok=True)
    return {"ok": True}


@app.post("/api/sop")
async def add_sop(file: UploadFile = File(...)):
    if (file.size or 0) > 30 * 1024 ** 2:
        raise HTTPException(400, "Keep the SOP file under 30 MB.")
    path = scripts.SOP / f"{uuid.uuid4().hex}.upload"
    try:
        await keep_upload(file, path)
        name = file.filename or "SOP"
        text = await asyncio.to_thread(problem, scripts.read_file, path, name)
        return {"id": problem(scripts.add_sop, Path(name).stem or "SOP", text)["id"]}
    finally:
        path.unlink(missing_ok=True)


@app.get("/api/sop/{sid}", response_class=PlainTextResponse)
def read_sop(sid: str):
    path = scripts.SOP / f"{check_id(sid)}.json"
    if not path.exists():
        raise HTTPException(404, "Not found")
    return json.loads(path.read_text())["text"]


@app.delete("/api/sop/{sid}")
def delete_sop(sid: str):
    (scripts.SOP / f"{check_id(sid)}.json").unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/images/{iid}/{which}")
def image_file(iid: str, which: str, download: bool = False):
    folder = pictures.IMAGES / check_id(iid)
    if which not in ("before.jpg", "after.jpg", "after.png", "view.jpg", "thumb.jpg") or not (folder / which).exists():
        raise HTTPException(404, "Not found")
    name = None
    if download:
        about = json.loads((folder / "image.json").read_text())
        title = re.sub(r"[^\w -]+", "", about["name"]).strip() or "image"
        name = f"{title} {about['to'][0]}x{about['to'][1]}{which[-4:]}"
    return FileResponse(folder / which, media_type="image/png" if which.endswith("png") else "image/jpeg", filename=name)


@app.delete("/api/images/{iid}")
def delete_image(iid: str):
    if busy.locked():
        raise HTTPException(409, "Wait for the current job to finish first.")
    shutil.rmtree(pictures.IMAGES / check_id(iid), ignore_errors=True)
    return {"ok": True}


def open_project(pid: str) -> dict:
    try:
        return projects.read(check_id(pid))
    except UserError as e:
        raise HTTPException(404, str(e))


@app.get("/api/projects/{pid}")
def get_project(pid: str):
    return open_project(pid)


class Line(BaseModel):
    text: str = Field(max_length=2000)
    translation: str | None = Field(None, max_length=2000)
    other: dict[str, str] | None = None


class Lines(BaseModel):
    lines: list[Line]


@app.put("/api/projects/{pid}")
def save_lines(pid: str, body: Lines):
    if busy.locked():
        raise HTTPException(409, "Wait for the current job to finish first.")
    project = open_project(pid)
    if len(body.lines) != len(project["segments"]):
        raise HTTPException(400, "The lines have changed. Reload the page.")
    for s, line in zip(project["segments"], body.lines):
        s["text"] = line.text.strip()
        if line.translation is not None:
            s["translation"] = line.translation.strip()
        for code in (s.get("other") or {}).keys() & (line.other or {}).keys():
            s["other"][code] = line.other[code].strip()[:2000]
    projects.write(project)
    return {"ok": True}


class Target(BaseModel):
    target: str


@app.post("/api/projects/{pid}/translate")
def retranslate(pid: str, body: Target):
    project = open_project(pid)
    if body.target not in projects.CODES or project["kind"] != "dub":
        raise HTTPException(400, "Unknown language.")
    claim()
    return start(timing.plan("translate", len(project["segments"]), engine.TRANSLATOR), projects.retranslate_job, pid, body.target)


class Dub(BaseModel):
    voice: str = "original"
    background: float = Field(0.0, ge=0, le=1)
    stability: float = Field(0.5, ge=0, le=1)
    consent: bool = False


@app.post("/api/projects/{pid}/dub")
def dub(pid: str, body: Dub):
    project = open_project(pid)
    if project["kind"] != "dub":
        raise HTTPException(400, "That project is not a dub.")
    if body.voice == "original" and not body.consent:
        raise HTTPException(400, "Confirm that the speaker is an adult who agreed to this.")
    claim()
    return start(projects.dub_plan(project, body.voice), projects.dub_job, pid, body.voice, body.background, body.stability)


COLOUR = "^#[0-9a-fA-F]{6}$"


Share = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class Look(BaseModel):
    """How a video from the studio should come out."""
    style: str = Field("highlight", pattern=f"^({'|'.join(studio.STYLES)})$")
    subtitles: bool = True
    letters: str = Field("original", pattern=f"^(original|english|{'|'.join(studio.INTO)})$")  # english: Hindi in English letters. en: translated
    shape: str = Field("original", pattern=f"^({'|'.join(studio.SHAPES)})$")
    framing: str = Field("fill", pattern="^(fill|fit)$")
    place: str = Field("bottom", pattern="^(top|middle|bottom)$")
    move: tuple[Share, Share] = (0, 0)  # how far the words were dragged from their usual place, as shares of the picture: right, down
    back: tuple[Share, Share] = (0, 0)  # the same for the large word behind the person
    size: float = Field(1, ge=0.5, le=2)
    colour: str = Field("", pattern="^(#[0-9a-fA-F]{6})?$")
    pause: float = Field(0, ge=0, le=5)
    brand: str = Field("", pattern="^([0-9a-f]{32})?$")
    font: str = Field("", pattern=f"^([0-9a-f]{{32}}|{'|'.join([*studio.LATIN, *studio.DEVANAGARI, *studio.BUNDLED])})?$")


def open_video(pid: str) -> dict:
    project = open_project(pid)
    if project["kind"] != "video":
        raise HTTPException(404, "Not found")
    return project


@app.get("/api/projects/{pid}/frame")
def video_frame(pid: str, t: float = 0, look: str = "{}"):
    project = open_video(pid)
    try:
        options = Look.model_validate_json(look).model_dump()
        picture, places = studio.frame(project, t, options)
        return Response(picture, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Places": json.dumps(places)})
    except ValueError:
        raise HTTPException(400, "Those settings are not right.")
    except UserError as e:
        raise HTTPException(400, str(e))


@app.post("/api/projects/{pid}/video")
def make_video(pid: str, body: Look):
    project = open_video(pid)
    options = body.model_dump()
    try:
        studio.font_of(options, studio.brand_of(options["brand"]))
    except UserError as e:
        raise HTTPException(400, str(e))
    if shutil.disk_usage(DATA).free < (PROJECTS / pid / "source").stat().st_size + 2 * 1024 ** 3:
        raise HTTPException(400, "There is not enough free disk space for that video.")
    claim()
    return start(file_plan("video_make", project["seconds"]), studio.make_job, pid, options)


class Words(BaseModel):
    language: str = Field(pattern=f"^({'|'.join(studio.INTO)})$")


@app.post("/api/projects/{pid}/words")
def other_words(pid: str, body: Words):
    """The subtitles in another language than the one spoken in the video."""
    project = open_video(pid)
    if not project["segments"]:
        raise HTTPException(400, "No speech was found in this video.")
    claim()
    return start(timing.plan("translate", len(project["segments"]), engine.TRANSLATOR), studio.words_job, pid, body.language)


@app.get("/api/styles/{style}.{kind}")
def style_sample(style: str, kind: str):
    """A still or a short film of a style, made once and shipped with the app."""
    if style not in studio.STYLES or kind not in ("jpg", "mp4"):
        raise HTTPException(404, "Not found")
    return FileResponse(engine.ROOT / "styles" / f"{style}.{kind}")


@app.post("/api/brands")
async def save_brand(id: str = Form("", pattern="^([0-9a-f]{32})?$"), name: str = Form(max_length=60), colour: str = Form(pattern=COLOUR), ink: str = Form(pattern=COLOUR),
                     corner: str = Form("top right", pattern="^(top|bottom) (left|right)$"), scale: float = Form(0.16, ge=0.05, le=0.4), drop: str = Form(""),
                     logo: UploadFile | None = File(None), font: UploadFile | None = File(None)):
    if not name.strip():
        raise HTTPException(400, "Give the brand a name.")
    if max((f.size or 0) for f in (logo, font) if f) > 40 * 1024 ** 2 if logo or font else False:
        raise HTTPException(400, "That file is too large. Use one under 40 MB.")
    with tempfile.TemporaryDirectory() as spare:
        files = {}
        for key, upload in (("logo", logo), ("font", font)):
            if upload:
                files[key] = Path(spare) / key
                await keep_upload(upload, files[key])
        try:
            return await asyncio.to_thread(studio.save_brand, id, name.strip(), colour, ink, corner, scale, files.get("logo"), files.get("font"),
                                           font.filename or "" if font else "", drop.split(","))
        except UserError as e:
            raise HTTPException(400, str(e))


@app.post("/api/fonts")
async def add_font(file: UploadFile = File(...)):
    if (file.size or 0) > 40 * 1024 ** 2:
        raise HTTPException(400, "That file is too large. Use one under 40 MB.")
    with tempfile.TemporaryDirectory() as spare:
        path = Path(spare) / "font"
        await keep_upload(file, path)
        try:
            return await asyncio.to_thread(studio.add_font, path)
        except (UserError, IndexError, ValueError) as e:
            raise HTTPException(400, str(e) if isinstance(e, UserError) else "That font could not be read. Use a TTF or OTF file.")


@app.delete("/api/fonts/{fid}")
def delete_font(fid: str):
    if busy.locked():
        raise HTTPException(409, "Wait for the current job to finish first.")
    shutil.rmtree(studio.FONTS / check_id(fid), ignore_errors=True)
    return {"ok": True}


@app.get("/api/brands/{bid}/logo.png")
def brand_logo(bid: str):
    path = studio.BRANDS / check_id(bid) / "logo.png"
    if not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="image/png")


@app.delete("/api/brands/{bid}")
def delete_brand(bid: str):
    if busy.locked():
        raise HTTPException(409, "Wait for the current job to finish first.")
    shutil.rmtree(studio.BRANDS / check_id(bid), ignore_errors=True)
    return {"ok": True}


@app.get("/api/projects/{pid}/{which}")
def project_file(pid: str, which: str, download: bool = False, words: str = "text"):
    project = open_project(pid)
    title = re.sub(r"[^\w -]+", "", project["name"]).strip() or apps.NAME.lower()
    key = "translation" if words == "translation" else "text"
    if words in studio.INTO:
        key = "words"
        project["segments"] = [{**s, "words": studio.said(s, words)} for s in project["segments"]]
    if which in ("subtitles.srt", "subtitles.vtt", "text.txt"):
        body = ("\n".join(s.get(key) or "" for s in project["segments"]) if which == "text.txt"
                else projects.subtitles(studio.as_finished(project) if project["kind"] == "video" else project["segments"], key, which[-3:]))
        from urllib.parse import quote
        headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(title)}{which[-4:]}"} if download else {}
        return PlainTextResponse(body, media_type="text/vtt" if which.endswith("vtt") else "text/plain", headers=headers)
    if which == "source":
        path, kind = PROJECTS / pid / "source", "video/mp4" if project["video"] else "audio/wav"
        if not project["video"]:
            path = PROJECTS / pid / "audio.wav"
    elif which == "background" and project.get("background"):
        path, kind, title = PROJECTS / pid / "background.wav", "audio/wav", title + " background"
    elif which == "output" and project["output"]:
        path, kind = PROJECTS / pid / project["output"], "video/mp4" if project["output"].endswith("mp4") else "audio/wav"
    else:
        raise HTTPException(404, "Not found")
    if not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type=kind, filename=f"{title} - {apps.NAME}{path.suffix}" if download else None)


@app.delete("/api/projects/{pid}")
def delete_project(pid: str):
    if busy.locked():
        raise HTTPException(409, "Wait for the current job to finish first.")
    open_project(pid)
    shutil.rmtree(PROJECTS / pid, ignore_errors=True)
    return {"ok": True}


@app.get("/api/previews/{voice}.wav")
def preview(voice: str):
    path = PREVIEWS / f"{voice}.wav"
    if re.fullmatch(r"[0-9a-f]{32}", voice) and (engine.BEST / voice / "preview.wav").exists():
        return FileResponse(engine.BEST / voice / "preview.wav", media_type="audio/wav")
    if voice not in engine.PRESET_IDS | engine.HINDI_IDS or not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="audio/wav")


@app.post("/api/samples")
async def add_sample(audio: UploadFile = File(...), clean: bool = Form(False)):
    """Accepts a recording of any length."""
    if busy.locked():
        raise HTTPException(409, "Another job is still running. Wait for it or stop it.")
    if shutil.disk_usage(DATA).free < (audio.size or 0) * 12 + 2 * 1024 ** 3:
        raise HTTPException(400, "There is not enough free disk space to read that recording.")
    for old in PENDING.iterdir():
        shutil.rmtree(old, ignore_errors=True)
    sid = uuid.uuid4().hex
    (PENDING / sid).mkdir()

    await keep_upload(audio, PENDING / sid / "upload")
    return await run(timing.plan("sample", 4, engine.WHISPER, *([engine.CLEAN] if clean else [])), engine.prepare_job, sid, clean)


@app.get("/api/samples/{sid}/{n}.wav")
def pending_sample(sid: str, n: int):
    path = PENDING / check_id(sid) / f"{n}.wav"
    if not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="audio/wav")


class Enhance(BaseModel):
    kind: str = Field(pattern="^(design|picture)$")
    text: str = Field(max_length=1000)


@app.post("/api/enhance")
async def enhance(body: Enhance):
    """Quick, and macOS does the writing, so it can run beside a job. Only translating needs a model of ours."""
    text = body.text.strip()
    if not re.search(r"\w", text):
        raise HTTPException(400, "Type a word or two first.")
    if engine.host.tool("enhance") and not busy.anywhere() and not await asyncio.to_thread(engine.plain_english, text):
        text = await run(timing.plan("enhance", None), engine.translate, text, "hi", "en")
    if not engine.host.tool("enhance"):
        return {"text": await run(timing.plan("enhance", None), engine.enhance, body.kind, text)}
    try:
        return {"text": await asyncio.to_thread(engine.enhance, body.kind, text)}
    except UserError as e:
        raise HTTPException(400, str(e))


class Design(BaseModel):
    about: str = Field(max_length=1000)
    text: str = Field(max_length=600)
    language: str = "english"


@app.post("/api/designs")
def design_voice(body: Design):
    about, text = body.about.strip(), body.text.strip()
    if len(re.findall(r"\w+", about)) < 3:
        raise HTTPException(400, "Describe the voice in a few words first.")
    if body.language not in projects.CODES or body.language in engine.INDIC or engine.indic_code(text):
        raise HTTPException(400, "Write the test words in English or another listed language. Once saved, the voice can speak Hindi too.")
    if engine.usual_seconds(text) < 4:
        raise HTTPException(400, "Write a little more for the voice to say, two or three sentences.")
    claim()
    return start(design_plan(text), engine.design_job, about, text, body.language, projects.CODES[body.language])


class NewVoice(BaseModel):
    sample: str
    section: int
    name: str
    transcript: str = ""
    consent: bool = False


@app.post("/api/voices")
def create_voice(body: NewVoice):
    if not body.consent and not engine.is_designed(check_id(body.sample)):
        raise HTTPException(400, "Confirm that you have permission to clone this voice.")
    name = body.name.strip()[:60]
    if not name:
        raise HTTPException(400, "Give the voice a name.")
    try:
        return engine.add_voice(check_id(body.sample), body.section, name, body.transcript.strip()[:2000])
    except UserError as e:
        raise HTTPException(400, str(e))


@app.get("/api/voices/{vid}/sample.wav")
def voice_sample(vid: str):
    path = VOICES / check_id(vid) / "sample.wav"
    if not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="audio/wav")


@app.delete("/api/voices/{vid}")
def delete_voice(vid: str):
    if busy.anywhere():
        raise HTTPException(409, "Wait for the current job to finish first.")
    shutil.rmtree(VOICES / check_id(vid), ignore_errors=True)
    shutil.rmtree(engine.DATA / "acted" / vid, ignore_errors=True)
    return {"ok": True}


@app.get("/api/clips/{cid}.wav")
def clip_audio(cid: str, download: bool = False):
    path = CLIPS / f"{check_id(cid)}.wav"
    if not path.exists():
        raise HTTPException(404, "Not found")
    return FileResponse(path, media_type="audio/wav",
                        filename=f"awazey-{cid[:8]}.wav" if download else None)


@app.delete("/api/clips/{cid}")
def delete_clip(cid: str):
    for ext in ("wav", "json"):
        (CLIPS / f"{check_id(cid)}.{ext}").unlink(missing_ok=True)
    return {"ok": True}


def watch_window():
    """Ends the server a minute after its last page was closed. Other pages ask for news far more often than that."""
    while True:
        time.sleep(5)
        if last_seen[1] and time.monotonic() - last_seen[0] > 70:
            os._exit(0)


def watch_parent():
    sys.stdin.buffer.read()  # until window.py goes away
    os._exit(0)


if __name__ == "__main__":
    import uvicorn

    engine.host.share_voices()
    threading.Thread(target=engine.watch_idle, daemon=True).start()
    if OWN_WINDOW:
        for watch in (watch_window, watch_parent):
            threading.Thread(target=watch, daemon=True).start()

    print(f"{apps.NAME} is running at http://localhost:{PORT}")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
