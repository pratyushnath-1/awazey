"""Opens Awazey or Nazarey in a window of its own, and stops it when that window is closed. The icons on the Desktop run this.
Usage: python window.py          starts Awazey and shows it. For Windows
       python window.py serve    starts it, prints its address and runs until standard input closes. For the Mac app
With the word pictures behind it, each starts Nazarey."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

if "pictures" in sys.argv[1:]:
    os.environ["AWAZEY_APP"] = "pictures"
import apps

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AWAZEY_DATA", ROOT / "data"))
WINDOWS = sys.platform == "win32"
FIRST = int(os.environ.get("PORT", apps.PORT))
LOG = {"voice": "app.log", "pictures": "app-nazarey.log", "": "app-all.log"}[apps.APP]
PROFILE = {"voice": "window", "pictures": "window-nazarey", "": "window-all"}[apps.APP]  # each has its own, or closing one window would not be noticed while the other is open


def taken(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ours(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home", timeout=2) as r:
            return json.load(r).get("home") == apps.COPY
    except (OSError, ValueError, AttributeError):
        return False


def begin() -> tuple[int, subprocess.Popen | None]:
    """The port the app answers on, and its program if it was started here."""
    port = FIRST
    while taken(port):
        if ours(port):
            return port, None
        port += 1
        if port > FIRST + 20:
            raise RuntimeError("no free port")
    DATA.mkdir(parents=True, exist_ok=True)
    python = ROOT / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    # The server ends when its standard input closes, so nothing is left running even if this program is killed.
    with open(DATA / LOG, "wb") as log:
        server = subprocess.Popen([str(python if python.exists() else sys.executable), str(ROOT / "server.py")], cwd=ROOT, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                  env={**os.environ, "PORT": str(port), "PYTHONUTF8": "1", "AWAZEY_WINDOW": "1"}, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    for _ in range(600):
        if server.poll() is not None:  # a second click may have started another one at the same moment
            if any(time.sleep(0.5) or ours(port) for _ in range(20)):
                return port, None
            break
        if taken(port) and ours(port):
            return port, server
        time.sleep(0.2)
    server.kill()
    raise RuntimeError("the server did not start")


def other_icon():
    """Awazey used to do everything. Whoever put the new files over an old copy gets the icon of Nazarey here, once. The installer makes both."""
    if apps.APP != "voice" or (DATA / "two-icons").exists():
        return
    run = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools" / "icon.ps1"), "Nazarey"] if WINDOWS else ["bash", str(ROOT / "tools" / "icon.sh"), "Nazarey"]
    try:
        subprocess.run(run, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    except (OSError, subprocess.SubprocessError):
        pass  # the installer can still do it


def serve() -> int:
    try:
        port, server = begin()
    except RuntimeError:
        print("failed", flush=True)
        return 1
    print(f"http://127.0.0.1:{port}/?window", flush=True)
    threading.Thread(target=other_icon, daemon=True).start()
    if server:
        threading.Thread(target=lambda: (server.wait(), os._exit(1)), daemon=True).start()
    sys.stdin.buffer.read()  # until the app that asked goes away
    if server:
        server.kill()
    return 0


def browser() -> Path | None:
    """A browser that can show one page as a window without tabs."""
    places = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    names = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
    return next((p for n in names for b in places if b and (p := Path(b) / n).exists()), None)


def room() -> list[str]:
    """Size and place of the window, so that it also fits a small laptop."""
    try:
        import ctypes
        from ctypes import wintypes

        free = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(free), 0)  # the screen without the taskbar
        across, down = free.right - free.left, free.bottom - free.top
        wide, high = min(1320, across - 40), min(880, down - 30)
        return [f"--window-size={wide},{high}", f"--window-position={free.left + (across - wide) // 2},{free.top + (down - high) // 2}"]
    except (AttributeError, OSError):
        return ["--window-size=1320,880"]


def splash():
    """A small sign while the app starts, so that nobody wonders whether the click worked. Gives a function that takes it away."""
    gone = threading.Event()

    def show():
        try:
            import tkinter

            sign = tkinter.Tk()
            sign.overrideredirect(True)
            sign.attributes("-topmost", True)
            sign.configure(bg="#14161c")
            wide, high = sign.winfo_fpixels("1i") * 3.2, sign.winfo_fpixels("1i") * 1.1
            sign.geometry(f"{wide:.0f}x{high:.0f}+{(sign.winfo_screenwidth() - wide) / 2:.0f}+{(sign.winfo_screenheight() - high) / 2:.0f}")
            tkinter.Label(sign, text=apps.NAME, font=("Segoe UI Semibold", 20), fg="#c1f25d", bg="#14161c").pack(expand=True, side="top", anchor="s")
            tkinter.Label(sign, text="Opening", font=("Segoe UI", 11), fg="#c9ccd4", bg="#14161c").pack(expand=True, side="top", anchor="n")

            def look():
                sign.destroy() if gone.is_set() else sign.after(100, look)

            look()
            sign.mainloop()
        except Exception:  # only a sign: the app opens without it too
            pass

    if WINDOWS:
        threading.Thread(target=show, daemon=True).start()
    return gone.set


def tell(text: str):
    if WINDOWS:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, apps.NAME, 0x30)
    else:
        print(text)


def main() -> int:
    hide = splash()
    try:
        port, server = begin()
    except RuntimeError:
        hide()
        tell(f"{apps.NAME} did not start. Run the installer again. If that does not help, send the file data/{LOG} to the person who gave you {apps.NAME}.")
        return 1
    address, program, profile = f"http://127.0.0.1:{port}/?window", browser(), DATA / PROFILE
    if program:
        subprocess.Popen([str(program), f"--app={address}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
                          "--autoplay-policy=no-user-gesture-required", *room()])
    else:
        import webbrowser

        webbrowser.open(address)
    time.sleep(1.5)
    hide()
    other_icon()
    if not server:
        return 0
    # The browser may swap its own program for another one as it opens, so its program says nothing about the window.
    # It keeps this file for as long as a window with this profile is open.
    sign = profile / "lockfile"
    for _ in range(60):
        if sign.exists():
            while sign.exists() or time.sleep(2) or sign.exists():  # looks twice, for the moment of such a swap
                time.sleep(0.5)
            server.kill()
            break
        time.sleep(0.5)
    server.wait()  # in the usual browser the page says when it is closed, and the server then ends by itself
    return 0


if __name__ == "__main__":
    sys.exit(serve() if "serve" in sys.argv[1:] else main())
