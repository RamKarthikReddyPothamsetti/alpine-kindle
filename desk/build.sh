#!/bin/sh
# Builds Desk and its pictures into desk/out/. Touches nothing on the Kindle.
#   ./build.sh        program and pictures        ./build.sh code   program only
set -e
cd "$(dirname "$0")"
ROOT=$(cd .. && pwd)
export ZIG_GLOBAL_CACHE_DIR="$ROOT/tools/zig-cache" ZIG_LOCAL_CACHE_DIR="$ROOT/tools/zig-cache"
mkdir -p out
"$ROOT/tools/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -Wall -Wextra -Wno-missing-field-initializers -static -s -o out/desk desk.c
# The house itself (house.bin, read by house.h) is drawn by its own program; it needs Node. Once is enough until the drawing changes.
[ -s out/house.bin ] || node "$ROOT/design/inkos/round2/src/house-kit.js" out
[ "$1" = code ] && exit 0
mkdir -p "$ROOT/design/retro/out" # a fresh copy from git has none
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
RETRO_URL="file://$(cd "$ROOT/design/retro" && pwd | sed 's/ /%20/g')/index.html"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/desk-build.XXXXXX")
trap 'rm -rf "$TMP"' EXIT

# The pages come from design/retro. "-proto" greys the buttons that do nothing yet; "-live" leaves the top bar's
# right part empty, because Desk draws it from the real time, battery and links.
PAGES="home-morning-live home-live home-evening-live home-night-live news-proto-live table-proto-live note-proto-live asleep"
for s in $PAGES; do rm -f "$ROOT/design/retro/out/$s@2x.png"; done # if Chrome crashes, the build must stop, not take an old picture
"$ROOT/design/retro/render.sh" $PAGES
for s in $PAGES; do [ -s "$ROOT/design/retro/out/$s@2x.png" ] || { echo "build.sh: Chrome drew no $s: run ./build.sh again" >&2; exit 1; }; done
bits() { ffmpeg -v error -y -i "$ROOT/design/retro/out/$1@2x.png" -vf "format=gray,lut=y='if(gt(val,110),255,0)'" -f rawvideo -pix_fmt monow "out/$2.bit"; }  # 1 = black
bits home-morning-live home-morning; bits home-live home-afternoon; bits home-evening-live home-evening; bits home-night-live home-night
bits news-proto-live news; bits table-proto-live table; bits note-proto-live note; bits asleep asleep

# The top bar's letters: the design's own glyphs (Krungthep 12), as JSON. The page's script holds the same
# tag in its text, so the last match is the real one.
"$CHROME" --headless=new --disable-gpu --no-first-run --user-data-dir="$TMP/chrome" --virtual-time-budget=20000 --dump-dom "$RETRO_URL?s=atlas" 2>/dev/null \
    | grep -o '<pre id="atlas">[^<]*</pre>' | tail -1 | sed -e 's/^<pre id="atlas">//' -e 's/<\/pre>$//' > out/font.json
grep -q '"126":{' out/font.json || { echo "build.sh: the letters (font.json) did not come out" >&2; exit 1; }

# The Control Panel in every state it can show, cut into rows (134 bytes each) from 11 renders. Render L has
# level L, Wi-Fi on for even L, and armed L mod 3 (0 nothing, 1 Restart, 2 Power off), so the 11 cover all states.
# panel.bit: the window with its shadow (screen rows 64..503, from render 0), the slider band (rows 102..247) for
# levels 0..10, the switch band (rows 250..363) with Wi-Fi off and on, the button band (rows 366..495) armed 0, 1, 2.
for L in 0 1 2 3 4 5 6 7 8 9 10; do REF_DIR="$TMP" ./ref.sh "p$L" "s=news-proto-live&ctl=$L,$(( (L + 1) % 2 )),$(( L % 3 ))" & done; wait
rows() { dd if="$TMP/p$1.bit" bs=134 skip="$2" count="$3" 2>/dev/null; }
{
    rows 0 64 440
    for L in 0 1 2 3 4 5 6 7 8 9 10; do rows "$L" 102 146; done
    rows 1 250 114; rows 0 250 114
    rows 0 366 130; rows 1 366 130; rows 2 366 130
} > out/panel.bit
[ "$(wc -c < out/panel.bit | tr -d ' ')" = $((134 * 2664)) ] || { echo "build.sh: panel.bit has the wrong size" >&2; exit 1; }
ls -l out
