"""Awazey's voices and transcripts. All model work happens here, on this computer."""
import difflib
import gc
import json
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import uuid
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Never contact the internet at run time: models are loaded from ./models.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import numpy as np

import expression
import host
import hinglish
import media
import samples

try:
    import fcntl
except ImportError:  # Windows
    import msvcrt
    fcntl = None

ROOT = Path(__file__).resolve().parent
MODELS = Path(os.environ.get("AWAZEY_MODELS", ROOT / "models"))
DATA = Path(os.environ.get("AWAZEY_DATA", ROOT / "data"))
VOICES = DATA / "voices"
CLIPS = DATA / "clips"
PROJECTS = DATA / "projects"  # transcripts, dubs and lip sync
PREVIEWS = ROOT / "previews"
BEST = ROOT / "best"  # voices made up for Awazey, one folder each, like the user's own in VOICES
PENDING = DATA / "pending"  # the sample being prepared, replaced by the next one
for folder in (VOICES, CLIPS, PROJECTS, PENDING):
    folder.mkdir(parents=True, exist_ok=True)

SPEECH = "Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit"
CLONE = "Qwen3-TTS-12Hz-1.7B-Base-8bit"
WHISPER = "whisper-large-v3-turbo-asr-fp16" if host.graphics() else "whisper-large-v3-turbo-processor"
DESIGN = "Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit"
CLEAN = "MossFormer2_SE_48K_MLX"
HINDI = "maya2-native"
TRANSLATOR = "translategemma-4b-it-4bit"
WRITER = "gemma-4-12B-it-MLX-4bit"
HINDI_CODEC = MODELS / "maya2-codec" / "tokenizer-e351c8d8-checkpoint125.safetensors"
HINDI_SPEAKER = MODELS / "maya2-speaker"
RATE = 24000
MAX_TEXT = 5000

PRESETS = [
    ("ryan", "Ryan", "Male, energetic", "English"),
    ("aiden", "Aiden", "Male, sunny American", "English"),
    ("vivian", "Vivian", "Female, bright", "Chinese"),
    ("serena", "Serena", "Female, warm and gentle", "Chinese"),
    ("uncle_fu", "Uncle Fu", "Older male, low and mellow", "Chinese"),
    ("dylan", "Dylan", "Young male", "Chinese, Beijing"),
    ("eric", "Eric", "Male, lively", "Chinese, Sichuan"),
    ("ono_anna", "Ono Anna", "Female, playful", "Japanese"),
    ("sohee", "Sohee", "Female, warm", "Korean"),
]
WIDE = "Hindi, Bengali, Tamil, Telugu, Kannada"  # languages the voice was trained on, among those offered here
HINDI_PRESETS = [
    ("ritvik", "Ritvik", "Male, conversational", "Hindi"),
    ("ishwari", "Ishwari", "Female, conversational", "Hindi"),
    ("vrinda", "Vrinda", "Young female, conversational", "Hindi"),
    ("abhay", "Abhay", "Male, conversational", "Hindi"),
    ("nivedita", "Nivedita", "Female, conversational", "Hindi"),
    ("akshat", "Akshat", "Male, conversational", "Hindi"),
    ("tanushree", "Tanushree", "Female, conversational", "Hindi"),
    ("shaunak", "Shaunak", "Young male, conversational", "Hindi"),
    ("sreekar", "Sreekar", "Male, conversational", "Hindi, Telugu"),
    ("ahana", "Ahana", "Young female, bright", WIDE),
    ("vaidehi", "Vaidehi", "Female, calm and gentle", WIDE),
    ("malini", "Malini", "Mature female narrator", WIDE),
    ("charvi", "Charvi", "Young female, energetic", WIDE),
    ("jahnavi", "Jahnavi", "Female, warm and friendly", WIDE),
    ("anirban", "Anirban", "Male narrator, steady", WIDE),
    ("nakul", "Nakul", "Young male, bright", WIDE),
    ("vasant", "Vasant", "Mature male narrator", WIDE),
    ("siddhant", "Siddhant", "Male, clear and professional", WIDE),
    ("satvik", "Satvik", "Young male, warm", WIDE),
]
HINDI_SAMPLE_LANGUAGES = {"as", "bn", "en", "gu", "hi", "kn", "ml", "mr", "or", "pa", "ta", "te"}
HINDI_IDS = {p[0] for p in HINDI_PRESETS}
PRESET_IDS = {p[0] for p in PRESETS}
# What Maya speaks besides English, and the letters that give each away.
INDIC = {"hindi": "hi", "bengali": "bn", "tamil": "ta", "telugu": "te", "kannada": "kn", "assamese": "as"}
SCRIPTS = (("as", r"[\u09f0\u09f1]"), ("bn", r"[\u0980-\u09ff]"), ("ta", r"[\u0b80-\u0bff]"), ("te", r"[\u0c00-\u0c7f]"), ("kn", r"[\u0c80-\u0cff]"))
LANGUAGES = ["auto", "english", *INDIC, "chinese", "japanese", "korean", "german",
             "french", "russian", "portuguese", "spanish", "italian"]

