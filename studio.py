"""Video studio: styled subtitles, brand kits, new shapes and shorter pauses. The preview and the finished video are drawn by the same code."""
import functools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

import engine
import host
import hinglish
import media
import projects
import samples
import templates
import timing
import upscale
from engine import PROJECTS, RATE, UserError, step, stopped

BRANDS = engine.DATA / "brands"
BRANDS.mkdir(parents=True, exist_ok=True)
FONTS = engine.DATA / "fonts"
FONTS.mkdir(parents=True, exist_ok=True)
SOUND = 48000
LARGEST = 3840
SHAPES = {"original": None, "tall": (1080, 1920), "portrait": (1080, 1350), "square": (1080, 1080), "wide": (1920, 1080)}

# most: words shown at once. grow: letter size against the shorter side of the picture.
STYLES = {
    "highlight": {"name": "Highlight", "about": "The spoken word gets a colour box", "most": 6, "grow": .08, "colour": "#2f6bff"},
    "pop": {"name": "Bold pop", "about": "Big capitals, a few words at a time", "most": 3, "grow": .115, "colour": "#ffd60a"},
    "single": {"name": "One word", "about": "One large word at a time", "most": 1, "grow": .19, "colour": "#ffd60a", "font": "Impact"},
    "headline": {"name": "Headline", "about": "One key word large, the rest small", "most": 5, "grow": .078, "colour": "#ffd60a"},
    "paper": {"name": "Paper", "about": "Dark words on a paper strip", "most": 6, "grow": .07, "colour": "#e8452c"},
    "clean": {"name": "Clean", "about": "Plain white lines, nothing moves", "most": 9, "grow": .062, "colour": "#ffffff"},
    "behind": {"name": "Behind you", "about": "The key word stands behind the person", "most": 6, "grow": .075, "colour": "#ffffff"},
    "editorial": {"name": "Editorial", "about": "Plain words and one in tall slanted letters", "most": 4, "grow": .08, "colour": "#ffffff"},
    "scatter": {"name": "Scatter", "about": "Words land left and right and build up", "most": 6, "grow": .095, "colour": "#ffffff"},
    "notes": {"name": "Notes", "about": "Paper strips and a taped key word", "most": 5, "grow": .072, "colour": "#f4c93a", "font": "American Typewriter"},
    "duo": {"name": "Script duo", "about": "Handwriting with heavy capitals", "most": 5, "grow": .074, "colour": "#ffd54a"},
    "tall": {"name": "Tall", "about": "Narrow stretched capitals", "most": 4, "grow": .115, "colour": "#fbf3b0", "font": "DIN Condensed"},
    "sticker": {"name": "Sticker", "about": "Round capitals with a hard shadow", "most": 4, "grow": .08, "colour": "#ffe680", "font": "Arial Rounded MT Bold"},
    "cinema": {"name": "Cinema", "about": "Small, calm, words fade in", "most": 6, "grow": .056, "colour": "#ff5a4d", "font": "Helvetica Neue"},
}
STYLES = {**{k: {**t, "group": "premium"} for k, t in templates.TEMPLATES.items()}, **STYLES}
INDIC = [(r"[\u0900-\u097f]", "ITF Devanagari", 1.22), (r"[\u0980-\u09ff]", "Kohinoor Bangla", 1.12), (r"[\u0a80-\u0aff]", "Kohinoor Gujarati", 1.12),
         (r"[\u0b80-\u0bff]", "Tamil Sangam MN", 1.0), (r"[\u0c00-\u0c7f]", "Kohinoor Telugu", 1.12), (r"[\u0c80-\u0cff]", "Kannada Sangam MN", 1.05)]
# Fonts that come with macOS. (name, family, bold, italic). The second list is for Hindi letters.
LATIN = {"avenir": ("Avenir Next Heavy", "Avenir Next Heavy", 0, 0), "helvetica": ("Helvetica", "Helvetica Neue", 1, 0), "futura": ("Futura", "Futura", 1, 0), "gill": ("Gill Sans", "Gill Sans", 1, 0),
         "impact": ("Impact", "Impact", 0, 0), "din": ("DIN Condensed", "DIN Condensed", 1, 0), "condensed": ("Avenir Condensed", "Avenir Next Condensed Heavy", 0, 0),
         "round": ("Arial Rounded", "Arial Rounded MT Bold", 0, 0), "georgia": ("Georgia", "Georgia", 1, 0), "baskerville": ("Baskerville", "Baskerville", 1, 0), "didot": ("Didot", "Didot", 1, 0),
         "bodoni": ("Bodoni", "Bodoni 72", 1, 0), "rockwell": ("Rockwell", "Rockwell", 1, 0), "optima": ("Optima", "Optima", 1, 0), "typewriter": ("American Typewriter", "American Typewriter", 1, 0),
         "menlo": ("Menlo", "Menlo", 1, 0), "bradley": ("Bradley Hand", "Bradley Hand", 1, 0), "marker": ("Marker Felt", "Marker Felt", 1, 0), "noteworthy": ("Noteworthy", "Noteworthy", 1, 0),
         "chalk": ("Chalkduster", "Chalkduster", 0, 0), "snell": ("Snell Roundhand", "Snell Roundhand", 1, 0), "brush": ("Brush Script", "Brush Script MT", 0, 0), "copperplate": ("Copperplate", "Copperplate", 1, 0)}
DEVANAGARI = {"hindi-bold": ("ITF Bold", "ITF Devanagari", 1, 0), "hindi-slant": ("ITF Slanted", "ITF Devanagari", 1, 1), "hindi-light": ("Kohinoor Light", "Kohinoor Devanagari", 0, 0),
              "hindi-sangam": ("Sangam", "Devanagari Sangam MN", 1, 0), "hindi-shree": ("Shree 714", "Shree Devanagari 714", 1, 0), "hindi-shree-slant": ("Shree 714 Slanted", "Shree Devanagari 714", 1, 1),
              "hindi-classic": ("Devanagari Classic", "Devanagari MT", 1, 0)}
if not host.MAC:  # the fonts of a Windows computer
    LATIN = {"helvetica": ("Arial", "Arial", 1, 0), "impact": ("Impact", "Impact", 0, 0), "georgia": ("Georgia", "Georgia", 1, 0), "gill": ("Trebuchet", "Trebuchet MS", 1, 0),
             "typewriter": ("Courier New", "Courier New", 1, 0), "menlo": ("Consolas", "Consolas", 1, 0), "snell": ("Segoe Script", "Segoe Script", 1, 0), "marker": ("Segoe Print", "Segoe Print", 1, 0)}
    DEVANAGARI = {"hindi-sangam": ("Nirmala", "Nirmala UI", 1, 0)}
# Open fonts that ship with the app, one folder per family: fonts/<family>/<cut>/font.ttf
FAMILIES = {"poppins": "Poppins", "cormorant": "Cormorant Garamond"}
CUTS = {"thin": "Thin", "extralight": "Extra Light", "light": "Light", "regular": "Regular", "medium": "Medium", "semibold": "Semi Bold", "bold": "Bold", "extrabold": "Extra Bold", "black": "Black"}
BUNDLED = {f"{f}-{c}{lean}": (f"{name} {'' if lean and c == 'regular' else cut + ' '}{'Italic' if lean else ''}".strip(), engine.ROOT / "fonts" / f / (c + lean) / "font.ttf")
           for f, name in FAMILIES.items() for lean in ("", "-italic") for c, cut in CUTS.items() if (engine.ROOT / "fonts" / f / (c + lean) / "font.ttf").exists()}
SMALL_WORDS = set("a an the and or of to in on is are was it its this that for with you your we our i me my be so as at by from not no do does did have has "
                  "hai hain ho hoon tha thi the ka ki ke ko se me mein par pe aur ya to toh bhi hi ye yeh wo woh ek jo na nahi kya aap hum main aapko aapka aapki hamara hamari hamare humara aisa aise kuch jab tab ab sab har is us in bahut liye wala wali wale raha rahi rahe karna karte karta kar will can your they them he she just very really more hota hoti hote hua hui hue maine mene tumne usne unhone humne jo log lekin magar phir fir abhi behind before after about into over under then than been being those these there their here who which what when where how why all any some me us ask get got also only told built kyun kaise kaun kahan aaj kal agar warna sirf".split())


# ---- pictures in ----

