#!/bin/bash
# Draws the wake-up (14 pictures) and makes wake.mp4 at 5 pictures per second, played twice.
cd "$(dirname "$0")"; D="${TMPDIR:-/tmp}/dots-frames"; mkdir -p "$D"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-first-run --user-data-dir="${TMPDIR:-/tmp}/dots-chrome-anim" --force-device-scale-factor=1 --hide-scrollbars --window-size=3752,1448 --virtual-time-budget=30000 --screenshot=out/anim-sheet.png "file://${PWD// /%20}/screens.html?s=anim" >/dev/null 2>&1
ffmpeg -v error -y -i out/anim-sheet.png -vf "untile=7x2,scale=1072:1448:flags=neighbor" -fps_mode passthrough "$D/%02d.png"
python3 - "$D" <<'PY'
import sys; D=sys.argv[1]; seq=([1]*8+list(range(2,15))+[14]*8)*2
open(D+"/list.txt","w").write("".join(f"file '{D}/{i:02d}.png'\nduration 0.2\n" for i in seq)+f"file '{D}/{seq[-1]:02d}.png'\n")
PY
ffmpeg -v error -y -f concat -safe 0 -i "$D/list.txt" -vf "fps=30,format=yuv420p" -c:v libx264 -crf 14 -movflags +faststart wake.mp4