# MLX work stays on one thread, so jobs queue and only one model is in memory.
worker = ThreadPoolExecutor(max_workers=1)
cancel = threading.Event()


def hold(file: int) -> bool:
    """Takes the lock on an open file, if nobody has it. It ends with the program, also when that crashes."""
    try:
        if fcntl:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:  # Windows locks a stretch of the file, and others cannot read that. So it is one far behind the text
            os.lseek(file, 1 << 30, os.SEEK_SET)
            msvcrt.locking(file, msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def let_go(file: int):
    if fcntl:
        fcntl.flock(file, fcntl.LOCK_UN)
    else:
        os.lseek(file, 1 << 30, os.SEEK_SET)
        msvcrt.locking(file, msvcrt.LK_UNLCK, 1)


class Turn:
    """One job at a time on this computer, also when Awazey and Nazarey are both open: two large models would not fit in memory together."""

    def __init__(self):
        self.mine = threading.Lock()
        self.path = DATA / "turn"
        self.file = self.open()
        self.seen = ""

    def open(self) -> int:
        return os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)

    def acquire(self, blocking: bool = False) -> bool:
        if not self.mine.acquire(blocking=False):
            return False
        if not any(hold(self.file) or time.sleep(0.02) for _ in range(3)):  # more than once, because the other app may only be looking: see anywhere
            self.mine.release()
            return False
        os.ftruncate(self.file, 0)
        os.lseek(self.file, 0, os.SEEK_SET)
        os.write(self.file, f"{os.getpid()} {time.time_ns()}".encode())  # the other app sees this and gives its model's memory back
        return True

    def release(self):
        let_go(self.file)
        self.mine.release()

    def locked(self) -> bool:
        return self.mine.locked()

    def anywhere(self) -> bool:
        """Whether this app or the other one is working right now."""
        if self.locked():
            return True
        file = self.open()
        try:
            free = hold(file)
            if free:
                let_go(file)
            return not free
        finally:
            os.close(file)

    def taken(self) -> bool:
        """Whether the other app has had a turn since the last look."""
        try:
            said = self.path.read_text()
        except OSError:
            return False
        if not said or said == self.seen:
            return False
        self.seen = said
        return not said.startswith(f"{os.getpid()} ")


busy = Turn()
status = {"message": "", "progress": None}
loaded = {"name": None, "model": None}
loads: dict[str, float] = {}  # seconds each model took to load during this job
last_used = time.time()
IDLE = 600  # seconds before an unused model gives its memory back


UserError = samples.SampleError  # shown to the user as written

HINGLISH = re.compile(
    r"\b(hai|hain|hoon|nahi|nahin|aap|aapka|aapki|kya|kyun|kaise|mein|mera|meri|mujhe|yeh|woh|aur|"
    r"ka|ki|ko|ke|se|bhi|toh|raha|rahi|rahe|karo|karna|tha|thi|acha|accha|bahut|namaste)\b", re.I)
# Words that give Hindi away on their own in a short line. None is a word in the other languages Awazey speaks.
SURELY_HINDI = re.compile(
    r"\b(hai|hain|hoon|hun|nahi|nahin|aap|aapka|aapki|aapko|kyun|kyon|kaise|mujhe|tujhe|yeh|woh|raha|rahi|rahe|raho|karo|karna|karke|bahut|"
    r"namaste|accha|gaya|gayi|gaye|liya|diya|kiya|aaya|aayi|aao|jao|jaao|chalo|chal|bhaag|bhaago|bhago|dekho|dekha|dekh|suno|ruko|bolo|batao|"
    r"kuch|kuchh|koi|kisi|kahan|kahin|yahan|yahin|wahan|abhi|kabhi|aaj|kaam|naam|ghar|bhai|yaar|dost|saaf|galat|sahi|jaldi|dheere|neeche|upar|"
    r"andar|bahar|kadam|saans|chup|theek|thik|hoga|hogi|hoge|lekin|magar|kyunki|sirf|mera|meri|mere|tera|teri|hamara|tumhara|kaun|kab|phir|mat)\b", re.I)


