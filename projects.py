"""Transcripts, dubbing and noise removal. Each project is a folder with its files and project.json."""
import json
import re
import shutil
import time
import uuid
from pathlib import Path

import numpy as np

import cleanup
import engine
import media
import samples
import timing
from engine import PROJECTS, RATE, UserError, step, stopped

CODES = {"english": "en", "hindi": "hi", "chinese": "zh", "japanese": "ja", "korean": "ko", "german": "de",
         "french": "fr", "russian": "ru", "portuguese": "pt", "spanish": "es", "italian": "it", **{name: code for name, code in engine.INDIC.items() if name != "assamese"}}  # the translator answers in Nepali when asked for Assamese
NAMES = {code: name for name, code in CODES.items()}
MIX = 48000
FULL_STOP = re.compile(r"[.!?।॥。！？…][\"'”’)]*$")
FASTEST = 1.35  # beyond this, sped-up speech sounds rushed


def folder(pid: str) -> Path:
    path = PROJECTS / pid
    if not re.fullmatch(r"[0-9a-f]{32}", pid) or not (path / "project.json").exists():
        raise UserError("That project no longer exists.")
    return path


def read(pid: str) -> dict:
    return json.loads((folder(pid) / "project.json").read_text())


def write(project: dict):
    path = PROJECTS / project["id"] / "project.json"
    path.with_suffix(".new").write_text(json.dumps(project, ensure_ascii=False))
    path.with_suffix(".new").replace(path)


def create(kind: str, name: str, **about) -> dict:
    project = {"id": uuid.uuid4().hex, "kind": kind, "name": name, "created": time.time(), "video": False,
               "seconds": 0, "language": "", "segments": [], "output": "", **about}
    (PROJECTS / project["id"]).mkdir()
    return project


def everything() -> list[dict]:
    found = [json.loads(p.read_text()) for p in PROJECTS.glob("*/project.json")]
    short = [{k: v for k, v in p.items() if k != "segments"} for p in found]
    return sorted(short, key=lambda p: -p["created"])


def attempt(project: dict, work) -> dict:
    """A first step that fails leaves nothing behind."""
    try:
        return work(project)
    except BaseException:
        shutil.rmtree(PROJECTS / project["id"], ignore_errors=True)
        raise


# ---- words ----

def windows(path: Path, longest: float = 28) -> list[tuple[int, int]]:
    """Pieces short enough for the transcriber, cut in pauses. Silence is skipped."""
    level, peak = samples.frame_levels(path)
    if peak.max() < 0.01:
        raise UserError("The recording is silent.")
    _, _, runs = samples.speech_runs(level)
    if not runs:
        raise UserError("No speech was found in that recording.")
    limit, out = int(longest * 50), []
    for a, b in runs:
        while b - a > limit:  # nobody paused: cut at the quietest moment
            c = a + limit // 2 + int(level[a + limit // 2: a + limit].argmin())
            out.append([a, c])
            a = c
        if out and b - out[-1][0] <= limit and a - out[-1][1] < 150:
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(max(0, a - 10), min(len(level), b + 10)) for a, b in out]


def sentences(words: list[dict]) -> list[dict]:
    """Groups timed words into lines, ending at full stops and pauses."""
    lines, current = [], []
    # A short pause inside a sentence should not split it, or it translates badly.
    # Without full stops to go by, pauses are the only guide.
    stops = sum(bool(FULL_STOP.search(w["word"].strip())) for w in words)
    pause = 1.6 if stops * 30 >= len(words) else 0.6

    def close():
        text = "".join(w["word"] for w in current).strip()
        if re.search(r"\w", text):
            times = []
            for w in current:  # a piece without a space before it belongs to the word before
                if not times or w["word"][:1].isspace():
                    times.append([round(w["start"], 2), round(w["end"], 2)])
                else:
                    times[-1][1] = round(w["end"], 2)
            lines.append({"start": round(current[0]["start"], 2), "end": round(max(current[-1]["end"], current[0]["start"] + 0.2), 2), "text": text, "times": times})
        current.clear()

    for w in words:
        if current:
            long = w["end"] - current[0]["start"]
            if w["start"] - current[-1]["end"] > pause or long > 14 or (long > 9 and re.search(r"[,;:،、，]$", current[-1]["word"].strip())):
                close()
        current.append(w)
        if FULL_STOP.search(w["word"].strip()) and w["end"] - current[0]["start"] > 1.2:
            close()
    if current:
        close()
    return lines


