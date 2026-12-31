#!/bin/bash
# Opens Awazey and Nazarey together, as one page in the browser. For when the icons are missing. Close this window to stop it.
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { echo "Run the installer first: Install on Mac.command"; read -r -p "Press Enter to close. "; exit 1; }
if curl -s -o /dev/null http://localhost:7866/; then open http://localhost:7866; exit 0; fi
echo "Awazey is starting. Keep this window open while you use it."
(for _ in $(seq 60); do sleep 1; curl -s -o /dev/null http://localhost:7866/ && open http://localhost:7866 && break; done) &
AWAZEY_APP=all PORT=7866 exec .venv/bin/python server.py