def curve(kind: int) -> str:
    """A colour table that turns phone HDR (HLG 18, PQ 16) into ordinary video colours."""
    path = Path(tempfile.gettempdir()) / f"awazey-hdr-{kind}-1.cube"
    if not path.exists():
        n = 33
        axis = np.linspace(0, 1, n)
        b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
        x = np.stack([r, g, b], -1).reshape(-1, 3)
        if kind == 18:
            light = np.where(x <= .5, x * x / 3, (np.exp((x - .55991073) / .17883277) + .28466892) / 12)
            luma = light @ [.2627, .678, .0593]
            nits = 1000 * light * np.maximum(luma, 1e-6)[:, None] ** .2
        else:
            p = x ** (1 / 78.84375)
            nits = 10000 * (np.maximum(p - .8359375, 0) / (18.8515625 - 18.6875 * p)) ** (1 / .1593017578125)
        y = np.maximum(nits / 203 @ np.array([[1.6605, -.1246, -.0182], [-.5876, 1.1329, -.1006], [-.0728, -.0083, 1.1187]]), 0)
        top = y.max(1, keepdims=True)
        knee = .6
        y = np.where(top > knee, y / np.maximum(top, 1e-6) * (knee + (1 - knee) * (1 - np.exp(-(top - knee) / (1 - knee)))), y)
        y = np.clip(y, 0, 1) ** (1 / 2.2)
        new = path.with_suffix(f".{uuid.uuid4().hex}")
        new.write_text(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % tuple(v) for v in y))
        new.replace(path)
    return str(path)


def filtered(width: int, height: int, *filters):
    """Sends pictures through FFmpeg filters, one in and one out."""
    graph = av.filter.Graph()
    source = graph.add_buffer(width=width, height=height, format="bgr24" if filters[0][0] != "lut3d" else "rgb48le", time_base=Fraction(1, 90000))
    chain = [source] + [graph.add(name, **(host.drawn(settings) if name == "ass" else settings)) for name, settings in filters] + [graph.add("buffersink")]
    for a, b in zip(chain, chain[1:]):
        a.link_to(b)
    graph.configure()
    count = 0

    def send(image: np.ndarray, seconds: float | None = None) -> np.ndarray:
        nonlocal count
        frame = av.VideoFrame.from_ndarray(image, format="bgr24" if image.dtype == np.uint8 else "rgb48le")
        count = max(count + 1, round((seconds or 0) * 90000))
        frame.pts, frame.time_base = count, Fraction(1, 90000)
        source.push(frame)
        return chain[-1].pull().to_ndarray(format="bgr24")

    return send


class Reader:
    """Upright pictures in ordinary colours, with their time in seconds."""

    def __init__(self, path: Path, longest: int = LARGEST):
        self.file = av.open(str(path))
        self.stream = next(s for s in self.file.streams.video if not s.disposition & av.stream.Disposition.attached_pic)
        self.stream.thread_type = "AUTO"
        self.start = max(0.0, (self.file.start_time or 0) / av.time_base)
        self.longest, self.hdr = longest, None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.file.close()

    def raw(self, most_fps: float = 31):
        keep = max(1, int(np.ceil(float(self.stream.average_rate or 25) / most_fps - .01)))
        for n, frame in enumerate(self.file.decode(self.stream)):
            if n % keep == 0:
                yield max(0.0, (frame.time or 0) - self.start), frame

    def picture(self, frame) -> np.ndarray:
        scale = min(1.0, self.longest / max(frame.width, frame.height))
        w, h = int(frame.width * scale) // 2 * 2, int(frame.height * scale) // 2 * 2
        if frame.color_trc in (16, 18):
            deep = frame.reformat(w, h, "rgb48le", src_colorspace=9).to_ndarray()
            if not self.hdr:
                self.hdr = filtered(w, h, ("lut3d", {"file": curve(int(frame.color_trc))}))
            image = self.hdr(deep)
        else:
            unknown = frame.colorspace == 2 and min(frame.width, frame.height) >= 700  # players take unmarked HD video as BT.709
            image = frame.reformat(w, h, "bgr24", src_colorspace="ITU709" if unknown else None).to_ndarray()
        turns = media.rotation(frame)
        return np.ascontiguousarray(np.rot90(image, turns)) if turns else image


@functools.lru_cache(maxsize=4)
def picture_at(path: str, seconds: float) -> np.ndarray:
    with Reader(Path(path), 1920) as video:
        video.file.seek(int((seconds + video.start) * av.time_base), backward=True)
        last = None
        for t, frame in video.raw(1000):
            last = frame
            if t >= seconds - .001:
                break
        if last is None:
            raise UserError("That moment of the video could not be read.")
        image = video.picture(last)
    image.flags.writeable = False
    return image


# ---- where to look ----

