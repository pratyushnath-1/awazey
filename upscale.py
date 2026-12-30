"""Makes an image larger, up to 8K. Two ways: Faithful keeps to what is there, Detail draws in new texture."""
import math
import subprocess
from pathlib import Path

import cv2
import mlx.core as mx
import numpy as np
from mlx import nn

import host

FAITHFUL = "Real-ESRGAN-x4plus"
DETAIL = "seedvr2-3b-4bit"
MODELS = {"faithful": FAITHFUL, "detail": DETAIL}
LARGEST = 7680
TILE = {"faithful": 256, "detail": 768}  # pixels going into the model at once
EDGE = {"faithful": 16, "detail": 96}  # how far neighbouring tiles overlap


class Dense(nn.Module):
    def __init__(self):
        super().__init__()
        for i in range(5):
            setattr(self, f"conv{i + 1}", nn.Conv2d(64 + 32 * i, 64 if i == 4 else 32, 3, padding=1))

    def __call__(self, x):
        seen = x
        for i in range(1, 5):
            seen = mx.concatenate([seen, nn.leaky_relu(getattr(self, f"conv{i}")(seen), 0.2)], axis=-1)
        return self.conv5(seen) * 0.2 + x


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.rdb1, self.rdb2, self.rdb3 = Dense(), Dense(), Dense()

    def __call__(self, x):
        return self.rdb3(self.rdb2(self.rdb1(x))) * 0.2 + x


class RealESRGAN(nn.Module):
    """Real-ESRGAN x4plus by Xintao Wang and others. Takes and gives (batch, height, width, RGB) from 0 to 1."""

    def __init__(self):
        super().__init__()
        self.conv_first = nn.Conv2d(3, 64, 3, padding=1)
        self.body = [Block() for _ in range(23)]
        for name in ("conv_body", "conv_up1", "conv_up2", "conv_hr"):
            setattr(self, name, nn.Conv2d(64, 64, 3, padding=1))
        self.conv_last = nn.Conv2d(64, 3, 3, padding=1)

    def __call__(self, x):
        first = x = self.conv_first(x.astype(self.conv_first.weight.dtype))
        for block in self.body:
            x = block(x)
        x = first + self.conv_body(x)
        for up in (self.conv_up1, self.conv_up2):
            x = nn.leaky_relu(up(mx.repeat(mx.repeat(x, 2, axis=1), 2, axis=2)), 0.2)
        return self.conv_last(nn.leaky_relu(self.conv_hr(x), 0.2))


def load(path: Path):
    if path.name == FAITHFUL:
        net = RealESRGAN()
        net.load_weights(str(path / "model.safetensors"))
        mx.eval(net.parameters())
        return net
    from seedvr2.seedvr2_transformer.transformer import SeedVR2Transformer
    from seedvr2.seedvr2_vae.vae import SeedVR2VAE

    parts = {"transformer": SeedVR2Transformer(rope_freqs_for="lang", text_rope_freqs_for="lang"), "vae": SeedVR2VAE()}
    for name, net in parts.items():
        weights = {}
        for file in sorted((path / name).glob("*.safetensors")):
            weights.update(mx.load(str(file)))
        nn.quantize(net, bits=4, group_size=64, class_predicate=lambda p, m: p + ".scales" in weights)
        net.load_weights(list(weights.items()))
        mx.eval(net.parameters())
    # The model was trained to follow one fixed prompt. This is that prompt, already encoded.
    parts["prompt"] = mx.load(str(Path(__file__).parent / "seedvr2" / "pos_emb.safetensors"))["embedding"][None]
    return parts


def open_image(source: Path, target: Path) -> np.ndarray:
    """Any image macOS can open, as sRGB in 8 bits. Leaves a PNG copy at target."""
    if host.MAC:
        done = subprocess.run(["/usr/bin/sips", "-s", "format", "png", "-m", "/System/Library/ColorSync/Profiles/sRGB Profile.icc",
                               str(source), "--out", str(target)], capture_output=True, timeout=120).returncode == 0
    else:
        done = host.read_image(source, target)
    image = cv2.imread(str(target), cv2.IMREAD_UNCHANGED) if done and target.exists() else None
    if image is None:
        return None
    if image.dtype == np.uint16:
        image = (image / 257).round().astype(np.uint8)
    return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image


def resize(image: np.ndarray, width: int, height: int) -> np.ndarray:
    smaller = width < image.shape[1]
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA if smaller else cv2.INTER_CUBIC)


