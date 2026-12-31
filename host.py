"""What differs between a Mac and a Windows or Linux computer. On a Mac, Apple's own tools do these jobs; elsewhere open ones do."""
import functools
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import types
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AWAZEY_DATA", ROOT / "data"))
MODELS = Path(os.environ.get("AWAZEY_MODELS", ROOT / "models"))
# AWAZEY_PLAIN=1 makes a Mac behave like any other computer, to test that way of working.
MAC = sys.platform == "darwin" and platform.machine() == "arm64" and not os.environ.get("AWAZEY_PLAIN")


if sys.platform == "win32":  # NVIDIA's own files sit in folders where Windows does not look
    for folder in (Path(sys.prefix) / "Lib" / "site-packages" / "nvidia").glob("*/bin"):
        os.add_dll_directory(str(folder))
        os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"
    # On an NVIDIA card the engine builds small programs as it goes, with these files. Without them it looks for NVIDIA's developer kit and stops.
    kit = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia" / "cuda_runtime"
    if (kit / "include" / "cuda.h").exists():
        os.environ["CUDA_HOME"] = str(kit)
    # mlx_lm raises the number of files it may open with a module that Windows does not have, or need.
    limits = types.ModuleType("resource")
    limits.RLIMIT_NOFILE, limits.setrlimit = 7, lambda *a: None
    sys.modules.setdefault("resource", limits)


def tool(name: str) -> Path | None:
    """One of the small programs in tools/, built from its .swift file by the Mac installer."""
    path = ROOT / "tools" / name
    return path if MAC and path.exists() else None


def ready():
    """Parts of the model code are written for Apple graphics only. Elsewhere this lets it load, and it then uses its ordinary way."""
    import mlx.core as mx

    if os.environ.get("AWAZEY_PLAIN"):
        mx.set_default_device(mx.cpu)
        mx.metal.is_available = lambda: False
    if mx.metal.is_available() or getattr(mx.fast.metal_kernel, "stand_in", False):
        return

    def stand_in(*args, **kwargs):
        def missing(*a, **k):
            raise RuntimeError("This step needs an Apple graphics chip.")
        return missing
    stand_in.stand_in = True
    mx.fast.metal_kernel = stand_in


@functools.lru_cache(maxsize=1)
def graphics() -> bool:
    """Whether the engine runs on a graphics chip. If not, only light work is quick enough."""
    if MAC:
        return True
    ready()
    import mlx.core as mx

    return mx.default_device() == mx.Device(mx.gpu)


class Listener:
    """Speech to text for computers without a graphics card. Answers in the same shape as the model used elsewhere."""

    def __init__(self, path: Path):
        from faster_whisper import WhisperModel

        self.model = WhisperModel(str(path), device="cpu", compute_type="int8", cpu_threads=max(2, (os.cpu_count() or 4) // 2), local_files_only=True)

    def generate(self, audio, language: str | None = None, word_timestamps: bool = False, condition_on_previous_text: bool = True):
        parts, about = self.model.transcribe(np.array(audio, dtype=np.float32), language=language, word_timestamps=word_timestamps,
                                             condition_on_previous_text=condition_on_previous_text)
        parts = list(parts)
        segments = [{"start": p.start, "end": p.end, "text": p.text, "avg_logprob": p.avg_logprob, "no_speech_prob": p.no_speech_prob,
                     "words": [{"word": w.word, "start": w.start, "end": w.end} for w in p.words or []]} for p in parts]
        return types.SimpleNamespace(text="".join(p.text for p in parts), language=about.language, segments=segments)


# ---- sound, video and images ----
def encoder() -> str:
    return "h264_videotoolbox" if MAC else "libx264"


def encoder_options() -> dict:
    return {} if MAC else {"preset": "veryfast"}


def read_image(source: Path, target: Path) -> bool:
    """Any image, as sRGB in 8 bits, written to target as PNG. For computers without sips."""
    import io

    from PIL import Image, ImageCms, ImageOps
    try:
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except ImportError:
        pass
    try:
        with Image.open(source) as opened:
            image, profile = ImageOps.exif_transpose(opened), opened.info.get("icc_profile")
            clear = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if clear else "RGB")
            if profile:
                try:
                    image = ImageCms.profileToProfile(image, ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"))
                except ImageCms.PyCMSError:
                    pass
            image.save(target, "PNG", icc_profile=None)
        return True
    except Exception:
        return False


# ---- documents ----
def read_document(path: Path, kind: str) -> str:
    """The words in a PDF, Word, RTF, ODT or web page. For computers without textutil."""
    try:
        if kind == ".pdf":
            from pypdf import PdfReader
            return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
        if kind in (".docx", ".odt"):
            with zipfile.ZipFile(path) as z:
                tree = ElementTree.fromstring(z.read("word/document.xml" if kind == ".docx" else "content.xml"))
            lines = []
            for node in tree.iter():
                name = node.tag.rsplit("}", 1)[-1]
                if name in ("p", "h"):
                    lines.append("".join(node.itertext()) if kind == ".odt" else
                                 "".join("\t" if n.tag.endswith("}tab") else n.text or "" for n in node.iter() if n.tag.rsplit("}", 1)[-1] in ("t", "tab")))
            return "\n".join(lines)
        raw = path.read_text("utf-8", "replace")
        if kind == ".rtf":
            raw = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m[1]).decode("cp1252", "replace"), raw)
            raw = re.sub(r"\\u(-?\d+)\s?\??", lambda m: chr(int(m[1]) % 65536), raw)
            raw = re.sub(r"\{\\\*[^{}]*\}|\{\\(?:fonttbl|colortbl|stylesheet|info)(?:[^{}]|\{[^{}]*\})*\}", "", raw)
            return re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", re.sub(r"\\par[d]?\b ?", "\n", raw))
        if kind in (".html", ".htm"):
            import html
            raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
            return html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d)>", "\n", raw)))
    except Exception:
        return ""
    return ""  # an old .doc file


