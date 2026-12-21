#!/bin/bash
# shot.sh NAME [WIDTH]: picture of the Kindle's screen
D="$(cd "$(dirname "$0")/.." && pwd)/.tmp/shots"; mkdir -p "$D"
ssh kindle-usb 'head -c 1575424 /dev/fb0' | ffmpeg -v error -y -f rawvideo -pix_fmt gray -s 1088x1448 -i - -vf "crop=1072:1448:0:0,scale=${2:-536}:-1" -frames:v 1 "$D/$1.png" && echo "$D/$1.png"
