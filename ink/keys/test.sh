#!/bin/sh
# Builds and runs the tests on the Mac, then proves with broken copies that they can fail. The last line: "N checks, M failed".
set -e
cd "$(dirname "$0")"
. ../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
python3 -I tests/data.py ../../apps/tests > "$T/data.h"
mkdir -p "$T/dir" "$T/b/ink/keys" && cp ../../apps/words/words.txt "$T/dir/"
# Pairs that are made up: the real list may not lie in git. The numbers are big: the first word is common, and its pair must count.
printf '%s\t%s\n' "my hair" 300000000 "my friend" 300000000 "no harm" 90000000 "over there" 900000000 "<S> hair" 900000000 "<S> the" 900000000 "I dont" 5000000 "my zzqx" 5000000 > "$T/made.txt"
python3 -I ../../apps/words/pairs.py "$T/made.txt" "$T/dir/made.bin" > /dev/null
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I$T"
KIT=""; for f in ../kit/*.c; do KIT="$KIT $f"; done
OURS="keys.c fingers.c layout.c look.c words.c learn.c pairs.c slides.c"
clang $W -Wno-format -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/test" tests/test.c $OURS ../touch/touch.c $KIT -lm
R=0; "$T/test" "$T/dir" > "$T/log" || R=1
sed '$d' "$T/log"
for f in $KIT ../touch/touch.c; do clang -std=c11 -D_GNU_SOURCE= -w -O1 -c -o "$T/$(basename "$f" .c).o" "$f"; done
ln -s "$PWD/../kit" "$T/b/ink/kit" && ln -s "$PWD/../touch" "$T/b/ink/touch" && ln -s "$PWD/../box.h" "$T/b/ink/box.h" && cp ./*.h "$T/b/ink/keys/" && cp -R tests "$T/b/ink/keys/"
M=0 K=0
broken() { # what it breaks, the file, the sed command
    M=$((M + 1)); n=$M; B="$T/b/ink/keys"
    sed "$3" "$2" > "$B/$n-$2"
    if cmp -s "$2" "$B/$n-$2"; then echo "FAILED: nothing was broken: $1" > "$T/bad$n"; return; fi
    turn; (   all=""; for f in $OURS; do [ "$f" = "$2" ] && all="$all $B/$n-$f" || all="$all $f"; done
        mkdir "$T/d$n" && ln "$T/dir/words.txt" "$T/dir/made.bin" "$T/d$n/"
        clang -std=c11 -D_GNU_SOURCE= -w -O1 -I"$T" -I. -o "$T/t$n" tests/test.c $all "$T"/*.o -lm || { echo "FAILED: does not build: $1" > "$T/bad$n"; exit; }
        if "$T/t$n" "$T/d$n" > "$T/l$n" 2>&1; then echo "FAILED: not noticed: $1" > "$T/bad$n"; fi ) 2> /dev/null &
}
broken "a word is never corrected" words.c 's/return f->typed - h\[0\].score > need/return 0 \&\& f->typed > need/'
broken "a keyboard that comes up again does not look into its file" keys.c 's/if (k->shut)/if (0 \&\& k->shut)/'
broken "words of the list are corrected too" words.c 's/SURE_LISTED = NAT(4)/SURE_LISTED = NAT(-9)/'
broken "the beginning of a word is finished by itself" words.c 's/keep(&f->fix, t, len, c - p)/keep(\&f->fix, t, len, (b < c ? b : c) - p)/'
broken "delete takes one letter of a corrected word" keys.c 's/if (k->done.on) {/if (0) {/'
broken "what he took back is corrected again" keys.c 's/ && !kept(k, low)//'
broken "a terminal learns and corrects" keys.c 's/if (k->kind == KEYS_PROSE \&\& c == .*letter(k, c.*$//; s/k->kind == KEYS_PROSE ? word_now(k) : 0/word_now(k)/'
broken "a password is kept" keys.c 's/return k->kind == KEYS_PROSE || k->kind == KEYS_ADDRESS;/return 1;/'
broken "the fingers of a password are kept" fingers.c 's/if (!f->slides || f->n == SLIDE_MOST) return;/if (f->n == SLIDE_MOST) return;/; s/memset(&k->f, 0, sizeof k->f);//'
broken "joined taps stay one" fingers.c 's/JUMP = 48/JUMP = 4800/'
broken "slides are cut into taps" fingers.c 's/GOES_ON_PC = 55/GOES_ON_PC = 5500/'
broken "a long press never counts twice" fingers.c 's/TWICE = 210/TWICE = 390/'
broken "the second thumb is lost" fingers.c 's/if (f->slot >= 0) {.*$/if (f->slot >= 0) return;/'
broken "held delete stays slow" fingers.c 's/f->times <= LETTERS ? 1 : 2/1/'
broken "missed deletes are made up for" fingers.c 's/f->due = now + (f->times/f->due += (f->times/'
broken "a slanted hand jumps through the lines" fingers.c 's/f->axis == 1 ? TURN : STEP_Y/STEP_Y/; s/f->axis == 1 ? 2 \* ay > 3 \* ax :/f->axis == 1 ? 1 :/; s/if (across \&\& f->axis == 1 \&\& down) across = 0;/if (down) across = 0;/'
broken "low thumbs miss" layout.c 's/h->dy\[c\] = down\[r\]/h->dy[c] = -10/; s/{20, 8, 0}/{-12, -12, -12}/'
broken "a removed word comes back" learn.c 's/if (s->mine\[i\].saved < 0) s->mine\[i--\]/if (0) s->mine[i--]/'
broken "a word seen once is written down" learn.c 's/WRITTEN = 2/WRITTEN = 1/'
broken "the old file is written over" learn.c 's/snprintf(tmp, sizeof tmp, "%s.new", file)/snprintf(tmp, sizeof tmp, "%s", file)/'
broken "a slow app confuses it" keys.c 's/k->is_late = 1, k->late_inside = inside;/take(k, before, inside);/'
broken "a pressed key is not taken back" look.c 's/pattern(p, (box){s->b.x, s->b.y, s->b.w, s->b.h + SHADE}, 0, GROUND);//'
broken "the word before means nothing" pairs.c 's/COUNTS = .8f/COUNTS = 0/'
broken "a sentence has no beginning" keys.c 's/return k->more || k->lost ? 0 : "";/return 0;/'
broken "a comma is looked through" keys.c 's/while (end && k->before\[end - 1\] == . .)/while (end \&\& strchr(" ,", k->before[end - 1]))/'
broken "a word that follows takes every other's place" words.c 's/SURE_FITS = NAT(2)/SURE_FITS = NAT(-9)/'
broken "a slide does not know the word before" slides.c 's/last = pairs_before(w, before)/last = -1/'
broken "a file of pairs that is cut is taken" pairs.c 's/if (!good) .*$//'
broken "what he took back is corrected after a restart" learn.c 's/keep ? " !" : ""/keep ? "" : ""/'
broken "what he wanted instead of typed letters teaches nothing" words.c 's/if (meant \&\& words_known/if (0 \&\& words_known/'
broken "nor what he wanted instead of a slide" slides.c 's/MEANT_TWICE = 8, MEANT = 20/MEANT_TWICE = 0, MEANT = 0/'
broken "one slip turns the keyboard round" learn.c 's/if (o->n > 1 \&\&/if (o->n > 0 \&\&/'
broken "his own pairs mean nothing" pairs.c 's/int his = o->n < 2/int his = o->n < 9999/'
broken "typed letters of a terminal are learned" keys.c 's/if (!has_text(k)) { k->gone = 0; return; }/if (k->kind == KEYS_PASSWORD) return;/; s/if (k->kind == KEYS_PROSE) {$/if (k->kind != KEYS_ADDRESS) {/; s/if (k->kind == KEYS_PROSE \&\& k->taps == n/if (k->taps == n/'
broken "a slid word that he deletes in a terminal is learned" keys.c 's/k->done.on = k->use.by = 0, change(k, cut, "")/k->done.on = 0, change(k, cut, "")/'
broken "what the other program learned is written over" learn.c 's/words_fresh(s, hand, file), stamp_of(&st, now);/stamp_of(\&st, now), memcpy(s->stamp, now, sizeof now);/'
broken "where the finger lands for the other one is lost" learn.c 's/x + h->dx\[c\] - base->dx\[c\]/h->dx[c]/'
broken "both write at the same time" learn.c 's/LOCK_EX | LOCK_NB/LOCK_UN/'
broken "an older keyboard takes the new lines out" learn.c 's/old |= .*$//'
broken "what cannot be read counts as taken out" learn.c 's/if (l.bad) {/if (0) {/'
wait
for n in $(seq $M); do if [ -f "$T/bad$n" ]; then cat "$T/bad$n"; else K=$((K + 1)); fi; done
echo "broken copies noticed: $K of $M"
set -- $(tail -1 "$T/log")
[ "$K" = "$M" ] || R=1
echo "$(($1 + M)) checks, $(($3 + M - K)) failed"
exit $R
