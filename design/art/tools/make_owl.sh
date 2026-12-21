#!/bin/sh
# make_owl.sh -> work/owl-moon.png, the grey composition that cands.py "owl-moon" dithers
cd "$(dirname "$0")" && clang -O3 -o owl owl.c && ffmpeg -v error -y -i ../src/owl-pine.jpg -vf "crop=1620:2900:684:300,format=gray" -f rawvideo ../work/scroll.gray &&
./owl ../work/scroll.gray 1620 2900 ../work/owl-moon.gray && ffmpeg -v error -y -f rawvideo -s 1072x756 -pix_fmt gray -i ../work/owl-moon.gray ../work/owl-moon.png
# the toned grey picture that clip_owl.c tilts the head from (same flags as cands.py "owl-moon")
./dith ../work/owl-moon.gray 1072 756 ../work/owl-tone.pbm -m atk -bp 20 -wp 238 -g 1.0 -lc 0.4 -lr 10 -speck 8 -sr 10 -tone ../work/owl-moon.tone
