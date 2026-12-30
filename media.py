"""Reads and writes video and audio files. FFmpeg comes with the PyAV package."""
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

import host

from samples import RATE, SampleError

av.logging.set_level(av.logging.PANIC)
LONG_SIDE = 1920  # larger videos are scaled down for lip sync


def probe(path: Path) -> dict:
    try:
        with av.open(str(path)) as f:
            video = next((s for s in f.streams.video if not s.disposition & av.stream.Disposition.attached_pic), None)
            seconds = f.duration / av.time_base if f.duration else 0
            return {"video": video is not None, "audio": bool(f.streams.audio), "seconds": round(seconds, 2),
                    "fps": float(video.average_rate or 25) if video else 0}
    except (av.FFmpegError, OSError, ValueError):
        raise SampleError("That file could not be read. Try an MP4, MOV, MP3, M4A or WAV.")


def fit(audio: np.ndarray, length: int) -> np.ndarray:
    """Cut or filled with silence to an exact length."""
    audio = audio[:length]
    return np.pad(audio, [(0, length - len(audio))] + [(0, 0)] * (audio.ndim - 1))


def read_audio(path: Path, rate: int = RATE, layout: str = "mono") -> np.ndarray:
    """The first sound track, lined up with the start of the picture."""
    parts, width = [], 1 if layout == "mono" else 2
    try:
        with av.open(str(path)) as f:
            if not f.streams.audio:
                raise SampleError("That file has no sound.")
            resampler = av.AudioResampler("flt", layout, rate)
            first = None
            for frame in f.decode(audio=0):
                if first is None:
                    first = max(0.0, frame.time or 0.0) - max(0.0, (f.start_time or 0) / av.time_base)
                    parts.append(np.zeros(int(max(0.0, first) * rate) * width, np.float32))
                parts += [r.to_ndarray().reshape(-1) for r in resampler.resample(frame)]
            parts += [r.to_ndarray().reshape(-1) for r in resampler.resample(None)]
    except av.FFmpegError:
        if not parts:
            raise SampleError("The sound in that file could not be read.")
    audio = np.concatenate(parts) if parts else np.zeros(0, np.float32)
    if not len(audio):
        raise SampleError("The recording is empty.")
    return audio if width == 1 else audio.reshape(-1, width)


def through(audio: np.ndarray, filters, rate: int = RATE) -> np.ndarray:
    """One channel sent through FFmpeg filters, given as (name, settings). Same length unless a filter changes it."""
    graph = av.filter.Graph()
    source = graph.add_abuffer(sample_rate=rate, format="flt", layout="mono", time_base=Fraction(1, rate))
    chain, sink = [source] + [graph.add(name, settings) for name, settings in filters], graph.add("abuffersink")
    shape = graph.add("aformat", f"sample_fmts=flt:sample_rates={rate}:channel_layouts=mono")
    for a, b in zip(chain, [*chain[1:], shape]):
        a.link_to(b)
    shape.link_to(sink)
    graph.configure()
    frame = av.AudioFrame.from_ndarray(audio.astype(np.float32).reshape(1, -1), format="flt", layout="mono")
    frame.sample_rate, frame.pts, frame.time_base = rate, 0, Fraction(1, rate)
    source.push(frame)
    source.push(None)
    out = []
    while True:
        try:
            out.append(sink.pull().to_ndarray().reshape(-1))
        except (av.BlockingIOError, av.EOFError):
            break
    return np.concatenate(out) if out else audio


def change_speed(audio: np.ndarray, speed: float, rate: int = RATE) -> np.ndarray:
    """Faster or slower at the same pitch."""
    if abs(speed - 1) < 0.01 or not len(audio):
        return audio
    return through(audio, (("atempo", f"{speed:.4f}"),), rate)


def change_pitch(audio: np.ndarray, semitones: float, rate: int = RATE) -> np.ndarray:
    """Deeper or higher at the same speed."""
    if abs(semitones) < 0.05 or not len(audio):
        return audio
    from scipy.signal import resample_poly

    ratio = Fraction(2 ** (semitones / 12)).limit_denominator(60)
    moved = resample_poly(audio, ratio.denominator, ratio.numerator).astype(np.float32)  # shorter and higher, or longer and deeper
    return fit(change_speed(moved, len(moved) / len(audio), rate), len(audio))


