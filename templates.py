"""Premium caption templates: two or three lettering voices in one line, moving words, film looks, and words that stand behind the person.

A template is a description only. `written` turns the words of a video into subtitle files, and `Effects` changes the picture around them.
"""
import re
import tempfile
import threading
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np


def voice(font, size=1.0, colour="ink", **more):
    return {"font": font, "size": size, "colour": colour, **more}


HEAVY, CONDENSED, SANS, SERIF, SCRIPT = "Avenir Next Heavy", "Avenir Next Condensed Heavy", "Helvetica Neue", "Bodoni 72", "Snell Roundhand"

# low: the ordinary words. key: the word that matters. back: that word again, large, behind the person.
TEMPLATES = {
    "glow": {"name": "Afterglow", "about": "Small words, then one glowing slanted word", "most": 5, "grow": .072, "colour": "#ffa35f", "lines": "stack", "film": "dark", "shade": .55,
             "low": voice(SANS, bold=1), "key": voice(SERIF, 2.3, "key", bold=1, italic=1, glow="#ff7426"), "enter": "rise", "key_enter": "blur"},
    "bold": {"name": "Big yellow", "about": "Handwriting in front, heavy yellow behind", "most": 5, "grow": .085, "colour": "#f8e33a", "film": "warm", "shade": .5,
             "low": voice("Bradley Hand", bold=1), "key": voice("Bradley Hand", 1, "key", bold=1), "back": voice(CONDENSED, caps=1), "enter": "sweep"},
    "alert": {"name": "Breaking", "about": "Red labels and a huge white word", "most": 4, "grow": .072, "colour": "#e8242c", "film": "dark", "shade": .4, "decor": "strips", "decor_colour": "key",
              "low": voice(CONDENSED, caps=1, colour="#ffffff"), "key": voice(CONDENSED, caps=1, colour="#ffffff"), "back": voice(CONDENSED, caps=1, colour="#ffffff", glow="key"), "enter": "slam"},
    "diary": {"name": "Soft diary", "about": "Gentle serif with pink handwriting", "most": 5, "grow": .08, "colour": "#ffa9d6", "ink": "#fff6c9", "lines": "stack", "film": "soft", "tight": .74,
              "low": voice("Baskerville", bold=1), "key": voice(SCRIPT, 1.9, "key", bold=1), "enter": "blur", "key_enter": "sweep"},
    "cutout": {"name": "Cut-out", "about": "White edge around you, paper words", "most": 4, "grow": .075, "colour": "#ffd83d", "lines": "stack", "film": "cut", "decor": "paper", "tilt": 2.2, "tight": 1.16,
               "low": voice("Rockwell", bold=1, colour="#15130f"), "key": voice("Rockwell", 1.45, "#15130f", bold=1), "enter": "pop"},
    "mono": {"name": "Black and red", "about": "Black and white film, red word behind you", "most": 5, "grow": .062, "colour": "#e4312b", "film": "mono", "shade": .45,
             "low": voice(SANS, bold=1), "key": voice(SANS, bold=1), "back": voice("Futura-CondensedExtraBold", caps=1), "enter": "rise"},
    "band": {"name": "Headline band", "about": "A bold headline block behind your head", "most": 5, "grow": .072, "colour": "#c4281f", "lines": "stack", "band": .33, "under": True, "tight": .86,
             "low": voice("Avenir Next", bold=1), "key": voice(HEAVY, 2.1, caps=1), "enter": "rise", "key_enter": "slam"},
    "story": {"name": "Documentary", "about": "Tall capitals with one coloured line", "most": 5, "grow": .075, "colour": "#ec5fc0", "lines": "stack", "film": "dark", "shade": .6, "tight": .84,
              "low": voice("DIN Condensed", 1.15, bold=1, caps=1, space=.03), "key": voice("DIN Condensed", 2.4, "key", bold=1, caps=1), "enter": "blur", "key_enter": "blur"},
    "prism": {"name": "Prism", "about": "Thin letters, the key word heavy and slanted", "most": 5, "grow": .08, "colour": "#ffffff", "film": "cool", "shade": .5,
              "low": voice("Helvetica Neue Light", space=-.03, thin=1), "key": voice(SANS, 1.45, "key", bold=1, italic=1, space=-.04), "enter": "blur"},
    "neon": {"name": "Neon", "about": "Glowing tube letters", "most": 5, "grow": .088, "colour": "#3df2ff", "film": "cool", "shade": .4,
             "low": voice("Arial Rounded MT Bold", glow="#ff2fb4"), "key": voice("Arial Rounded MT Bold", 1.25, "#ffffff", glow="key"), "enter": "flicker"},
    "volt": {"name": "Volt", "about": "Electric green with outlined echoes behind", "most": 4, "grow": .078, "colour": "#c9ff2f", "lines": "stack", "film": "dark", "shade": .5, "tight": .84,
             "low": voice("Avenir Next", bold=1), "key": voice("Avenir Next Heavy Italic", 1.55, "key", glow="key"), "back": voice(CONDENSED, caps=1, colour="#ffffff", hollow=1), "echo": 2, "enter": "slide", "key_enter": "slam"},
    "pill": {"name": "Pill", "about": "A calm line on a rounded label", "most": 5, "grow": .064, "colour": "#1f4bd8", "decor": "pill", "decor_colour": "#fbf8f1", "ahead": "faint",
             "low": voice("Baskerville", colour="#1b1d26", bold=1), "key": voice("Baskerville", 1, "key", bold=1, italic=1), "enter": "rise"},
    "glide": {"name": "Glide", "about": "A rounded marker slides from word to word", "most": 6, "grow": .08, "colour": "#8af0c0", "decor": "glide", "shade": .3,
              "low": voice("Avenir Next Demi Bold"), "key": voice("Avenir Next Demi Bold"), "enter": "none", "ahead": "show"},
    "labels": {"name": "Side title", "about": "Rounded labels and a giant word up the side", "most": 5, "grow": .07, "colour": "#ec4a31", "decor": "labels", "decor_colour": "key", "tight": 1.12,
               "low": voice("Avenir Next Demi Bold", colour="#ffffff"), "key": voice("Avenir Next Heavy Italic", colour="#ffffff"), "back": voice(CONDENSED, caps=1, colour="#ffffff"), "side": True, "enter": "slide"},
    "bloom": {"name": "Bloom", "about": "Light capitals with handwriting over them", "most": 5, "grow": .075, "colour": "#ffffff", "lines": "stack", "film": "soft", "shade": .35, "tight": .7,
              "low": voice("Avenir Next", caps=1, space=.04, thin=1), "key": voice(SCRIPT, 2.2, "key", bold=1), "enter": "blur", "key_enter": "sweep"},
    "outline": {"name": "Outline", "about": "Hollow letters fill as they are spoken", "most": 4, "grow": .125, "colour": "#ffffff", "film": "dark", "shade": .5, "tight": .86,
                "low": voice("DIN Condensed", bold=1, caps=1), "key": voice("DIN Condensed", 1, "key", bold=1, caps=1), "enter": "none", "ahead": "hollow"},
    "sonnet": {"name": "Sonnet", "about": "Quiet serif lines, one word in italics", "most": 7, "grow": .07, "colour": "#ffffff", "lines": "step", "film": "warm", "shade": .45,
               "low": voice("Georgia"), "key": voice("Georgia", 1.05, "key", italic=1), "enter": "blur"},
    "magazine": {"name": "Magazine", "about": "Your video on a page, words in a black box", "most": 5, "grow": .062, "colour": "#f3f06a", "frame": {"box": (.09, .1, .91, .74), "paper": "#f4f3ee", "line": "#b9b7ae"},
                 "decor": "pill", "decor_colour": "#14130f", "radius": .12, "ahead": "faint", "low": voice(SANS, bold=1, colour="#ffffff"), "key": voice(SANS, 1, "key", bold=1), "enter": "rise", "at": .86},
    "quiet": {"name": "Quiet page", "about": "White page, typewriter words", "most": 4, "grow": .05, "colour": "#111111", "frame": {"box": (.08, .12, .92, .8), "paper": "#ffffff"},
              "decor": "pill", "decor_colour": "#ffffff", "radius": 0, "low": voice("Menlo", caps=1, colour="#111111"), "key": voice("Menlo", 1, "#111111", caps=1, bold=1), "enter": "type", "at": .74},
    "glass": {"name": "Glass", "about": "Frosted label, big slanted key line", "most": 5, "grow": .064, "colour": "#ffffff", "lines": "stack", "decor": "glass", "ahead": "faint", "tight": .98,
              "low": voice("Avenir Next Medium"), "key": voice("Avenir Next Heavy Italic", 1.4, "key", caps=1), "enter": "rise", "key_enter": "rise"},
    "split": {"name": "Colour block", "about": "Large tight words on a solid block", "most": 5, "grow": .075, "colour": "#3557ff", "lines": "stack", "block": .7, "tight": .82, "at": .84,
              "low": voice("Helvetica Neue Medium", space=-.02), "key": voice(SANS, 2.1, "ink", bold=1, space=-.05), "enter": "rise", "key_enter": "slam"},
    "handmade": {"name": "Handmade", "about": "Marker letters with a ring drawn around", "most": 5, "grow": .08, "colour": "#ffe14d", "shade": .4, "film": "warm", "tight": 1.02,
                 "low": voice("Noteworthy", bold=1), "key": voice("Marker Felt", 1.35, "key", bold=1, caps=1), "decor": "ring", "enter": "sweep", "key_enter": "pop"},
    "gold": {"name": "Gold", "about": "Cinema serif with a gold shine", "most": 5, "grow": .072, "colour": "#e9b949", "lines": "stack", "film": "dark", "shade": .6, "tight": .86,
             "low": voice("Didot", bold=1, caps=1, space=.06, size=.8), "key": voice("Didot", 1.9, "key", bold=1, caps=1, shine=1), "enter": "blur", "key_enter": "blur"},
}