# ---- fonts ----
# The styles are drawn with fonts that only a Mac has. These come nearest among the fonts that ship with Awazey and with Windows.
NEAR = {"Avenir Next Heavy Italic": "Poppins ExtraBold Italic", "Avenir Next Condensed Heavy": "Impact", "Avenir Next Heavy": "Poppins ExtraBold", "Avenir Next Demi Bold": "Poppins SemiBold",
        "Avenir Next Medium": "Poppins Medium", "Avenir Next": "Poppins", "Helvetica Neue Light": "Poppins Light", "Helvetica Neue Medium": "Poppins Medium", "Helvetica Neue": "Arial",
        "Bodoni 72": "Cormorant Garamond", "Didot": "Cormorant Garamond", "Baskerville": "Georgia", "Rockwell": "Georgia", "American Typewriter": "Courier New", "Menlo": "Consolas",
        "Futura-CondensedExtraBold": "Impact", "Futura": "Poppins", "Gill Sans": "Trebuchet MS", "Optima": "Trebuchet MS", "DIN Condensed": "Impact", "Arial Rounded MT Bold": "Poppins Bold", "Snell Roundhand": "Segoe Script",
        "Brush Script MT": "Segoe Script", "Bradley Hand": "Segoe Print", "Marker Felt": "Segoe Print", "Noteworthy": "Segoe Print", "Chalkduster": "Segoe Print", "Copperplate": "Georgia",
        "ITF Devanagari": "Poppins", "Kohinoor Devanagari": "Poppins Light", "Devanagari Sangam MN": "Nirmala UI", "Shree Devanagari 714": "Nirmala UI", "Devanagari MT": "Nirmala UI",
        "Kohinoor Bangla": "Nirmala UI", "Kohinoor Gujarati": "Nirmala UI", "Tamil Sangam MN": "Nirmala UI", "Kohinoor Telugu": "Nirmala UI", "Kannada Sangam MN": "Nirmala UI"}
WINDOWS_FONTS = ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf", "impact.ttf", "georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf", "segoesc.ttf", "segoescb.ttf", "segoepr.ttf",
                 "segoeprb.ttf", "trebuc.ttf", "trebucbd.ttf", "cour.ttf", "courbd.ttf", "consola.ttf", "consolab.ttf", "Nirmala.ttc", "Nirmala.ttf", "NirmalaB.ttf")


@functools.lru_cache(maxsize=1)
def font_folder() -> Path:
    """All the fonts the styles need in one folder, as FFmpeg wants them. Windows' own fonts are copied from this computer and stay on it."""
    folder = DATA / "fontcache"
    folder.mkdir(parents=True, exist_ok=True)
    for font in (ROOT / "fonts").glob("*/*/font.ttf"):
        target = folder / f"{font.parent.parent.name}-{font.parent.name}.ttf"
        if not target.exists():
            shutil.copyfile(font, target)
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" if sys.platform == "win32" else None
    if windows:
        for name in WINDOWS_FONTS:
            if (windows / name).exists() and not (folder / name).exists():
                shutil.copyfile(windows / name, folder / name)
    return folder


