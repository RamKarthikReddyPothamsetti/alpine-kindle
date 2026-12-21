#!/bin/bash
# Draws the v3 screens at the Kindle's own size: out/NAME.png is 1072 x 1448, exactly what the Kindle shows.
#   ./render3.sh home3-a-afternoon home3-a-night more3 icons3 ...   (home3-a-TIME; TIME morning|afternoon|evening|night)
#   PIC=picture.png ./render3.sh home3-a-afternoon   puts a 1-bit 1072 x 756 picture in the slot instead of the desk scene and
#                                                    writes out/home3-pic-PICTURE.png (the scene's own render is not touched)
cd "$(dirname "$0")" || exit 1; Q="" N=""
if [ -n "$PIC" ]; then
  case "$PIC" in /*) ;; *) PIC="$OLDPWD/$PIC" ;; esac
  [ "$(sips -g pixelWidth -g pixelHeight "$PIC" 2>/dev/null | awk '/pixel/ { printf "%s ", $2 }')" = "1072 756 " ] || { echo "render3.sh: $PIC is not a picture of 1072 x 756" >&2; exit 1; }
  Q="&pic=$(node -p 'encodeURIComponent("file://" + encodeURI(process.argv[1]).replace(/[#?]/g, encodeURIComponent))' "$PIC")"; N=$(basename "$PIC"); N="home3-pic-${N%.*}"
fi
one() { # s: the screen, o: the file. Chrome now and then ends without a picture, so up to three tries
  local s=$1 o=$2 dir; for _ in 1 2 3; do dir=$(mktemp -d "${TMPDIR:-/tmp}/retro3.XXXXXX")
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-first-run --allow-file-access-from-files --user-data-dir="$dir/p" --force-device-scale-factor=1 --hide-scrollbars --window-size=1072,1448 --virtual-time-budget=20000 --screenshot="$dir/o.png" "file://${PWD// /%20}/index.html?s=$s$Q" >/dev/null 2>&1
    if [ -s "$dir/o.png" ]; then mv "$dir/o.png" "out/$o.png"; rm -rf "$dir" 2>/dev/null; return 0; fi; rm -rf "$dir" 2>/dev/null; done
  echo "render3.sh: no picture for $s" >&2; return 1; }
for s in "$@"; do one "$s" "${N:-$s}" & done; wait
