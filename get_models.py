"""Downloads the models Awazey needs, from Hugging Face into ./models. Run by the installers, and safe to run again: finished files are kept.
Usage: python get_models.py            asks which features to add
       python get_models.py video hindi ...   or: all"""
import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
ROOT = Path(__file__).resolve().parent
MODELS = Path(os.environ.get("AWAZEY_MODELS", ROOT / "models"))
# Without a graphics card the engine manages subtitles well, and little else in a useful time.
SLOW = {k: "   needs a graphics card" for k in ("voices", "hindi", "writer", "design", "sounds", "upscale")} | {"noise": "   very slow here", "translate": "   slow here"}
PACKS = [p for p in json.loads((ROOT / "models.json").read_text("utf-8")) if p.get("only", sys.platform) == sys.platform]
KIND = "processor" if os.environ.get("AWAZEY_NO_GRAPHICS") else "graphics"
for pack in PACKS:
    pack["models"] = [m for m in pack["models"] if m.get("for", KIND) == KIND]


def home(model: dict) -> Path:
    """Most models are in ./models. One that runs in its own environment has its own place."""
    return ROOT / model["place"] if "place" in model else MODELS / model["folder"]


def missing(pack: dict) -> list[tuple]:
    return [(m, name, size) for m in pack["models"] for name, size in m["files"].items()
            if not (home(m) / name).exists() or (home(m) / name).stat().st_size != size]


def choose() -> list[dict]:
    print("\nWhat should this computer be able to do?\n")
    for n, pack in enumerate(PACKS, 1):
        size = sum(s for *_, s in missing(pack))
        slow = SLOW.get(pack["key"], "") if os.environ.get("AWAZEY_NO_GRAPHICS") else ""
        print(f"  {n}. {pack['name']:<46} {'already here' if not size else f'{size / 1e9:.1f} GB'}{slow}")
    print("\nType the numbers with spaces, such as: 2 3   Type all for everything, or press Enter for 3.")
    while True:
        said = input("> ").strip().lower().replace(",", " ") or "3"
        if said == "all":
            return PACKS
        if all(w.isdigit() and 1 <= int(w) <= len(PACKS) for w in said.split()):
            return [PACKS[int(w) - 1] for w in dict.fromkeys(said.split())]
        print(f"Please type numbers from 1 to {len(PACKS)}.")


def main() -> int:
    asked = sys.argv[1:]
    known = {p["key"]: p for p in PACKS}
    if unknown := [a for a in asked if a != "all" and a not in known]:
        print(f"Unknown: {', '.join(unknown)}. Choose from: all, {', '.join(known)}")
        return 2
    packs = PACKS if "all" in asked else [known[a] for a in asked] if asked else choose()
    wanted = [f for p in packs for f in missing(p)]
    total = sum(s for *_, s in wanted)
    MODELS.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(MODELS).free
    if total + 2e9 > free:
        print(f"\nThis needs {total / 1e9:.1f} GB and 2 GB to spare, but only {free / 1e9:.1f} GB is free. Free some space or choose fewer features.")
        return 1
    if not wanted:
        print("\nEverything you chose is already here.")
        return 0
    from huggingface_hub import hf_hub_download

    print(f"\nDownloading {total / 1e9:.1f} GB. If it stops, run the installer again and it carries on from there.\n")
    for n, (model, name, size) in enumerate(wanted, 1):
        print(f"{n} of {len(wanted)}: {name} ({size / 1e6:,.0f} MB)", flush=True)
        try:
            path = Path(hf_hub_download(model["repo"], name, revision=model["revision"], local_dir=home(model)))
        except Exception as e:
            print(f"\nThe download stopped: {type(e).__name__}. Check the internet and run the installer again.")
            return 1
        if path.stat().st_size != size:
            print(f"\n{name} did not arrive whole. Run the installer again.")
            return 1
    print("\nAll models are here.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
