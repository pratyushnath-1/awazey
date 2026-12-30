"""Lets any voice act out a written direction, such as "angry, shouting" or "tired and sarcastic".

Qwen's CustomVoice model follows directions but only knows its own speakers. Its Base model makes a voice print of any
sample, and the two share the same print format, so a print from one can speak through the other. Maya 2, which speaks
the Indian languages, takes no directions. It copies how its sample sounds, so it is given a sample acted out this way.
"""
import hashlib
import json
import re
from pathlib import Path

import numpy as np

import engine

# Spoken by the acted samples. Neutral enough to be said in any mood.
LINE = "Listen to me. This is really happening, right now, and I can hardly believe it."
FEELINGS = {
    "happy": "Happy and warm, smiling while speaking, light and bright",
    "excited": "Extremely excited, high energy, fast and loud, almost laughing with joy",
    "sad": "Very sad and heavy, slow and low, voice close to breaking",
    "crying": "Crying while speaking, sobbing, voice trembling and breaking",
    "angry": "Very angry, loud and harsh, biting off every word",
    "shouting": "Shouting at the top of the voice across a noisy place, urgent and strained",
    "whispers": "Whispering with almost no voice, only breath, extremely quiet and secretive, close to the ear",
    "scared": "Terrified, breathing fast, shaky and hushed, voice trembling",
    "tense": "Tense and alert, low and tight, short clipped words, under pressure",
    "sarcastic": "Sarcastic and mocking, drawn out words, rolling the eyes",
    "tired": "Exhausted and out of breath, slow and weak, heavy sighs",
    "romantic": "Tender and romantic, soft and slow, full of affection",
    "confident": "Bold and confident, firm and steady, full of authority",
    "calm": "Very calm and gentle, slow and soothing",
}
SAME = {word: feeling for feeling, words in {
    "whispers": "whisper, whispering, phusphusakar, phusphusa kar, dheere se, kaan mein",
    "shouting": "shout, shouts, yelling, chillakar, chilla kar, chillate hue, zor se, cheekh kar",
    "angry": "anger, furious, gussa, gusse mein, gusse se", "crying": "cry, rote hue, ro kar, rokar",
    "sad": "dukhi, udaas, udas", "happy": "khush, khushi se, haste hue", "scared": "afraid, dara hua, darr kar, dar kar",
    "tired": "thaka hua, thak kar", "romantic": "pyaar se, pyar se", "calm": "shaant, aaram se", "excited": "josh mein, josh se",
}.items() for word in words.split(", ")}
EVENTS = {"laughs": "laughing", "chuckles": "chuckling", "sighs": "sighing", "gasps": "gasping"}  # Maya makes these sounds itself
PAUSES = {"pause": 0.6, "short pause": 0.3, "long pause": 1.2}
CHIPS = [*FEELINGS, *EVENTS, "pause", "normal"]
# How strongly to act: words added to the direction, and how far the voice print may move with the mood.
STRENGTHS = {"subtle": ("Only slightly, holding it back: ", 0.2), "natural": ("", 0.6), "strong": ("With extreme intensity: ", 1.0)}
CUE = re.compile(r"\[(?=[^\[\]\n]*[^\W\d_])([^\[\]\n]{1,120})\]\s*")
told: dict[str, str] = {}
prints: dict[str, object] = {}
tools: dict[str, object] = {}


def parse(text: str, style: str = "") -> list[tuple[str, str, float]]:
    """Parts to speak in order: the words, the mood, and a silence before them in seconds.
    A mood lasts until the next one or [normal]."""
    parts, mood, wait, held, at = [], style.strip(), 0.0, "", 0

    def close():
        nonlocal held, wait
        if re.search(r"\w", CUE.sub("", held)):
            parts.append((held.strip(), mood, wait))
            wait = 0.0
        held = ""

    for m in CUE.finditer(text):
        held += text[at:m.start()]
        at = m.end()
        cue = m[1].strip().lower()
        if cue in EVENTS:
            held += f"[{cue}] "
            continue
        close()
        if cue in PAUSES:
            wait += PAUSES[cue]
        else:
            mood = "" if cue in ("normal", "neutral") else m[1].strip()
    held += text[at:]
    close()
    return parts