def step(message: str, progress: float | None = None):
    status.update(message=message, progress=progress)


def stopped() -> bool:
    return cancel.is_set()


def is_hindi(text: str) -> bool:
    """Devanagari, or Hindi written in English letters."""
    if re.search(r"[\u0900-\u097f]", text):
        return True
    words, sure = len(text.split()), len(SURELY_HINDI.findall(text))
    return len(HINGLISH.findall(text)) >= max(2, words * 0.15) or sure >= max(1, words * 0.15) and (sure > 1 or words < 7)


def indic_code(text: str, language: str = "auto") -> str | None:
    """The code of the Indian language to speak, or None for any other language."""
    if language != "auto":
        return INDIC.get(language)
    return next((code for code, letters in SCRIPTS if re.search(letters, text)), "hi" if is_hindi(text) else None)


def unload():
    if loaded["model"] is not None:
        import mlx.core as mx

        loaded.update(name=None, model=None)
        gc.collect()
        mx.clear_cache()


def watch_idle():
    while True:
        time.sleep(0.5)
        other = busy.taken()
        if loaded["model"] is not None and not busy.locked() and (other or time.time() - last_used > IDLE):
            worker.submit(lambda: None if busy.locked() else unload())


def get_model(name: str):
    if loaded["name"] == name:
        return loaded["model"]
    import mlx.core as mx

    loaded.update(name=None, model=None)
    gc.collect()
    mx.clear_cache()
    mx.set_cache_limit(1024 ** 3)  # give freed memory back instead of hoarding it
    path = MODELS / name
    if not path.exists():
        raise UserError("This feature is not installed on this computer yet. Run the Awazey installer again and add it.")
    if name == HINDI and not (HINDI_CODEC.exists() and (path / "model-00001-of-00002.safetensors").exists()):
        raise UserError("The Hindi voices are not installed on this computer yet. Run the Awazey installer again and add them.")
    host.ready()
    step("Loading the model")
    began = time.time()
    if name.endswith("-processor"):
        load = host.Listener
    elif name == CLEAN:
        from cleanup import load
    elif name in ("Real-ESRGAN-x4plus", "seedvr2-3b-4bit"):
        from upscale import load
    elif name in (TRANSLATOR, WRITER):
        from mlx_lm import load
    elif name == WHISPER:
        from mlx_audio.stt import load
    else:
        from mlx_audio.tts.utils import load_model as load
    model = load(path)
    if name == HINDI:
        from mlx_audio.codec.models.mimi import Mimi
        from mlx_audio.codec.models.mimi.mimi import mimi_202407

        codec = Mimi(mimi_202407(32))
        codec.load_pytorch_weights(str(HINDI_CODEC), strict=True)
        mx.eval(codec.parameters())
        codec.eval()
        model._codec = codec
        expression.blend(model)
        model.config.speaker_encoder_repo = str(HINDI_SPEAKER)
    loaded.update(name=name, model=model)
    loads[name] = round(time.time() - began, 2)
    return model


def split_text(text: str, limit: int = 280) -> list[str]:
    """Split into chunks at sentence ends, since long passages drift."""
    chunks: list[str] = []
    for para in re.split(r"\n+", text):
        current = ""
        for sentence in re.findall(r".+?(?:[.!?…]+[\"'”’)]*(?=\s|$)|[。！？।॥]+|$)", para.strip()):
            sentence = sentence.strip()
            while len(sentence) > limit:
                cut = max(sentence.rfind(c, 0, limit) for c in ",;:，、； ")
                cut = cut + 1 if cut > limit // 3 else limit
                if current:
                    chunks.append(current)
                    current = ""
                chunks.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if current and len(current) + len(sentence) + 1 > limit:
                chunks.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip()
        if current:
            chunks.append(current)
    return [c for c in chunks if re.search(r"\w", c)]


def write_wav(path: Path, audio: np.ndarray, rate: int = RATE):
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1 if audio.ndim == 1 else audio.shape[1])
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(pcm.tobytes())


