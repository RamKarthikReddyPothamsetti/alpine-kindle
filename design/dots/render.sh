#!/bin/bash
# Draws every screen to out/*.png (536 x 724) and out/*@2x.png (the Kindle's 1072 x 1448). Usage: ./render.sh [names]
cd "$(dirname "$0")"; mkdir -p out; T="${TMPDIR:-/tmp}/dots-chrome"
for s in ${@:-sleep wake desk deskdark things}; do ( "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-first-run --user-data-dir="$T-$s" --force-device-scale-factor=1 --hide-scrollbars --window-size=536,724 --virtual-time-budget=9000 --enable-logging=stderr --screenshot="out/$s.png" "file://${PWD// /%20}/screens.html?s=$s" 2>&1 | grep CONSOLE
 ffmpeg -v error -y -i "out/$s.png" -vf "scale=1072:1448:flags=neighbor" "out/$s@2x.png" ) & done; wait
