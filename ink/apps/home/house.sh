#!/bin/sh
# Makes build/house.bin, the drawing of Home, out of design/inkos/round2/src (needs node; a few seconds). Only when it is missing or older than the drawing.
cd "$(dirname "$0")" || exit 2
FROM=../../../design/inkos/round2/src
[ -d "$FROM" ] || exit 0
[ ! -s build/house.bin ] || [ -n "$(find "$FROM" house.sh -name '*.*' -newer build/house.bin)" ] || exit 0
mkdir -p build/new && node "$FROM/house-kit.js" build/new wave > build/log 2>&1 && mv build/new/house.bin build/house.bin || { cat build/log; exit 1; }