def listen(project: dict, spoken: str) -> dict:
    """Fills in the project's words. spoken is a language code, or empty to detect it."""
    import mlx.core as mx
    from mlx_audio.utils import resample_audio

    here = PROJECTS / project["id"]
    pieces, words = windows(here / "audio.wav"), []
    model = engine.get_model(engine.WHISPER)
    for i, (a, b) in enumerate(pieces):
        if stopped():
            raise UserError("Stopped.")
        step("Writing down the words", i / len(pieces))
        with samples.wave.open(str(here / "audio.wav"), "rb") as f:
            f.setpos(a * samples.HOP)
            audio = np.frombuffer(f.readframes((b - a) * samples.HOP), "<i2").astype(np.float32) / 32768
        audio16 = mx.array(np.array(resample_audio(audio, RATE, 16000), dtype=np.float32))
        options = {"word_timestamps": True, "condition_on_previous_text": False}
        result = model.generate(audio16, language=spoken or None, **options)
        if result.language == "ur" and not spoken:  # spoken Hindi and Urdu sound alike to it
            result = model.generate(audio16, language="hi", **options)
        spoken = spoken or result.language
        start = a * samples.HOP / RATE
        for s in result.segments or []:
            if s.get("no_speech_prob", 0) > 0.8 and s.get("avg_logprob", 0) < -0.8:
                continue
            timed = s.get("words") or [{"word": s["text"], "start": s["start"], "end": s["end"]}]
            words += [{"word": w["word"], "start": start + float(w["start"]), "end": start + float(w["end"])} for w in timed]
    project["segments"] = sentences(words)
    project["language"] = spoken
    if not project["segments"]:
        raise UserError("No clear speech was found in that recording.")
    return project


def cues(lines: list[dict], key: str = "text"):
    """Subtitle-sized pieces: two short lines at most, timed by their length."""
    for s in lines:
        text = re.sub(r"\s+", " ", s.get(key) or "").strip()
        if not text:
            continue
        pieces, current = [], ""
        for word in text.split(" ") if " " in text else [text[i:i + 20] for i in range(0, len(text), 20)]:
            if current and len(current) + len(word) + 1 > 76:
                pieces.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        pieces.append(current)
        total, at = sum(map(len, pieces)), s["start"]
        for piece in pieces:
            end = at + (s["end"] - s["start"]) * len(piece) / total
            middle = min((m.start() for m in re.finditer(" ", piece)), key=lambda i: abs(i - len(piece) / 2), default=None)
            if len(piece) > 40 and middle:
                piece = piece[:middle] + "\n" + piece[middle + 1:]
            yield at, end, piece
            at = end


def subtitles(lines: list[dict], key: str = "text", style: str = "srt") -> str:
    def clock(s):
        ms = round(s * 1000)
        mark = "," if style == "srt" else "."
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{mark}{ms % 1000:03d}"

    out = [] if style == "srt" else ["WEBVTT\n"]
    for n, (a, b, text) in enumerate(cues(lines, key), 1):
        out.append((f"{n}\n" if style == "srt" else "") + f"{clock(a)} --> {clock(b)}\n{text}\n")
    return "\n".join(out)


# ---- jobs ----

def take_in(project: dict) -> dict:
    here = PROJECTS / project["id"]
    step("Reading the file")
    info = media.probe(here / "source")
    if not info["audio"]:
        raise UserError("That file has no sound.")
    audio = media.read_audio(here / "source")
    engine.write_wav(here / "audio.wav", audio)
    project.update(video=info["video"], seconds=round(max(info["seconds"], len(audio) / RATE), 2))
    timing.size(project["seconds"])
    return project


def transcript_job(project: dict, spoken: str) -> dict:
    def work(p):
        write(listen(take_in(p), spoken))
        return p

    return attempt(project, work)


def translate_lines(project: dict, only: list[int] | None = None) -> dict:
    picks = range(len(project["segments"])) if only is None else only
    for done, i in enumerate(picks):
        if stopped():
            raise UserError("Stopped.")
        step(f"Translating line {done + 1} of {len(picks)}", done / len(picks))
        s = project["segments"][i]
        text, spoken, target = s["text"], project["language"], CODES[project["target"]]
        if target == "kn" and spoken != "hi":  # straight into Kannada it mixes scripts and loses nouns
            text, spoken = engine.translate(text, spoken, "hi"), "hi"
        s["translation"] = engine.translate(text, spoken, target)
    return project


def dub_start_job(project: dict, spoken: str) -> dict:
    def work(p):
        listen(take_in(p), spoken)
        write(translate_lines(p))
        return p

    return attempt(project, work)


def retranslate_job(pid: str, target: str) -> dict:
    project = read(pid)
    project["target"] = target
    write(translate_lines(project))
    return project


def own_voice(project: dict) -> Path:
    """The speaker's voice, cloned from the clearest part of the recording."""
    here = PROJECTS / project["id"]
    keep = here / "voice"
    if (keep / "voice.json").exists():
        return keep
    step("Learning the speaker's voice")
    keep.mkdir(exist_ok=True)
    best = engine.clear_parts(here / "audio.wav", keep)[0][0]
    (keep / f"{best['n']}.wav").replace(keep / "sample.wav")
    for extra in keep.glob("[0-9].wav"):
        extra.unlink()
    (keep / "voice.json").write_text(json.dumps({"name": "Original speaker", **{k: best[k] for k in ("transcript", "language")}}))
    return keep


