#!/bin/sh
# Tests of glass on this computer: the rules, then the same with rules broken on purpose (each of these must fail).
#   ./test.sh        all, under a minute        ./test.sh N     only N random sequences, no broken rules
# They need python3 and the waveform table of the display (gzipped), which is the maker's and not in this repository:
# GLASS_TABLE says where it is. Without it only the dots are tested.
set -e
cd "$(dirname "$0")"
GLASS_TABLE=${GLASS_TABLE:-$HOME/Kindle-archive/waves/maker-table.bin.gz}
B=$(mktemp -d); trap 'rm -rf "$B"' EXIT
PARTS="glass.c glass_rules.c glass_send.c glass_dots.c glass_jobs.c glass_film.c"
SMALL="-DGLASS_W=96 -DGLASS_H=64 -DGLASS_CELL_W=16 -DGLASS_CELL_H=8 -DGLASS_PLACE=32 -DGLASS_JOIN=200"
CHECKED="-fsanitize=address,undefined -fno-sanitize-recover=all"
CC="cc -std=c11 -Wall -Wextra -Werror -O2 -I."

for f in $PARTS glass_fb.c; do $CC -c $f -o "$B/part.o"; done       # in the real size: no warning
echo "NEON against plain C:"
$CC $CHECKED glass_dots_test.c glass_rules.c -o "$B/dots"
"$B/dots"
[ -f "$GLASS_TABLE" ] || { echo "no waveform table at $GLASS_TABLE: the rules are not tested"; exit 1; }

# The tables: the maker's, and our own waveform with 10 to 17 pushes.
gunzip -c "$GLASS_TABLE" > "$B/maker.bin"
python3 - "$B" <<'P'
import struct, sys
sys.path.insert(0, '../../tools/wave')
sys.dont_write_bytecode = True
import own
for pushes in range(10, 18):
    with open('%s/own-%d.bin' % (sys.argv[1], pushes), 'wb') as f:
        for table in own.build(pushes):
            f.write(struct.pack('<Q', len(table) // 1024) + table)
P
echo "the rules:"
$CC $SMALL $CHECKED $PARTS glass_sim.c glass_test.c -o "$B/test"
"$B/test" "$B/maker.bin" "$B" "${1:-1200}"
[ -n "$1" ] && exit
echo "the rules without NEON:"
$CC $SMALL -DGLASS_PLAIN $PARTS glass_sim.c glass_test.c -o "$B/plain"
"$B/plain" "$B/maker.bin" "$B" 1500
echo "a film:"
$CC $SMALL $CHECKED $PARTS glass_sim.c glass_film_test.c -o "$B/film" -lm
"$B/film" "$B/maker.bin"
echo "faults that are known (README.md); they do not count here:"
"$B/test" "$B/maker.bin" "$B" 0 faults || true

# Broken on purpose: what, the file, the line as it is, the line as it must not be.
echo "broken on purpose:"
broken=0; caught=0; TEST=glass_test.c; ARGS="$B 250 quiet"
breaks() {
    cp $PARTS glass.h glass_inside.h "$B/"
    python3 - "$B/$2" "$3" "$4" <<'P'
import sys
name, line, other = sys.argv[1:]
text = open(name).read()
assert text.count(line) == 1, 'not found once: ' + line
open(name, 'w').write(text.replace(line, other).replace('"../box.h"', '"box.h"'))
P
    sed 's|"../box.h"|"box.h"|' glass.h > "$B/glass.h"; cp ../box.h "$B/"
    (cd "$B" && cc -std=c11 -w -O1 $SMALL $PARTS "$OLDPWD/glass_sim.c" "$OLDPWD/$TEST" -I. -o broken -lm)
    broken=$((broken + 1))
    if r=$("$B/broken" "$B/maker.bin" $ARGS); then echo "NOT CAUGHT: $1"
    elif [ "${r%failed}" = "$r" ]; then echo "CRASHED: $1"
    else caught=$((caught + 1)); echo "caught: $1 ($r)"; fi
}
breaks "sending into a box where something still moves" glass_send.c "if (r->end > until) until = r->end;" ""
breaks "trusting the clock instead of asking" glass_send.c "    g->out.done(g->out.me, g->run[i].marker);" ""
breaks "writing dots for another mode before the driver has read the last" glass_send.c \
    "        g->out.taken(g->out.me, r->marker);" ""
breaks "another mode over a refresh that waits" glass_send.c "if (may_follow && (!r->waits ||" "if (may_follow && (1 ||"
breaks "more at once than the display holds" glass_send.c "glass_held(g) > GLASS_RUNS - 3" "g->runs > GLASS_RUNS - 2"
breaks "GL16 from the soft greys of DU4" glass_rules.c "    if (is_soft(s)) return (way){DU4, solid};" ""
breaks "a light page that moves without taking its greys along" glass_rules.c "{is_soft(s) ? DU4 : DU, solid}" "{NONE, s}"
breaks "believing that A2 moves the soft greys" glass_rules.c "        g->to_white[BLACK] = PALE_WHITE;" \
    "        g->to_white[BLACK] = PALE_WHITE, g->to_white[DARK] = g->to_white[LIGHT] = WHITE;"
breaks "a dark page settled by something else than our own waveform" glass_rules.c \
    "same_side && (s == FAST_WHITE || s == FAST_BLACK)" "0"
breaks "finishing with more pushes than are missing" glass_rules.c "{{27, 2,  4}, {-1," "{{26, 4,  8}, {-1,"
breaks "sending what is there already" glass_dots.c "            if (!changed.to) continue;" \
    "            if (!changed.to) changed.to = n;"
breaks "a full picture refresh beside other dots that move" glass_jobs.c "(p == GL16 && kinds == 1)" "p == GL16"
breaks "a new temperature under unfinished dots" glass_rules.c "if (g->jobs || (g->told == g->warm" "if ((g->told == g->warm"
breaks "a flash in the middle of a movement" glass_jobs.c "if (g->jobs || box_empty(g->flash)) return 1e18;" \
    "if (!box_empty(g->flash)) return 0; else return 1e18;"
TEST=glass_film_test.c ARGS=quiet
breaks "a field that does not wait for itself" glass_film.c "if (fields == 4 && f->end[k] > now) return f->end[k];" ""
breaks "a whole picture that turns dots which still move" glass_film.c "turn[i] &= (uint8_t)~m[i];" "(void)0;"
breaks "a film that begins on greys as if they were black" glass_film.c "((have[i] ^ bits[i]) | grey)" "(have[i] ^ bits[i])"
breaks "a film that goes on after a page was drawn over it" glass.c "    if (overlap(b, g->film.b)) g->film.on = 0;
    const" "    const"
breaks "a film that ends without a flash" glass_film.c "g->flash = box_join(g->flash, g->film.b);" "(void)0;"
breaks "a film that begins under something unfinished" glass_film.c "if (overlap(b, g->job[i].b)) {" "if (0) {"
echo "$caught of $broken broken rules caught"
[ "$caught" = "$broken" ]
