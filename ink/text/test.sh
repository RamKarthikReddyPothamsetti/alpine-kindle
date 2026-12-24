#!/bin/sh
# Builds and runs the tests on the Mac, then proves with broken copies of text.c, note.c and talk.c that they can fail. Prints "N checks, M failed" as the last line.
set -e
cd "$(dirname "$0")"
. ../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
W="-std=c11 -Wall -Wextra -Werror"
export INK_FONTS="${INK_FONTS:-$PWD/../../third_party/inkwell-1.2.0/fonts}" # talk_test looks at letters
clang $W -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/text" tests/test.c text.c
clang $W -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/note" tests/note_test.c note.c text.c
clang $W -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -D_GNU_SOURCE= -I../app -I../kit -o "$T/talk" tests/talk_test.c talk.c text.c draw.c ../kit/*.c -lm
R=0
"$T/text" > "$T/log1" || R=1
"$T/note" "$T/notes" > "$T/log2" || R=1
"$T/talk" > "$T/log3" || R=1
cat "$T/log1" "$T/log2" "$T/log3"
for F in tests/test tests/note_test text; do clang -std=c11 -O1 -c -o "$T/$(basename $F).o" $F.c; done
M=0
broken() { # which test, what it breaks, the sed command
    M=$((M + 1))
    turn; try "$T/m$M" "$@" &
    [ $((M % 6)) != 0 ] || wait
}
try() {
    mkdir "$1" && cp *.h "$1/"
    sed "$4" "$2.c" > "$1/$2.c"
    if cmp -s "$2.c" "$1/$2.c"; then echo "FAILED: nothing was broken: $3"; return; fi
    case $2 in
        text) F="$T/test.o" ;;
        note) F="$T/note_test.o $T/text.o" ;;
        talk) F="tests/talk_test.c text.c draw.c ../kit/*.c -D_GNU_SOURCE= -I../app -I../kit -lm" ;;
    esac
    clang -std=c11 -w -O1 -o "$1/run" $F "$1/$2.c" || return
    # an endless loop is noticed too
    if perl -e 'close STDERR; alarm 5; exec @ARGV' "$1/run" "$1/notes" 30000 > "$1/log" 2>&1; then echo "FAILED: not noticed: $3"; else : > "$1/seen"; fi
}
broken talk "a bubble is as wide as its first row" "s/for (int i = \*first; i <= \*last/for (int i = *first; i <= *first/"
broken talk "a heading is counted each time" "s/    k->runs = k->answer;//"
broken text "only the row before is looked at again" 's/most_of(0, a - 3)/a/; s/- 2); /- 1); /'
broken text "rows after the change are not checked against the old ones" 's/if (over || (t->tail \&\& t->len - end\[-t->tail\] == e)) break;/if (over || t->tail) break;/'
broken text "too few rows are news" 's/news(t, first, t->head, text_rows/news(t, first, t->head - 1, text_rows/'
broken text "too many rows are news" 's/news(t, first, t->head, text_rows(t) - rows)/news(t, 0, text_rows(t), text_rows(t) - rows)/'
broken text "news of two changes are not joined" 's/t->to = t->to >= old ? t->to + shift : to;/t->to = to;/'
broken text "half letters are taken" 's/v >= 0xD800 && v < 0xE000/0/'
broken text "an accent stands alone" 's/return mark(c) || (before/return (before/'
broken text "one undo step more or less" 's/while (t->at != t->last \&\& step(t, t->at)->chain)/while (0)/'
broken text "a run of Backspaces comes back forwards" "s/p->kind == 'b'); while/0); while/"
broken text "typing never pauses" 's/PAUSE = 1500/PAUSE = 150000/'
broken text "half of a large paste is kept" 's/if (t->joined) { t->lost = 1; return; }//'
broken text "the column is forgotten" 's/    t->goal = goal;//'
broken text "the first word is let go" 's/a = least(a, t->word_a), b = most_of(b, t->word_b);//'
broken text "a finger far away counts" 's/best = (long)t->reach \* t->reach + 1/best = 1L << 40/'
broken text "Option deletes a whole row" 's/{"Backspace", ALT, WIPE | TEXT_WORD_LEFT}/{"Backspace", ALT, WIPE | TEXT_ROW_START}/; s/{"Delete", ALT, WIPE | TEXT_WORD_RIGHT}/{"Delete", ALT, WIPE | TEXT_ROW_END}/'
broken text "a password is kept" 's/if (t->kind & TEXT_SECRET) return;//'
broken text "the text around it is cut inside words" 's/i < a + 80/i < a/'
broken text "a cut clip is taken" 's/ + 3 != n) return 0;/ + 3 < n) return 0;/'
broken note "no fsync before the rename" 's/ok = ok && !sys_sync(n, "fsync", fd) &&/ok = ok \&\&/'
broken note "no fsync after it" 's/int bad = sys_sync(n, "fsync", fd);/int bad = 0;/'
broken note "no fsync of the folder" 's/dfd < 0 || (sys_sync(n, "fsync folder", dfd) && errno != EINVAL)/dfd < 0/'
broken note "written over what somebody else wrote" 's/if (is && h != \*known)/if (0)/'
broken note "names are compared letter by letter" 's/strcasecmp(e->d_name, file)/strcmp(e->d_name, file)/'
broken note "a file that lies around is written over" 's/O_WRONLY | O_CREAT | O_EXCL/O_WRONLY | O_CREAT | O_TRUNC/'
broken note "a failed save leaves a file" 's/unlink(tmp), errno = e;/errno = e;/'
broken note "a failed save counts as saved" 's/if (r < 0) { n->why = errno; return NOTE_FAILED; }//'
broken note "a text without a title gets one" 's/p\[1\] = t->len && line ?/p[1] = t->len \&\& line \&\& title ?/'
broken note "a note that is too long is saved short" 's/if (n->state != NOTE_OPEN || (!n->loose/if ((!n->loose/'
broken note "written straight over the old one" 's/snprintf(hidden, sizeof hidden, ".saving-%d.tmp", k)/snprintf(hidden, sizeof hidden, "%s", file)/; s/| O_EXCL/| O_TRUNC/'
broken note "a full list keeps the first ones" 's/st.st_mtime <= out\[at\].time/1/'
wait
K=$(ls "$T"/m*/seen | wc -l | tr -d " ")
echo "broken copies noticed: $K of $M"
set -- $(tail -1 "$T/log1") $(tail -1 "$T/log2") $(tail -1 "$T/log3")
[ "$K" = "$M" ] || R=1
echo "$(($1 + $5 + $9 + M)) checks, $(($3 + $7 + ${11} + M - K)) failed"
exit $R
