#!/bin/sh
# Home: its rules on a clock of its own (test/rules.c, every picture beside today's house), Home in the real Ink on a pretend screen (test/test_home.py), then
# broken copies, to prove that the tests notice. Needs desk/out/house.bin (desk/build.sh) for the house of before. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
DESK=$(cd ../../../desk && pwd)
[ -s "$DESK/out/house.bin" ] || { echo "no desk/out/house.bin: run desk/build.sh"; echo "1 checks, 1 failed"; exit 1; }
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -g" # relative: the path has a space
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
APP="../../app/app.c ../../app/wire.c $(ls ../../kit/*.c)"
sh house.sh && cp build/house.bin "$T/" && mkdir "$T/old" && cp "$DESK/out/house.bin" "$T/old/"
for a in sketch wifi video illusions inkwell waves rub; do echo "$a old /bin/sh"; done > "$T/apps.txt" && echo "film old /bin/not-there" >> "$T/apps.txt"
rules() { # folder of the sources, where to, options: the rules with these sources
    cc $F $3 -Dfacts_steady=real_steady -Dfacts_clock=real_clock -Dfacts_read=real_read -Dfacts_open=real_open -c "$1/facts.c" -o "$2.facts.o" &&
    cc $F $3 -o "$2" "$1/test/rules.c" "$1/house.c" "$1/words.c" ../../kit/smooth.c ../../kit/signal.c "$2.facts.o" "$T/old.o" -lm
}
cc $F -w -O2 -c test/old.c -o "$T/old.o" || { echo "1 checks, 1 failed"; exit 1; }
rules . "$T/plain" "-O2 $SAFE" && sh ../../core/build.sh mac "$T/bin" > /dev/null &&
    cc $F -O2 -o "$T/bin/home-quick" home.c house.c words.c facts.c $APP || { echo "1 checks, 1 failed"; exit 1; }
"$T/plain" "$T" 7 > "$T/1" 2>&1 &
python3 test/test_home.py "$T/bin" > "$T/2" 2>&1 &
N=0
broken() { # what is broken, the file, the sed command
    N=$((N + 1))
    turn; (
        mkdir -p "$T/b$N/ink/apps/home" && cp -R ./*.c ./*.h test "$T/b$N/ink/apps/home/" && cp ../../box.h "$T/b$N/ink/" && ln -s "$DESK" "$T/b$N/desk" && ln -s "$DESK/../apps" "$T/b$N/apps"
        D="$T/b$N/ink/apps/home"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        rules "$D" "$D/rules" "-O1 -w" > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        "$D/rules" "$T" 7 > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken "the hour has a zero in front" house.c 's/skip = o < 10/skip = 0/'
broken "a piece moves twice in a row" house.c 's/ \&\& what >= h->last) what++/ \&\& what > 99) what++/'
broken "one piece starts later than today" house.c 's/{HS_ROBOT, 21}/{HS_ROBOT, 22}/'
broken "the alarm goes on behind another app" home.c 's/    ink_timer(a, -1), h->house.until = 0;/    h->house.until = 0;/'
broken "a movement goes on under More" home.c 's/o->until = 0, more_draw/more_draw/'
broken "the date stays yesterday's" home.c 's/ | (strcmp(was, h->date) != 0)//; s/facts_time(facts_clock(&h->facts), &hour, &minute, h->date)/facts_time(facts_clock(\&h->facts), \&hour, \&minute, h->date[0] ? was : h->date)/'
broken "what rests again is still called a film" home.c 's/    else if (!box_empty(h->filmed)) .*//'
broken "he comes back and sees the old time first" home.c 's/.same = same, //'
broken "it fidgets although nobody is there" home.c 's/now - h->active <= STILL_MS/1/'
broken "Ink is told only half of what changed" house.c 's/changed = (box){l, t, r - l + 1, u - t + 1}/changed = (box){l, t, (r - l + 1) \/ 2, u - t + 1}/'
wait
cat "$T/1" "$T/2" "$T"/broken*
set -- $(tail -1 "$T/1") $(tail -1 "$T/2")
B=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$(($1 + $5 + N)) checks, $(($3 + $7 + B)) failed"
[ $(($3 + $7 + B)) = 0 ]