def direction(mood: str, strength: str = "natural") -> str:
    """The mood as a full direction in English."""
    key = re.sub(r"\s+", " ", mood.strip().lower())
    full = FEELINGS.get(SAME.get(key, key)) or told.get(key)
    if not full:
        # The model needs a fuller, English direction than "gusse mein".
        full = mood
        if len(key.split()) < 4 or not engine.plain_english(mood):
            try:
                full = engine.enhance("delivery", mood)
            except engine.UserError:
                pass  # the bare words still help
        told[key] = full
    return STRENGTHS[strength][0] + full


def sample_of(voice) -> tuple[Path, Path]:
    """A voice's sample, and the folder for its acted samples."""
    if isinstance(voice, Path):
        return voice / "sample.wav", voice / "acted"
    sample = engine.PREVIEWS / f"{voice}.wav" if voice in engine.HINDI_IDS else engine.home_of(voice) / "sample.wav"
    return sample, engine.DATA / "acted" / voice


def acted_path(voice, how: str) -> Path:
    return sample_of(voice)[1] / (hashlib.sha1(f"2|{LINE}|{how}".encode()).hexdigest()[:20] + ".wav")


class Director:
    """The CustomVoice model speaking with the voice print of a sample."""

    def __init__(self, model, sample: Path):
        self.model, self.print = model, voice_print(model, sample)

    def generate(self, text, max_tokens, lang_code="auto", instruct=None, temperature=0.9):
        prepare = type(self.model)._prepare_generation_inputs
        self.model._prepare_generation_inputs = lambda **k: prepare(self.model, **k, ref_audio=self.print)
        try:
            yield from self.model._generate_with_instruct(
                text=text, speaker=None, language=lang_code, instruct=instruct, temperature=temperature, max_tokens=max_tokens,
                top_k=50, top_p=1.0, repetition_penalty=1.05, verbose=False)
        finally:
            del self.model._prepare_generation_inputs


def voice_print(model, sample: Path):
    import mlx.core as mx
    import media

    if model.speaker_encoder is None:
        if "encoder" not in tools:
            from mlx_audio.tts.models.qwen3_tts.config import Qwen3TTSSpeakerEncoderConfig
            from mlx_audio.tts.models.qwen3_tts.speaker_encoder import Qwen3TTSSpeakerEncoder

            home, start = engine.MODELS / engine.CLONE, "speaker_encoder."
            weights = [(k[len(start):], v) for f in home.glob("*.safetensors") for k, v in mx.load(str(f)).items() if k.startswith(start)]
            encoder = Qwen3TTSSpeakerEncoder(Qwen3TTSSpeakerEncoderConfig(**json.loads((home / "config.json").read_text())["speaker_encoder_config"]))
            encoder.load_weights(weights)
            encoder.eval()
            tools["encoder"] = encoder
        measure = type(model).extract_speaker_embedding
        model.speaker_encoder = tools["encoder"]
        model.extract_speaker_embedding = lambda audio: audio if audio.shape == (1, 2048) else measure(model, audio)
    key = str(sample)
    if key not in prints:
        prints[key] = model.extract_speaker_embedding(mx.array(media.read_audio(sample).astype(np.float32)).reshape(1, -1))
    return prints[key]


def likeness(a: np.ndarray, b: np.ndarray) -> float:
    """How alike two voices are. Around 0.1 for different people."""
    from mlx_audio.codec.models.ecapa_tdnn.speaker import EcapaSpeakerEmbeddingExtractor
    from scipy.signal import resample_poly

    if "ear" not in tools:
        tools["ear"] = EcapaSpeakerEmbeddingExtractor.from_pretrained(str(engine.HINDI_SPEAKER))
    x, y = (np.array(tools["ear"].encode(resample_poly(v, 2, 3).astype(np.float32))).reshape(-1) for v in (a, b))
    return float(x @ y / (np.linalg.norm(x) * np.linalg.norm(y)))


