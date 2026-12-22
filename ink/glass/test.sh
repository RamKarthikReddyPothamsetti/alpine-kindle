#!/bin/sh
# Tests of glass on the Mac: the rules, then the same with rules broken on purpose (each of these must fail). Needs the maker's table and python3.
#   ./test.sh          all, under a minute        ./test.sh N     only N random sequences, no broken rules
set -e
cd "$(dirname "$0")"
B=$(mktemp -d); trap 'rm -rf "$B"' EXIT
gunzip -c "$HOME/Kindle-archive/waves/maker-table.bin.gz" > "$B/maker.bin"
python3 - "$B" <<'P'
import struct, sys
sys.path.insert(0, '../../tools/wave'); sys.dont_write_bytecode = True
import own
for p in range(10, 18): open('%s/own-%d.bin' % (sys.argv[1], p), 'wb').write(b''.join(struct.pack('<Q', len(t) // 1024) + t for t in own.build(p)))
P
SMALL="-DGLASS_W=96 -DGLASS_H=64 -DGLASS_CELL_W=16 -DGLASS_CELL_H=8 -DGLASS_PLACE=32 -DGLASS_JOIN=200"
CC="cc -std=c11 -Wall -Wextra -Werror -O2 -I."
$CC -c glass.c -o "$B/big.o"; $CC -c glass_fb.c -o "$B/fb.o"
$CC $SMALL -fsanitize=address,undefined -fno-sanitize-recover=all glass.c glass_sim.c glass_test.c -o "$B/test"
"$B/test" "$B/maker.bin" "$B" "${1:-1200}"
[ -n "$1" ] && exit
$CC $SMALL -DGLASS_PLAIN glass.c glass_sim.c glass_test.c -o "$B/plain"; echo "without NEON:"; "$B/plain" "$B/maker.bin" "$B" 1500
# Broken on purpose: what, the line as it is, the line as it must not be.
broken=0; caught=0
breaks() {
    python3 - "$B" "$2" "$3" <<'P'
import sys
s = open('glass.c').read(); assert s.count(sys.argv[2]) == 1, 'not found once: ' + sys.argv[2]
open(sys.argv[1] + '/broken.c', 'w').write(s.replace(sys.argv[2], sys.argv[3]))
P
    cc -std=c11 -w -O1 -I. $SMALL "$B/broken.c" glass_sim.c glass_test.c -o "$B/broken"
    broken=$((broken + 1))
    if r=$("$B/broken" "$B/maker.bin" "$B" 250 quiet); then echo "NOT CAUGHT: $1"; elif [ "${r%failed}" = "$r" ]; then echo "CRASHED: $1"; else caught=$((caught + 1)); echo "caught: $1 ($r)"; fi
}
breaks "sending into a box where something still moves" "if (r->end > t) t = r->end;" ""
breaks "trusting the clock instead of asking" "{ g->out.done(g->out.me, g->run[i].marker), g->run[i]" "{ g->run[i]"
breaks "writing dots for another mode before the driver has read the last" "g->out.taken(g->out.me, r->marker), r->unread = 0" "r->unread = 0"
breaks "another mode over a refresh that waits" "if (joins && (!r->waits ||" "if (joins && (1 ||"
breaks "more at once than the display holds" "held(g) > GLASS_RUNS - 3" "g->runs > GLASS_RUNS - 2"
breaks "GL16 from the soft greys of DU4" "    if (soft) return *next = solid, DU4;" ""
breaks "a light page that moves without taking its greys along" "(*next = solid, soft ? DU4 : DU)" "NONE"
breaks "believing that A2 moves the soft greys" "else g->to_white[BLACK] = PALE_W," "else g->to_white[DARK] = g->to_white[LIGHT] = WHITE, g->to_white[BLACK] = PALE_W,"
breaks "a dark page settled by something else than our pulses" "if (same && (s == FAST_W || s == FAST_B)) return" "if (0) return"
breaks "finishing with the 15 pushes of panel.h" "{24, 10, 22, 38, 24, {{27, 2, 4}" "{24, 10, 22, 38, 24, {{26, 4, 8}"
breaks "sending what is there already" "if (f >= t) continue;" "if (f >= t) f = 0, t = m;"
breaks "a full picture refresh beside other dots that move" "(p == GL16 && kinds == 1)" "p == GL16"
breaks "a new temperature under unfinished dots" "if (g->jobs || (g->told == g->warm" "if ((g->told == g->warm"
breaks "a flash in the middle of a movement" "if (g->jobs || box_empty(g->flash) || over" "if (!box_empty(g->flash)) return 0; if (over"
echo "$caught of $broken broken rules caught"; [ "$caught" = "$broken" ]