def blocks(grey: np.ndarray) -> float:
    """How many times an image was enlarged by repeating pixels, or 1. The repeats leave steps at one even distance, across and down alike."""
    height, width = grey.shape

    def loss(across, down, back=cv2.INTER_NEAREST):
        small = cv2.resize(grey, (round(across), round(down)), interpolation=cv2.INTER_AREA)
        return float(np.abs(grey - cv2.resize(small, (width, height), interpolation=back)).mean())

    found = []
    for axis, length in ((0, width), (1, height)):
        steps = np.abs(np.diff(grey, axis=1 - axis)).mean(axis=axis)
        steps = steps - cv2.blur(steps.reshape(-1, 1), (1, 31)).ravel()
        wave = np.abs(np.fft.rfft(steps))
        first = len(steps) // 8
        found.append([length / n for n in np.argsort(wave[first:])[::-1][:6] + first if wave[n] > 8 * np.median(wave)])
    for rank, times in enumerate(found[0]):
        if times < 1.3 or not any(abs(times - other) < 0.01 * times for other in found[1]):
            continue
        across, best = min((loss(width / times + n, height / times + n * height / width), width / times + n) for n in (-1, 0, 1))
        near = lambda share: min(loss(best * t, best * t * height / width) for t in (1 - share, 1 + share))
        # A JPG has steps of its own, 8 pixels apart, that also show as a half, a third and so on of that.
        # Repeated pixels come back almost unharmed from exactly their own size, and that tells the two apart.
        smooth = loss(best, best * height / width, cv2.INTER_CUBIC)
        if across < 0.8 * near(0.07) and across < smooth or rank == 0 and across < 0.97 * near(0.01) and all(abs(times - 8 / n) > 0.02 * times for n in range(1, 7)):
            if width / best > 2.6 and loss(2 * best, 2 * best * height / width) < 0.4 * across:
                best *= 2  # one and a half times repeats every third pixel, and looks like three times
            return float(width / best)
    return 1.0


def real_size(image: np.ndarray) -> float:
    """How many times larger the image is than the detail in it, for one that was enlarged before or is out of focus. 1 when it is as sharp as it can be."""
    grey = cv2.cvtColor(image[:, :, :3], cv2.COLOR_BGR2GRAY).astype(np.float32)
    height, width = grey.shape
    if min(height, width) < 128:
        return 1.0
    times = blocks(grey)
    if times > 1:
        return min(times, 8.0, max(height, width) / 128)

    def without(t):
        small = cv2.resize(grey, (max(1, round(width / t)), max(1, round(height / t))), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_CUBIC)

    # Next to nothing is lost by making it smaller, up to its real size. After that the loss jumps.
    for t in (6, 5, 4, 3.5, 3, 2.5, 2, 1.75, 1.5):
        if max(height, width) / t >= 256:
            less = without(t)
            gone, next_gone = np.abs(grey - less), np.abs(less - without(2 * t)).mean()
            if next_gone > 0.2 and gone.mean() < 0.55 * next_gone and np.percentile(gone, 99.5) < 22:  # the last one keeps thin lines and letters
                return float(t)
    return 1.0


