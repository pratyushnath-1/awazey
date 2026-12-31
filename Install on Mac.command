#!/bin/bash
# Installs Awazey on a Mac with an Apple chip (M1 or newer). Safe to run again, to add features or to update.
cd "$(dirname "$0")" || exit 1
stop() { echo; echo "$1"; echo; read -r -p "Press Enter to close. "; exit 1; }
echo; echo "Awazey installer"; echo
[ "$(uname -m)" = "arm64" ] || stop "This Mac has an Intel chip. Awazey needs an Apple chip, M1 or newer."
memory=$(( $(sysctl -n hw.memsize) / 1073741824 ))
[ "$memory" -ge 16 ] || echo "This Mac has $memory GB of memory. Awazey is made for 16 GB or more, so large features may be slow or stop."
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null; then
  echo "Awazey needs uv, a free tool from astral.sh that sets up Python for it."
  read -r -p "Download and install it now? Type y for yes: " answer
  [ "$answer" = "y" ] || stop "Nothing was installed."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh || stop "uv could not be installed. Check the internet and try again."
fi
echo "Setting up the engine. This takes a few minutes the first time."
[ -x .venv/bin/python ] || uv venv --python 3.12 .venv || stop "Python could not be set up."
uv pip install --python .venv/bin/python -r requirements.txt || stop "The engine could not be downloaded. Check the internet and try again."
.venv/bin/python check.py >/dev/null || stop "The engine did not start on this Mac."
if xcrun --find swiftc >/dev/null 2>&1; then
  for name in faces person enhance; do
    [ -x "tools/$name" ] && continue
    extra=""; [ "$name" = enhance ] && extra="-parse-as-library"
    xcrun swiftc -O $extra "tools/$name.swift" -o "tools/$name" 2>/dev/null || rm -f "tools/$name"
  done
fi
.venv/bin/python get_models.py "$@" || stop "Not everything was downloaded."
if [ -f drawing/model/transformer/0.safetensors ]; then
  echo; echo "Setting up Make an image."
  # Without its own Python the tool stays hidden, so a half finished one is taken away again.
  { [ -x drawing/.venv/bin/python ] || uv venv --python 3.12 drawing/.venv; } && uv pip install --python drawing/.venv/bin/python -r tools/drawing.txt \
    && drawing/.venv/bin/python -c "import mflux.models.z_image.variants.z_image" 2>/dev/null \
    || { rm -rf drawing/.venv; stop "Make an image could not be set up. Everything else is ready. Check the internet and run the installer again."; }
fi
echo; echo "Putting the icons of Awazey and Nazarey on your Desktop."
if note="$(bash tools/icon.sh)"; then
  echo; echo "Done. Two icons are on your Desktop: Awazey for voices, sound and scripts, Nazarey for video, dubbing and pictures."; echo
else
  echo "$note"; echo; echo "Done. To open everything in your browser, type bash and a space in Terminal, drag in Start on Mac.command and press Enter."; echo
fi
