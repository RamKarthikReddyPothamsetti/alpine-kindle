#!/bin/sh
# Settings: its rules without Ink (test/rules.c), then the whole app in the real Ink on a pretend screen with a made-up Kindle (test/test_settings.py; the pictures go to out/),
# then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -g"
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
APP="../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm"
sh ../../core/build.sh mac "$T/bin" > "$T/build.log" 2>&1 # Ink, the stand-in and the first page; a part of another worker that does not link yet must not stop this
[ -x "$T/bin/sim" ] && [ -x "$T/bin/settings" ] && [ -x "$T/bin/start" ] || { cat "$T/build.log"; echo "1 checks, 1 failed"; exit 1; }
cc $F $SAFE -o "$T/rules" test/rules.c world_pretend.c $APP || { echo "1 checks, 1 failed"; exit 1; }
Z=../../../tools/zig-aarch64-macos-0.17.1/zig # the real one is Linux only: it must at least build for the Kindle
if [ -x "$Z" ]; then ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 $F -c world_kindle.c -o "$T/kindle.o" || { echo "1 checks, 1 failed"; exit 1; }; fi
"$T/rules" > "$T/1" 2>&1 &
python3 test/test_settings.py "$T/bin" out > "$T/2" 2>&1 &
N=0
broken() { # what is broken, the file, the sed command, which test must notice (1 rules, 2 the whole)
    N=$((N + 1))
    (
        D="$T/b$N"; mkdir -p "$D/test" && cp ./*.c ./*.h "$D/" && cp test/rules.c "$D/test/"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        if [ "$4" = 1 ]; then
            cc $F -w -o "$D/rules" "$D/test/rules.c" "$D/world_pretend.c" ../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            "$D/rules" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        else
            mkdir "$D/bin" && cp "$T"/bin/* "$D/bin/" 2> /dev/null
            cc $F -w -o "$D/bin/settings" "$D/settings.c" "$D/world_pretend.c" ../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            python3 test/test_settings.py "$D/bin" "$D/out" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        fi
    ) > "$T/broken$N" 2>&1 &
}
wait # the two runs first: the broken ones need the processor for their own timing
broken "no network is not called Not connected" settings.c 's/"Not connected"/"Offline"/' 1
broken "the Battery row opens another page" settings.c 's/go(a, i == 1 ? P_BATTERY : P_KINDLE)/go(a, i == 1 ? P_KINDLE : P_BATTERY)/' 2
broken "Restart can be pressed" settings.c 's/kit_button(p, b\[i\], label\[i\], KIT_NOT)/kit_button(p, b[i], label[i], KIT_FREE)/' 2
broken "the root page cannot be left" settings.c 's/if (s->page == P_SETTINGS) return 0;/if (s->page == P_SETTINGS) return 1;/' 2
broken "the page he was on is not kept" settings.c 's/snprintf(place, WIRE_TEXT, "%d", (int)((settings \*)a->me)->page)/snprintf(place, WIRE_TEXT, "0")/' 2
broken "a not available button turns dark" settings.c 's/return (box){0, 0, 0, 0}; \/\* the buttons/return (box){KIT.edge, 700, 400, 120}; \/* the buttons/' 2
wait
cat "$T"/broken*
cat "$T/1" "$T/2" | grep -v '^[0-9]* checks, ' | head -20
C=0; M=0
for f in "$T/1" "$T/2"; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || { C=$((C + 1)); M=$((M + 1)); continue; }; C=$((C + ${l%% *})); M=$((M + $(echo "$l" | sed 's/.*, \([0-9]*\) failed/\1/'))); done
M=$((M + $(cat "$T"/broken* | grep -c '^FAILED')))
echo "$C checks, $M failed"
[ "$M" = 0 ]
