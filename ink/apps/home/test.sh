#!/bin/sh
# Home: its rules on a clock of its own (test/rules.c), Home in the real Ink on a pretend screen (test/test_home.py), then broken copies, to prove that the
# tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -g" # relative: the path has a space
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
KIT=$(ls ../../kit/*.c); APP="../../app/app.c ../../app/wire.c $KIT"
sh home.sh && cp build/home.bin build/home-wide.bin build/home-shelves.bin build/home-shelves-wide.bin "$T/" || { echo "1 checks, 1 failed"; exit 1; }
rules() { # folder of the sources, where to, options: the rules with these sources
    cc $F $3 -Dfacts_steady=real_steady -Dfacts_clock=real_clock -Dfacts_read=real_read -Dfacts_open=real_open -c "$1/facts.c" -o "$2.facts.o" &&
    cc $F $3 -o "$2" "$1/test/rules.c" "$1/house.c" "$1/words.c" $KIT "$2.facts.o" -lm
}
rules . "$T/plain" "-O2 $SAFE" && sh ../../core/build.sh mac "$T/bin" > /dev/null && cc $F -O2 -o "$T/bin/home-quick" home.c house.c words.c facts.c $APP || { echo "1 checks, 1 failed"; exit 1; }
"$T/plain" "$T" > "$T/1" 2>&1 &
python3 test/test_home.py "$T/bin" > "$T/2" 2>&1 &
N=0
broken() { # what is broken, the file, the sed command
    N=$((N + 1))
    turn; (
        mkdir -p "$T/b$N/ink/apps/home" && cp -R ./*.c ./*.h test "$T/b$N/ink/apps/home/" && cp ../../box.h "$T/b$N/ink/" && ln -s "$PWD/../../../desk" "$T/b$N/desk" && ln -s "$PWD/../../../apps" "$T/b$N/apps"
        D="$T/b$N/ink/apps/home"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        rules "$D" "$D/rules" "-O1 -w" > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        "$D/rules" "$T" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken "the alarm goes on behind another app" home.c 's/    ink_timer(a, -1), h->house.until = 0;/    h->house.until = 0;/'
broken "it fidgets although nobody is there" home.c 's/now - h->active <= STILL_MS/1/'
broken "the seconds never stop" home.c 's/h->ticking = !h->ticking/h->ticking = 1/'
broken "the seconds leave something behind" words.c 's/house_ground(h, b), //'
broken "a digit in the air takes the roof along" house.c 's/uint64_t there, not_its_own = .*/uint64_t there, not_its_own = 0;/'
wait
cat "$T/1" "$T/2" "$T"/broken*
set -- $(tail -1 "$T/1") $(tail -1 "$T/2")
B=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$(($1 + $5 + N)) checks, $(($3 + $7 + B)) failed"
[ $(($3 + $7 + B)) = 0 ]
