#!/bin/sh
# one.sh PROGRAM OUT.png : builds a scene program and draws only its resting frame
cd "$(dirname "$0")" && clang -O3 -ffast-math -Wall -Wno-unused -Wno-absolute-value -o $1 $1.c && ./$1 - bn128.bin "$2.bit" one && ffmpeg -v error -y -f rawvideo -pix_fmt monow -s 1072x756 -i "$2.bit" -vf format=gray "$2" && rm "$2.bit"