def spots(length: int, tile: int, edge: int) -> list[int]:
    """Where tiles start, so that they cover the length and overlap by at least edge."""
    if length <= tile:
        return [0]
    count = -(-(length - edge) // (tile - edge))
    return [round(i * (length - tile) / (count - 1) / 16) * 16 if i < count - 1 else length - tile for i in range(count)]


def tiles(width: int, height: int, mode: str) -> list[tuple[int, int]]:
    return [(x, y) for y in spots(height, TILE[mode], EDGE[mode]) for x in spots(width, TILE[mode], EDGE[mode])]


def stages(width: int, height: int, size: int, mode: str) -> list[tuple[int, int, str]]:
    """The sizes each pass works on: what goes into Faithful, what comes out of Detail."""
    longest, plan = max(width, height), []
    at = lambda long: (max(1, round(width * long / longest)), max(1, round(height * long / longest)))
    if mode == "faithful":
        now = longest
        while not plan or now * 1.25 < size:
            plan.append((*at(now), mode))
            now = min(now * 4, size)
        return plan
    # In one great leap the model invents scratches, so it goes about four times at a time.
    leap = size / longest
    steps = max(1, math.ceil(math.log(leap / 1.25, 4))) if leap > 1.25 else 1
    return [(*at(round(longest * leap ** (i / steps))), mode) for i in range(1, steps + 1)]


def work(width: int, height: int, size: int, mode: str) -> int:
    """How many tiles that takes."""
    return sum(len(tiles(w, h, m)) for w, h, m in stages(width, height, size, mode))


def keep_colours(made: np.ndarray, given: np.ndarray) -> np.ndarray:
    """Only fine detail comes from the model. Light and colour stay as they were."""
    return made + cv2.GaussianBlur(given - made, (0, 0), 12, borderType=cv2.BORDER_REPLICATE)


def run_faithful(net, image: np.ndarray, tick) -> np.ndarray:
    """Four times as large. Every tile keeps only its middle, so no seam shows."""
    height, width = image.shape[:2]
    size, half = TILE["faithful"], EDGE["faithful"] // 2
    out = np.empty((height * 4, width * 4, 3), np.uint8)
    for x, y in tiles(width, height, "faithful"):
        tick()
        part = image[y:y + size, x:x + size]
        h, w = part.shape[:2]
        made = net(mx.array(part[None, :, :, ::-1].astype(np.float32) / 255))
        made = np.array(made[0].astype(mx.float32))[:, :, ::-1] * 255
        made = keep_colours(made, resize(part, w * 4, h * 4).astype(np.float32))
        made = np.clip(made, 0, 255).round().astype(np.uint8)
        top, left = (half if y else 0), (half if x else 0)
        out[(y + top) * 4:(y + h) * 4, (x + left) * 4:(x + w) * 4] = made[top * 4:, left * 4:]
    return out


def restore(parts, tile: np.ndarray, noise: mx.array) -> np.ndarray:
    """One tile, already at its final size, redrawn with detail. RGB from -1 to 1."""
    vae, transformer = parts["vae"], parts["transformer"]
    half = mx.float16  # half the memory, and the picture differs by less than a tenth of a shade
    seen = vae.encode(mx.array(tile.transpose(2, 0, 1)[None]).astype(half))
    mx.eval(seen)
    given = mx.concatenate([noise.astype(half), seen, mx.ones((1, 1, *seen.shape[2:]), dtype=half)], axis=1)
    latent = noise - transformer(txt=parts["prompt"].astype(half), vid=given, timestep=mx.array(1000.0))
    mx.eval(latent)
    made = vae.decode(latent.astype(half))[0, :, 0]
    return np.array(made.astype(mx.float32)).transpose(1, 2, 0)


def run_detail(parts, image: np.ndarray, tick) -> np.ndarray:
    """The same size, redrawn. Overlapping tiles fade into each other and share one field of noise."""
    height, width = image.shape[:2]
    size, edge = TILE["detail"], EDGE["detail"]
    padded = cv2.copyMakeBorder(image, 0, -height % 16, 0, -width % 16, cv2.BORDER_REFLECT_101 if min(height, width) > 16 else cv2.BORDER_REPLICATE)
    H, W = padded.shape[:2]
    noise = np.random.default_rng(42).standard_normal((1, 16, 1, H // 8, W // 8), np.float32)
    out, weight = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 1), np.float32)
    ramp = lambda n: np.minimum(1, np.minimum(np.arange(n) + 1, n - np.arange(n)) / edge).astype(np.float32)
    for x, y in tiles(W, H, "detail"):
        tick()
        part = padded[y:y + size, x:x + size, ::-1].astype(np.float32) / 127.5 - 1
        h, w = part.shape[:2]
        made = restore(parts, part, mx.array(noise[..., y // 8:(y + h) // 8, x // 8:(x + w) // 8]))
        made = keep_colours(made, part)
        share = (ramp(h)[:, None] * ramp(w)[None])[:, :, None]
        out[y:y + h, x:x + w] += made * share
        weight[y:y + h, x:x + w] += share
    out /= weight
    return ((np.clip(out[:height, :width], -1, 1) + 1) * 127.5).round().astype(np.uint8)[:, :, ::-1]


def enlarge(model, image: np.ndarray, size: int, mode: str, tick) -> np.ndarray:
    """image is BGR, or BGRA when it is see-through. size is the longest side to reach."""
    height, width = image.shape[:2]
    end = (max(1, round(width * size / max(width, height))), max(1, round(height * size / max(width, height))))
    picture = image[:, :, :3]
    for w, h, m in stages(width, height, size, mode):
        if picture.shape[:2] != (h, w):
            picture = resize(picture, w, h)
        picture = (run_faithful if m == "faithful" else run_detail)(model, picture, tick)
    if picture.shape[:2] != (end[1], end[0]):
        picture = resize(picture, *end)
    return np.dstack([picture, resize(image[:, :, 3], *end)]) if image.shape[2] == 4 else picture
