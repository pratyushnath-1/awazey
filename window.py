"""Opens Awazey in a window of its own, and stops it when that window is closed. The icons on the Desktop run this.
Usage: python window.py          starts Awazey and shows it
       python window.py serve    starts it, prints its address and runs until standard input closes. For the Mac app"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AWAZEY_DATA", ROOT / "data"))
HOME = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]  # the server says the same, so another copy is never taken for this one
WINDOWS = sys.platform == "win32"
FIRST = int(os.environ.get("PORT", "7860"))


def taken(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ours(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/home", timeout=2) as r:
            return json.load(r).get("home") == HOME
    except (OSError, ValueError, AttributeError):
        return False


def begin() -> tuple[int, subprocess.Popen | None]:
    """The port Awazey answers on, and its program if it was started here."""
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
    with open(DATA / "app.log", "wb") as log:
        server = subprocess.Popen([str(python if python.exists() else sys.executable), str(ROOT / "server.py")], cwd=ROOT, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                  env={**os.environ, "PORT": str(port), "PYTHONUTF8": "1", "AWAZEY_WINDOW": "1"}, creationflags=subprocess.CREATE_NO_WINDOW if WINDOWS else 0)
    for _ in range(600):
        if server.poll() is not None:
            break
        if taken(port) and ours(port):
            return port, server
        time.sleep(0.2)
    server.kill()
    raise RuntimeError("the server did not start")


def serve() -> int:
    try:
        port, server = begin()
    except RuntimeError:
        print("failed", flush=True)
        return 1
    print(f"http://localhost:{port}/?window", flush=True)
    if server:
        threading.Thread(target=lambda: (server.wait(), os._exit(1)), daemon=True).start()
    sys.stdin.buffer.read()  # until the app that asked goes away
    if server:
        server.kill()
    return 0


def browser() -> Path | None:
    """A browser that can show one page as a window without tabs."""
    if WINDOWS:
        places = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
        names = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
    else:
        places = ["/Applications", str(Path.home() / "Applications")]
        names = tuple(f"{n}.app/Contents/MacOS/{n}" for n in ("Google Chrome", "Microsoft Edge", "Brave Browser"))
    return next((p for n in names for b in places if b and (p := Path(b) / n).exists()), None)


def splash():
    """A small sign while Awazey starts, so that nobody wonders whether the click worked. Gives a function that takes it away."""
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
            tkinter.Label(sign, text="Awazey", font=("Segoe UI Semibold", 20), fg="#c1f25d", bg="#14161c").pack(expand=True, side="top", anchor="s")
            tkinter.Label(sign, text="Opening", font=("Segoe UI", 11), fg="#c9ccd4", bg="#14161c").pack(expand=True, side="top", anchor="n")

            def look():
                sign.destroy() if gone.is_set() else sign.after(100, look)

            look()
            sign.mainloop()
        except Exception:  # only a sign: Awazey opens without it too
            pass

    if WINDOWS:
        threading.Thread(target=show, daemon=True).start()
    return gone.set


def tell(text: str):
    if WINDOWS:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "Awazey", 0x30)
    else:
        subprocess.run(["osascript", "-e", "on run a", "-e", 'display alert "Awazey" message (item 1 of a)', "-e", "end run", text], capture_output=True)


def main() -> int:
    hide = splash()
    try:
        port, server = begin()
    except RuntimeError:
        hide()
        tell("Awazey did not start. Run the installer again. If that does not help, send the file data/app.log to the person who gave you Awazey.")
        return 1
    address, program = f"http://localhost:{port}/?window", browser()
    if program:
        window = subprocess.Popen([str(program), f"--app={address}", f"--user-data-dir={DATA / 'window'}", "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--window-size=1320,880"])
    else:
        import webbrowser

        window = webbrowser.open(address)
    time.sleep(1.5)
    hide()
    if not server:
        return 0
    if program and WINDOWS:
        window.wait()  # ends with its last window
        server.kill()
    server.wait()  # elsewhere the page says when it is closed, and the server then ends by itself
    return 0


if __name__ == "__main__":
    sys.exit(serve() if sys.argv[1:] == ["serve"] else main())