_sizes, _lock = {}, threading.Lock()


def rounded(w: float, h: float, r: float) -> str:
    """A box with round corners as an ASS drawing."""
    r = min(r, w / 2, h / 2)
    k, p = r * .4477, lambda *v: " ".join(str(round(x)) for x in v)
    if r < 1:
        return f"m 0 0 l {p(w, 0)} {p(w, h)} {p(0, h)}"
    return (f"m {p(r, 0)} l {p(w - r, 0)} b {p(w - k, 0, w, k, w, r)} l {p(w, h - r)} b {p(w, h - k, w - k, h, w - r, h)} "
            f"l {p(r, h)} b {p(k, h, 0, h - k, 0, h - r)} l {p(0, r)} b {p(0, k, k, 0, r, 0)}")


def moved(dx: float, dy: float, drawing: str) -> str:
    """The same drawing further right and down. A drawing that starts left of zero would land in the wrong place."""
    turn = iter(range(10 ** 6))
    return f"m 0 0 m {2 * dx:.0f} {2 * dy:.0f} " + re.sub(r"-?\d+", lambda m: str(round(int(m[0]) + (dy if next(turn) % 2 else dx))), drawing)


class Lettering:
    """Knows how each voice writes a word and how large it comes out."""

    def __init__(self, studio, own: dict | None, ink: str, accent: str):
        self.studio, self.own, self.folder, self.ink, self.accent = studio, own, own["folder"] if own else "", ink, accent

    def paint(self, name: str) -> str:
        return {"ink": self.ink, "key": self.accent}.get(name, name)

    def look(self, text: str, v: dict, size: float) -> tuple[str, str]:
        """The tags for the font, and the word as it is shown."""
        shown = text.replace("\\", "/").replace("{", "(").replace("}", ")")
        for found, family, scale in self.studio.INDIC:
            if re.search(found, shown):
                if self.own and found in self.own["scripts"]:
                    return f"\\fn{self.own['family']}\\b{self.own['bold']}\\i{self.own['italic']}\\fsp0\\fs{size * v['size'] * (1.1 if self.folder else scale):.1f}", shown
                hindi = family == "ITF Devanagari"  # the only one here with a slanted cut
                lean = int(hindi and bool(v.get("italic") or v["font"] == SCRIPT))
                return f"\\fn{family}\\b{0 if v.get('thin') else 1}\\i{lean}\\fsp0\\fs{size * v['size'] * scale:.1f}", shown
        shown = shown.upper() if v.get("caps") else shown
        size *= v["size"]
        if self.own and "latin" in self.own["scripts"]:
            return f"\\fn{self.own['family']}\\b{self.own['bold']}\\i{self.own['italic']}\\fsp0\\fs{size:.1f}", shown
        return f"\\fn{v['font']}\\b{v.get('bold', 0)}\\i{v.get('italic', 0)}\\fsp{size * v.get('space', 0):.1f}\\fs{size:.1f}", shown

    def key(self, text, v):
        tags, shown = self.look(text, v, 100 / v["size"])
        return self.folder, tags, shown

    def learn(self, pairs):
        """Measures many words at once: one drawing pass, one picture per word."""
        wanted = list({self.key(t, v) for t, v in pairs} - _sizes.keys())
        if not wanted:
            return
        w, h = 2000, 340
        with tempfile.TemporaryDirectory() as spare:
            file = Path(spare) / "all.ass"
            stamp = self.studio.stamp
            file.write_text(self.studio.head_of(w, h) + BASE + self.studio.EVENTS + "".join(
                f"Dialogue: 0,{stamp(i * .2)},{stamp(i * .2 + .2)},t,,0,0,0,,{{\\q2\\pos({w // 2},{h // 2}){tags}}}{shown}\n" for i, (_, tags, shown) in enumerate(wanted)))
            draw = self.studio.filtered(w, h, ("ass", {"filename": str(file), **({"fontsdir": self.folder} if self.folder else {})}))
            blank = np.zeros((h, w, 3), np.uint8)
            for i, k in enumerate(wanted):
                ink = draw(blank, i * .2 + .1)[:, :, 1] > 70
                xs, ys = np.flatnonzero(ink.any(0)), np.flatnonzero(ink.any(1))
                box = ((xs[0] - w / 2) / 100, (xs[-1] + 1 - w / 2) / 100, (ys[0] - h / 2) / 100, (ys[-1] + 1 - h / 2) / 100) if len(xs) else (-.2, .2, -.3, .3)
                with _lock:
                    if len(_sizes) > 20000:
                        _sizes.clear()
                    _sizes[k] = box

    def box(self, text, v) -> tuple:
        """Left, right, top and bottom of the ink around the point where the word is put, at size 1."""
        k = self.key(text, v)
        if k not in _sizes:
            self.learn([(text, v)])
        return _sizes.get(k, (-.2, .2, -.3, .3))

    def base(self, text, v) -> float:
        """How far the line the letters stand on is below that point."""
        script = next((s for f, s in (("[\u0900-\u097f]", "क"), ("[\u0980-\u09ff]", "ক"), ("[\u0a80-\u0aff]", "ક"), ("[\u0b80-\u0bff]", "ப"), ("[\u0c00-\u0c7f]", "గ"), ("[\u0c80-\u0cff]", "ಗ")) if re.search(f, text)), "H")
        return self.box(script, v)[3]