def token_cap(text: str) -> int:
    """12.5 tokens is one second. Leaves ample room, but stops endless babble."""
    cjk = len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text))
    digits = len(re.findall(r"\d", text))  # each can become a long word
    return 120 + 3 * (len(text) - cjk) + 8 * cjk + 12 * digits


def usual_seconds(text: str) -> float:
    """Roughly how long the words take to say."""
    cjk = len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text))
    digits = len(re.findall(r"\d", text))
    return (len(text) - cjk - digits) / 13 + cjk / 4 + digits / 2


def generate_chunk(model, text: str, **kwargs) -> np.ndarray:
    cap = token_cap(text)
    best = None
    for _ in range(3):
        results = list(model.generate(text=text, max_tokens=cap, **kwargs))
        if not results:
            continue
        audio = np.concatenate([np.array(r.audio, dtype=np.float32).reshape(-1) for r in results])
        if not 0 < len(audio) < (cap - 2) / 12.5 * RATE or np.abs(audio).max() <= 0.005:
            continue
        # Now and then the model hums or mumbles before it speaks. Take a shorter try if there is one.
        best = audio if best is None or len(audio) < len(best) else best
        if kwargs.get("instruct") or expression.CUE.search(text) or len(best) / RATE < 1.5 * usual_seconds(text) + 0.8:
            return best
    if best is not None:
        return best
    raise UserError("The voice model lost its way on this text. Try again or reword it.")


def warmth(stability: float) -> float:
    """Stability 0 to 1 becomes a multiplier for the model's own temperature."""
    return 1.2 - 0.4 * stability if stability < 0.5 else 1.4 - 0.8 * stability


def choose(voice, language: str, text: str, model: str = "auto") -> tuple[str, str, dict]:
    """Voice name, model and settings. voice is an id, or a folder holding a sample."""
    indic = indic_code(text, language)
    known = ("auto", "english", *INDIC)
    if voice in PRESET_IDS:
        name = next(p[1] for p in PRESETS if p[0] == voice)
        if model == "maya" or indic and indic != "hi" or language == "hindi":
            raise UserError(f"{name} does not speak Hindi or other Indian languages. Pick a Hindi voice or one of yours.")
        return name, SPEECH, {"voice": voice, "lang_code": language}
    if voice in HINDI_IDS:
        name = next(p[1] for p in HINDI_PRESETS if p[0] == voice)
        if model == "qwen" or language not in known:
            raise UserError(f"{name} works with the Maya 2 model, in Indian languages and English.")
        return name, HINDI, {"voice": voice, "lang_code": indic or "en"}
    folder = voice if isinstance(voice, Path) else home_of(voice)
    meta = json.loads((folder / "voice.json").read_text()) if isinstance(voice, Path) else read_voice(voice)
    sample = str(folder / "sample.wav")
    if model == "qwen" and indic:
        raise UserError("Qwen3 does not speak Indian languages. Choose Maya 2 or Automatic.")
    if model == "maya" and language not in known:
        raise UserError("Maya 2 speaks Indian languages and English only.")
    if model == "maya" or indic:
        kwargs = {"lang_code": indic or "en", "ref_audio": sample}
        spoken = meta.get("language", "en")
        if spoken in HINDI_SAMPLE_LANGUAGES:
            kwargs |= {"ref_text": meta["transcript"], "ref_lang": spoken}
        else:  # the model cannot read this transcript, so match the voice alone
            kwargs["conditioning"] = "spk"
        return meta["name"], HINDI, kwargs
    return meta["name"], CLONE, {"ref_audio": sample, "ref_text": meta["transcript"], "lang_code": language}