def trim(audio: np.ndarray) -> np.ndarray:
    loud = np.flatnonzero(np.abs(audio) > 0.01)
    return audio[max(0, loud[0] - RATE // 50): loud[-1] + RATE // 12] if len(loud) else audio


def loudness(audio: np.ndarray) -> float:
    x = audio[np.abs(audio) > 0.01]
    return float(np.sqrt((x ** 2).mean())) if len(x) else 0.0


def lay_out(lengths: list[float], lines: list[dict], total: float) -> tuple[list[float], list[float]]:
    """Start and speed of every line. A long line may begin a little early, then speeds up."""
    for fastest in (FASTEST, 1.45, 1.6, 1.8, 2.0):
        starts, speeds, free = [], [], 0.0
        for i, (length, s) in enumerate(zip(lengths, lines)):
            nextline = (lines[i + 1]["start"] if i + 1 < len(lines) else total) - 0.06
            early = min(max(length - (nextline - s["start"]), 0), 0.8)
            start = max(s["start"] - early, free)
            speed = min(max(length / max(nextline - start, 0.2), 1.0), fastest)
            starts.append(start)
            speeds.append(speed)
            free = start + length / speed + 0.06
        if free <= total + 0.1:
            break
    return starts, speeds


def dub_plan(project: dict, voice: str) -> dict:
    words = " ".join(s.get("translation") or "" for s in project["segments"])
    speaker = engine.HINDI if project["target"] in engine.INDIC or voice in engine.HINDI_IDS else (
        engine.SPEECH if voice in engine.PRESET_IDS else engine.CLONE)
    return timing.plan("dub", engine.usual_seconds(words), speaker)


def dub_job(pid: str, voice: str, background: float, stability: float) -> dict:
    project = read(pid)
    here = folder(pid)
    lines = [s for s in project["segments"] if re.search(r"\w", s.get("translation") or "")]
    if not lines:
        raise UserError("There are no translated lines to speak.")
    speaker = own_voice(project) if voice == "original" else voice
    share = 0.95
    spoken = []
    for i, s in enumerate(lines):
        step(f"Speaking line {i + 1} of {len(lines)}", share * i / len(lines))
        spoken.append(trim(engine.say(s["translation"], speaker, project["target"], stability=stability)[0]))
    step("Mixing the sound", share)
    total = project["seconds"]
    starts, speeds = lay_out([len(a) / RATE for a in spoken], lines, total)
    source = here / "source"
    original = media.fit(media.read_audio(source, MIX, "stereo"), int(total * MIX))
    before = np.concatenate([original[int(s["start"] * MIX):int(s["end"] * MIX)].mean(axis=1) for s in lines])
    level = min(max(loudness(before), 0.05), 0.2)
    track = np.zeros(int(total * RATE) + RATE, np.float32)
    spans = [(s["start"], s["end"]) for s in lines]
    for s, a, start, speed in zip(lines, spoken, starts, speeds):
        a = media.change_speed(a, speed)
        a = a * (level / max(loudness(a), 1e-3))
        i = int(start * RATE)
        a = a[: max(0, len(track) - i)]
        track[i:i + len(a)] += a
        spans.append((start, start + len(a) / RATE))
        s["speed"] = round(speed, 2)
    track = media.fit(track, int(total * RATE))
    # The original stays between lines and drops to the chosen level under the new voice.
    t = np.arange(0, total, 0.01)
    under = np.zeros(len(t))
    for a, b in spans:
        under = np.maximum(under, np.clip(np.minimum(t - (a - 0.3), (b + 0.3) - t) / 0.12, 0, 1))
    gain = np.interp(np.arange(len(original)) / MIX, t, 1 - under * (1 - background)).astype(np.float32)
    wide = np.interp(np.arange(len(original)) / MIX, np.arange(len(track)) / RATE, track).astype(np.float32)
    mix = original * gain[:, None] + wide[:, None]
    mix *= min(1.0, 0.98 / max(np.abs(mix).max(), 1e-3))
    result = "output.mp4" if project["video"] else "output.wav"
    draft = here / ("draft.mp4" if project["video"] else "draft.wav")
    if not project["video"]:
        engine.write_wav(draft, mix, MIX)
    else:
        step("Saving the video", 0.97)
        media.replace_sound(source, draft, mix, MIX)
    if stopped():
        draft.unlink(missing_ok=True)
        raise UserError("Stopped.")
    draft.replace(here / result)
    project.update(output=result, made=time.time(), rushed=sum(s > 1.25 for s in speeds), voice=voice)
    write(project)
    return project


def clean_job(project: dict, better: bool = False) -> dict:
    """The same recording or video with only the speech, and what was behind the speech in a file of its own."""
    def work(p):
        here = PROJECTS / p["id"]
        take_in(p)
        full = media.read_audio(here / "source", MIX)
        audio = engine.clean_audio(full, MIX, lambda part: step("Removing the noise", part))
        behind = full - audio
        p["background"] = bool(cleanup.loudness(behind) > -60)
        if p["background"]:
            engine.write_wav(here / "background.wav", behind, MIX)
        if better:
            step("Enhancing the voice")
            audio = cleanup.enhance(audio)
            p["enhanced"] = True
        step("Saving the file")
        p["output"] = "output.mp4" if p["video"] else "output.wav"
        if p["video"]:
            media.replace_sound(here / "source", here / "output.mp4", audio, MIX)
        else:
            engine.write_wav(here / "output.wav", audio, MIX)
        write(p)
        return p

    return attempt(project, work)
