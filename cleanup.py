"""Takes noise and hum out of speech, with MossFormer2, and makes clean speech fuller and even."""
from pathlib import Path

import numpy as np

RATE = 48000
BLOCK, EDGE, FADE = 12 * RATE, RATE, RATE // 4


def load(path: Path):
    import mlx.core as mx
    from mlx.utils import tree_unflatten
    from mlx_audio.sts.models.mossformer2_se.config import MossFormer2SEConfig
    from mlx_audio.sts.models.mossformer2_se.model import MossFormer2SEModel
    from mlx_audio.sts.models.mossformer2_se.mossformer2_se_wrapper import MossFormer2SE

    MossFormer2SEModel._enable_fast_layer_norm()
    config = MossFormer2SEConfig()
    network = MossFormer2SE(config)
    # The download holds weights only, so its own loader cannot open it.
    network.update(tree_unflatten(list(mx.load(str(path / "model_fp32.safetensors")).items())))
    mx.eval(network.parameters())
    return MossFormer2SEModel(config=config, model=network)


def clean(model, audio: np.ndarray, tick=lambda part: None) -> np.ndarray:
    """Speech at RATE, one channel. Works in blocks that fade into each other, so any length fits in memory."""
    total = len(audio)
    out = np.zeros(total, np.float32)
    ramp = np.linspace(0, 1, FADE, dtype=np.float32)
    for start in range(0, total, BLOCK):
        tick(start / total)
        a, b = max(0, start - EDGE), min(total, start + BLOCK + FADE + EDGE)
        piece = audio[a:b]
        if np.abs(piece).max() < 1e-4:
            continue
        padded = np.pad(piece, (0, max(0, RATE - len(piece))))
        done = np.nan_to_num(model.enhance(padded, chunked=False)).astype(np.float32)[:len(piece)]
        done = done[start - a:start - a + BLOCK + FADE]
        if start:
            done[:FADE] *= ramp[:len(done)]
        if start + BLOCK < total:
            tail = done[BLOCK:]
            tail *= 1 - ramp[:len(tail)]
        out[start:start + len(done)] += done
    return np.clip(out, -1, 1)


# ---- enhance ----
LOUD = -16.0  # LUFS, the usual level for speech online
TONE = (("highpass", "f=75"), ("equalizer", "f=170:t=q:w=0.9:g=2"), ("equalizer", "f=380:t=q:w=1:g=-2"),
        ("equalizer", "f=3800:t=q:w=0.8:g=2.5"), ("highshelf", "f=9500:g=2"), ("deesser", "i=0.3"),
        ("acompressor", "threshold=-20dB:ratio=2.5:attack=8:release=160:knee=6dB"))


def loudness(audio: np.ndarray) -> float:
    """LUFS of one channel at RATE, by ITU-R BS.1770. -70 for silence."""
    from scipy.signal import lfilter

    heard = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], audio)
    heard = lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], heard)
    power = levels(heard, int(0.4 * RATE), RATE // 10)
    power = power[power > 10 ** ((-70 + 0.691) / 10)]
    if not len(power):
        return -70.0
    return float(10 * np.log10(power[power >= power.mean() / 10].mean()) - 0.691)


def levels(audio: np.ndarray, width: int, step: int) -> np.ndarray:
    """Mean power of overlapping windows."""
    total = np.concatenate([[0.0], np.cumsum(np.square(audio, dtype=np.float64))])
    starts = np.arange(0, max(1, len(audio) - width + 1), step)
    return (total[np.minimum(starts + width, len(audio))] - total[starts]) / width


def even(audio: np.ndarray) -> np.ndarray:
    """Brings quiet and loud sentences closer together. Pauses keep the volume of the speech around them."""
    step, width = RATE // 10, RATE
    level = 10 * np.log10(levels(np.pad(audio, width // 2), width, step) + 1e-10)
    usual = np.percentile(level, 90)
    speech = level > usual - 25
    if not speech.any():
        return audio
    middle = np.median(level[speech])
    gain = np.interp(np.arange(len(level)), np.flatnonzero(speech), np.clip(0.7 * (middle - level[speech]), -8, 10))
    soft = np.hanning(17)[1:-1]
    gain = np.convolve(np.pad(gain, 7, mode="edge"), soft / soft.sum(), "valid")
    return audio * 10 ** (np.interp(np.arange(len(audio)), np.arange(len(gain)) * step, gain) / 20).astype(np.float32)


def enhance(audio: np.ndarray) -> np.ndarray:
    """Clean speech at RATE with even volume, more body and clearer consonants."""
    import media

    now = loudness(audio)
    if now <= -70:
        return audio
    audio = even(audio * 10 ** ((-20 - now) / 20))
    audio = media.through(audio, TONE, RATE)
    audio = audio * 10 ** ((LOUD - loudness(audio)) / 20)
    return np.clip(media.through(audio, (("alimiter", "limit=0.84:attack=5:release=60:level=0:latency=1"),), RATE), -1, 1)