def say(text: str, voice, language: str = "auto", style: str = "", model: str = "auto", stability: float = 0.5,
        speed: float = 1.0, tick=None, pitch: float = 0, strength: str = "natural") -> tuple[np.ndarray, str]:
    """Speech at RATE, and the voice's name. style and cues in square brackets say how to act it."""
    name, wanted, plain = choose(voice, language, expression.CUE.sub("", text), model)
    parts = expression.parse(text, style)
    if not parts:
        raise UserError("Type some words to speak first.")
    hows = {mood: expression.direction(mood, strength) for _, mood, _ in parts if mood}
    if hows and wanted == CLONE:
        wanted = SPEECH  # the model that follows directions, with this voice's print
    if wanted == HINDI:
        # All acting comes first, so each model is loaded once.
        acted = {how: expression.act(voice, how) for how in hows.values()}
        aims = {how: expression.traits(media.read_audio(path)) for how, path in acted.items()}
    elif hows:
        usual = expression.traits(media.read_audio(PREVIEWS / f"{voice}.wav" if voice in PRESET_IDS else expression.sample_of(voice)[0]))
    engine = get_model(wanted)
    if wanted == SPEECH and voice not in PRESET_IDS:
        engine = expression.Director(engine, expression.sample_of(voice)[0])
        plain = {"lang_code": plain["lang_code"]}
    lines = [(line, hows.get(mood), wait if i == 0 else 0) for words, mood, wait in parts for i, line in enumerate(split_text(words))]
    out = []
    for i, (line, how, wait) in enumerate(lines):
        if stopped():
            raise UserError("Stopped.")
        if tick:
            tick(i, len(lines))
        kwargs = {**plain, "temperature": 0.9 * warmth(stability)}
        if wanted == HINDI:
            if plain["lang_code"] == "hi":
                line = hinglish.to_devanagari(line)
            if how:
                kwargs = {"lang_code": plain["lang_code"], "temperature": kwargs["temperature"], "ref_text": expression.LINE, "ref_lang": "en",
                          "ref_audio": (str(acted[how]), str(expression.sample_of(voice)[0]), expression.STRENGTHS[strength][1])}
        else:
            events = [expression.EVENTS[c.lower()] for c in expression.CUE.findall(line)]
            line = expression.CUE.sub("", line).strip()
            if wanted == SPEECH:
                kwargs["instruct"] = ", ".join(filter(None, [how, *dict.fromkeys(events)])) or None
        if out or wait:
            out.append(np.zeros(int(RATE * max(wait, 0.25 if out else 0)), dtype=np.float32))
        # Every take acts a little differently. Maya's should be close to the acted sample, Qwen's far from the usual voice.
        takes = [generate_chunk(engine, line, **kwargs) for _ in range(1 if not how else 3 if wanted == HINDI and len(line) < 120 else 2)]
        audio = takes[0] if not how else (min(takes, key=lambda a: expression.distance(a, aims[how])) if wanted == HINDI
                                          else max(takes, key=lambda a: expression.distance(a, usual)))
        out.append(expression.level(audio, how) if hows else audio)
    return media.change_speed(media.change_pitch(np.concatenate(out), pitch), speed), name


def plain_english(text: str) -> bool:
    """Whether every word is in the Mac's English word list."""
    if not text.isascii():
        return False
    try:
        words = {w.strip().lower() for w in open("/usr/share/dict/words")}
    except OSError:
        return not is_hindi(text)
    return all(w in words or w.rstrip("s") in words for w in re.findall(r"[a-z]+", text.lower()))


