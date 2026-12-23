# sheet.sh SHOTS OUT K [dark]: every page's window K as dots, side by side in OUT.png
D=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); cc -std=gnu11 -O2 -Wall -Wextra -o "$T/dots" "$D/dots.c" "$D/test/dots_cli.c" -lm || exit 1
for f in "$1"/*-$3.ppm; do b=$(basename "$f" .ppm); echo "$("$T/dots" "$f" "$1/$b.parts" "$T/$b.pgm" $4) ms $b"; done | sort -rn | head -3
ffmpeg -v error -y -pattern_type glob -i "$T/*.pgm" -vf "scale=268:-1:flags=area,tile=9x3:padding=6:color=gray" -frames:v 1 "$2.png"; mkdir -p "$2"; mv "$T"/*.pgm "$2"; rm -r "$T"
