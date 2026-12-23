#!/bin/sh
# The computer's half of films: its parts, the pictures of all made-up films, and all of them played in real time against a pretend Kindle; then broken copies, which the tests
# must notice. About 6 minutes, most of it films that play. ./test.sh quick: without the pictures and the broken copies; broken: only those. No window, no sound. Last line: "N checks, M failed".
# FILMS: a folder that keeps the made-up films for the next time.
cd "$(dirname "$0")" || exit 2
T=${FILMS:-$(mktemp -d)}; mkdir -p "$T"; T=$(cd "$T" && pwd)
[ "$FILMS" ] || trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1
cc -O2 -std=c11 -Wall -Wextra -Werror -c dots.c -o "$T/dots.o" || { echo "1 checks, 1 failed"; exit 1; }
[ "$1" = broken ] && python3 test/films.py "$T/films" > "$T/made"
[ "$1" = broken ] || python3 test/test_film.py "$T" | tee "$T/1"
[ "$1" = broken ] || python3 test/parts.py | tee "$T/4"
[ "$1" = broken ] || python3 test/captions.py | tee "$T/7"
[ "$1" = broken ] || python3 test/chance.py 120 | tee "$T/5"
[ "$1" = broken ] || { cc -g -O1 -std=c11 -fsanitize=address,undefined -o "$T/memory" test/memory.c -lm && "$T/memory" || echo "1 checks, 1 failed"; } 2>&1 | tee "$T/6"
[ "$1" ] || python3 test/contents.py "$T" | tee "$T/2"
[ "$1" = broken ] || python3 test/playing.py "$T" | tee "$T/3"
N=0; M=0
broken() { # what is broken, the file, the line as it is, the line as it must not be, the test, its films
    N=$((N + 1)); B="$T/broken"; rm -rf "$B"; mkdir -p "$B/film" && cp -R ./*.c ./*.py film test "$B/film/" && mkdir -p "$B/../line" && cp ../../line/*.py "$B/../line/"
    python3 - "$B/film/$2" "$3" "$4" <<'P' || { echo "FAILED: nothing was broken: $1"; M=$((M + 1)); return; }
import sys
t = open(sys.argv[1]).read(); assert t.count(sys.argv[2]) == 1; open(sys.argv[1], "w").write(t.replace(sys.argv[2], sys.argv[3]))
P
    if PYTHONPATH="$PWD/../../line" python3 "$B/film/test/$5.py" "$T" ${6:+"$6"} > "$B/log" 2>&1; then echo "FAILED: not noticed: $1"; M=$((M + 1)); elif ! grep -q '^FAILED: ' "$B/log"; then echo "FAILED: the broken copy did not run: $1"; tail -2 "$B/log"; M=$((M + 1)); else echo "noticed: $1"; fi
}
if [ "$1" != quick ]; then
    broken "white on black stays black" dots.c "(255 << Q) - (v > s ? v - s : s - v)" "v" contents drawn-on-black
    broken "every even place is a ground" dots.c "wanders(d, m) > 3 &&" "0 &&" parts
    broken "a drawn night scene becomes a negative" dots.c "&& !(d->parts[i].dark && filled[i] * 4 > all[i]);" ";" parts
    broken "a man against the light becomes white" dots.c "good[i] = on[i] * 1000 >= even * (is ? 5 : 10) &&" "good[i] =" parts
    broken "a page that boxes cut in two is two pages" dots.c "- shades[i]) <= 4" "- shades[i]) <= -1" chance number=11078
    broken "writing at the edge of a box belongs to the page" dots.c "has(place, x, y) ? size_of(place) :" "has(place, x, y) ? 1 :" parts
    broken "writing between two pieces of a page belongs to nobody" dots.c "has(reach, x, y) ? 1 << 20 : 0" "0" chance number=11078
    broken "a film is cut into photographs" dots.c "if (clear * 2 < inner) return 0;" "" contents shape-huge
    broken "a page runs into the box beside it" dots.c "return f.off <= .6 ? keep : m;" "return m;" chance number=11217
    broken "writing up to the edge of its box is lost" dots.c "if (ground[best] != ground[i] ||" "if (1 ||" chance number=3206
    broken "no line where two grounds meet" dots.c "line ? 0 :" "line ? 255 :" parts
    broken "soft letters have stray dots" dots.c "for (int k = 2; k < 5; k++)" "for (int k = 2; k < 3; k++)" parts
    broken "faint writing is lost" dots.c "fmin(6, fmax(2.5, light * .03))" "12" parts
    broken "sections do not count: the dark room is one black" dots.c "k < 1 ? 1 : k > MOST ? MOST : k" "0" parts
    broken "one odd picture turns it" dots.c "waited[i] > PROOF_MS * all[i]" "1" parts
    broken "what is new gets its light slowly" dots.c "same ? fmin(1, .06 * ms / 47.6) : 1" "d->begun ? .06 : 1" parts
    broken "still pictures flicker" dots.c "hold = step == 2 ? 8 : 16" "hold = -40" contents drawn-on-white
    broken "a drawing on black has bars" source.py "same * 2 < len(boxes) or wide == high" "same * 2 < len(boxes)" test_film
    broken "the Kindle's store runs over" player.py "or ms - self.at() > self.ahead: return" ": return" playing "a small store"
    broken "it does not wait for the store" player.py "store >= self.need or self.finished()" "True" playing "line 0.15 MB/s"
    broken "it sends all pictures on a slow line" player.py "else: self.share = max(LEAST" "else: self.share = 1 or max(LEAST" playing "line 0.15 MB/s"
    broken "lost pictures are not sent again" player.py "if number == self.number: self.begin(self.at(), START)" "pass" playing "pictures lost"
    broken "his pause is forgotten" player.py "def pause(self):" "def pause(self): return
    def never(self):" playing "his hands"
    broken "the end is not noticed" player.py "elif self.is_over(at)" "elif 0 and self.is_over(at)" playing "5 s long"
    broken "captions are asked for once" source.py "if self.tries >= len(CAPTION_TRIES)" "if 1" captions
    broken "an error page counts as captions" source.py 'if "-->" in text:' "if text:" captions
    broken "captions are not kept" source.py "if kept: _keep(key, kept); return done(kept)" "pass" captions
    broken "kept captions grow without an end" source.py "> CAPTIONS_ROOM: items.pop(0)" "< 0: pass" captions
    broken "it goes on asking for a film that is gone" source.py "if self.clock: self.clock.cancel()" "pass" captions
    broken "a site that breaks off counts as the end" player.py "if source.is_address(self.stream[\"picture\"]): self.fail(\"The connection" "if 0: self.fail(\"The connection" test_film
fi
A=0; F=0
for f in "$T"/1 "$T"/2 "$T"/3 "$T"/4 "$T"/5 "$T"/6 "$T"/7; do [ -f "$f" ] || continue; l=$(tail -1 "$f"); A=$((A + ${l%% *})); F=$((F + $(echo "$l" | sed 's/.*, \([0-9]*\) failed.*/\1/'))); done
rm -f "$T"/[1234567]
echo "$((A + N)) checks, $((F + M)) failed"
[ $((F + M)) = 0 ]
