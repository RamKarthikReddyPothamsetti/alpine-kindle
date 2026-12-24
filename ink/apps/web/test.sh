#!/bin/sh
# Web, the half on the Kindle: all of its code by chance (test/chance.c); the real program in the real Ink on a pretend screen with a pretended computer (test/test_web.py); then broken copies, to prove
# that the tests notice. Last line: "N checks, M failed".
#   sh test.sh          all of that      sh test.sh joint [PICTURES]      instead: with the real half, ink/host/web, and a Chrome of its own without a window (test/test_joint.py)
cd "$(dirname "$0")" || exit 2
# The folder above may have a space in its name, and $C is a list of words: so all goes through a link in a folder without one.
if [ "$1" = job ]; then L=$2; else L=$(mktemp -d) && trap 'rm -rf "$L"' EXIT; ln -s "$(cd ../.. && pwd)" "$L/ink"; fi
INK=$L/ink; export PYTHONDONTWRITEBYTECODE=1 INK_FONTS="$INK/../third_party/inkwell-1.2.0/fonts"
C="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I$INK/app -I$INK/kit -I$INK/apps/web"; SAFE="-g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all"; TOOLS="$INK/../tools"
KITS="$INK/text/text.c $INK/kit/*.c"

by_chance() { # a folder with a web/ in it
    cc $C $SAFE -o "$1/chance" "$1/web/test/chance.c" $(ls "$1"/web/*.c | grep -v '/web\.c$') $KITS -lm || return 1
    for s in 1 2 3 4 5 6 7 8; do "$1/chance" $s 60000 2>&1 || return 1; done
}
if [ "$1" = job ]; then # what is done for one line of the file `jobs`: a test alone, or "what is broken | the file | the sed command | the test that must notice"
    T=$2; IFS='|' read -r what file change test <<EOF
$(sed -n "$3p" "$T/jobs")
EOF
    exec > "$T/said/$3" 2>&1; D="$T/$3"; mkdir "$D"
    case "$what $file" in
    "chance ") ln -s "$INK/apps/web" "$D/web"; by_chance "$D" || echo "FAILED: by chance"; exit ;;
    "kindle ") Z="$TOOLS/zig-aarch64-macos-0.17.1/zig"; [ ! -x "$Z" ] || ZIG_GLOBAL_CACHE_DIR="$TOOLS/zig-cache" ZIG_LOCAL_CACHE_DIR="$TOOLS/zig-cache" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static $C -o "$D/web" ./*.c "$INK/app/app.c" "$INK/app/wire.c" $KITS -lm || echo "FAILED: it does not build for the Kindle"; exit ;;
    *" ") python3 test/test_web.py "$T/bin" "$what"; exit ;;
    esac
    cp -R "$INK/apps/web" "$D/web"; mkdir "$D/bin" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/web"; sed "$change" "$file" > "$D/web/$file"
    if cmp -s "$file" "$D/web/$file"; then echo "FAILED: nothing was broken: $what"; exit; fi
    if [ "$test" = chance ]; then by_chance "$D" > "$D/log" 2>&1; else cc $C -w $SAFE -o "$D/bin/web" "$D"/web/*.c "$T"/o/*.o -lm > "$D/log" 2>&1 && ONE=1 python3 test/test_web.py "$D/bin" "$test" >> "$D/log" 2>&1; fi
    if grep -q '^FAILED\|runtime error:\|ERROR: AddressSanitizer' "$D/log"; then echo "noticed: $what"; elif grep -q ' checks, 0 failed' "$D/log"; then echo "FAILED: not noticed: $what"; else echo "FAILED: proves nothing: $what"; tail -5 "$D/log"; fi
    exit
fi

T=$L; mkdir "$T/said" "$T/o"
QUICK=1 sh "$INK/core/build.sh" mac "$T/bin" > "$T/log" 2>&1 && # Ink itself has its own tests: without the checks of the compiler it is built sooner
    (cd "$T/o" && cc $C $SAFE -c "$INK/app/app.c" "$INK/app/wire.c" $KITS) >> "$T/log" 2>&1 && cc $C $SAFE -o "$T/bin/web" ./*.c "$T"/o/*.o -lm >> "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
if [ "$1" = joint ]; then python3 test/test_joint.py "$T/bin" $2; exit; fi
{ python3 test/test_web.py "$T/bin" names; cat; } > "$T/jobs" <<'E2'
chance
kindle
old dots of a row stay|store.c|s/if (slot < 0) s->free/if (0) s->free/|chance
a row is taken from beyond its message|store.c|s/if (takes > n .. /if (/|chance
a message that was cut short is read beyond its end|says.c|s/if (b->n < size)/if (0)/|chance
the computer does not hear where he rests|page.c|s/at(w, 0, 0), page_wants(w)/page_wants(w)/|scroll
missing rows are not asked for|page.c|s/^    tell(w, SAY_WANT/    if (0) tell(w, SAY_WANT/|missing
rows that were lost on the way never come|page.c|s/if (w->want.times == LOST)/if (0)/|missing
rows that moved are thrown away|says.c|s/along = other && store_turns(.*);/along = 0;/|moved
what comes in above pushes him down|says.c|s/if (w->laid.h) w->shift += by;//|moved
a small thing stays when it has gone|says.c|s/if (!stays(&old\[i\], new, n))/if (0)/|sticker
nothing moves under a small thing|hand.c|s/else if (!w->laid.h && !flat)/else if (0)/|sticker
a list in the page does not move|hand.c|s/grab_at(w, from, wide > high ? 2 : 1) >= 0/0/|grabs
a field stays under the keyboard|page.c|s/if (w->lift == was && y == w->y) return;/return;/|low_field
his letters wait for the page|field.c|s/if (!moves && (\*gone .. \*new)) {/if (0) {/|typing
his letters are seen in a password|field.c|s/ .. secret(w)//; s/ .. f->kind == 5) return;/) return;/|other_mind
only the word under his finger is marked|web.c|s/, w->sel.goes = 1;/;/|words
a tap near the edge is always a page down|says.c|s/if (w->tap.edge) page_tapped(w);//|edges
a page of which nothing is here comes at once|page.c|s/if (!here .. page_missing(.*)) return;//|pages
what the page has in its field takes the place of the address he types|field.c|s/text_set(&w->line, "", 0);/text_set(\&w->address, "", 0);/|typed
a page that closes itself takes his address with it|says.c|s/if (w->keys != KEYS_ADDRESS) ink_leave/ink_leave/|typed
an address that nobody heard is not said again|web.c|s/if (w->goes\[0\]) ink_talk/if (0) ink_talk/|goes
and one that was heard is said again and again|says.c|s/ w->goes\[0\] = 0;/;/|goes
go throws the address away when nobody is there|web.c|s/if (s\[a\] && !w->there) {/if (0) {/|goes
a page that goes from screen to screen runs freely|hand.c|s/if (w->screens.step >= 1) {/if (0) {/|screens
only the first piece of the words goes along|says.c|s/if (!more) sends(w, 1);/sends(w, 1);/|send
a silent computer is asked only once|web.c|s/if (w->silent .. !w->there) here(w); else w->next_ask = 0;/w->next_ask = 0;/|silence
E2
N=$(grep -c . "$T/jobs"); seq 1 "$N" | xargs -n 1 -P 14 sh test.sh job "$T"  # fourteen at a time: fingers need their time, but hardly a processor
cat $(seq 1 "$N" | sed "s|^|$T/said/|")
set -- $(awk '/ checks, .* failed$/ { a += $1; b += $3 } END { print a, b }' "$T"/said/*); B=$(grep -c '|' "$T/jobs"); F=$(cat "$T"/said/* | grep -c '^FAILED: \(not noticed\|nothing was\|proves\|by chance\|it does not build\)')
echo "$(($1 + B + 1)) checks, $(($2 + F)) failed"
[ $(($2 + F)) = 0 ]