BASE = "Style: t,Helvetica Neue,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1\n"
ENTER = {"rise": 200, "blur": 260, "pop": 170, "slam": 170, "slide": 200, "sweep": 300, "flicker": 220, "none": 0, "type": 0}


def written(studio, words: list[dict], options: dict, width: int, height: int, brand: dict | None, face=lambda t: None):
    """Front subtitles, subtitles that go under the person the whole time, and single words behind the person."""
    t, brand = TEMPLATES[options["style"]], brand or {}
    accent = options.get("colour") or brand.get("colour") or t["colour"]
    solid = accent if t.get("band") or t.get("block") else None
    ink = studio.on(solid) if solid else brand.get("ink") or t.get("ink", "#ffffff")
    pen = Lettering(studio, studio.font_of(options, brand), ink, accent)
    short = min(width, height)
    size = short * t["grow"] * options.get("size", 1) * (1.32 if height > width * 1.2 else 1.05)
    tall = height > width * 1.2
    room = width * (.84 if tall else .7)
    low, key_voice, back_voice = t["low"], t["key"], t.get("back")
    bare = lambda x: re.sub(r"^[\"'“‘(]+|[,.;:।\"'”’)]+$", "", x) or x
    stamp, front, under, spans = studio.stamp, [], [], []

    def line(layer, a, b, text):
        return f"Dialogue: {layer},{stamp(a)},{stamp(b)},t,,0,0,0,,{text}\n"

    put = front
    end = max((w["end"] for w in words), default=0) + 3600
    if t.get("band"):
        under.append(line(0, 0, end, f"{{\\an7\\pos(0,0)\\1c{studio.bgr(accent)}\\p1}}m 0 0 l {width} 0 {width} {height * t['band']:.0f} 0 {height * t['band']:.0f}"))
    if t.get("block"):
        front.append(line(0, 0, end, f"{{\\an7\\pos(0,{height * t['block']:.0f})\\1c{studio.bgr(accent)}\\p1}}m 0 0 l {width} 0 {width} {height * (1 - t['block']) + 2:.0f} 0 {height * (1 - t['block']) + 2:.0f}").replace(",t,,", ",t,still,", 1))  # stays where it is when the words are moved

    sets = studio.groups(words, t["most"], room / size * 2.2)
    texts_of = [[bare(w["text"]) for w in g] for g in sets]
    pen.learn([(x, v) for texts in texts_of for x in texts for v in (low, key_voice, back_voice) if v])
    pen.learn([(s, v) for s in ("H", "क") for v in (low, key_voice)])

    for n, (group, texts) in enumerate(zip(sets, texts_of)):
        begin = group[0]["start"]
        finish = max(group[-1]["end"] + .35, begin + .4)
        if n + 1 < len(sets):
            following = sets[n + 1][0]["start"]
            finish = following if following - group[-1]["end"] < .6 else min(finish, following)
        moments = [begin, *(max(begin, w["start"]) for w in group[1:])]
        spans.append({"line": True, "from": begin, "to": finish})
        rank = lambda i: (bool(re.search(r"\d", texts[i])), not studio.small(texts[i]), studio.em(texts[i]), -i)
        key = max(range(len(texts)), key=rank)
        if studio.small(texts[key]) and len(texts) > 1 and t.get("lines") != "stack":
            key = -1
        voices = [key_voice if i == key else low for i in range(len(texts))]

        # ---- lines ----
        wide = lambda idx, s=size: sum((pen.box(texts[i], voices[i])[1] - pen.box(texts[i], voices[i])[0]) * voices[i]["size"] * s for i in idx) + s * .27 * (len(idx) - 1) + (s * .5 if t.get("decor") == "ring" and key in idx else 0)
        all_of = list(range(len(texts)))
        if t.get("lines") == "stack" and key >= 0:
            rows = [r for r in (all_of[:key], [key], all_of[key + 1:]) if r]
        else:
            target = room * (.62 if t.get("lines") == "step" else 1)
            for count in range(1, min(4, len(texts) + 1)):
                cuts = min(combinations(range(1, len(texts)), count - 1), key=lambda c: max(wide(all_of[a:b]) for a, b in zip((0, *c), (*c, len(texts)))))
                rows = [all_of[a:b] for a, b in zip((0, *cuts), (*cuts, len(texts)))]
                if max(map(wide, rows)) <= target:
                    break
        # Too wide lines get smaller letters, each line on its own where lines have their own size.
        fits = [min(1.0, room / max(1, wide(r))) for r in rows]
        if t.get("band"):  # everything has to fit in the block, above the head where there is room for that
            spot, edge = face((begin + finish) / 2), height * t["band"]
            hair = spot[1] - 1.4 * spot[2] if spot else edge
            space = (hair if edge * .5 < hair < edge else edge) - height * .03
            need = sum(max(voices[i]["size"] for i in r) * size * f for r, f in zip(rows, fits)) * 1.12
            fits = [f * min(1.0, space * .92 / need) for f in fits]
        if t.get("lines") != "stack":
            fits = [min(fits)] * len(rows)
        high = [max(voices[i]["size"] for i in r) * size * f for r, f in zip(rows, fits)]
        indian = any(re.search(r"[\u0900-\u0dff]", x) for x in texts)
        tight = max(t.get("tight", 1.0), .98 if indian else 0) * 1.12
        drops = [0.0]
        for above, below in zip(high, high[1:]):
            drops.append(drops[-1] + (above * .28 + below * .78) * tight)
        block = high[0] * .74 + drops[-1]
        where = options.get("place", "bottom")
        if t.get("band"):
            top = height * .03 + (space - block) / 2
        elif t.get("at"):
            top = height * t["at"] - block / 2
        else:
            low_edge = height * (.8 if tall else .9)
            top = {"bottom": low_edge - block, "middle": (height - block) / 2, "top": height * (.13 if tall else .08)}[where]
        lay, tilts = [], []
        for r, (row, f) in enumerate(zip(rows, fits)):
            s, total = size * f, wide(row, size * f)
            x = (width - total) / 2
            if t.get("lines") == "step" and len(rows) > 1:
                x = min(max(width * .1, x + (r - (len(rows) - 1) / 2) * size * .9), width * .95 - total)
            stand = top + high[0] * .74 + drops[r]
            for i in row:
                v, (left, right, up, down) = voices[i], pen.box(texts[i], voices[i])
                aside = s * .25 if t.get("decor") == "ring" and i == key else 0  # room for the ring
                x += aside
                z = s * v["size"]
                lay.append({"i": i, "row": r, "size": s, "x": x - left * z, "y": stand - pen.base(texts[i], v) * z, "ink": (x, stand + (up - pen.base(texts[i], v)) * z, x + (right - left) * z, stand + (down - pen.base(texts[i], v)) * z)})
                x += (right - left) * z + s * .27 + aside
            tilts.append((t.get("tilt", 0) * (1 if (n + r) % 2 else -1)))
        edges = []
        for r, row in enumerate(rows):
            inks = [p["ink"] for p in lay if p["row"] == r]
            stand = top + high[0] * .74 + drops[r]
            edges.append((min(b[0] for b in inks), stand - high[r] * (.86 if indian else .76), max(b[2] for b in inks), stand + high[r] * .2))

        # ---- shapes behind the words ----
        decor, fill = t.get("decor"), pen.paint(t.get("decor_colour", "ink"))
        shape = lambda layer, a, b, box, r, tags: put.append(line(layer, a, b, f"{{\\an5\\pos({(box[0] + box[2]) / 2:.0f},{(box[1] + box[3]) / 2:.0f}){tags}\\p1}}" + rounded(box[2] - box[0], box[3] - box[1], r)))
        grow = lambda b, dx, dy: (b[0] - dx, b[1] - dy, b[2] + dx, b[3] + dy)
        starts = [moments[row[0]] for row in rows]
        if decor in ("pill", "glass"):
            whole = grow((min(e[0] for e in edges), edges[0][1], max(e[2] for e in edges), edges[-1][3]), size * .42, size * .26)
            soft = size * (t.get("radius", .7 if len(rows) == 1 else .5))
            fade = "\\fad(120,0)" if n == 0 or begin - sets[n - 1][-1]["end"] > .6 else ""
            if decor == "glass":
                shape(1, begin, finish, whole, size * .4, f"\\1c&HFFFFFF&\\1a&HC4&\\bord{max(1, size * .025):.1f}\\3c&HFFFFFF&\\3a&H90&{fade}")
                spans.append({"glass": whole, "radius": size * .4, "from": begin, "to": finish})
            else:
                shape(1, begin, finish, whole, soft, f"\\1c{studio.bgr(fill)}{fade}")
        elif decor in ("strips", "labels", "paper"):
            for r, e in enumerate(edges):
                colour = pen.paint("key") if decor == "paper" and key in rows[r] else "#fbf8f0" if decor == "paper" else fill
                left, y0, _, y1 = grow(e, size * .26, size * .12)
                middle, before = (y0 + y1) / 2, None
                turn = f"\\org({width / 2:.0f},{middle:.0f})\\frz{tilts[r]:.1f}" if tilts[r] else ""
                drop = f"\\shad{size * .05:.0f}\\4a&H70&" if decor == "paper" else ""
                inside = [p for p in lay if p["row"] == r]
                for j, p in enumerate(inside):
                    a, b = moments[p["i"]], moments[inside[j + 1]["i"]] if j + 1 < len(inside) else finish
                    wider = p["ink"][2] + size * .26 - left
                    if b > a + .01:
                        put.append(line(1, a, b, f"{{\\an4\\pos({left:.0f},{middle:.0f})\\1c{studio.bgr(colour)}{turn}{drop}\\fscx{100 * max((before or 0) / wider, .8):.0f}\\t(0,80,.6,\\fscx100)\\p1}}" + rounded(wider, y1 - y0, {"labels": size * .34, "paper": 0}.get(decor, size * .04))))
                        before = wider
        elif decor == "glide":
            before = None
            for j, p in enumerate(lay):
                a, b = moments[p["i"]], moments[p["i"] + 1] if p["i"] + 1 < len(texts) else finish
                r = p["row"]
                box = grow((p["ink"][0], edges[r][1], p["ink"][2], edges[r][3]), size * .14, size * .03)
                centre = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                move = f"\\move({before[0]:.0f},{before[1]:.0f},{centre[0]:.0f},{centre[1]:.0f},0,120)\\fscx{100 * before[2] / (box[2] - box[0]):.0f}\\t(0,120,\\fscx100)" if before else f"\\pos({centre[0]:.0f},{centre[1]:.0f})\\fscx70\\fscy70\\t(0,110,\\fscx100\\fscy100)"
                if b > a + .01:
                    put.append(line(1, a, b, f"{{\\an5{move}\\1c{studio.bgr(accent)}\\p1}}" + rounded(box[2] - box[0], box[3] - box[1], size * .24)))
                before = (*centre, box[2] - box[0])
        elif decor == "ring" and key >= 0:
            p = next(p for p in lay if p["i"] == key)
            x0, y0, x1, y1 = grow(p["ink"], size * .3, size * .2)
            w, h = (x1 - x0) / 2, (y1 - y0) / 2
            loop = lambda w, h: moved(w * 1.1, h * 1.1, f"m {-w:.0f} 0 b {-w:.0f} {-h * .7:.0f} {-w * .5:.0f} {-h:.0f} {w * .1:.0f} {-h:.0f} b {w * .7:.0f} {-h:.0f} {w:.0f} {-h * .5:.0f} {w:.0f} {h * .1:.0f} b {w:.0f} {h * .8:.0f} {w * .4:.0f} {h:.0f} {-w * .1:.0f} {h:.0f} b {-w * .7:.0f} {h:.0f} {-w:.0f} {h * .6:.0f} {-w:.0f} 0")
            for k, (turn, grown) in enumerate(((-2.5, 1), (2, 1.05))):
                a = moments[key] + .08 + k * .1
                put.append(line(2, a, max(a + .05, finish), f"{{\\an5\\pos({(x0 + x1) / 2:.0f},{(y0 + y1) / 2:.0f})\\frz{turn}\\1a&HFF&\\3c{studio.bgr(ink)}\\bord{size * .035:.1f}\\clip({x0 - size:.0f},0,{x0 - size:.0f},{height})\\t(0,260,\\clip({x0 - size:.0f},0,{x1 + size:.0f},{height}))\\p1}}" + loop(w * grown, h * grown)))

        # ---- words ----
        for p in lay:
            i, v = p["i"], voices[p["i"]]
            tags, shown = pen.look(texts[i], v, p["size"])
            z = p["size"] * v["size"]
            colour = pen.paint(v["colour"])
            a, way = moments[i], t.get("key_enter", t["enter"]) if i == key else t["enter"]
            ms = min(ENTER[way], int(max(60, (finish - a) * 500)))
            x, y, turn = p["x"], p["y"], tilts[p["row"]]
            here = f"\\pos({x:.0f},{y:.0f})"
            move = {"rise": f"\\move({x:.0f},{y + z * .32:.0f},{x:.0f},{y:.0f},0,{ms})\\fad({ms},0)", "blur": here + f"\\fad({ms},0)",
                    "pop": here + f"\\fscx60\\fscy60\\t(0,{ms * .55:.0f},\\fscx108\\fscy108)\\t({ms * .55:.0f},{ms},\\fscx100\\fscy100)",
                    "slam": here + f"\\fad(70,0)\\fscx150\\fscy150\\t(0,{ms},.5,\\fscx100\\fscy100)", "slide": f"\\move({x - z * .5:.0f},{y:.0f},{x:.0f},{y:.0f},0,{ms})\\fad({ms},0)",
                    "sweep": here + f"\\clip({p['ink'][0] - z * .3:.0f},0,{p['ink'][0] - z * .3:.0f},{height})\\t(0,{ms},\\clip({p['ink'][0] - z * .3:.0f},0,{p['ink'][2] + z * .6:.0f},{height}))\\t({ms},{ms + 1},\\clip(0,0,{width},{height}))",
                    "flicker": here + f"\\alpha&HFF&\\t(0,30,\\alpha&H00&)\\t(50,80,\\alpha&HC0&)\\t(110,150,\\alpha&H00&)", "none": here, "type": here}[way]
            e = edges[p["row"]]  # tilted words turn around the middle of their strip
            lean = f"\\org({width / 2:.0f},{(e[1] + e[3]) / 2:.0f})\\frz{turn:.1f}" if turn else ""
            from_blur = lambda rest: f"\\blur{z * .16:.1f}\\t(0,{ms},\\blur{rest:.1f})" if way in ("blur", "slam") else f"\\blur{rest:.1f}"
            colour_tag = f"\\1c{studio.bgr(colour)}"
            plain = decor in ("pill", "strips", "labels", "paper") or solid
            thin = max(1.0, z * .022)
            hollow = f"\\1a&HFF&\\bord{thin:.1f}\\3c{studio.bgr(colour)}"
            if t.get("ahead") and a > begin:  # shown before it is spoken
                put.append(line(5, begin, a, f"{{{here}{lean}{tags}" + {"hollow": hollow, "faint": colour_tag + "\\1a&HC0&"}.get(t["ahead"], colour_tag) + f"\\blur.5}}{shown}"))
                if t["ahead"] == "show":
                    put.append(line(3, begin, a, f"{{{here}{tags}\\1a&HFF&\\bord{z * .05:.1f}\\3a&H78&\\blur{z * .09:.1f}}}{shown}"))
            if decor == "glide":
                b = moments[i + 1] if i + 1 < len(texts) else finish
                if b > a + .01:
                    put.append(line(5, a, b, f"{{{here}{tags}{colour_tag}\\t(40,110,\\1c{studio.bgr(studio.on(accent))})\\blur.5}}{shown}"))
                if finish > b + .01:
                    put.append(line(3, b, finish, f"{{{here}{tags}\\1a&HFF&\\bord{z * .05:.1f}\\3a&H78&\\blur{z * .09:.1f}}}{shown}"))
                    put.append(line(5, b, finish, f"{{{here}{tags}{colour_tag}\\blur.5}}{shown}"))
                continue
            if not plain:
                put.append(line(3, a, finish, f"{{{move}{lean}{tags}\\1c&H000000&\\1a&H60&\\bord{z * .035:.1f}\\3c&H000000&\\3a&H60&\\blur{z * .1:.1f}}}{shown}"))
            if v.get("glow"):
                g = studio.bgr(pen.paint(v["glow"]))
                put.append(line(4, a, finish, f"{{{move}{lean}{tags}\\1c{g}\\1a&H50&\\bord{z * .05:.1f}\\3c{g}\\3a&H50&\\blur{z * .22:.1f}}}{shown}"))
                put.append(line(4, a, finish, f"{{{move}{lean}{tags}\\1c{g}\\bord{z * .02:.1f}\\3c{g}\\3a&H30&\\blur{z * .06:.1f}}}{shown}"))
            if v.get("shine"):  # light from above, dark in the middle, light again
                x0, y0, x1, y1 = p["ink"]
                r, g, b = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
                count = 14
                for k in range(count):
                    u = (k + .5) / count
                    lit = np.interp(u, [0, .42, .52, .62, 1], [1.65, 1.0, .62, 1.05, 1.5])
                    mix = [int(np.clip(c * lit if lit <= 1 else c + (255 - c) * (lit - 1), 0, 255)) for c in (r, g, b)]
                    ya, yb = (0 if k == 0 else y0 + (y1 - y0) * k / count), (height if k == count - 1 else y0 + (y1 - y0) * (k + 1) / count)
                    put.append(line(5, a, finish, f"{{{here}\\fad({ms},0){tags}\\1c&H{mix[2]:02X}{mix[1]:02X}{mix[0]:02X}&\\clip(0,{ya:.0f},{width},{yb:.0f})}}{shown}"))
                continue
            put.append(line(5, a, finish, f"{{{move}{lean}{tags}{colour_tag}{from_blur(.5)}}}{shown}"))

        # ---- the word behind the person ----
        if back_voice and key >= 0 and len(texts[key]) > 2 and not (studio.small(texts[key])):
            v, word = {**back_voice, "size": 1.0}, texts[key]
            if v["colour"] == "ink" and options["style"] != "labels":
                v["colour"] = "key"
            left, right, up, down = pen.box(word, v)
            a, w, h = moments[key], right - left, down - up
            side = bool(t.get("side"))
            grown = min(height * .74 / w, width * .3 / h) if side else min(width * .92 / w, height * (.2 if tall else .34) / t.get("echo", 1) ** .5 / h)
            tags, shown = pen.look(word, v, grown)
            colour, copies = studio.bgr(pen.paint(v["colour"])), t.get("echo", 1)
            pitch = h * grown * 1.12
            hollow = f"\\1a&HFF&\\bord{max(1.5, grown * .012):.1f}\\3c{colour}\\3a&H20&"

            def drawn(y, a=a, b=finish, tags=tags, shown=shown, grown=grown, box=(left, right, up, down), colour=colour, v=v, copies=copies, pitch=pitch, hollow=hollow, side=side):
                out = ""
                for c in range(copies):
                    cy = y + (c - (copies - 1) / 2) * pitch - (box[2] + box[3]) / 2 * grown
                    x = width / 2 - (box[0] + box[1]) / 2 * grown
                    if side:
                        x, cy = width * .035 + (box[3] - box[2]) * grown / 2 - (box[2] + box[3]) / 2 * grown, height * .47 + (box[0] + box[1]) / 2 * grown
                    here = f"\\an5\\q2\\pos({x:.0f},{cy:.0f})" + ("\\frz90" if side else "")
                    if v.get("glow"):
                        g = studio.bgr(pen.paint(v["glow"]))
                        out += line(0, a, b, f"{{{here}\\fad(120,0){tags}\\1c{g}\\bord{grown * .03:.1f}\\3c{g}\\3a&H30&\\blur{grown * .1:.1f}}}{shown}")
                    fill = hollow if v.get("hollow") else f"\\1c{colour}"
                    out += line(1, a, b, f"{{{here}\\fad(90,0)\\fscx112\\fscy112\\t(0,200,.5,\\fscx100\\fscy100){tags}{fill}\\blur{grown * .04:.1f}\\t(0,200,\\blur.6)}}{shown}")
                return studio.head_of(width, height) + BASE + studio.EVENTS + out

            spot = face((a + finish) / 2)
            spans.append({"from": a, "to": finish, "w": w * grown, "h": h * grown + pitch * (copies - 1), "low": spot[1] - .3 * spot[2] if spot else height * .3, "ass": drawn, "side": side})
    head = studio.head_of(width, height) + BASE + studio.EVENTS
    return head + "".join(front), head + "".join(under) if under else "", spans


