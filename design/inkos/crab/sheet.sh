#!/bin/sh
# sheet.sh OUT.mp4 [dark]: all moves of moves.c as one film that repeats, 6 pictures a second as on the Kindle
cd "$(dirname "$0")" || exit 1
K=../../../ink; T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
cc -std=c11 -D_GNU_SOURCE= -O2 -Wall -Wextra -Wno-missing-field-initializers -I$K/kit -I. -o "$T/moves" moves.c crab.c $K/kit/*.c -lm || exit 1
"$T/moves" "${INK_FONTS:-../../../third_party/inkwell-1.2.0/fonts}" $2 > "$T/all.pgm" || { echo "no pictures"; exit 1; }
ffmpeg -v error -y -f pgm_pipe -framerate 6 -i "$T/all.pgm" -vf "loop=1:48:0,format=yuv420p" -r 24 -c:v libx264 -crf 20 -movflags +faststart "$1"
ffmpeg -v error -y -f pgm_pipe -framerate 6 -i "$T/all.pgm" -vf "select='eq(n,6)+eq(n,13)+eq(n,21)+eq(n,34)',scale=960:-1,tile=2x2" -frames:v 1 "${1%.mp4}.png"
