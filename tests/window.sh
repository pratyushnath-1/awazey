#!/bin/bash
# Opens Awazey and Nazarey from their Desktop icons on a Mac, takes pictures, closes them and checks that everything stopped.
desk="${AWAZEY_DESKTOP:-$HOME/Desktop}"
answers() { curl -s -m 2 -o /dev/null "http://127.0.0.1:$1/api/home"; }
fail() { echo "FAILED $1"; tail -20 data/app*.log; screencapture -x look-failed.png; exit 1; }
answers 7860 && fail "something is already running"
rm -rf "$desk/Nazarey.app" data/two-icons # a copy from before Nazarey had an icon of its own gets it when Awazey is opened
for app in Awazey:7860 Nazarey:7863; do
  name="${app%:*}" port="${app#*:}"
  open "$desk/$name.app" || fail "$name cannot be opened"
  for i in $(seq 90); do answers "$port" && break; sleep 1; done
  answers "$port" || fail "$name does not answer"
  sleep 1; screencapture -x "look-$name-opening.png"; sleep 7; screencapture -x "look-$name.png"
  for i in $(seq 20); do [ -d "$desk/Nazarey.app" ] && [ -e data/two-icons ] && break; sleep 1; done
  [ -d "$desk/Nazarey.app" ] || fail "the icon of Nazarey did not come by itself"
  pgrep -x "$name" >/dev/null || fail "$name closed again"
  echo "ok     $name opened after $i s"
done
pkill -x Nazarey; sleep 4
answers 7863 && fail "Nazarey goes on after it was closed"
answers 7860 || fail "Awazey stopped when Nazarey was closed"
pkill -x Awazey; sleep 4
answers 7860 && fail "Awazey goes on after it was closed"
pgrep -fl 'server\.py|window\.py' && fail "left running"
echo "ok     closing one leaves the other, and nothing is left at the end"
