#!/bin/sh
# Web: the real program in the real Ink on a pretend screen, with a made-up computer (test/test_web.py), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
#   sh test.sh          all of that      sh test.sh joint     instead: with the true companion/ and a Chrome of its own (test/test_joint.py)
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
HERE=$PWD; T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
INK=$(cd ../.. && pwd)
sh "$INK/core/build.sh" mac "$T/bin" > "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
if [ "$1" = joint ]; then python3 test/test_joint.py "$T/bin"; exit; fi
N=0
cc -std=c11 -Wall -Wextra -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/link" test/link_test.c link.c && "$T/link" > "$T/links" 2>&1; tail -1 "$T/links" | grep -q ' 0 failed' || { cat "$T/links"; echo "FAILED: link_test"; } > "$T/broken0"
broken() { # what is broken, the file, the sed command, the test that must notice
    N=$((N + 1))
    turn; (
        D="$T/$N"; mkdir -p "$D/bin" "$D/a/web" && cp ./*.c ./*.h "$D/a/web/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/web"
        sed "$3" "$2" > "$D/a/web/$2"
        if cmp -s "$2" "$D/a/web/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        ln -s "$INK/text" "$D/text"
        cc -std=c11 -D_GNU_SOURCE= -w -O1 -I"$INK/app" -I"$INK/kit" -o "$D/bin/web" "$D"/a/web/*.c "$T"/o/*.o -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        if [ "$4" = link ]; then cc -std=c11 -w -g -o "$D/bin/link" test/link_test.c "$D/a/web/link.c" && try="$D/bin/link"; else try="python3 test/test_web.py $D/bin $4"; fi
        $try > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
python3 test/test_web.py "$T/bin" > "$T/all" 2>&1 # alone: fingers need their time
mkdir "$T/o" && (cd "$T/o" && cc -std=c11 -D_GNU_SOURCE= -w -O1 -I"$INK/app" -I"$INK/kit" -c "$INK"/text/text.c "$INK"/app/app.c "$INK"/app/wire.c "$INK"/kit/*.c)
broken "the computer is not told where he is" page.c 's/go_to(w, page_place(w));$/;/' scroll
broken "rows of the old page stay" page.c 's/if (!same) page_forget(w), /if (!same) /' no_ahead
broken "a late picture pulls him back" page.c 's/page_lay(w, .same .*;/page_lay(w, n.p, !same);/' late
broken "nothing is fetched while he moves" page.c 's/^    if (p != w->told) go_to(w, p);/    (void)p;/' quick
broken "a field stays under the keyboard" page.c 's/if (w->moving) return;$/return;/' field_low
broken "his letters are seen in a password" draw.c 's/ || w->kind == INK_PASSWORD) return 0/) return 0/' echo
broken "a picture reaches out of the page" link.c 's/ || y > VIEW_H - h//' link
broken "any bytes are text" link.c 's/if (!is_utf8(.*) return bad(l);//' link
broken "a field comes over the address he types" says.c '/never over an address/d' focus
broken "the marks are never taken away" web.c 's/, link_send(&w->l, "mark off\\n")//' words
broken "Ask only shares" web.c 's/if (what == DO_ASK) ink_ask(w->a, w->work, k);/if (what == DO_ASK) ink_share(w->a, w->work, k, 0);/' test_ask
broken "a silent computer is never noticed" web.c 's/(w->looked \&\& now >= w->looked + SILENT)/0/' silent
wait
cat "$T/links" "$T/all" "$T"/broken*
set -- $(cat "$T/links" "$T/all" | awk '/ checks, .* failed$/ { a += $1; b += $3 } END { print a, "checks,", b }')
B=$(cat "$T"/broken* | grep -c '^FAILED')
echo "$(($1 + N)) checks, $(($3 + B)) failed"
[ $(($3 + B)) = 0 ]
