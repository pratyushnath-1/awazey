"""Which app this is. The same files run as Awazey (voices, sound and scripts), as Nazarey (video and pictures), or as both in one."""
import base64
import hashlib
import os
import re
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = os.environ.get("AWAZEY_APP", "voice")  # "voice", "pictures", or "all" for everything in one app
APP = "" if APP == "all" else APP
NAME = "Nazarey" if APP == "pictures" else "Awazey"
OTHER = "Awazey" if APP == "pictures" else "Nazarey"
PORT = {"voice": 7860, "pictures": 7863, "": 7866}[APP]  # where window.py begins to look for a free one
COPY = hashlib.sha256((str(ROOT) + ("" if APP == "voice" else "|" + APP)).encode()).hexdigest()[:16]  # another app, or another copy, is never taken for this one
MARK = '''<path fill="#fff" d="M4.900 12.300C6.600 9.200 9.100 7.700 12 7.700s5.400 1.500 7.100 4.600C17.400 15.400 14.900 16.900 12 16.900s-5.400-1.500-7.100-4.600z"/><circle cx="12" cy="12.300" r="3" fill="#2b323d"/><circle cx="12" cy="12.300" r="1.900" fill="#b6f23d"/>'''
WORD = '''<path class=lime transform="translate(0)" d="M666 0 L526 0 L209 -479 L209 0 L69 0 L69 -699 L209 -699 L526 -219 L526 -699 L666 -699 Z"/><path class=lime transform="translate(725)" d="M33 -279 Q33 -363 67 -428 Q100 -493 158 -528 Q215 -563 286 -563 Q348 -563 395 -538 Q441 -513 469 -475 L469 -554 L610 -554 L610 0 L469 0 L469 -81 Q442 -42 395 -17 Q347 9 285 9 Q215 9 158 -27 Q100 -63 67 -129 Q33 -194 33 -279 Z M469 -277 Q469 -328 449 -365 Q429 -401 395 -421 Q361 -440 322 -440 Q283 -440 250 -421 Q217 -402 197 -366 Q176 -329 176 -279 Q176 -229 197 -192 Q217 -154 251 -134 Q284 -114 322 -114 Q361 -114 395 -134 Q429 -153 449 -190 Q469 -226 469 -277 Z"/><path class=lime transform="translate(1393)" d="M197 -115 L444 -115 L444 0 L38 0 L38 -113 L280 -439 L39 -439 L39 -554 L441 -554 L441 -441 Z"/><path class=lime transform="translate(1866)" d="M33 -279 Q33 -363 67 -428 Q100 -493 158 -528 Q215 -563 286 -563 Q348 -563 395 -538 Q441 -513 469 -475 L469 -554 L610 -554 L610 0 L469 0 L469 -81 Q442 -42 395 -17 Q347 9 285 9 Q215 9 158 -27 Q100 -63 67 -129 Q33 -194 33 -279 Z M469 -277 Q469 -328 449 -365 Q429 -401 395 -421 Q361 -440 322 -440 Q283 -440 250 -421 Q217 -402 197 -366 Q176 -329 176 -279 Q176 -229 197 -192 Q217 -154 251 -134 Q284 -114 322 -114 Q361 -114 395 -134 Q429 -153 449 -190 Q469 -226 469 -277 Z"/><path class=lime transform="translate(2534)" d="M209 -468 Q236 -512 280 -537 Q323 -562 379 -562 L379 -415 L342 -415 Q276 -415 243 -384 Q209 -353 209 -276 L209 0 L69 0 L69 -554 L209 -554 L209 -468 Z"/><path transform="translate(2928)" d="M584 -289 Q584 -259 580 -235 L175 -235 Q180 -175 217 -141 Q254 -107 308 -107 Q386 -107 419 -174 L570 -174 Q546 -94 478 -43 Q410 9 311 9 Q231 9 168 -27 Q104 -62 69 -127 Q33 -192 33 -277 Q33 -363 68 -428 Q103 -493 166 -528 Q229 -563 311 -563 Q390 -563 453 -529 Q515 -495 550 -433 Q584 -370 584 -289 Z M439 -329 Q438 -383 400 -416 Q362 -448 307 -448 Q255 -448 220 -417 Q184 -385 176 -329 Z"/><path transform="translate(3535)" d="M599 -554 L256 262 L107 262 L227 -14 L5 -554 L162 -554 L305 -167 L450 -554 Z"/>'''
WIDE = 4065  # the width of WORD, which starts at 69


def page(path: Path) -> str:
    """The page, dressed as this app."""
    html = path.read_text("utf-8")
    if not APP:
        return html
    html = html.replace('<html lang="en">', f'<html lang="en" data-app="{APP}" data-other="{OTHER}">', 1)
    if APP == "voice":
        return html
    glass = re.search(r'<g id="logoMark">(.*?)<path fill="#fff"', html, re.S)[1]
    html = re.sub(r'(<g id="logoMark">).*?(</g></svg>)', lambda m: m[1] + glass + MARK + m[2], html, count=1, flags=re.S)
    html = re.sub(r'(<g id="logoWord">).*?(</g>)', lambda m: m[1] + WORD + m[2], html, count=1, flags=re.S)
    html = html.replace('viewBox="26 -699 3861 ', f'viewBox="69 -699 {WIDE} ').replace('<g class="by" transform="translate(5.0', '<g class="by" transform="translate(48.0')
    icon = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none">{glass + MARK}</svg>'
    html = re.sub(r'(<link rel="icon" type="image/svg\+xml" href=")[^"]*', lambda m: m[1] + "data:image/svg+xml," + urllib.parse.quote(icon), html, count=1)
    # its own opening: an eye instead of a voice
    drawing, sound = (ROOT / "opening" / "nazarey.js").read_text("utf-8"), base64.b64encode((ROOT / "opening" / "nazarey.m4a").read_bytes()).decode()
    html = re.sub(r"const \$ = i => .*?(?=// ---- playing it ----)", lambda m: drawing, html, count=1, flags=re.S)
    html = re.sub(r"(new Audio\('data:audio/mp4;base64,)[^']*", lambda m: m[1] + sound, html, count=1)
    return html.replace("Awazey", NAME).replace('data-other="Nazarey"', 'data-other="Awazey"', 1)
