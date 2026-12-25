#!/bin/sh
# Sonnet: the real program in the real Ink on a pretend screen, over the real line (test/test_sonnet.py), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
# Made-up talks in temporary folders; for Claude stands host/ask/test/claude.py.
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
sh ../../core/build.sh mac "$T/bin" > "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
N=0
broken() { # what is broken, the file, the sed command, the test that must notice
    N=$((N + 1))
    turn; (
        D="$T/$N"; mkdir -p "$D/src" "$D/bin" && cp ./*.c ./*.h "$D/src/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/sonnet"
        sed "$3" "$2" > "$D/src/$2"
        if cmp -s "$2" "$D/src/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        sed -i.was 's|"\.\./\.\./|"|' "$D"/src/*.[ch]
        cc -std=c11 -D_GNU_SOURCE= -w -O1 -I../.. -I../../app -I../../kit -I../../text -o "$D/bin/sonnet" "$D"/src/*.c ../../text/text.c ../../text/draw.c ../../text/talk.c ../../crab/crab.c ../../app/app.c ../../app/wire.c ../../kit/*.c -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        python3 test/test_sonnet.py "$D/bin" "$4" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
    [ $((N % 4)) != 0 ] || wait
}
python3 test/test_sonnet.py "$T/bin" > "$T/all" 2>&1
sh ../turned/check.sh sonnet > "$T/turned" 2>&1
broken "a new talk never gets its answer" sonnet.c 's/s->fresh = 0, s->follow = 0,/s->follow = 0,/' none
broken "a question is not written down" keep.c 's/^int keep_asked(.*$/&\n    return 1;/' offline
broken "the title is back over a talk" draw.c 's/return s->page == RENAME ||/return s->page != LIST ||/' title
broken "a line pushes the talk down" sonnet.c 's/inside(s->a->place + by, s->rows)/INK_STAY/' title
broken "he is taken to the end of an answer" sonnet.c 's/s->follow >= 0 ? s->follow : place/s->follow >= 0 ? 1 << 20 : place/' long
broken "Remove does not ask" sonnet.c 's/what == DO_REMOVE \&\& !s->asks/0/' remove
broken "the crab does not greet" sonnet.c 's/wave(s, 1), alarm_set(s)/alarm_set(s)/' wave
broken "Undo does nothing" sonnet.c 's/wishes(s, BACK, id, ""), //' remove
broken "what he did offline is forgotten" keep.c 's/^int keep_wish(.*$/&\n    return 1;/' tools_offline
broken "what he chooses runs away" sonnet.c 's/if (s->holds || s->menu_n) { s->stale = 1; return; }//' marking_while
broken "what he typed is lost" sonnet.c 's/^static void draft_keep(sonnet \*s) {/&\n    return;/' killed
broken "back from the sheet's talk leads to the list" sonnet.c 's/s->from_outside = 1;/s->from_outside = 0;/' from_sheet
broken "a swipe to the right is the next talk, too" sonnet.c 's/talk_beside(s, m->at.w < 0 ? 1 : -1)/talk_beside(s, 1)/' beside
wait
cat "$T/all" "$T/turned" "$T"/broken*
set -- $(tail -1 "$T/all") $(tail -1 "$T/turned")
B=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$(($1 + $5 + N)) checks, $(($3 + $7 + B)) failed"
[ $(($3 + $7 + B)) = 0 ]