def look(path: Path, tick=lambda t: None) -> dict:
    """Where the main face is, four times a second, and when the shot changes."""
    points, cuts, times, lines, proc, seer = [], [], [], [], None, None
    before, usual = None, 4.0
    try:
        with Reader(path, 960) as video:
            size, following = None, 0.0
            for t, frame in video.raw():
                tiny = frame.reformat(64, 36, "gray").to_ndarray().astype(np.float32)
                if before is not None:
                    change = float(np.abs(tiny - before).mean())
                    if change > max(18, 5 * usual):
                        cuts.append(round(t, 3))
                        following = t
                    else:
                        usual += .1 * (change - usual)
                before = tiny
                if t < following:
                    continue
                following = t + .25
                image = video.picture(frame)
                if proc is None:
                    size = image.shape[1], image.shape[0]
                    if not host.tool("faces"):
                        seer = seer or host.Faces(*size)
                        face = seer(image)
                        if face:
                            points.append([round(t, 3), *(round(v, 4) for v in face)])
                        tick(t)
                        if stopped():
                            raise UserError("Stopped.")
                        continue
                    proc = subprocess.Popen([str(host.tool("faces")), *map(str, size)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    reader = threading.Thread(target=lambda: lines.extend(proc.stdout), daemon=True)
                    reader.start()
                proc.stdin.write(cv2.cvtColor(image, cv2.COLOR_BGR2BGRA).tobytes())
                times.append(t)
                tick(t)
                if stopped():
                    raise UserError("Stopped.")
        if proc:
            proc.stdin.close()
            reader.join(60)
            for t, line in zip(times, lines):
                face = json.loads(line)
                if face:
                    (x, y), tall = np.mean(face["contour"], 0), np.ptp(np.array(face["contour"])[:, 1])
                    points.append([round(t, 3), round(float(x) / size[0], 4), round(float(y) / size[1], 4), round(float(tall) / size[1], 4)])
    except BrokenPipeError:
        points = []  # frame the middle instead
    finally:
        if proc and proc.poll() is None:
            proc.kill()
    return {"points": points, "cuts": cuts}


def follow(track: dict, seconds: float):
    """A calm camera: still while the person stays about where they are, slow when they move, and a jump only where the shot changes."""
    edges = [0.0, *track["cuts"], seconds + 1e6]
    shots = []
    for a, b in zip(edges, edges[1:]):
        inside = np.array([p for p in track["points"] if a - .001 <= p[0] < b])
        if not len(inside):
            shots.append((a, None))
            continue
        t, xy = inside[:, 0], inside[:, 1:]
        if np.ptp(np.percentile(xy[:, 0], [5, 95])) < .1 and np.ptp(np.percentile(xy[:, 1], [5, 95])) < .14:
            shots.append((a, (t[:1], np.median(xy, 0)[None])))
            continue
        even = np.arange(t[0], t[-1] + .1, .1)
        near = np.stack([np.interp(even, t, xy[:, k]) for k in (0, 1, 2)], 1)
        wide = np.exp(-.5 * (np.arange(-20, 21) / 8) ** 2)
        near = np.stack([np.convolve(np.pad(near[:, k], 20, mode="edge"), wide / wide.sum(), "valid") for k in (0, 1, 2)], 1)
        shots.append((a, (even, near)))
    starts = [s[0] for s in shots]

    def at(when: float) -> tuple[float, float, float]:
        """Across, down, and how tall the lower face is. 0 where nobody is seen."""
        path = shots[max(0, int(np.searchsorted(starts, when + 1e-4, side="right")) - 1)][1]
        return (.5, .42, 0.0) if path is None else tuple(float(np.interp(when, path[0], path[1][:, k])) for k in (0, 1, 2))

    return at


def shape_of(shape: str, width: int, height: int) -> tuple[int, int]:
    if SHAPES[shape]:
        return SHAPES[shape]
    scale = min(1.0, LARGEST / max(width, height))
    return int(width * scale) // 2 * 2, int(height * scale) // 2 * 2


def cut_out(w: int, h: int, width: int, height: int, fit: bool, at: tuple) -> tuple[float, int, int, int, int]:
    """Scale, and the part of the picture that fills the new shape."""
    scale = max(width / w, height / h)
    cw, ch = min(w, round(width / scale)), min(h, round(height / scale))
    x = int(np.clip(at[0] * w - cw / 2, 0, w - cw)) if not fit else (w - cw) // 2
    y = int(np.clip(at[1] * h - ch * .42, 0, h - ch)) if not fit else (h - ch) // 2
    return scale, x, y, cw, ch


def place(image: np.ndarray, width: int, height: int, fit: bool, at: tuple) -> np.ndarray:
    """The picture in its new shape: cut around the face, or whole on a soft copy of itself."""
    h, w = image.shape[:2]
    if (w, h) == (width, height):
        return image.copy()
    scale, x, y, cw, ch = cut_out(w, h, width, height, fit, at)
    part = image[y:y + ch, x:x + cw]
    if not fit or abs(width / height - w / h) < .01:
        return cv2.resize(part, (width, height), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    soft = cv2.GaussianBlur(cv2.resize(part, (max(2, width // 16), max(2, height // 16)), interpolation=cv2.INTER_AREA), (0, 0), 3)
    out = (cv2.resize(soft, (width, height), interpolation=cv2.INTER_CUBIC) * .6).astype(np.uint8)
    scale = min(width / w, height / h)
    nw, nh = min(width, round(w * scale)), min(height, round(h * scale))
    x, y = (width - nw) // 2, (height - nh) // 2
    out[y:y + nh, x:x + nw] = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    return out


# ---- pauses ----

def kept(folder: Path, segments: list[dict], seconds: float, pause: float) -> list[tuple[float, float]]:
    """The parts that stay when every pause longer than this is made short."""
    whole = [(0.0, seconds)]
    if not pause or not (folder / "audio.wav").exists():
        return whole
    level, peak = samples.frame_levels(folder / "audio.wav")
    if not len(level) or peak.max() < .01:
        return whole
    talk = [(a / 50, b / 50) for a, b in samples.speech_runs(level)[2]]
    # Quiet words count too. A very long "word" is really a word and the silence after it.
    talk += [(a, b) for s in segments for a, b in s.get("times", []) if b - a < .8]
    if not talk:
        return whole
    joined = []
    for a, b in sorted(talk):
        if joined and a - joined[-1][1] <= pause:
            joined[-1][1] = max(joined[-1][1], b)
        else:
            joined.append([a, b])
    out = []
    for a, b in joined:
        a, b = max(0.0, a - .12), min(seconds, b + .18)
        if out and a <= out[-1][1]:
            out[-1] = out[-1][0], b
        elif b > a:
            out.append((a, b))
    return out


def mover(parts: list[tuple[float, float]]):
    """Old time to new time."""
    starts, ends = np.array(parts).T
    before = np.concatenate([[0], np.cumsum(ends - starts)])

    def new(t: float) -> float:
        i = max(0, int(np.searchsorted(starts, t, side="right")) - 1)
        return float(before[i] + np.clip(t - starts[i], 0, ends[i] - starts[i]))

    return new


def joined_sound(sound: np.ndarray, parts: list[tuple[float, float]]) -> np.ndarray:
    fade, out = int(.008 * SOUND), []
    for n, (a, b) in enumerate(parts):
        piece = sound[round(a * SOUND):round(b * SOUND)].copy()
        if len(piece) > 2 * fade:
            ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
            if n:
                piece[:fade] *= ramp
            if n < len(parts) - 1:
                piece[-fade:] *= ramp[::-1]
        out.append(piece)
    return np.concatenate(out)


def as_finished(project: dict) -> list[dict]:
    """The lines with the times they have in the finished video, where pauses may be gone."""
    if not project.get("output") or not project.get("parts"):
        return project["segments"]
    new = mover(project["parts"])
    return [{**s, "start": new(s["start"]), "end": new(s["end"])} for s in project["segments"]]


# ---- words ----

def split(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) > 12 and text.count(" ") * 12 < len(text) and re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text):
        return re.findall(r".{1,5}[、。，！？,.!?]?", text)  # no spaces between words
    return text.split(" ") if text else []


INTO = {**projects.NAMES, "hinglish": "hinglish"}  # languages the subtitles can be translated into


def said(segment: dict, letters: str) -> str:
    """The words of a line as they are spoken, in English letters, or in another language."""
    if letters == "english":
        return segment.get("translation") or segment["text"]
    return (segment.get("other") or {}).get(letters) or segment["text"]


def timed(segment: dict, key: str) -> list[dict]:
    """Every word with its time. Words the user added or took away share out the time of that line."""
    words, times = split(segment.get(key) or segment.get("text")), segment.get("times") or [[segment["start"], segment["end"]]]
    if not words:
        return []
    if len(words) != len(times):
        spots = np.concatenate([[0], np.cumsum([len(w) + 1 for w in words])]) / sum(len(w) + 1 for w in words)
        known = np.linspace(0, 1, len(times) + 1)
        at = np.interp(spots, known, [*(t[0] for t in times), times[-1][1]])
        times = list(zip(at, at[1:]))
    return [{"text": w, "start": float(a), "end": float(max(b, a + .05))} for w, (a, b) in zip(words, times)]


def em(text: str) -> float:
    """About how wide a text is, in letter heights."""
    total = 0.0
    for c in text:
        mark = unicodedata.category(c)
        if mark in ("Mn", "Me", "Cf"):
            continue
        total += (.3 if mark == "Mc" else .8 if "\u0b80" <= c <= "\u0cff" else .62 if "\u0900" <= c <= "\u0b7f" else 1.0 if c > "\u2fff" else .28 if c in " .,'!|:;iljI" else .4 if c in "tfr-()" else
                  .86 if c in "mwMW@%" else .68 if c.isupper() else .6 if c.isdigit() else .56)
    return total


def groups(words: list[dict], most: int, room: float) -> list[list[dict]]:
    """Words that share the screen: up to a pause, the end of a sentence, or a full line."""
    out = []
    for w in words:
        last = out[-1] if out else None
        if (not last or w.get("first") or len(last) >= most or w["start"] - last[-1]["end"] > .7 or re.search(r"[.!?।…]$", last[-1]["text"])
                or em(" ".join(x["text"] for x in [*last, w])) > room or re.search(r"[,;:،]$", last[-1]["text"]) and len(last) * 2 >= most):
            out.append([w])
        else:
            last.append(w)
    if most > 2:  # no lonely word at the end of a sentence
        for a, b in zip(out, out[1:]):
            if len(b) == 1 and len(a) > 2 and b[0]["start"] - a[-1]["end"] < .3 and not re.search(r"[.!?।…,]$", a[-1]["text"]):
                b.insert(0, a.pop())
    return out


def small(word: str) -> bool:
    return hinglish.to_roman(word).lower().strip(".,!?") in SMALL_WORDS


def bgr(colour: str) -> str:
    return f"&H{colour[5:7]}{colour[3:5]}{colour[1:3]}&".upper()


def on(colour: str) -> str:
    """Black or white, whichever reads better on this colour."""
    r, g, b = (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return "#111111" if .2126 * r ** 2.2 + .7152 * g ** 2.2 + .0722 * b ** 2.2 > .3 else "#ffffff"


def stamp(t: float) -> str:
    c = round(max(0, t) * 100)
    return f"{c // 360000}:{c // 6000 % 60:02d}:{c // 100 % 60:02d}.{c % 100:02d}"


@functools.lru_cache(maxsize=4000)
def measured(text: str) -> tuple[float, float, float]:
    """Real width and height of one styled word, and how far its middle is below the middle of its line, as shares of its font size."""
    with tempfile.TemporaryDirectory() as spare:
        file = Path(spare) / "one.ass"
        folder, text = text.split("|", 1)
        file.write_text(head_of(1600, 300) + "Style: one,Avenir Next,100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1\n" + EVENTS
                        + "Dialogue: 0,0:00:00.00,0:00:09.00,one,,0,0,0,,{\\q2\\pos(800,150)}" + text + "\n")
        image = filtered(1600, 300, ("ass", {"filename": str(file), **({"fontsdir": folder} if folder else {})}))(np.zeros((300, 1600, 3), np.uint8), 1)
    ys, xs = np.nonzero(image[:, :, 1] > 60)
    return ((xs.max() - xs.min() + 1) / 100, (ys.max() - ys.min() + 1) / 100, ((ys.max() + ys.min()) / 2 - 150) / 100) if len(xs) else (.5, .5, 0.0)


EVENTS = "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"


def head_of(width: int, height: int) -> str:
    return (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: None\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
            "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")


# Two voices in one line: how the small words and the key word look. (font, bold, italic, size, capitals)
PAIRS = {"headline": (("Georgia", 0, 1, .92, 0), ("Avenir Next", 1, 0, 2.5, 0)), "editorial": (("Helvetica Neue", 1, 0, .8, 0), ("Bodoni 72", 1, 1, 2.9, 0)),
         "duo": (("Snell Roundhand", 1, 0, 1.5, 0), ("Impact", 0, 0, 2.3, 1)), "behind": (("Helvetica Neue", 1, 0, .85, 0), ("Helvetica Neue", 1, 0, 9, 0)),
         "scatter": (("Helvetica Neue", 1, 0, 1, 0), ("Bodoni 72", 1, 1, 1.7, 0))}


def written(words: list[dict], options: dict, width: int, height: int, brand: dict | None, face=lambda t: None) -> tuple[str, str, list]:
    """The subtitles as an ASS file, those that stay under the person, and the words that go behind the person: when, how large, and their own ASS file once their height is known.
    face: where the main face is in the finished picture at a moment, as x, y and height in pixels."""
    if options["style"] in templates.TEMPLATES:
        return templates.written(sys.modules[__name__], words, options, width, height, brand, face)
    name, style = options["style"], STYLES[options["style"]]
    brand = brand or {}
    accent = options.get("colour") or brand.get("colour") or style["colour"]
    ink = brand.get("ink") or style.get("ink", "#ffffff")
    own = font_of(options, brand)
    fonts = own["folder"] if own else ""
    size = min(width, height) * style["grow"] * options.get("size", 1)
    font = own["family"] if own else style.get("font", "Avenir Next")
    side = width * .07
    room = (width - 2 * side) / size / (.97 if fonts else .8)  # letters are narrower than their height
    tall = height > width * 1.2
    where = options.get("place", "bottom")
    margin = height * ({"bottom": .19, "top": .13}.get(where, 0) if tall else .075)
    align = {"bottom": 2, "middle": 5, "top": 8}[where]

    def look_of(key, colour, edge, box=False, outline=0.0, shadow=0.0, back="&H78000000", at=align):
        plain = lambda c: "&H00" + bgr(c)[2:8]
        return (f"Style: {key},{font},{size:.1f},{plain(colour)},{plain(colour)},{plain(edge)},{back},{-1 if not own or own["bold"] else 0},0,0,0,100,100,0,0,{3 if box else 1},"
                f"{outline:.1f},{shadow:.1f},{at},{side:.0f},{side:.0f},{margin:.0f},1\n")

    head = head_of(width, height)
    if name == "highlight":
        head += look_of("text", ink, "#000000", outline=size * .05, shadow=size * .03) + look_of("box", accent, accent, True, size * .12)
    elif name in ("pop", "single"):
        head += look_of("text", ink, "#000000", outline=size * .085, shadow=size * .05)
    elif name == "headline":
        head += look_of("text", ink, "#000000", outline=size * .035, shadow=size * .05)
    elif name == "paper":
        head += look_of("text", "#1b1a17", "#f8f2e4", True, size * .24) + look_of("over", "#1b1a17", "#f8f2e4")
    elif name == "sticker":
        head += look_of("text", accent, "#14203a", outline=size * .06, shadow=size * .09, back="&H003A2014")
    elif name == "notes":
        head += look_of("text", "#1d1c1a", "#fbf8f0", True, size * .26, at=5) + look_of("tape", on(accent), accent, True, size * .16, at=5)
    elif name == "clean":
        head += look_of("text", ink, "#000000", outline=size * .045, shadow=size * .035)
    else:  # a soft shadow and no edge
        head += look_of("text", ink, "#000000", outline=size * .012, shadow=size * .05, back="&H70000000")
    head += EVENTS

    squeeze = 1.0  # makes a line smaller when one word alone is wider than the picture

    def letters(text: str, bigger: float = 1.0, kind: tuple | None = None, tight: float = 0) -> str:
        """One word with the font its script needs. Indian letters join up, so they are never moved closer or further apart."""
        shown = text.replace("\\", "/").replace("{", "(").replace("}", ")")
        bigger *= 1 if kind else squeeze
        for found, family, scale in INDIC:
            if re.search(found, shown):
                if own and found in own["scripts"]:
                    return f"{{\\fn{own['family']}\\b{own['bold']}\\i{own['italic']}\\fsp0\\fs{size * bigger * (1.1 if fonts else scale):.1f}}}{shown}"
                return f"{{\\fn{family}\\b1\\i0\\fsp0\\fs{size * bigger * scale:.1f}}}{shown}"
        mine = own and "latin" in own["scripts"]
        family, bold, italic = (own["family"], own["bold"], own["italic"]) if mine else (style.get("font", "Avenir Next"), 1, 0) if not kind else kind[:3]
        if kind and kind[4]:
            shown = shown.upper()
        return f"{{\\fn{family}\\b{bold}\\i{italic}\\fsp{-size * bigger * tight:.1f}\\fs{size * bigger:.1f}}}{shown}"

    def real(text: str, kind: tuple | None = None) -> tuple[float, float, float]:
        """Width and height of a word at size 1."""
        nonlocal squeeze
        squeeze = 1.0
        return measured(fonts + "|" + re.sub(r"\\fs[\d.]+", r"\\fs100", letters(text, 1, kind)))

    def broken(texts: list[str]) -> int | None:
        """Before which word the second line starts, when one line is not enough."""
        if em(" ".join(texts)) <= room * .92 or len(texts) < 2:
            return None
        return min(range(1, len(texts)), key=lambda i: abs(em(" ".join(texts[:i])) - em(" ".join(texts[i:]))))

    def line(layer, a, b, key, text):
        return f"Dialogue: {layer},{stamp(a)},{stamp(b)},{key},,0,0,0,,{text}\n"

    def main_word(texts: list[str]) -> int:
        return max(range(len(texts)), key=lambda i: (bool(re.search(r"\d", texts[i])), not small(texts[i]), em(texts[i]), -i))

    lines = 2 if name in ("highlight", "pop", "clean", "paper", "tall") else 1
    wide = room * (.88 * lines if name not in ("scatter", "behind") else 1.6)
    if name == "duo":
        wide *= .8
    sets = groups(words, style["most"], wide if name != "single" else 1e9)
    out, spans = [], []
    enter = "{\\fscx82\\fscy82\\t(0,90,\\fscx100\\fscy100)}"
    soft = "\\alpha&HFF&\\blur8\\t(0,140,\\alpha&H00&\\blur0.6)"
    bare = lambda t: re.sub(r"^[\"'“‘(]+|[,.;:।\"'”’)]+$", "", t) or t
    for n, group in enumerate(sets):
        begin = group[0]["start"]
        finish = max(group[-1]["end"] + .35, begin + .3)
        if n + 1 < len(sets):
            following = sets[n + 1][0]["start"]
            finish = following if following - group[-1]["end"] < .6 else min(finish, following)
        texts = [w["text"] if name in ("highlight", "paper", "clean", "cinema") else bare(w["text"]) for w in group]
        if name in ("pop", "single", "sticker", "tall"):
            texts = [t.upper() for t in texts]
        if name in ("highlight", "pop", "paper", "clean", "tall", "sticker", "cinema"):
            squeeze = min(1.0, *((width - 2 * side) / size / real(t)[0] for t in texts if len(t) > 9), 1.0)
        moments = [begin, *(max(begin, w["start"]) for w in group[1:]), finish]
        spans.append({"line": True, "from": begin, "to": finish})
        steps = [(i, a, b) for i, (a, b) in enumerate(zip(moments, moments[1:])) if round(b * 100) > round(a * 100)]
        second = broken(texts)
        gap = [("\\N" if i == second else " ") if i else "" for i in range(len(texts))]
        key = main_word(texts)

        if name == "clean":
            out.append(line(1, begin, finish, "text", "{\\blur1}" + "".join(g + letters(t) for g, t in zip(gap, texts))))
        elif name == "highlight":
            for i, a, b in steps:
                out.append(line(0, a, b, "box", "{\\alpha&HFF&}" + "".join(g + ("{\\alpha&H00&}" if j == i else "") + letters(t) + ("{\\alpha&HFF&}" if j == i else "")
                                                                         for j, (g, t) in enumerate(zip(gap, texts)))))
                out.append(line(1, a, b, "text", "".join(g + (f"{{\\c{bgr(on(accent))}\\bord0\\shad0}}" if j == i else "") + letters(t) + (
                    f"{{\\c{bgr(ink)}\\bord{size * .05:.1f}\\shad{size * .03:.1f}}}" if j == i else "") for j, (g, t) in enumerate(zip(gap, texts)))))
        elif name == "pop":
            for i, a, b in steps:
                out.append(line(1, a, b, "text", (enter if not i else "") + "".join(g + f"{{\\c{bgr(accent if j == i else ink)}}}" + letters(t) for j, (g, t) in enumerate(zip(gap, texts)))))
        elif name == "single":
            for i, a, b in steps:
                strong = re.search(r"\d", texts[i]) or len(texts[i]) > 4 and not small(texts[i])
                bigger = min(1.0, (width - 2 * side) / size / real(texts[i])[0])
                out.append(line(1, a, b, "text", enter + f"{{\\c{bgr(accent if strong else ink)}}}" + letters(texts[i], bigger)))
        elif name == "paper":
            out.append(line(0, begin, finish, "text", "".join(g + letters(t) for g, t in zip(gap, texts))))
            for i, a, b in steps:  # drawn once more on top, or the strip of the second line covers the feet of the first
                out.append(line(1, a, b, "over", "".join(g + f"{{\\c{bgr(accent if j == i else '#1b1a17')}}}" + letters(t) for j, (g, t) in enumerate(zip(gap, texts)))))
        elif name == "sticker":
            for i, a, b in steps:
                out.append(line(1, a, b, "text", (enter if not i else "") + "".join(g + letters(t, 1.0) for g, t in zip(gap, texts))))
        elif name == "cinema":
            for i, a, b in steps:
                out.append(line(1, a, b, "text", "".join(g + "{" + ("\\alpha&H00&\\blur0.6" if j < i else soft if j == i else "\\alpha&HFF&") + f"\\c{bgr(accent if j == key and not small(t) else ink)}}}" + letters(t)
                                                       for j, (g, t) in enumerate(zip(gap, texts)))))
        elif name == "tall":
            for i, a, b in steps:
                out.append(line(1, a, b, "text", f"{{\\fscy165\\c{bgr(accent)}\\blur0.6}}" + "".join(g + ("{\\alpha&H00&}" if j <= i else "{\\alpha&HFF&}") + letters(t, tight=.012) for j, (g, t) in enumerate(zip(gap, texts)))))
        elif name == "notes":
            # Strips of paper with the key word on tape between them, in the order they are said.
            turn, shift, tape = (1.6, -1.8, 1.0, -1.2)[n % 4], width * (.03 if n % 2 else -.03), ("Courier New", 1, 0, 1, 1)
            strips = [r for r in (range(key), [key], range(key + 1, len(texts))) if len(r)]
            step_down = size * 1.36
            y = {2: height - margin - size * .5 - step_down * (len(strips) - 1), 5: height / 2 - step_down * (len(strips) - 1) / 2, 8: margin + size * .6}[align]
            for k, strip in enumerate(strips):
                loud = key in strip
                kind = tape if loud else None
                fit_in = min(1.25 if loud else 1.0, width * .82 / size / max(.1, sum(real(texts[i], kind)[0] + .28 for i in strip)))
                lean, aside = (-turn * 1.4, -shift * 1.5) if loud else (turn, shift)
                out.append(line(int(loud), moments[strip[0]], finish, "tape" if loud else "text", f"{{\\pos({width / 2 + aside:.0f},{y + k * step_down:.0f})\\frz{lean:.1f}\\t(0,60,\\fscx105\\fscy105)\\t(60,120,\\fscx100\\fscy100)}}"
                                + " ".join(letters(texts[i], fit_in, kind) for i in strip)))
        elif name == "scatter":
            # Every word finds its own place, left and right in turn, and stays until the thought is finished.
            low, high = PAIRS[name]
            rows, tilt = [], (0, 0, 0)
            sizes = [min(high[3] if i == key and len(texts) > 1 else 1.0 if i % 3 else 1.12, (width - 2 * side) / size / real(t, high if i == key and len(texts) > 1 else low)[0]) for i, t in enumerate(texts)]
            spots, y = [], 0.0
            for i, t in enumerate(texts):
                y += size * (.56 if i and i != key and i - 1 != key else 1.0 * sizes[i] if i else 0)
                spots.append(y)
            top = {2: height - margin * (.75 if tall else 1) - y, 5: (height - y) / 2, 8: margin + size * .6}[align]
            for i, t in enumerate(texts):
                loud = i == key and len(texts) > 1
                anchor, x = (5, width / 2) if loud or len(texts) == 1 else ((4, side * 1.6) if i % 2 == 0 else (6, width - side * 1.6))
                out.append(line(1, moments[i], finish, "text", f"{{\\an{anchor}\\q2\\pos({x:.0f},{top + spots[i]:.0f})\\c{bgr(accent if loud else ink)}{soft}}}" + letters(t, sizes[i], high if loud else low, .02)))
        else:  # headline, editorial, duo, behind: a key word, and the rest around it
            low, high = PAIRS[name]
            behind = name == "behind" and (not small(texts[key]) or len(texts) == 1) and len(texts[key]) > 2
            if name == "behind" and not behind:
                key = -1
            if behind:
                w, h, low_by = real(texts[key], high)
                grown = min(width * .9 / size / w, height * .2 / size / h)
                text = f"\\fsp0\\c{bgr(accent)}{soft}}}" + letters(texts[key], grown, high, .02)
                spot = face((moments[key] + finish) / 2)
                spans.append({"from": moments[key], "to": finish, "w": w * grown * size, "h": h * grown * size, "low": spot[1] - .3 * spot[2] if spot else height * .3,
                              "ass": lambda y, a=moments[key], b=finish, text=text, off=low_by * grown * size: head + line(0, a, b, "text", f"{{\\an5\\q2\\pos({width / 2:.0f},{y - off:.0f})" + text)})
                rest = range(len(texts)) if len(texts) > 1 else []  # the whole line stays readable in front
                for i, a, b in steps:
                    if rest:
                        out.append(line(1, a, b, "text", " ".join("{" + ("\\alpha&H00&\\blur0.6" if j < i else soft if j == i else "\\alpha&HFF&") + "}" + letters(texts[j], low[3], low) for j in rest)))
                continue
            grown = min(high[3], (width - 2 * side) / size / real(texts[key], high)[0]) if key >= 0 else 1
            for i, a, b in steps:
                shown = ""
                for j, t in enumerate(texts):
                    apart = "" if not j else "\\N" if key >= 0 and j in (key, key + 1) else " "
                    seen = "\\alpha&H00&\\blur0.6" if j < i else soft if j == i else "\\alpha&HFF&"
                    shown += apart + f"{{{seen}\\c{bgr(accent if j == key or name == 'duo' else ink)}}}" + letters(t, *((grown, high) if j == key else (low[3], low)))
                out.append(line(1, a, b, "text", shown))
    return head + "".join(out), "", spans


# ---- words moved by hand ----

PLACES = re.compile(r"\\(pos|move|org|clip)\(([^()]*)\)")


def shifted(event: str, dx: float, dy: float, usual: dict) -> str:
    """One line of an ASS file, that many pixels further right and down. usual: where the lines of each style stand that name no place themselves."""
    def one(found):
        numbers = found[2].split(",")
        for i in range(2 if found[1] in ("pos", "org") else 4):
            numbers[i] = f"{float(numbers[i]) + (dy if i % 2 else dx):.0f}"
        return f"\\{found[1]}({','.join(numbers)})"

    parts = event.split(",", 9)
    if not re.search(r"\\(pos|move)\(", parts[9]):
        x, y = usual[parts[3]]
        parts[9] = f"{{\\pos({x:.0f},{y:.0f})}}" + parts[9]
    parts[9] = PLACES.sub(one, parts[9])
    return ",".join(parts)


def seconds_of(text: str) -> float:
    h, m, s = text.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def boxes_of(ass: str, times: list, width: int, height: int, fonts: dict) -> list:
    """Where the letters are at each of these moments, in order: left, top, right, bottom in pixels, or None."""
    small = min(1.0, 540 / max(width, height))
    w, h = int(width * small) // 2 * 2, int(height * small) // 2 * 2
    empty = np.empty((h, w, 3), np.uint8)
    empty[:] = (160, 60, 200)  # a colour no style uses
    boxes = []
    with tempfile.TemporaryDirectory() as spare:
        file = Path(spare) / "words.ass"
        file.write_text(ass)
        send = filtered(w, h, ("ass", {"filename": str(file), **fonts}))
        for t in times:
            seen = np.abs(send(empty, t).astype(np.int16) - empty).max(axis=2) > 40
            across, down = np.flatnonzero(seen.any(axis=0)), np.flatnonzero(seen.any(axis=1))
            boxes.append((across[0] * width / w, down[0] * height / h, (across[-1] + 1) * width / w, (down[-1] + 1) * height / h) if len(across) else None)
    return boxes


def joined(boxes: list):
    boxes = [b for b in boxes if b]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)) if boxes else None


def allowed(box, move, width: int, height: int) -> tuple[float, float]:
    """The part of a move that keeps the words in the picture, in pixels."""
    edge = min(width, height) * .02
    return tuple(min(max(m * whole, min(0, edge - low)), max(0, whole - edge - high)) for m, whole, low, high in ((move[0], width, box[0], box[2]), (move[1], height, box[1], box[3])))


def moved_by_hand(ass: str, spans: list, move, width: int, height: int, fonts: dict, at: float | None = None) -> tuple[str, dict | None]:
    """The words at the place they were dragged to, all words of one line together. at: also tells where the line of that moment is now."""
    lines = sorted((x for x in spans if "line" in x), key=lambda x: x["from"])
    here = next((i for i, x in enumerate(lines) if at is not None and x["from"] <= at < x["to"]), None)
    if not lines or not any(move) and here is None:
        return ass, None
    events = ass.splitlines(keepends=True)
    wanted = range(len(lines)) if any(move) else [here]
    times = [t for i in wanted for t in (lines[i]["from"] * .5 + lines[i]["to"] * .5, max(lines[i]["from"], lines[i]["to"] - .02))]
    found = boxes_of("".join(e for e in events if ",still,0,0,0," not in e), times, width, height, fonts)
    boxes = {i: joined(found[2 * n:2 * n + 2]) for n, i in enumerate(wanted)}
    steps = {i: allowed(b, move, width, height) if b else (0.0, 0.0) for i, b in boxes.items()}
    if any(move):
        usual = {}
        for e in events:
            if e.startswith("Style:"):
                f = e[6:].strip().split(",")
                usual[f[0]] = width / 2, {2: height - float(f[21]), 5: height / 2, 8: float(f[21])}[int(f[18])]
        starts = [round(x["from"], 2) for x in lines]
        which = lambda t: max(0, int(np.searchsorted(starts, t + .006, side="right")) - 1)
        events = [shifted(e, *steps[which(seconds_of(e.split(",", 2)[1]))], usual) if e.startswith("Dialogue:") and ",still,0,0,0," not in e else e for e in events]
        for x in spans:
            if "glass" in x:
                dx, dy = steps[which(x["from"])]
                x["glass"] = x["glass"][0] + dx, x["glass"][1] + dy, x["glass"][2] + dx, x["glass"][3] + dy
    return "".join(events), told(boxes[here], steps[here], width, height) if here is not None and boxes[here] else None


def told(box, step, width: int, height: int) -> dict:
    """For the page: where the words are, and how far from their usual place, as shares of the picture."""
    return {"box": [round((v + step[i % 2]) / (height if i % 2 else width), 4) for i, v in enumerate(box)], "by": [round(step[0] / width, 4), round(step[1] / height, 4)]}


# ---- brands ----

def brands() -> list[dict]:
    return sorted((json.loads(p.read_text()) for p in BRANDS.glob("*/brand.json")), key=lambda b: b["name"].lower())


def brand_of(bid: str | None) -> dict | None:
    if not bid:
        return None
    path = BRANDS / bid / "brand.json"
    if not re.fullmatch(r"[0-9a-f]{32}", bid) or not path.exists():
        raise UserError("That brand kit no longer exists. Choose another one.")
    return json.loads(path.read_text())


def number(data: bytes, at: int, size: int = 2) -> int:
    return int.from_bytes(data[at:at + size], "big")


def tables(data: bytes) -> dict:
    return {data[12 + 16 * i:16 + 16 * i]: number(data, 20 + 16 * i, 4) for i in range(number(data, 4))}


def scripts_of(font: Path) -> list[str]:
    """Which letters a TTF or OTF file can draw: "latin", and the Indian scripts from INDIC."""
    data = font.read_bytes()
    base = tables(data).get(b"cmap")
    if base is None:
        return []
    have = set()
    wanted = {"latin": 0x61, **{found: int(found[3:7], 16) + 0x15 for found, _, _ in INDIC}}  # the letter ka
    for i in range(number(data, base + 2)):
        at = base + number(data, base + 8 + 8 * i, 4)
        kind = number(data, at)
        for name, letter in wanted.items():
            if kind == 4:
                n = number(data, at + 6) // 2
                for k in range(n):
                    if number(data, at + 14 + 2 * k) >= letter:
                        start, shift, step_to = (number(data, at + 16 + 2 * n * m + 2 * k) for m in (1, 2, 3))
                        if start <= letter:
                            place = at + 16 + 6 * n + 2 * k
                            glyph = (letter + shift) % 65536 if not step_to else number(data, place + step_to + 2 * (letter - start))
                            if glyph:
                                have.add(name)
                        break
            elif kind == 12:
                for k in range(number(data, at + 12, 4)):
                    if number(data, at + 16 + 12 * k, 4) <= letter <= number(data, at + 20 + 12 * k, 4):
                        have.add(name)
    return sorted(have)


@functools.lru_cache(maxsize=64)
def own_font(path: str, changed: float) -> dict:
    return {"family": family(Path(path)), "bold": 0, "italic": 0, "folder": str(Path(path).parent), "scripts": scripts_of(Path(path))}


def font_of(options: dict, brand: dict | None) -> dict | None:
    """The font chosen for this video, else the brand's. None: the style keeps its own."""
    name = options.get("font") or ""
    for fonts, scripts in ((LATIN, ["latin"]), (DEVANAGARI, [INDIC[0][0]])):
        if name in fonts:
            return {"family": fonts[name][1], "bold": fonts[name][2], "italic": fonts[name][3], "folder": "", "scripts": scripts}
    path = BUNDLED[name][1] if name in BUNDLED else FONTS / name / "font.ttf" if name else BRANDS / brand["id"] / "font" / "brand.ttf" if brand and brand.get("font") else None
    if path is None:
        return None
    if not path.exists():
        raise UserError("That font no longer exists. Choose another one.")
    return own_font(str(path), path.stat().st_mtime)


def my_fonts() -> list[dict]:
    return sorted((json.loads(p.read_text()) for p in FONTS.glob("*/about.json")), key=lambda f: f["name"].lower())


def add_font(file: Path) -> dict:
    """Keeps a font the user brought. The same font added twice is kept once."""
    name, scripts = family(file), scripts_of(file)
    if not scripts:
        raise UserError("That font has no English or Hindi letters in it. Try another file.")
    for old in my_fonts():
        if (FONTS / old["id"] / "font.ttf").read_bytes() == file.read_bytes():
            return old
    about = {"id": uuid.uuid4().hex, "name": name, "latin": "latin" in scripts, "hindi": INDIC[0][0] in scripts, "made": time.time()}
    folder = FONTS / about["id"]
    folder.mkdir()
    shutil.copyfile(file, folder / "font.ttf")
    (folder / "about.json").write_text(json.dumps(about, ensure_ascii=False))
    return about


def family(font: Path) -> str:
    """The name inside a TTF or OTF file."""
    data = font.read_bytes()
    number = lambda at, size=2: int.from_bytes(data[at:at + size], "big")
    if data[:4] not in (b"\0\1\0\0", b"OTTO", b"true"):
        raise UserError("That font could not be read. Use a TTF or OTF file.")
    names = {}
    for i in range(number(4)):
        at = 12 + 16 * i
        if data[at:at + 4] == b"name":
            table = number(at + 8, 4)
            for k in range(number(table + 2)):
                r = table + 6 + 12 * k
                platform, kind = number(r), number(r + 6)
                if kind in (1, 4) and platform in (0, 1, 3):
                    start = table + number(table + 4) + number(r + 10)
                    text = data[start:start + number(r + 8)].decode("mac_roman" if platform == 1 else "utf-16-be", "ignore").strip()
                    if text and (platform != 1 or kind not in names):
                        names[kind] = text
    found = re.sub(r"[,{}\\\n]", " ", names.get(4) or names.get(1) or "").strip()
    if not found:
        raise UserError("That font has no name inside it. Try another file.")
    return found


def save_brand(bid: str, name: str, colour: str, ink: str, corner: str, scale: float, logo: Path | None, font: Path | None, font_name: str, drop: list[str]) -> dict:
    """A new brand, or a change to one. Nothing is stored unless every part is good."""
    old = brand_of(bid) or {}
    about = {"id": bid or uuid.uuid4().hex, "name": name, "colour": colour, "ink": ink, "corner": corner, "scale": scale, "logo": old.get("logo", False),
             "font": old.get("font", ""), "font_file": old.get("font_file", ""), "made": time.time()}
    picture = None
    if logo:
        with tempfile.TemporaryDirectory() as spare:
            picture = upscale.open_image(logo, Path(spare) / "logo.png")
        if picture is None:
            raise UserError("That logo could not be opened. A PNG with a clear background works best.")
        if picture.shape[2] == 4 and picture[:, :, 3].any():  # cut the empty edges away
            ys, xs = np.nonzero(picture[:, :, 3] > 8)
            if len(ys):
                picture = picture[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        if max(picture.shape[:2]) > 1600:
            r = 1600 / max(picture.shape[:2])
            picture = upscale.resize(picture, max(1, round(picture.shape[1] * r)), max(1, round(picture.shape[0] * r)))
        about["logo"] = True
    if font:
        about.update(font=family(font), font_file=re.sub(r"[^\w .-]", "", font_name)[-80:] or "font")
    if "logo" in drop:
        about["logo"] = False
    if "font" in drop:
        about.update(font="", font_file="")
    folder = BRANDS / about["id"]
    (folder / "font").mkdir(parents=True, exist_ok=True)
    if picture is not None:
        cv2.imwrite(str(folder / "logo.png"), picture)
    if font:
        shutil.copyfile(font, folder / "font" / "brand.ttf")
    (folder / "brand.new").write_text(json.dumps(about, ensure_ascii=False))
    (folder / "brand.new").replace(folder / "brand.json")
    return about


def stamper(brand: dict | None, width: int, height: int):
    """Puts the logo in its corner."""
    path = BRANDS / brand["id"] / "logo.png" if brand and brand.get("logo") else None
    logo = cv2.imread(str(path), cv2.IMREAD_UNCHANGED) if path and path.exists() else None
    if logo is None:
        return lambda image: image
    if logo.shape[2] == 3:
        logo = np.dstack([logo, np.full(logo.shape[:2], 255, np.uint8)])
    # The same area for every logo, so a wide one and a square one look equally large.
    r = np.sqrt((min(width, height) * brand.get("scale", .16)) ** 2 / (logo.shape[0] * logo.shape[1]))
    r = min(r, width * .45 / logo.shape[1], height * .2 / logo.shape[0])
    w, h = max(1, round(logo.shape[1] * r)), max(1, round(logo.shape[0] * r))
    share = logo[:, :, 3:].astype(np.float32) / 255
    flat = np.dstack([logo[:, :, :3] * share, share * 255])
    flat = cv2.resize(flat, (w, h), interpolation=cv2.INTER_AREA if r < 1 else cv2.INTER_CUBIC).clip(0, 255)
    colour, rest = flat[:, :, :3], 1 - flat[:, :, 3:] / 255
    edge, corner = round(min(width, height) * .05), brand.get("corner", "top right")
    x = edge if "left" in corner else width - w - edge
    y = round(edge * (1.6 if height > width * 1.2 else 1)) if "top" in corner else height - h - edge

    def put(image):
        spot = image[y:y + h, x:x + w]
        spot[:] = (spot * rest + colour + .5).astype(np.uint8)
        return image

    return put


# ---- drawing ----

class Cutter:
    """Finds the people in a picture, with the Mac's own tool where there is one."""

    def __init__(self, width: int, height: int):
        scale = min(1.0, 960 / max(width, height))
        self.size = int(width * scale), int(height * scale)
        self.other = None if host.tool("person") else host.People()
        if self.other:
            return
        self.proc = subprocess.Popen([str(host.tool("person")), *map(str, self.size)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def __call__(self, image: np.ndarray) -> np.ndarray:
        """How much of each pixel is a person, 0 to 1."""
        if self.other:
            return self.other(image)
        self.proc.stdin.write(cv2.cvtColor(cv2.resize(image, self.size, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2BGRA).tobytes())
        self.proc.stdin.flush()
        w, h = np.frombuffer(self.proc.stdout.read(8), "<u4").astype(int)
        if not w:
            return np.zeros((*image.shape[:2], 1), np.float32)
        mask = np.frombuffer(self.proc.stdout.read(w * h), np.uint8).reshape(h, w)
        return cv2.resize(mask, image.shape[1::-1], interpolation=cv2.INTER_CUBIC).astype(np.float32)[:, :, None] / 255

    def close(self):
        if self.other:
            return
        self.proc.stdin.close()
        self.proc.kill()
        self.proc.wait()


class Drawer:
    """Turns a picture of the source into a picture of the result."""

    def __init__(self, project: dict, options: dict, new=lambda t: t, near: float | None = None):
        self.folder = PROJECTS / project["id"]
        self.options = options
        self.width, self.height = shape_of(options.get("shape", "original"), *project["size"])
        track = json.loads((self.folder / "track.json").read_text())
        self.at = follow(track, project["seconds"])
        brand = brand_of(options.get("brand"))
        self.stamp = stamper(brand, self.width, self.height)
        self.text = self.under = self.cutter = self.low = None
        self.near, self.places = near, {}
        self.spans, self.glass, words = [], [], []
        premium = options.get("subtitles", True) and options["style"] in templates.TEMPLATES and any(s.get("text") for s in project["segments"])
        self.effects = templates.Effects(options["style"], self.width, self.height) if premium else None
        if options.get("subtitles", True):
            lines = [s for s in project["segments"] if near is None or s["start"] - 1 < near < s["end"] + 1]
            words = [{**w, "first": not i} for s in lines for i, w in enumerate(timed({**s, "text": said(s, options.get("letters", "original"))}, "text"))]
            words = [{**w, "start": new(w["start"]), "end": new(w["end"])} for w in words]
        if words or premium:
            self.spare = tempfile.TemporaryDirectory()
            file = Path(self.spare.name) / "words.ass"
            old = {round(new(p), 2): p for p in np.arange(0, project["seconds"], .04)} if near is None else {}
            olds = sorted(old)

            def face(when):
                if olds:
                    when = old[olds[min(len(olds) - 1, int(np.searchsorted(olds, when)))]]
                x, y, tall = self.at(when)
                w, h = project["size"]
                fit = options.get("framing") == "fit"
                scale, left, top, _, _ = cut_out(w, h, self.width, self.height, fit, (x, y))
                if fit:
                    scale = min(self.width / w, self.height / h)
                    left, top = (w - self.width / scale) / 2, (h - self.height / scale) / 2
                return ((x * w - left) * scale, (y * h - top) * scale, tall * h * scale) if tall else None

            front, low, spans = written(words, options, self.width, self.height, brand, face)
            self.spans, self.glass = [x for x in spans if "ass" in x], [x for x in spans if "glass" in x]
            own = font_of(options, brand)
            self.fonts = fonts = {"fontsdir": own["folder"]} if own and own["folder"] else {}
            front, self.places["move"] = moved_by_hand(front, spans, options.get("move") or (0, 0), self.width, self.height, fonts, near)
            file.write_text(front)
            self.text = filtered(self.width, self.height, ("ass", {"filename": str(file), **fonts}))
            if low:
                (Path(self.spare.name) / "low.ass").write_text(low)
                self.low = filtered(self.width, self.height, ("ass", {"filename": str(Path(self.spare.name) / "low.ass"), **fonts}))
            if self.spans or low or self.effects and self.effects.needs_person:
                self.cutter = Cutter(self.width, self.height)

    def close(self):
        if self.cutter:
            self.cutter.close()

    def behind(self, image: np.ndarray, person: np.ndarray, span: dict, now: float) -> np.ndarray:
        """The word goes as low as it can while most of it can still be read."""
        if self.under is None or self.under[0] is not span:
            w, h = int(span["w"] / 2), int(span["h"] / 2)
            top = h + self.height * .05
            tries = np.linspace(top, max(top, min(span["low"], self.height * .6)), 24)
            middle = self.width // 2
            hidden = [float(person[max(0, int(y) - h):int(y) + h, max(0, middle - w):middle + w].mean()) for y in tries]
            fine = [y for y, share in zip(tries, hidden) if share <= .3]
            y = fine[-1] if fine else tries[int(np.argmin(hidden))]
            file = Path(self.spare.name) / f"{uuid.uuid4().hex}.ass"
            words, move = span["ass"](y), self.options.get("back") or (0, 0)
            if any(move) or self.near is not None:
                box = joined(boxes_of(words, [max(span["from"], span["to"] - .02)], self.width, self.height, self.fonts))
                step = allowed(box, move, self.width, self.height) if box else (0.0, 0.0)
                self.places["back"] = told(box, step, self.width, self.height) if box else None
                if any(step):
                    words = "".join(shifted(e, *step, {}) if e.startswith("Dialogue:") else e for e in words.splitlines(keepends=True))
            file.write_text(words)
            self.under = span, filtered(self.width, self.height, ("ass", {"filename": str(file), **self.fonts}))
        return self.under[1](image, now)

    def draw(self, image: np.ndarray, old: float, now: float) -> np.ndarray:
        image = place(image, self.width, self.height, self.options.get("framing") == "fit", self.at(old))
        span = next((x for x in self.spans if x["from"] <= now < x["to"]), None)
        needs = self.effects and self.effects.needs_person
        person = self.cutter(image) if span or self.low or needs else None
        if self.effects:
            image = self.effects.before(image, person)
        if span or self.low:
            under = self.low(image, now) if self.low else image
            under = self.behind(under, person, span, now) if span else under
            image = (image * person + under * (1 - person) + .5).clip(0, 255).astype(np.uint8)
        if self.effects:
            image = self.effects.after(image, self.at(old))
        for g in self.glass:
            if g["from"] <= now < g["to"]:
                image = templates.frosted(image, *g["glass"], g["radius"])
        if self.text:
            image = np.ascontiguousarray(self.text(image, now))
        return self.stamp(image)


def frame(project: dict, seconds: float, options: dict) -> tuple[bytes, dict]:
    """One picture of the result, as JPG, before anything is made, and where its words are."""
    image = picture_at(str(PROJECTS / project["id"] / "source"), round(min(max(0, seconds), max(0, project["seconds"] - .1)), 2))
    drawer = Drawer(project, options, near=seconds)
    try:
        image = drawer.draw(image, seconds, seconds)
    finally:
        drawer.close()
    scale = 1080 / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), {k: v for k, v in drawer.places.items() if v}


class Writer:
    """H.264 and AAC, marked with the right colours, sound and picture side by side in the file."""

    def __init__(self, path: Path, width: int, height: int, fps: float, sound: np.ndarray | None):
        self.file = av.open(str(path), "w", format="mp4", options={"movflags": "+faststart"})
        self.stream = self.file.add_stream(host.encoder(), rate=Fraction(fps).limit_denominator(1001), options=host.encoder_options())
        c = self.stream.codec_context
        c.width, c.height, c.pix_fmt = width, height, "yuv420p"
        c.bit_rate = int(max(3_000_000, width * height * fps * .17))
        c.time_base = Fraction(1, 90000)
        c.colorspace = c.color_primaries = c.color_trc = c.color_range = 1
        self.sound, self.sent, self.last = sound, 0, -1
        if sound is not None:
            self.voice = self.file.add_stream("aac", rate=SOUND, layout="stereo")
            self.voice.bit_rate = 192_000
            self.resampler = av.AudioResampler("fltp", "stereo", SOUND, frame_size=1024)

    def picture(self, seconds: float, image: np.ndarray):
        frame = av.VideoFrame.from_ndarray(image, format="bgr24").reformat(format="yuv420p", dst_colorspace="ITU709", dst_color_range="MPEG")
        frame.colorspace = frame.color_range = frame.color_trc = frame.color_primaries = 1
        frame.pts, frame.time_base = max(self.last + 1, round(seconds * 90000)), Fraction(1, 90000)
        self.last = frame.pts
        self.file.mux(self.stream.encode(frame))
        self.hear(seconds + .5)

    def hear(self, until: float):
        while self.sound is not None and self.sent < min(len(self.sound), until * SOUND):
            part = np.ascontiguousarray(self.sound[self.sent:self.sent + SOUND // 4], dtype=np.float32).reshape(1, -1)
            frame = av.AudioFrame.from_ndarray(part, format="flt", layout="stereo")
            frame.sample_rate, frame.pts, frame.time_base = SOUND, self.sent, Fraction(1, SOUND)
            self.sent += part.shape[1] // 2
            for r in self.resampler.resample(frame):
                self.file.mux(self.voice.encode(r))

    def close(self):
        self.hear(1e9)
        self.file.mux(self.stream.encode(None))
        if self.sound is not None:
            for r in self.resampler.resample(None):
                self.file.mux(self.voice.encode(r))
            self.file.mux(self.voice.encode(None))
        self.file.close()


# ---- jobs ----

LETTERS = """Rewrite Hindi subtitles in English letters, the way people in India type Hindi on their phones.
Rules: Do not translate. Keep every word, in the same order, and the same number of words on each line. English words written in Hindi letters get their
normal English spelling: प्रोजेक्ट is project, इंजीनियर is engineer. Keep numbers, names and punctuation. Write । as a full stop.
Answer with the numbered lines only."""


def in_english_letters(segments: list[dict]):
    """Adds each Hindi line in English letters. The writer spells best; by-sound spelling stands in wherever it changed the words."""
    import scripts

    hindi = [s for s in segments if re.search(r"[\u0900-\u097f]", s["text"])]
    for s in segments:
        s["translation"] = hinglish.to_roman(s["text"])
    if not hindi or not host.graphics() or not (engine.MODELS / engine.WRITER).exists():
        return
    model, tokenizer = engine.get_model(engine.WRITER)
    for i in range(0, len(hindi), 12):
        step("Writing Hinglish letters", i / len(hindi))
        part = hindi[i:i + 12]
        asked = "\n".join(f"{n}. {s['text']}" for n, s in enumerate(part, 1))
        answer = scripts.reply(model, tokenizer, [{"role": "user", "content": LETTERS + "\n\n" + asked}], 200 + 3 * len(asked), warmth=0.1)
        for n, text in re.findall(r"^\s*(\d+)[.)]\s*(.+?)\s*$", answer, re.M):
            if 1 <= int(n) <= len(part):
                s, text = part[int(n) - 1], text.replace("।", ".").replace("*", "")
                same = len(split(text)) == len(split(s["text"])) and not re.search(r"[\u0900-\u097f]", text)
                if same and all(hinglish.alike(a, b) for a, b in zip(split(s["translation"]), split(text))):
                    s["translation"] = text


def into_language(project: dict, code: str):
    """Adds every line in another language, for the subtitles only. The voice stays as it is."""
    lines, spoken, goal = project["segments"], project["language"], "hi" if code == "hinglish" else code
    out = []
    for i, s in enumerate(lines):
        if stopped():
            raise UserError("Stopped.")
        step(f"Translating line {i + 1} of {len(lines)}", i / len(lines))
        text, source = s["text"], spoken
        if goal == "kn" and source != "hi":  # straight into Kannada it mixes scripts and loses nouns
            text, source = engine.translate(text, source, "hi"), "hi"
        out.append({"text": engine.translate(text, source, goal) if re.search(r"\w", text) else text})
    if code == "hinglish":
        in_english_letters(out)
        out = [{"text": s["translation"]} for s in out]
    for s, new in zip(lines, out):
        s["other"] = {**(s.get("other") or {}), code: re.sub(r"\s+", " ", new["text"]).strip()}
    project["words_in"] = code


def words_job(pid: str, code: str) -> dict:
    project = projects.read(pid)
    into_language(project, code)
    projects.write(project)
    return project


def read_job(project: dict, spoken: str, into: str = "") -> dict:
    """Takes a video in: its words, its shots and where the face is. into: a language for the subtitles, when it is not the spoken one."""
    def work(p):
        here = PROJECTS / p["id"]
        step("Reading the file")
        info = media.probe(here / "source")
        if not info["video"]:
            raise UserError("That file has no picture. Add a video.")
        with Reader(here / "source") as video:
            first = next(video.raw(), None)
            if not first:
                raise UserError("The picture in that file could not be read.")
            image = video.picture(first[1])
        if info["seconds"] < .2:
            raise UserError("That file is a picture, or it is far too short. Add a video.")
        p.update(video=True, seconds=info["seconds"], size=[image.shape[1], image.shape[0]], fps=info["fps"], hdr=first[1].color_trc in (16, 18))
        timing.size(p["seconds"])
        if info["audio"]:
            engine.write_wav(here / "audio.wav", media.read_audio(here / "source"))
        step("Finding faces and shots", 0)
        (here / "track.json").write_text(json.dumps(look(here / "source", lambda t: step("Finding faces and shots", min(1, t / max(p["seconds"], .1))))))
        if info["audio"]:
            try:
                projects.listen(p, spoken)
            except UserError:
                if stopped():
                    raise
                p["segments"] = []  # nobody speaks: it can still get a new shape and a logo
        if any(re.search(r"[\u0900-\u097f]", s["text"]) for s in p["segments"]):
            in_english_letters(p["segments"])
        if into and p["segments"]:
            if into == "hinglish" and p["language"] == "hi":
                p["words_in"] = "english"
            elif into == p["language"]:
                p["words_in"] = "original"
            else:
                into_language(p, into)
        projects.write(p)
        return p

    return projects.attempt(project, work)


def make_job(pid: str, options: dict) -> dict:
    project = projects.read(pid)
    here, seconds = PROJECTS / pid, project["seconds"]
    step("Getting ready")
    parts = kept(here, project["segments"], seconds, options.get("pause", 0))
    new = mover(parts)
    length = sum(b - a for a, b in parts)
    sound = None
    if (here / "audio.wav").exists():
        sound = joined_sound(media.fit(media.read_audio(here / "source", SOUND, "stereo"), round(seconds * SOUND)), parts)
    drawer = Drawer(project, options, new)
    spare = here / "making.mp4"
    fps = min(float(project.get("fps") or 25), 30)
    out = Writer(spare, drawer.width, drawer.height, fps, sound)
    # The inside of a pause goes; the frame that covers the start of the next part stays.
    try:
        n, count = 0, 0
        with Reader(here / "source") as video:
            for t, raw in video.raw():
                while n < len(parts) and t >= parts[n][1] - 1e-3:
                    n += 1
                if n == len(parts):
                    break
                if t < parts[n][0] - 1e-3:
                    continue
                now = new(t)
                out.picture(now, drawer.draw(video.picture(raw), t, now))
                count += 1
                if count % 10 == 0:
                    if stopped():
                        raise UserError("Stopped.")
                    step("Making the video", min(1, now / max(length, .1)))
        step("Saving the file")
        out.close()
        if not count:
            raise UserError("Nothing was left of the video. Turn off pause removal and try again.")
        spare.replace(here / "output.mp4")
    except BaseException:
        spare.unlink(missing_ok=True)
        raise
    finally:
        drawer.close()
    project = projects.read(pid)
    project.update(output="output.mp4", made=time.time(), options=options, parts=[[round(a, 3), round(b, 3)] for a, b in parts], result={"size": [drawer.width, drawer.height], "seconds": round(length, 2), "removed": round(seconds - length, 2)})
    projects.write(project)
    return project