def drawn(settings: dict) -> dict:
    """The settings of a subtitle filter, with fonts this computer has."""
    if MAC:
        return settings
    file, own = Path(settings["filename"]), settings.get("fontsdir")
    text = file.read_text("utf-8")
    for name in sorted(NEAR, key=len, reverse=True):
        text = text.replace(f"\\fn{name}\\", f"\\fn{NEAR[name]}\\").replace(f",{name},", f",{NEAR[name]},")
    file.write_text(text, "utf-8")
    folder = font_folder()
    if own and Path(own) != folder:
        for font in Path(own).glob("*.ttf"):
            target = folder / f"own-{Path(own).name}-{font.name}"
            if not target.exists() or target.stat().st_mtime < font.stat().st_mtime:
                shutil.copyfile(font, target)
    return {**settings, "fontsdir": str(folder)}


# ---- finding people ----
FACES, PEOPLE = "face_detection_yunet_2023mar.onnx", "human_segmentation_pphumanseg_2023mar.onnx"


class Faces:
    """The main face in each picture. Without the small model for it, nobody is found and pictures are framed in the middle."""

    def __init__(self, width: int, height: int):
        import cv2

        self.size, self.last, self.lost = (width, height), None, 0
        model = MODELS / "small" / FACES
        self.net = cv2.FaceDetectorYN.create(str(model), "", self.size, .7) if model.exists() else None

    def __call__(self, image: np.ndarray):
        """Across, down and the height of the lower face, as shares of the picture, or None."""
        found = self.net.detect(image)[1] if self.net is not None else None
        if found is None or not len(found):
            self.lost += 1
            if self.lost > 12:
                self.last = None
            return None

        def overlap(f):
            a, b = f[:4], self.last
            wide = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
            tall = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
            both = max(0, wide) * max(0, tall)
            return both / (a[2] * a[3] + b[2] * b[3] - both)
        face = max(found, key=lambda f: f[2] * f[3])
        if self.last is not None and overlap(same := max(found, key=overlap)) > .2:
            face = same
        self.last, self.lost = face[:4], 0
        x, y, w, h = (float(v) for v in face[:4])
        return (x + w / 2) / self.size[0], (y + h * .68) / self.size[1], h * .62 / self.size[1]


class People:
    """How much of each pixel is a person, 0 to 1. Without the small model for it, words simply stay in front."""

    def __init__(self):
        import cv2

        model = MODELS / "small" / PEOPLE
        self.net, self.before = cv2.dnn.readNet(str(model)) if model.exists() else None, None

    def __call__(self, image: np.ndarray) -> np.ndarray:
        import cv2

        if self.net is None:
            return np.zeros((*image.shape[:2], 1), np.float32)
        small = cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2RGB), (192, 192), interpolation=cv2.INTER_AREA).astype(np.float32)
        self.net.setInput(cv2.dnn.blobFromImage(small / 127.5 - 1))
        out = self.net.forward()[0]
        mask = np.exp(out[1]) / (np.exp(out[0]) + np.exp(out[1])) if out.min() < 0 or out.max() > 1.001 else out[1]
        if self.before is not None and np.abs(mask - self.before).mean() < .15:
            mask = .6 * mask + .4 * self.before  # steadies the edge from frame to frame
        self.before = mask
        mask = cv2.resize(mask.astype(np.float32), image.shape[1::-1], interpolation=cv2.INTER_CUBIC)
        return np.clip((mask - .25) / .5, 0, 1)[:, :, None]

    def close(self):
        pass


# ---- the team's voices ----
def share_voices():
    """Copies the voices that come with Awazey into this computer's own, once each. One that was deleted does not come back.
    Awazey and Nazarey may both do this at the same moment, so each copies to a place of its own and then moves the whole folder."""
    note, own = DATA / "shared-voices.json", DATA / f"copying-{os.getpid()}"
    try:
        given = set(json.loads(note.read_text("utf-8")))
    except (OSError, ValueError):
        given = set()
    before = set(given)
    (DATA / "voices").mkdir(parents=True, exist_ok=True)
    for folder in sorted((ROOT / "voices").glob("*")):
        if folder.name in given or not (folder / "voice.json").exists():
            continue
        target = DATA / "voices" / folder.name
        try:
            if not target.exists():
                shutil.copytree(folder, own)
                own.rename(target)
        except OSError:
            pass  # the other app was quicker, or the next start tries again
        shutil.rmtree(own, ignore_errors=True)
        if target.exists():
            given.add(folder.name)
    if given != before:
        fresh = DATA / f"{note.name}-{os.getpid()}"
        fresh.write_text(json.dumps(sorted(given)), "utf-8")
        try:
            fresh.replace(note)  # in one step, so that nobody reads half of it
        except OSError:
            fresh.unlink(missing_ok=True)