def traits(audio: np.ndarray) -> tuple[float, ...]:
    """Pitch, how much it moves, and how sharp or breathy it is, scaled so that 1 is a clear change in any of them."""
    pitches, size = [], 1200
    for i in range(0, len(audio) - size, 600):
        piece = audio[i:i + size]
        if np.sqrt((piece ** 2).mean()) < 0.02:
            continue
        echo = np.correlate(piece, piece, "full")[size - 1:]
        k = 60 + int(echo[60:400].argmax())
        if echo[k] > 0.45 * echo[0]:
            pitches.append(12 * np.log2(engine.RATE / k / 100))
    power = np.abs(np.fft.rfft(audio)) ** 2
    sharp = power[np.fft.rfftfreq(len(audio), 1 / engine.RATE) > 1000].sum() / power.sum()
    return (float(np.median(pitches)) / 3, float(np.std(pitches)) / 3, float(sharp) / 0.2) if pitches else (0.0, 0.0, float(sharp) / 0.2)


def distance(audio: np.ndarray, to: tuple[float, ...]) -> float:
    return sum(abs(a - b) for a, b in zip(traits(audio), to))


def level(audio: np.ndarray, how: str | None) -> np.ndarray:
    """Whispers come out quieter than speech and shouts louder. The models make them all about the same."""
    how = (how or "").lower()
    change = -6 if re.search(r"whisper|hushed|very quiet", how) else 4 if re.search(r"shout|scream|yell|very loud|loud and harsh", how) else 0
    spoken = audio[np.abs(audio) > 0.01]
    if not len(spoken):
        return audio
    audio = audio * (0.09 * 10 ** (change / 20) / float(np.sqrt((spoken ** 2).mean())))
    over = np.abs(audio) > 0.7  # round off the peaks instead of clipping them
    audio[over] = np.sign(audio[over]) * (0.7 + 0.28 * np.tanh((np.abs(audio[over]) - 0.7) / 0.28))
    return audio


def act(voice, how: str) -> Path:
    """The voice acting out a direction, kept for next time."""
    import media

    path = acted_path(voice, how)
    if not path.exists():
        engine.step("Learning this expression")
        sample = sample_of(voice)[0]
        real = media.read_audio(sample).astype(np.float32)
        model = Director(engine.get_model(engine.SPEECH), sample)
        tries = []
        for _ in range(3):
            if engine.stopped():
                raise engine.UserError("Stopped.")
            tries.append(engine.generate_chunk(model, LINE, instruct=how, lang_code="english"))
        path.parent.mkdir(parents=True, exist_ok=True)
        # The take that acts most, among those that still sound like the voice. Tame takes make tame speech.
        alike = [likeness(a, real) for a in tries]
        before = traits(real)
        best = max((i for i in range(3) if alike[i] > max(alike) - 0.25), key=lambda i: distance(tries[i], before))
        engine.write_wav(path.with_suffix(".part"), tries[best])
        path.with_suffix(".part").rename(path)
    return path


def blend(model):
    """Lets Maya take the mood from one sample and the voice from another: ref_audio=(acted, real, share)."""
    import mlx.core as mx

    read = model._reference

    def reference(audio, mode):
        if not isinstance(audio, tuple):
            return read(audio, mode)
        acted, real, share = audio
        codes, moved = read(acted, "icl_spk")
        own = read(real, "spk")[1]
        mix = (1 - share) * own + share * moved
        return codes, mix * (mx.linalg.norm(own) / mx.linalg.norm(mix))

    model._reference = reference


def learning(voice, text: str, style: str, strength: str) -> int:
    """How many acted samples are still to be made for this text. Unknown moods count as new."""
    missing = 0
    for mood in {m for _, m, _ in parse(text, style) if m}:
        key = re.sub(r"\s+", " ", mood.strip().lower())
        full = FEELINGS.get(SAME.get(key, key)) or told.get(key)
        missing += not (full and acted_path(voice, STRENGTHS[strength][0] + full).exists())
    return missing