def rotation(frame) -> int:
    return int(round((getattr(frame, "rotation", 0) or 0) / 90)) % 4


def frames(path: Path, most_fps: float = 31):
    """Yields (seconds, upright BGR picture). Very fast video is thinned out."""
    with av.open(str(path)) as f:
        stream = f.streams.video[0]
        stream.thread_type = "AUTO"
        start = max(0.0, (f.start_time or 0) / av.time_base)
        fps = float(stream.average_rate or 25)
        keep = max(1, int(np.ceil(fps / most_fps)))
        for n, frame in enumerate(f.decode(stream)):
            if n % keep:
                continue
            w, h = frame.width, frame.height
            scale = min(1.0, LONG_SIDE / max(w, h))
            w, h = int(w * scale) // 2 * 2, int(h * scale) // 2 * 2
            image = frame.reformat(w, h, "bgr24").to_ndarray()
            turns = rotation(frame)
            if turns:
                image = np.ascontiguousarray(np.rot90(image, turns))
            yield max(0.0, (frame.time or 0) - start), image


class VideoWriter:
    """H.264 with AAC sound, made by the Mac's own video chip where there is one."""

    def __init__(self, path: Path, width: int, height: int, fps: float):
        self.file = av.open(str(path), "w", options={"movflags": "+faststart"})
        self.stream = self.file.add_stream(host.encoder(), rate=Fraction(fps).limit_denominator(1001), options=host.encoder_options())
        self.stream.width, self.stream.height, self.stream.pix_fmt = width, height, "yuv420p"
        self.stream.bit_rate = int(max(2_500_000, width * height * fps * 0.16))
        self.stream.codec_context.time_base = Fraction(1, 90000)
        self.sound = None
        self.last = -1

    def add_sound(self, rate: int = RATE):
        self.sound = self.file.add_stream("aac", rate=48000, layout="stereo")
        self.sound.bit_rate = 192_000
        self.rate = rate

    def picture(self, seconds: float, image: np.ndarray):
        frame = av.VideoFrame.from_ndarray(image, format="bgr24")
        frame.pts = max(self.last + 1, round(seconds * 90000))
        frame.time_base = Fraction(1, 90000)
        self.last = frame.pts
        self.file.mux(self.stream.encode(frame))

    def close(self, audio: np.ndarray | None = None):
        self.file.mux(self.stream.encode(None))
        if audio is not None:
            encode_sound(self.file, self.sound, audio, self.rate)
        self.file.close()


def encode_sound(file, stream, audio: np.ndarray, rate: int):
    resampler = av.AudioResampler("fltp", "stereo", 48000, frame_size=1024)
    layout = "mono" if audio.ndim == 1 else "stereo"
    for i in range(0, len(audio), rate):
        part = np.ascontiguousarray(audio[i:i + rate], dtype=np.float32).reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(part, format="flt", layout=layout)
        frame.sample_rate, frame.pts, frame.time_base = rate, i, Fraction(1, rate)
        for r in resampler.resample(frame):
            file.mux(stream.encode(r))
    for r in resampler.resample(None):
        file.mux(stream.encode(r))
    file.mux(stream.encode(None))


def replace_sound(source: Path, target: Path, audio: np.ndarray, rate: int = RATE):
    """Copies the picture untouched and swaps the sound."""
    with av.open(str(source)) as f, av.open(str(target), "w", format="mp4", options={"movflags": "+faststart"}) as out:
        picture = f.streams.video[0]
        try:
            copy = out.add_stream_from_template(picture)
            copy.codec_context.codec_tag  # raises when MP4 cannot hold this kind of video
        except (av.FFmpegError, ValueError, AttributeError):
            copy = out.add_stream_from_template(picture)
        sound = out.add_stream("aac", rate=48000, layout="stereo")
        sound.bit_rate = 192_000
        start = round(max(0.0, (f.start_time or 0) / av.time_base) / picture.time_base)
        for packet in f.demux(picture):
            if packet.dts is None:
                continue
            packet.pts -= start
            packet.dts -= start
            packet.stream = copy
            out.mux(packet)
        encode_sound(out, sound, audio, rate)