def frosted(image: np.ndarray, x0: float, y0: float, x1: float, y1: float, radius: float) -> np.ndarray:
    """The picture seen through frosted glass inside a rounded box."""
    h, w = image.shape[:2]
    x0, y0, x1, y1 = max(0, round(x0)), max(0, round(y0)), min(w, round(x1)), min(h, round(y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return image
    part = image[y0:y1, x0:x1]
    small = cv2.resize(part, (max(2, (x1 - x0) // 8), max(2, (y1 - y0) // 8)), interpolation=cv2.INTER_AREA)
    soft = cv2.resize(cv2.GaussianBlur(small, (0, 0), 3), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC) * .62
    mask, r = np.zeros(part.shape[:2], np.float32), int(min(radius, (y1 - y0) / 2, (x1 - x0) / 2))
    cv2.rectangle(mask, (r, 0), (x1 - x0 - r, y1 - y0), 1, -1)
    cv2.rectangle(mask, (0, r), (x1 - x0, y1 - y0 - r), 1, -1)
    for cx in (r, x1 - x0 - r - 1):
        for cy in (r, y1 - y0 - r - 1):
            cv2.circle(mask, (cx, cy), r, 1, -1, cv2.LINE_AA)
    mask = mask[:, :, None]
    image = image.copy()
    image[y0:y1, x0:x1] = (soft * mask + part * (1 - mask)).clip(0, 255).astype(np.uint8)
    return image


class Effects:
    """What a template does to the picture itself."""

    def __init__(self, name: str, width: int, height: int):
        self.t = t = TEMPLATES.get(name, {})
        self.film, self.frame = t.get("film"), t.get("frame")
        self.shade = None
        if t.get("shade"):
            y = np.linspace(0, 1, height)[:, None]
            down = 1 - t["shade"] * np.clip((y - .5) / .5, 0, 1) ** 1.4
            self.shade = np.repeat(np.repeat((down * 255).astype(np.uint8), width, 1)[:, :, None], 3, 2)
        x = np.arange(256) / 255
        bend = lambda *p: (np.interp(x, np.linspace(0, 1, len(p)), p) * 255).clip(0, 255).astype(np.uint8)
        curves = {"dark": [bend(0, .17, .40, .66, .93)] * 3, "warm": [bend(0, .2, .44, .69, .9), bend(0, .23, .49, .75, .97), bend(.01, .26, .54, .8, 1)],
                  "cool": [bend(.03, .27, .53, .78, 1), bend(0, .22, .47, .73, .97), bend(0, .2, .45, .71, .95)], "soft": [bend(.07, .33, .58, .81, 1), bend(.06, .32, .58, .81, 1), bend(.08, .35, .61, .83, 1)],
                  "mono": [bend(0, .17, .47, .76, 1)] * 3, "cut": [bend(.02, .15, .38, .62, .82)] * 3}
        self.curve = np.dstack(curves[self.film]) if self.film else None  # one curve each for blue, green and red
        self.paper = None
        if self.frame:
            l, top, r, b = self.frame["box"]
            self.box = round(l * width), round(top * height), round(r * width), round(b * height)
            rgb = lambda c: tuple(int(c[i:i + 2], 16) for i in (5, 3, 1))
            self.paper = np.full((height, width, 3), rgb(self.frame["paper"]), np.uint8)
            if self.frame.get("line"):
                thin, ink = max(1, round(width / 700)), rgb(self.frame["line"])
                for x in (self.box[0] - thin, self.box[2]):
                    self.paper[:, x:x + thin] = ink
                for y in (self.box[1] - thin, self.box[3]):
                    self.paper[y:y + thin] = ink

    @property
    def needs_person(self) -> bool:
        return self.film == "cut" or bool(self.t.get("under"))

    def before(self, image: np.ndarray, person: np.ndarray | None) -> np.ndarray:
        """The film look, under every word."""
        if self.film == "cut":
            gray = cv2.cvtColor(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            back = cv2.LUT(gray, self.curve).astype(np.float32)
            h, w = image.shape[:2]
            small = cv2.resize(person, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
            wide = max(3, round(min(w, h) / 4 * .024)) | 1
            edge = cv2.GaussianBlur(cv2.dilate((small > .5).astype(np.float32), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (wide, wide))), (0, 0), 1)
            edge = np.clip((cv2.resize(edge, (w, h), interpolation=cv2.INTER_CUBIC) - .5) * 3 + .5, 0, 1)[:, :, None]
            person = np.clip((person - .35) * 1.9, 0, 1)
            out = back * (1 - edge) + 250 * edge
            return (out * (1 - person) + image * person).clip(0, 255).astype(np.uint8)
        if self.film == "mono":
            image = cv2.cvtColor(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        return cv2.LUT(image, self.curve) if self.film else image

    def after(self, image: np.ndarray, at=(.5, .4)) -> np.ndarray:
        """Darker towards the bottom, or on a page."""
        if self.shade is not None:
            image = cv2.multiply(image, self.shade, scale=1 / 255)
        if self.frame:
            x0, y0, x1, y1 = self.box
            h, w = image.shape[:2]
            scale = max((x1 - x0) / w, (y1 - y0) / h)
            cw, ch = min(w, round((x1 - x0) / scale)), min(h, round((y1 - y0) / scale))
            x, y = (w - cw) // 2, int(np.clip(at[1] * h - ch * .42, 0, h - ch))
            out = self.paper.copy()
            out[y0:y1, x0:x1] = cv2.resize(image[y:y + ch, x:x + cw], (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
            return out
        return image
