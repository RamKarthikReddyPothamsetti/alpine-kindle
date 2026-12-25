#!/bin/sh
# Clock: its rules without Ink (test/rules.c), then the whole app in the real Ink on a pretend screen with a pretend Kindle (test/test_clock.py; the pictures go to out/),
# then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -g"
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
APP="../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm"
sh ../../core/build.sh mac "$T/bin" > "$T/build.log" 2>&1 # Ink, the stand-in, this app and a Home for its tests
[ -x "$T/bin/sim" ] && [ -x "$T/bin/clock" ] && [ -x "$T/bin/clock-home" ] || { cat "$T/build.log"; echo "1 checks, 1 failed"; exit 1; }
cc $F $SAFE -o "$T/rules" test/rules.c rules.c || { echo "1 checks, 1 failed"; exit 1; }
Z=../../../tools/zig-aarch64-macos-0.17.1/zig # the real one is Linux only: it must at least build for the Kindle
if [ -x "$Z" ]; then ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 $F -c clock.c -o "$T/kindle.o" || { echo "1 checks, 1 failed"; exit 1; }; fi
"$T/rules" > "$T/1" 2>&1 &
python3 test/test_clock.py "$T/bin" out > "$T/2" 2>&1 &
sh ../turned/check.sh clock > "$T/3" 2>&1 &
N=0
broken() { # what is broken, the file, the sed command, which test must notice (1 rules, 2 the whole)
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/test" && cp ./*.c ./*.h "$D/" && cp test/rules.c "$D/test/"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        if [ "$4" = 1 ]; then
            cc $F -w -I"$D" -o "$D/rules" "$D/test/rules.c" "$D/rules.c" > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            "$D/rules" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        else
            mkdir "$D/bin" && cp "$T"/bin/* "$D/bin/" 2> /dev/null
            cc $F -w -I"$D" -o "$D/bin/clock" "$D/clock.c" "$D/rules.c" ../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            python3 test/test_clock.py "$D/bin" "$D/out" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        fi
    ) > "$T/broken$N" 2>&1 &
}
wait # the two runs first: the broken ones need the processor for their own timing
broken "a weekday alarm rings on Saturday" rules.c 's/(c.tm_wday == 0 || c.tm_wday == 6)/(c.tm_wday == 0)/' 1
broken "a stopwatch that runs on forgets what it had" rules.c 's/long long ms = s->ran + /long long ms = 0 * s->ran + /' 1
broken "an alarm at its own second rings now, not tomorrow" rules.c 's/at <= now ||/at < now ||/' 1
broken "a once-alarm stays on after it rang" clock.c 's/if (al->repeat == REPEAT_ONCE) al->on = 0;/if (0) {}/' 2
broken "the next ring of a daily alarm is not kept" clock.c 's/ink_ring(a, id > SLOTS ? id - SLOTS : id + SLOTS, rules_next(al, when > now ? when : now), text);//' 2
broken "Stop leaves the ring with Ink" clock.c 's/else ink_ring(a, r->id, 0, "");//' 2
broken "In 5 minutes is at once" clock.c 's/SNOOZE_S = 300/SNOOZE_S = 0/' 2
broken "Pause forgets the seconds left" clock.c 's/c->s.left = c->s.end - wall(), //' 2
broken "a late ring does not say so" clock.c 's/LATE_S = 120/LATE_S = 999999/' 2
broken "a deleted alarm is still due" clock.c 's/alarms_set_from(c, i), keep(c);/keep(c);/' 2
broken "he comes back and sees the old time first" clock.c 's/, .same = same//; s/.same = same, //' 2
broken "the switch does not tell Ink" clock.c 's/case A_TOGGLE: al->on = !al->on, alarm_set(c, h.arg); break;/case A_TOGGLE: al->on = !al->on; break;/' 2
broken "there are more alarms than room" clock.c 's/c->s.n < ALARMS ? KIT_FREE : KIT_NOT/KIT_FREE/' 2
broken "the stopwatch does not run while he is away" clock.c 's/c->s.since = now, c->s.watch/c->s.since = now + 9999999, c->s.watch/' 2
broken "a swipe turns two pages" clock.c 's/c->tab + (m->at.w < 0 ? 1 : -1)/c->tab + (m->at.w < 0 ? 2 : -2)/' 2
wait
cat "$T"/broken*
cat "$T/1" "$T/2" "$T/3" | grep -v '^[0-9]* checks, ' | head -20
C=0; M=0
for f in "$T/1" "$T/2" "$T/3"; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || { C=$((C + 1)); M=$((M + 1)); continue; }; C=$((C + ${l%% *})); M=$((M + $(echo "$l" | sed 's/.*, \([0-9]*\) failed/\1/'))); done
M=$((M + $(cat "$T"/broken* | grep -c '^FAILED')))
echo "$C checks, $M failed"
[ "$M" = 0 ]
