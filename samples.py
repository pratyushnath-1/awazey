"""Turns a recording of any length into short, clean sections to clone from."""
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

import host

RATE = 24000
HOP = RATE // 50  # 20 ms
SHORTEST, LONGEST = 6.0, 12.0  # both voice models clone best from a sample this long


class SampleError(Exception):
    pass


def to_wav(source: Path, target: Path):
    """Decode with the converter built into macOS, else with FFmpeg."""
    if host.MAC:
        done = subprocess.run(
            ["/usr/bin/afconvert", "-f", "WAVE", "-d", f"LEI16@{RATE}", "-c", "1", "--mix", str(source), str(target)],
            capture_output=True)
        if done.returncode == 0 and target.exists():
            return
    import media

    try:
        audio = media.read_audio(source)
    except Exception:
        raise SampleError("That file could not be read as audio. Try a WAV, MP3 or M4A.")
    save(target, audio)


def save(path: Path, audio: np.ndarray):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


def frame_levels(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Loudness in dB and peak of every 20 ms, read in blocks to keep memory low."""
    levels, peaks = [], []
    with wave.open(str(path), "rb") as f:
        while raw := f.readframes(HOP * 3000):
            x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
            x = x[: len(x) // HOP * HOP].reshape(-1, HOP)
            if len(x):
                levels.append(20 * np.log10(np.sqrt((x ** 2).mean(axis=1)) + 1e-5))
                peaks.append(np.abs(x).max(axis=1))
    if not levels:
        raise SampleError("The recording is empty.")
    return np.concatenate(levels), np.concatenate(peaks)


def cut(path: Path, start: int, end: int) -> np.ndarray:
    with wave.open(str(path), "rb") as f:
        first = max(0, start * HOP - RATE // 10)
        f.setpos(first)
        raw = f.readframes(min(f.getnframes(), end * HOP + RATE // 10) - first)
    x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
    x = x / max(np.abs(x).max(), 1e-4) * 0.9
    fade = np.linspace(0, 1, RATE // 100, dtype=np.float32)
    x[: len(fade)] *= fade
    x[-len(fade):] *= fade[::-1]
    return x


def speech_runs(level: np.ndarray) -> tuple[float, np.ndarray, list[tuple[int, int]]]:
    """Speech loudness, which frames are voiced, and stretches of speech as frame ranges."""
    loud, quiet = np.percentile(level, 95), np.percentile(level, 5)
    # Halfway between room noise and speech, but never more than 30 dB below speech.
    voiced = level > max(loud - 30, min((loud + quiet) / 2, loud - 12))
    edges = np.flatnonzero(np.diff(np.concatenate([[0], voiced.astype(np.int8), [0]])))
    runs = []
    for a, b in edges.reshape(-1, 2):  # join speech across gaps shorter than 0.2 s
        if runs and a - runs[-1][1] < 10:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    return loud, voiced, [(int(a), int(b)) for a, b in runs if b - a >= 5]


def find_sections(path: Path, count: int = 4) -> tuple[list[tuple[int, int]], float]:
    """Best non-overlapping sections as frame ranges, and the total seconds."""
    level, peak = frame_levels(path)
    total = len(level) * HOP / RATE
    if peak.max() < 0.01:
        raise SampleError("The recording is silent. Check your microphone and try again.")
    loud, voiced, runs = speech_runs(level)
    if not runs:
        raise SampleError("No speech was found in that sample.")
    lo, hi = int(SHORTEST * 50), int(LONGEST * 50)
    first, last = runs[0][0], runs[-1][1]
    if last - first < 150:
        raise SampleError(f"The sample has only {(last - first) / 50:.1f} seconds of speech. Use at least 3 seconds.")
    if last - first <= hi:
        return [(first, last)], total

    # Long pauses are fine between sections, not inside one.
    pieces = []
    for a, b in runs:
        while b - a > hi:  # nobody paused: cut at the quietest moment
            c = a + lo + int(level[a + lo: a + hi].argmin())
            pieces.append((a, c))
            a = c
        pieces.append((a, b))
    # Speech rises and falls with every syllable; hum, music and hiss hold steady.
    w = 50
    c1, c2 = (np.concatenate([[0], np.cumsum(v.astype(np.float64))]) for v in (level, level ** 2))
    var = (c2[w:] - c2[:-w]) / w - ((c1[w:] - c1[:-w]) / w) ** 2
    steady = np.pad(np.sqrt(np.maximum(var, 0)) < 3, (w // 2, w), mode="edge")[: len(level)] & voiced
    sums = {k: np.concatenate([[0], np.cumsum(v)]) for k, v in
            {"voiced": voiced, "steady": steady, "clip": peak > 0.985, "db": np.where(voiced, level, 0),
             "db2": np.where(voiced, level, 0) ** 2}.items()}
    scored = []
    for i, (a, _) in enumerate(pieces):
        for _, b in pieces[i:]:
            if b - a > hi:
                break
            if b - a < lo:
                continue
            part = {k: v[b] - v[a] for k, v in sums.items()}
            n = max(part["voiced"], 1)
            mean = part["db"] / n
            spread = max(part["db2"] / n - mean ** 2, 0) ** 0.5
            floor = np.percentile(level[a:b], 5)
            score = (min(mean - floor, 40) / 10 + 3 * n / (b - a) + (b - a) / hi
                     - spread / 6 - 40 * part["clip"] / (b - a) - 8 * part["steady"] / (b - a)
                     - abs(mean - loud) / 15)
            scored.append((float(score), a, b))
    if not scored:  # speech is sparse: take the densest stretch
        a = max((r[0] for r in runs), key=lambda s: sums["voiced"][min(s + hi, len(voiced))] - sums["voiced"][s])
        return [(a, min(a + hi, last))], total
    chosen = []
    for _, a, b in sorted(scored, reverse=True):
        if all(b <= x or a >= y for x, y in chosen):
            chosen.append((a, b))
            if len(chosen) == count:
                break
    return chosen, total