def enhance(kind: str, text: str) -> str:
    """A few simple words become a full prompt, written by the language model built into macOS, else by the script writer's model.
    Without tools/enhance, call this only from a job."""
    if not host.tool("enhance"):
        return enhance_here(kind, text)
    try:
        done = subprocess.run([str(host.tool("enhance")), kind], input=text, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        raise UserError("Enhance did not answer. Try again.")
    if done.returncode == 3:
        raise UserError("Enhance needs Apple Intelligence. Turn it on in System Settings, then try again.")
    return tidy("" if done.returncode else done.stdout)


def enhance_here(kind: str, text: str) -> str:
    import prompts
    from mlx_lm import generate
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = get_model(WRITER)
    shown = "\n\n".join(f"Words: {a}\nDescription: {b}" for a, b in prompts.EXAMPLES[kind])
    ask = f"{prompts.GUIDES[kind]}\n\nExamples:\n\n{shown}\n\nWords: {text}\nThe description must clearly match these words: {text}\nDescription:"
    prompt = tokenizer.apply_chat_template([{"role": "user", "content": ask}], add_generation_prompt=True, enable_thinking=False)
    return tidy(generate(model, tokenizer, prompt, max_tokens=120, sampler=make_sampler(temp=0.4)))


def tidy(answer: str) -> str:
    better = re.sub(r"^\s*description:\s*", "", answer.strip(), flags=re.I).strip(" \"'\n")
    if not better or re.match(r"(I'm sorry|I cannot|I can't|Sorry)", better):
        raise UserError("Enhance could not work with those words. Try saying it another way.")
    return better[:1000]


def save_clip(audio: np.ndarray, rate: int, started: float, **about) -> dict:
    clip = {"id": uuid.uuid4().hex, "kind": "speech", "created": time.time(),
            "seconds": round(len(audio) / rate, 1), "took": round(time.time() - started, 1), **about}
    write_wav(CLIPS / f"{clip['id']}.wav", audio, rate)
    (CLIPS / f"{clip['id']}.json").write_text(json.dumps(clip))
    return clip


def speak_job(text: str, voice: str, language: str, style: str, model: str = "auto",
              stability: float = 0.5, speed: float = 1.0, pitch: float = 0, strength: str = "natural") -> dict:
    started = time.time()

    def tick(i, n):
        step(f"Generating part {i + 1} of {n}" if n > 1 else "Generating speech", i / n if n > 1 else None)

    audio, name = say(text, voice, language, style, model, stability, speed, tick, pitch, strength)
    return save_clip(audio, RATE, started, text=text, voice=name)


def translate(text: str, source: str, target: str) -> str:
    """source and target are language codes."""
    if source == target:
        return text
    from mlx_lm import generate
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = get_model(TRANSLATOR)
    tokenizer.add_eos_token("<end_of_turn>")
    message = [{"role": "user", "content": [{"type": "text", "source_lang_code": source,
                                             "target_lang_code": target, "text": text}]}]
    prompt = tokenizer.apply_chat_template(message, add_generation_prompt=True)
    out = generate(model, tokenizer, prompt, max_tokens=80 + 4 * len(text), sampler=make_sampler(temp=0.0))
    return one_script(re.sub(r"<[^>]*>", "", out).strip(), target)


def one_script(text: str, code: str) -> str:
    """The translator sometimes slips a letter of another Indian script into a word. Their Unicode blocks run in parallel,
    so each stray letter has its twin at the same place in the right block."""
    start = {"hi": 0x900, "bn": 0x980, "ta": 0xB80, "te": 0xC00, "kn": 0xC80}.get(code)
    if start is None:
        return text

    def twin(found):
        letter = ord(found[0])
        if letter in (0x964, 0x965) or start <= letter < start + 0x80:  # the full stop is shared
            return found[0]
        moved = chr(start + letter % 0x80)
        return moved if unicodedata.name(moved, "") else found[0]
    return re.sub(r"[\u0900-\u0dff]", twin, text)


def transcribe(audio: np.ndarray) -> dict:
    import mlx.core as mx
    from mlx_audio.utils import resample_audio

    model = get_model(WHISPER)
    audio16 = mx.array(np.array(resample_audio(audio, samples.RATE, 16000), dtype=np.float32))
    result = model.generate(audio16)
    if result.language == "ur":  # spoken Hindi and Urdu sound alike to it
        result = model.generate(audio16, language="hi")
    sure = [x["avg_logprob"] - x["no_speech_prob"] for x in result.segments or []]
    return {"transcript": result.text.strip(), "language": result.language,
            "sure": float(np.mean(sure)) if sure else -9.0}


def clean_audio(audio: np.ndarray, rate: int, tick=None) -> np.ndarray:
    """Speech with the background noise taken out, at the rate it came in."""
    import cleanup
    from mlx_audio.utils import resample_audio

    def between(part):
        if stopped():
            raise UserError("Stopped.")
        if tick:
            tick(part)

    model = get_model(CLEAN)
    step("Removing the noise")
    if rate == cleanup.RATE:
        return cleanup.clean(model, audio, between)
    done = cleanup.clean(model, np.array(resample_audio(audio, rate, cleanup.RATE), np.float32), between)
    return media.fit(np.array(resample_audio(done, cleanup.RATE, rate), np.float32), len(audio))


def clear_parts(wav: Path, folder: Path, clean: bool = False) -> tuple[list[dict], float]:
    """Saves the best sections of a recording as 0.wav, 1.wav and so on, clearest first."""
    found, total = samples.find_sections(wav)
    options = []
    parts = [samples.cut(wav, a, b) for a, b in found]
    if clean:
        parts = [clean_audio(p, RATE) for p in parts]
        step("Finding the clearest part")
    for n, ((a, b), audio) in enumerate(zip(found, parts)):
        options.append({"n": n, "start": round(a * samples.HOP / RATE, 1),
                        "seconds": round(len(audio) / RATE, 1), **transcribe(audio)})
        write_wav(folder / f"{n}.wav", audio)
    options = [o for o in options if re.search(r"\w", o["transcript"])]
    if not options:
        raise UserError("No speech was found in that sample.")
    # Music, noise and mumbling make the transcriber unsure.
    return sorted(options, key=lambda o: -round(o["sure"], 1)), total


def prepare_job(sid: str, clean: bool = False) -> dict:
    """Decode a recording, find its clearest sections and write down their words."""
    folder = PENDING / sid
    try:
        step("Reading the recording")
        samples.to_wav(folder / "upload", folder / "full.wav")
        (folder / "upload").unlink()
        step("Finding the clearest part")
        options, total = clear_parts(folder / "full.wav", folder, clean)
        (folder / "full.wav").unlink()
        (folder / "options.json").write_text(json.dumps(options))
        return {"id": sid, "total": round(total, 1), "options": options}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def design_job(about: str, text: str, language: str, code: str) -> dict:
    """Three made-up voices that fit a description. They wait in PENDING, as samples do, until one is saved."""
    wanted = translate(about, "hi", "en") if is_hindi(about) else about
    model = get_model(DESIGN)
    for old in PENDING.iterdir():
        shutil.rmtree(old, ignore_errors=True)
    sid = uuid.uuid4().hex
    folder = PENDING / sid
    folder.mkdir()
    try:
        options = []
        for n in range(3):
            if stopped():
                raise UserError("Stopped.")
            step(f"Making voice {n + 1} of 3", n / 3)
            audio = generate_chunk(model, text, instruct=wanted, lang_code=language)
            write_wav(folder / f"{n}.wav", audio)
            options.append({"n": n, "start": 0, "seconds": round(len(audio) / RATE, 1), "transcript": text,
                            "language": code, "designed": about})
        (folder / "options.json").write_text(json.dumps(options))
        return {"id": sid, "options": options}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def is_designed(sid: str) -> bool:
    path = PENDING / sid / "options.json"
    return path.exists() and all(o.get("designed") for o in json.loads(path.read_text()))


def matches_sample(typed: str, heard: str, seconds: float) -> bool:
    """False when the words clearly are not the ones spoken, which breaks cloning."""
    letters = lambda t: re.sub(r"[\W_]+", " ", t.lower()).strip()
    typed, heard = letters(typed), letters(heard)
    if len(typed) > 32 * seconds:  # faster than anyone can talk
        return False
    if bool(re.search(r"[a-z]", typed)) != bool(re.search(r"[a-z]", heard)):
        return True  # different scripts cannot be compared
    return difflib.SequenceMatcher(None, typed, heard, autojunk=False).ratio() > 0.5


def add_voice(sid: str, n: int, name: str, transcript: str) -> dict:
    source = PENDING / sid
    if not (source / "options.json").exists():
        raise UserError("Add the voice sample again, it has expired.")
    option = next((o for o in json.loads((source / "options.json").read_text()) if o["n"] == n), None)
    if not option:
        raise UserError("Unknown section.")
    if transcript and not matches_sample(transcript, option["transcript"], option["seconds"]):
        raise UserError("Those words don't match the recording. Keep the words Awazey filled in, "
                                 "and type what you want to hear in the Speech tab.")
    vid = uuid.uuid4().hex
    folder = VOICES / vid
    folder.mkdir()
    shutil.copyfile(source / f"{n}.wav", folder / "sample.wav")
    meta = {"id": vid, "name": name, "transcript": transcript or option["transcript"],
            "language": option["language"], "created": time.time(),
            "seconds": option["seconds"]}
    meta |= {"designed": option["designed"]} if option.get("designed") else {"consent_confirmed": True}
    (folder / "voice.json").write_text(json.dumps(meta))
    shutil.rmtree(source, ignore_errors=True)
    return meta


def home_of(vid: str) -> Path:
    built_in = re.fullmatch(r"[0-9a-f]{32}", vid) and (BEST / vid / "voice.json").exists()
    return (BEST if built_in else VOICES) / vid


def read_voice(vid: str) -> dict:
    path = home_of(vid) / "voice.json"
    if not re.fullmatch(r"[0-9a-f]{32}", vid) or not path.exists():
        raise UserError("That voice no longer exists.")
    return json.loads(path.read_text())


