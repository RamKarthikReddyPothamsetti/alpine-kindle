#!/bin/sh
# Builds and runs the tests on the Mac, then proves with broken copies of touch.c that they can fail. Prints "N checks, M failed" as the last line.
set -e
cd "$(dirname "$0")"
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
python3 -I tests/data.py ../../apps/tests > "$T/data.h"
W="-std=c11 -Wall -Wextra -Werror -I$T"
clang $W -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/test" tests/test.c touch.c touch_dev.c -lm
R=0; "$T/test" > "$T/log" || R=1
sed '$d' "$T/log"
mkdir "$T/m" && cp touch.h touch_dev.h touch_dev.c "$T/m/" && mkdir "$T/m/tests" && cp tests/test.c "$T/m/tests/" && cp ../box.h "$T/"
M=0 K=0
broken() { # what it breaks, the sed command
    sed "$2" touch.c > "$T/m/touch.c"
    M=$((M + 1))
    if cmp -s touch.c "$T/m/touch.c"; then echo "FAILED: nothing was broken: $1"; return; fi
    clang -std=c11 -w -O1 -I"$T" -o "$T/m/test" "$T/m/tests/test.c" "$T/m/touch.c" "$T/m/touch_dev.c" -lm
    if "$T/m/test" > "$T/m/log" 2>&1; then echo "FAILED: not noticed: $1"; else K=$((K + 1)); fi
}
broken "Back begins anywhere" 's/r.edge = 120;/r.edge = 400;/'
broken "Home waits less for a rest" 's/r.rest = 350;/r.rest = 150;/'
broken "joined taps stay one" 's/!rested ||/1 || !rested ||/'
broken "swipes are cut into taps" 's/HOP_GOES_PC = 55/HOP_GOES_PC = 5500/; s/HOP_REST = 60/HOP_REST = 20/'
broken "no CANCEL when the system takes a finger" 's/if (f->told) say(t, f, CANCEL, ms);//'
broken "a pinch with any change of distance" 's/r.pinch_one = 110;/r.pinch_one = 20;/'
broken "the keyboard is not asked" 's/if (box_has(k, x, y))/if (0)/'
broken "lost lifts stay down" 's/r.ms - o->seen >= t->r.lost/0/'
broken "the sideways page is read upright" 's/^static void hold_of.*/static void hold_of(touch *t, touch_raw r, int *x, int *y) { (void)t; *x = r.x, *y = r.y; }/'
broken "gestures act before the second finger is there" 's/r.together = 80;/r.together = 0;/'
broken "a slanted pull opens nothing" 's/if (ax < ARC) return; .*$//'
echo "broken copies noticed: $K of $M"
set -- $(tail -1 "$T/log")
[ "$K" = "$M" ] || R=1
echo "$(($1 + M)) checks, $(($3 + M - K)) failed"
exit $R
