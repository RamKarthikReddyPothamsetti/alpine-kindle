#!/bin/sh
# Wi-Fi: its rules without Ink (test/rules.c), then the real app in the real Ink on a pretend screen, talking to a pretend wpa_supplicant (test/pretend_wpa.py) with made-up
# networks (test/test_wifi.py, in groups; the pictures go to out/), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
# Nothing outside temporary folders is touched; no file of his, no Kindle.
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"; pkill -f "$T" 2> /dev/null' EXIT
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -I../../text -g"
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
sh ../../core/build.sh mac "$T/bin" > "$T/build.log" 2>&1 # Ink, the stand-in, Settings, this app and a Home for its tests
for p in sim wifi wifi-home start settings; do [ -x "$T/bin/$p" ] || { cat "$T/build.log"; echo "1 checks, 1 failed"; exit 1; }; done
cc $F $SAFE -o "$T/rules" test/rules.c rules.c store.c campus.c ../../kit/signal.c || { echo "1 checks, 1 failed"; exit 1; }
Z=../../../tools/zig-aarch64-macos-0.17.1/zig # the real one is Linux only: it must at least build for the Kindle
if [ -x "$Z" ]; then ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 $F -o "$T/kindle-wifi" wifi.c draw.c rules.c wpa.c join.c campus.c store.c dhcp_kindle.c ../../text/text.c ../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm || { echo "1 checks, 1 failed"; exit 1; }; fi
run() { # bin folder, out folder, group, result file
    python3 test/test_wifi.py "$1" "$2" "$3" > "$4" 2>&1
}
"$T/rules" > "$T/rules.out" 2>&1
for g in pages join odd send; do run "$T/bin" out "$g" "$T/g-$g" & done
wait
for g in fail forget campus settings; do run "$T/bin" out "$g" "$T/g-$g" & done
sh ../turned/check.sh wifi > "$T/g-turned" 2>&1 &
sh login/test.sh > "$T/g-login" 2>&1 & # the login service (Python), with its own tests and broken copies
wait
N=0
broken() { # what is broken, the file, the sed command, which test must notice: rules, or a group of test_wifi.py
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/test" && cp ./*.c ./*.h "$D/" && cp test/rules.c "$D/test/"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        if [ "$4" = rules ]; then
            cc $F -w -I"$D" -o "$D/rules" "$D/test/rules.c" "$D/rules.c" "$D/store.c" "$D/campus.c" ../../kit/signal.c > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            "$D/rules" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        else
            mkdir "$D/bin" && cp "$T"/bin/* "$D/bin/" 2> /dev/null
            cc $F -w -I"$D" -o "$D/bin/wifi" "$D/wifi.c" "$D/draw.c" "$D/rules.c" "$D/wpa.c" "$D/join.c" "$D/campus.c" "$D/store.c" "$D/dhcp_pretend.c" ../../text/text.c ../../app/app.c ../../app/wire.c $(ls ../../kit/*.c) -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
            run "$D/bin" "$D/out" "$4" "$D/log" && echo "FAILED: not noticed: $1" || echo "noticed: $1"
        fi
    ) > "$T/broken$N" 2>&1 &
    [ $((N % 4)) = 0 ] && wait
}
broken "a failed join leaves its network in wpa_supplicant" join.c 's/^    if (j->added >= 0) {$/    if (0) {/' fail
broken "a network is saved although saving failed" join.c 's/if (!wpa_ok(w, "SAVE_CONFIG")) { join_cancel/if (0) { join_cancel/' fail
broken "a password is sent without its quote marks" wpa.c 's/"SET_NETWORK %d %s \\"%s\\""/"SET_NETWORK %d %s %s"/' join
broken "forgetting does not save" join.c 's/ || !wpa_ok(w, "SAVE_CONFIG")) { wpa_ok/) { wpa_ok/' forget
broken "a file is written in place" store.c 's/"%s.tmp", path)/"%s", path)/' rules
broken "a file is written in place (campus)" store.c 's/"%s.tmp", path)/"%s", path)/' campus
broken "closing the app leaves a join going" wifi.c 's/join_cancel(&n->j, n->off), probe_end(n)/probe_end(n)/' fail
broken "a short password is accepted" rules.c 's/return n < 8 ? PASSWORD_SHORT/return n < 1 ? PASSWORD_SHORT/' rules
broken "a short password is tried" rules.c 's/return n < 8 ? PASSWORD_SHORT/return n < 1 ? PASSWORD_SHORT/' join
broken "Wi-Fi off does not disconnect" wifi.c 's/on ? "RECONNECT" : "DISCONNECT"/"RECONNECT"/' pages
broken "a hidden network is not asked for by name" join.c 's/if (ok \&\& t->hidden) ok = wpa_set/if (0) ok = wpa_set/' odd
broken "the login password is sent as it is" join.c 's/wpa_set(j->w, j->id, "password", nt, 0)/wpa_set(j->w, j->id, "password", t->password, 1)/' odd
broken "a join that fails does not go back to the old network" join.c 's/if (j->previous >= 0 \&\& !off) {/if (0) {/' fail
broken "the hash is wrong" rules.c 's/0x5a827999u/0x5a827998/' rules
broken "he can forget what is not saved" wifi.c 's/if (saved_id(n, \&s->name) < 0) return;//' forget
broken "the settings of the login are not private" campus.c 's/n, 0600);/n, 0644);/' rules
broken "saving the settings does not wake the service" campus.c 's/if (good) poke(p);//' rules
broken "a password he has made visible goes along" wifi.c 's/\.secret = n->page == P_FORM/.secret = 0/' send
wait
cat "$T"/broken*
cat "$T/rules.out" "$T"/g-* | grep -v '^[0-9]* checks, ' | head -30
C=0; M=0
for f in "$T/rules.out" "$T"/g-*; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || { C=$((C + 1)); M=$((M + 1)); continue; }; C=$((C + ${l%% *})); M=$((M + $(echo "$l" | sed 's/.*, \([0-9]*\) failed/\1/'))); done
M=$((M + $(cat "$T"/broken* | grep -c '^FAILED')))
echo "$C checks, $M failed"
[ "$M" = 0 ]
