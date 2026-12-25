#!/bin/sh
# Makes build/home*.bin, the drawings of Home, out of design/inkos/home (needs node; some 15 seconds). Only when one is missing or older than what it is drawn with.
cd "$(dirname "$0")" || exit 2
FROM=../../../design/inkos
[ -d "$FROM/home/src" ] || exit 0
mkdir -p build && N=
for wear in "" xmas; do for wide in "" 1; do
    f=build/home${wear:+-$wear}${wide:+-wide}.bin
    [ ! -s "$f" ] || [ -n "$(find "$FROM/home/src" "$FROM/round2/src" -name '*.js' -newer "$f")" ] || continue
    INK_WIDE=$wide node "$FROM/home/src/build.js" "$f.new" $wear > "$f.log" 2>&1 && grep -q "overlaps: 0" "$f.log" && mv "$f.new" "$f" || { cat "$f.log"; echo "home.sh: $f could not be made"; } &
done; done
wait
for f in home home-wide home-xmas home-xmas-wide; do [ -s build/$f.bin ] || exit 1; done
