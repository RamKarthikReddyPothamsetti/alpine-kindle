#!/bin/sh
# strip.sh PACK OUT.png COLS SCALEWIDTH frame... : looks at chosen frames of a pack side by side
D="$(dirname "$0")/../out/packs/$1/frames"; O=$2; C=$3; SW=$4; shift 4; T=$(mktemp); n=0
for k in "$@"; do cat "$D/$(printf %03d $k).bit" >> "$T"; n=$((n+1)); done
ffmpeg -v error -y -f rawvideo -pix_fmt monow -s 1072x756 -i "$T" -vf "format=gray,scale=$SW:-1:flags=area,pad=iw+6:ih+6:3:3:gray,tile=${C}x$(( (n + C - 1) / C ))" -frames:v 1 "$O"; rm -f "$T"
