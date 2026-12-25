#!/bin/sh
# last.sh FOLDER: the pictures of the last screen, out of design/inkos/home (needs node; some 5 seconds)
cd "$(dirname "$0")/../../design/inkos/home/src" || exit 2
mkdir -p "$1" && { node last.js "$1" & INK_WIDE=1 node last.js "$1" & wait; }
for n in restarting shutdown stock; do for w in "" -wide; do [ "$(wc -c < "$1/$n$w.bin")" -eq 194032 ] || { echo "last.sh: $n$w is not whole"; exit 1; }; done; done
