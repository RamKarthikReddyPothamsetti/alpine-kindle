#!/bin/sh
# Numbers for the line of Sketch. On this computer: from the finger's report to the display call, in the real Ink with the real Sketch (test/latency.c).
# For the Kindle: the computing parts (a line, the page of the canvas) as a program that you start by hand, and that writes only to the screen of the terminal:
#   sh bench.sh kindle        builds /tmp/sketch-bench for the Kindle (static ARM) and says how to copy it and start it
#   sh bench.sh               builds and runs the pretend-Kindle measurement on this computer
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
KIT=$(ls ../../kit/*.c)
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -O2 -I. -I../../app -I../../kit -I../../core"
GLASS="../../glass/glass.c ../../glass/glass_rules.c ../../glass/glass_send.c ../../glass/glass_dots.c ../../glass/glass_jobs.c"
if [ "$1" = kindle ]; then
    Z=../../../tools/zig-aarch64-macos-0.17.1/zig
    export ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc"
    OUT=${2:-/tmp/sketch-bench}
    "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s -std=c11 -D_GNU_SOURCE= -I. -I../../kit -o "$OUT" test/canvas_test.c canvas.c $KIT -lm || exit 1
    echo "built $OUT. To run it on the Kindle (it draws nothing and writes nothing; about 3 seconds):"
    echo "  ssh kindle-usb 'cat > /tmp/sketch-bench && chmod 755 /tmp/sketch-bench && /tmp/sketch-bench time; rm /tmp/sketch-bench' < $OUT"
    cp "$OUT" "$OUT" 2> /dev/null
    exit 0
fi
# the core, as core/build.sh builds it
C=../../core
CORE="$C/ink.c $C/apps.c $C/ring.c $C/power.c $C/zoom.c $C/view.c $C/turn.c $C/look.c $C/roll.c $C/ask.c $C/panel.c $C/typing.c $C/share.c ../../line/line.c ../../line/keep.c ../../text/text.c $(ls ../../keys/*.c) ../../app/wire.c $GLASS ../../touch/touch.c $KIT"
cc $W -o "$T/latency" test/latency.c $C/power_pretend.c $CORE -lm -lpthread || exit 1
cc $W ${SKETCH_PACE:+-DSKETCH_PACE=$SKETCH_PACE} -o "$T/sketch" *.c ../notes/files.c ../../text/text.c ../../text/note.c ../../png/png.c ../../app/app.c ../../app/wire.c $KIT -lm || exit 1
export INK_FONTS="$(cd ../../../third_party/inkwell-1.2.0/fonts && pwd)"
"$T/latency" "$T/sketch" "${1:-8}"
