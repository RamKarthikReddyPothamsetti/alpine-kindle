#!/bin/sh
# The computer's half of films: its parts, the pictures of all made-up films, and all of them played in real time against a pretend Kindle; then broken copies, which the tests
# must notice. About 4 minutes, most of it films that play. ./test.sh quick: without the pictures and the broken copies; broken: only those. No window, no sound. Last line: "N checks, M failed".
# FILMS: a folder that keeps the made-up films for the next time.
cd "$(dirname "$0")" || exit 2
T=${FILMS:-$(mktemp -d)}; mkdir -p "$T"; T=$(cd "$T" && pwd)
[ "$FILMS" ] || trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1
cc -O2 -std=c11 -Wall -Wextra -Werror -c dots.c -o "$T/dots.o" || { echo "1 checks, 1 failed"; exit 1; }
[ "$1" = broken ] && python3 test/films.py "$T/films" > "$T/made"
[ "$1" = broken ] || python3 test/test_film.py "$T" | tee "$T/1"
[ "$1" ] || python3 test/contents.py "$T" | tee "$T/2"
[ "$1" = broken ] || python3 test/playing.py "$T" | tee "$T/3"
N=0; M=0
broken() { # what is broken, the file, the line as it is, the line as it must not be, the test, its films
    N=$((N + 1)); B="$T/broken"; rm -rf "$B"; mkdir -p "$B/film" && cp -R ./*.c ./*.py film test "$B/film/" && mkdir -p "$B/../line" && cp ../../line/*.py "$B/../line/"
    python3 - "$B/film/$2" "$3" "$4" <<'P' || { echo "FAILED: nothing was broken: $1"; M=$((M + 1)); return; }
import sys
t = open(sys.argv[1]).read(); assert t.count(sys.argv[2]) == 1; open(sys.argv[1], "w").write(t.replace(sys.argv[2], sys.argv[3]))
P
    if PYTHONPATH="$PWD/../../line" python3 "$B/film/test/$5.py" "$T" ${6:+"$6"} > "$B/log" 2>&1; then echo "FAILED: not noticed: $1"; M=$((M + 1)); else echo "noticed: $1"; fi
}
if [ "$1" != quick ]; then
    broken "white on black stays black" dots.c "flat >= (already ? .42 : .5)" "flat >= 2" contents drawn-on-black
    broken "a dark film is taken for a drawing" dots.c "g->soft <= flows" "1" contents bars-none-dark
    broken "still pictures flicker" dots.c "hold = step == 2 ? 8 : 16" "hold = -40" contents drawn-on-white
    broken "a drawing on black has bars" source.py "same * 2 < len(boxes) or wide == high" "same * 2 < len(boxes)" test_film
    broken "the Kindle's store runs over" player.py "or ms - self.at() > self.ahead: return" ": return" playing "a small store"
    broken "it does not wait for the store" player.py "store >= self.need or self.finished()" "True" playing "line 0.15 MB/s"
    broken "it sends all pictures on a slow line" player.py "else: self.share = max(LEAST" "else: self.share = 1 or max(LEAST" playing "line 0.15 MB/s"
    broken "lost pictures are not sent again" player.py "if number == self.number: self.begin(self.at(), START)" "pass" playing "pictures lost"
    broken "his pause is forgotten" player.py "def pause(self):" "def pause(self): return
    def never(self):" playing "his hands"
    broken "the end is not noticed" player.py "elif self.is_over(at)" "elif 0 and self.is_over(at)" playing "5 s long"
    broken "a site that breaks off counts as the end" player.py "if source.is_address(self.stream[\"picture\"]): self.fail(\"The connection" "if 0: self.fail(\"The connection" test_film
fi
A=0; F=0
for f in "$T"/1 "$T"/2 "$T"/3; do [ -f "$f" ] || continue; l=$(tail -1 "$f"); A=$((A + ${l%% *})); F=$((F + $(echo "$l" | sed 's/.*, \([0-9]*\) failed.*/\1/'))); done
rm -f "$T"/[123]
echo "$((A + N)) checks, $((F + M)) failed"
[ $((F + M)) = 0 ]
