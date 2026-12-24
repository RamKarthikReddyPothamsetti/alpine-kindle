#!/bin/sh
# Terminal: one screen by itself (test/vt_test.c, with recordings of vim, less and top), the keeper by itself (test/test_shells.py), then app and keeper in the real Ink on a
# pretend screen (test/test_terminal.py); then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
VT=third/libvterm; W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -g -O1 -I../../app -I../../kit -I$VT/include"; SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
bad() { cat "$1"; echo "1 checks, 1 failed"; exit 1; }
sh ../../core/build.sh mac "$T/bin" > "$T/log" 2>&1 || bad "$T/log"
mkdir "$T/vt"; for f in $VT/src/*.c; do cc $W -w $SAFE -c "$f" -o "$T/vt/$(basename "$f" .c).o" || exit 1; done
cc $W -Werror $SAFE -I. -o "$T/vt_test" test/vt_test.c vt.c "$T"/vt/*.o > "$T/log" 2>&1 || bad "$T/log"
"$T/vt_test" test/streams > "$T/1" 2>&1 &
python3 test/test_shells.py "$T/bin" > "$T/2" 2>&1 &
python3 test/test_terminal.py "$T/bin" > "$T/3" 2>&1 &
sh ../turned/check.sh terminal > "$T/4" 2>&1 &
wait # first the real one: the tests are about time
N=0
broken() { # what is broken, the file, the sed command, which test must notice (vt, shells, or one of test_terminal.py)
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/bin" && cp ./*.c ./*.h "$D/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/terminal" "$D/bin/shells"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        { cc $W -w $SAFE -o "$D/bin/shells" "$D/shells.c" "$D/vt.c" "$D/world.c" ../../app/wire.c "$T"/vt/*.o &&
          sed 's,"../../text/text.h","text.h",' "$D/terminal.h" > "$D/h" && mv "$D/h" "$D/terminal.h" && cc $W -w $SAFE -I../../text -o "$D/bin/terminal" "$D/terminal.c" "$D/draw.c" ../../text/text.c ../../app/app.c ../../app/wire.c ../../kit/*.c -lm &&
          cc $W -w $SAFE -I"$D" -o "$D/vt_test" test/vt_test.c "$D/vt.c" "$T"/vt/*.o; } > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        case "$4" in vt) "$D/vt_test" test/streams ;; shells) python3 test/test_shells.py "$D/bin" ;; *) python3 test/test_terminal.py "$D/bin" "$4" ;; esac > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken "the oldest lines are never given up" vt.c 's/if (t->hist - t->first > BACK) t->first = t->hist - BACK;//' vt
broken "arrows are always the usual ones" vt.c 's/    if (!t->mouse) { vt_key/    if (0) { vt_key/' vt
broken "a line that comes back is empty" vt.c 's/cell_back(i < COLS ? &from\[i\]/cell_back(0 ? \&from[i]/' vt
broken "the shells belong to the app" shells.c 's/    setsid();.*//' shells
broken "the end of a paste is lost" shells.c 's/        put(b, (size_t)k, s);/        if (s->to < 8192) put(b, (size_t)k, s);/' shells
broken "what does not listen lives on" shells.c 's/kill(-runs, SIGHUP), end_later(k, runs);/kill(-runs, SIGHUP);/' shells
broken "it speaks before the app has looked" shells.c 's/if (!news || !k->looked || k->app < 0) return;/if (k->app < 0) return;/' shells
broken "a closed shell leaves its line open" shells.c 's/    close(s->master), vt_close/    vt_close/' shells
broken "lines that left the screen are not looked at again" terminal.c 's/        if (n < from) from = n;/        if (n < hist) continue; if (n < from) from = n;/' back_lines
broken "new lines move him while he reads" terminal.c 's/if (moved \&\& t->follow \&\& !t->finger) to_newest(t)/if (moved) to_newest(t)/' back_lines
broken "the program is not told the new size" shells.c 's/, size_tell(k, &k->s\[i\]);/;/' sizes
broken "it closes without a question" terminal.c 's/item == DO_CLOSE \&\& v \&\& v->runs/0/' many
broken "Ask knows nothing of the lines around" terminal.c 's/enum { AROUND = 20 }/enum { AROUND = 0 }/' ask
broken "a tap on the text leaves the keyboard open" terminal.c 's/if (plain) \*free = /if (0) *free = /' shell
broken "a tap in the lowest rows does not open it" terminal.c 's/return plain \&\& !t->keys;/return 0;/' shell
wait
cat "$T"/broken*; cat "$T/1" "$T/2" "$T/3" "$T/4" | grep -v '^[0-9]* checks, ' | head -30
C=$N; M=$(cat "$T"/broken* | grep -vc '^noticed')
for f in 1 2 3 4; do set -- $(grep '^[0-9]* checks, ' "$T/$f" | tail -1); C=$((C + ${1:-1})); M=$((M + ${3:-1})); done
echo "$C checks, $M failed"
[ "$M" = 0 ]
