#!/bin/sh
# check.sh APP: the app is turned, and turned back, and his place is kept; and what is left when something comes between (turned.py). The real app, but with stand.c instead of Ink: so it needs no socket, no screen and no
# other program, and takes a few seconds. Last line: "N checks, M failed".   check.sh APP build FILE: only builds that program
cd "$(dirname "$0")" || exit 2
A=../$1 X=../../text/text.c PUFF=../../../third_party/puff/puff.c
case "$1" in
notes) S="$A/*.c $X ../../text/note.c ../../text/draw.c" ;;
sketch) S="$A/*.c $X ../notes/files.c ../../text/note.c ../../png/png.c" ;;
sonnet) S="$A/*.c $X ../../text/draw.c ../../text/talk.c ../../crab/crab.c" ;;
terminal) V=$A/third/libvterm; I="-I$V/include" S="$A/terminal.c $A/draw.c $X keeper.c $A/vt.c" ;; # libvterm is somebody else's: it is built by itself, without our warnings
files) S="$A/*.c $X $PUFF" ;;
settings) S="$A/settings.c $A/world_pretend.c" ;;
wifi) S="$A/wifi.c $A/draw.c $A/rules.c air.c $A/join.c $A/campus.c $A/store.c $A/dhcp_pretend.c $X" ;;
clock) S="$A/clock.c $A/rules.c" ;;
chess) S="$A/*.c" ;;
games) S="$A/*.c ../chess/look.c ../chess/rules.c ../chess/kept.c" I="-I../chess -I../play" ;;
cows|boxes|barrier|ludo|tictac) A=../play; S="$A/$1.c $A/table.c" I="-I$A" ;;
books) S="$(ls $A/*.c | grep -v engine.c) paper.c $PUFF ../notes/files.c $X ../../text/note.c" ;;
*) echo "no such app: $1"; echo "1 checks, 1 failed"; exit 1 ;;
esac
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
P=${3:-$T/app}
[ -z "$V" ] || for f in "$V"/src/*.c; do cc -std=c11 -w -g -O1 -I"$V/include" -c "$f" -o "$T/$(basename "$f" .c).o" || exit 1; S="$S $T/$(basename "$f" .c).o"; done
cc -std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -I../../app -I../../kit -I../../text $I -o "$P" stand.c $S ../../kit/*.c -lm > "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
[ "$2" = build ] || python3 turned.py "$1" "$P"
