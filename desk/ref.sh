#!/bin/sh
# Draws one reference picture for the tests: desk/ref/OUT.bit, packed like Desk's pictures (1072 x 1448,
# 1 bit per dot, 1 = black), from design/retro/index.html?QUERY. Touches nothing on the Kindle.
#   ./ref.sh home-l7 's=home-live&ctl=7,1,0'
#   ./ref.sh bar1 's=home&bar=Fri 18 Dec|3:42 PM|72|0|1|1'
# Spaces and | in the query are fine, and several ref.sh may run at once (each has its own Chrome profile and
# temporary files). REF_DIR=DIR writes DIR/OUT.bit instead (build.sh uses this).
set -e
[ $# -eq 2 ] || { echo "usage: ./ref.sh OUT 'QUERY'" >&2; exit 2; }
cd "$(dirname "$0")"
OUT=$1 RETRO=$(cd ../design/retro && pwd)
DIR=${REF_DIR:-$(pwd)/ref}
mkdir -p "$DIR"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/desk-ref.XXXXXX")
trap 'rm -rf "$TMP" 2>/dev/null' EXIT
# The address: spaces and | written as %20 and %7C, so that Chrome takes it as one address.
Q=$(printf '%s' "$2" | sed -e 's/ /%20/g' -e 's/|/%7C/g')
URL="file://$(printf '%s' "$RETRO" | sed 's/ /%20/g')/index.html?$Q"
# Chrome under load now and then ends with an error code or without a picture: try up to three times.
for try in 1 2 3; do
    rm -rf "$TMP/chrome" "$TMP/shot.png" "$TMP/out.bit" 2>/dev/null || true
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-first-run --user-data-dir="$TMP/chrome" \
        --force-device-scale-factor=1 --hide-scrollbars --window-size=1072,1448 --virtual-time-budget=20000 \
        --screenshot="$TMP/shot.png" "$URL" >/dev/null 2>&1 || echo "ref.sh: $OUT: Chrome ended with $? (try $try)" >&2
    # The same threshold as build.sh's pictures.
    [ -s "$TMP/shot.png" ] && ffmpeg -v error -y -i "$TMP/shot.png" -vf "format=gray,lut=y='if(gt(val,110),255,0)'" -f rawvideo -pix_fmt monow "$TMP/out.bit" \
        && [ "$(wc -c < "$TMP/out.bit" | tr -d ' ')" = 194032 ] && break
    [ "$try" = 3 ] && { echo "ref.sh: $OUT: no picture after three tries" >&2; exit 1; }
done
cp "$TMP/out.bit" "$DIR/.$OUT.$$" && mv -f "$DIR/.$OUT.$$" "$DIR/$OUT.bit" # whole or not at all
