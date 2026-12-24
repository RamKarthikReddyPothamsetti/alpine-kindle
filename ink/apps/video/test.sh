#!/bin/sh
# Video: the real app in the real Ink, over the real line, with the real host/film on the other end and made-up films (test/test_video.py; pictures go to out/), then broken copies,
# to prove that the tests notice. Before that the list turned a quarter (test/test_turned.py). About 4 minutes. No window, no sound. Last line: "N checks, M failed". ./test.sh quick: without the broken copies; broken: only those. FILMS: a folder that keeps the made-up films for the next time.
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; F=${FILMS:-$T/films}; export PYTHONDONTWRITEBYTECODE=1
sh ../../core/build.sh mac "$T/bin" > "$T/build.log" 2>&1 || { cat "$T/build.log"; echo "1 checks, 1 failed"; exit 1; }
Z=../../../tools/zig-aarch64-macos-0.17.1/zig; W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit"
for f in video.c ../../core/film.c ../../glass/glass_film.c; do # it must at least build for the Kindle
    [ ! -x "$Z" ] || ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 $W -c $f -o "$T/kindle.o" || { echo "1 checks, 1 failed"; exit 1; }
done
cc $W -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/turned" video.c ../turned/stand.c ../../kit/*.c -lm || { echo "1 checks, 1 failed"; exit 1; }
python3 test/test_turned.py "$T/turned" | tee "$T/list"
if [ "$1" = broken ]; then echo "0 checks, 0 failed" > "$T/log"; else python3 test/test_video.py "$T/bin" "$F" out | tee "$T/log"; fi
N=0; M=0
broken() { # what is broken, the file (from ink/), the sed command, the test that must notice
    N=$((N + 1)); D="$T/b"; rm -rf "$D"; mkdir -p "$D"; cp -R ../../ "$D/ink"; mkdir -p "$D/third_party"
    sed "$3" "../../$2" > "$D/ink/$2"
    if cmp -s "../../$2" "$D/ink/$2"; then echo "FAILED: nothing was broken: $1"; M=$((M + 1)); return; fi
    QUICK=1 sh "$D/ink/core/build.sh" mac "$D/bin" > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; tail -5 "$D/log"; M=$((M + 1)); return; }
    if python3 test/test_video.py "$D/bin" "$F" "$D/out" "$4" > "$D/log" 2>&1; then echo "FAILED: not noticed: $1"; M=$((M + 1)); else echo "noticed: $1"; fi
}
if [ "$1" != quick ]; then
    broken "it plays on under a sheet" core/film.c 's/ \&\& !k->sheet \&\& / \&\& /' away
    broken "nothing lies over the film" core/film.c 's/if (box_empty(box_cut(over, held(f))) && box_empty(box_cut(tip, held(f)))) return bits;/return bits;/' keys
    broken "turned the wrong way round" core/film.c 's/f->turned ? page\[(long)(f->wide - 1 - x)/f->turned ? page[(long)(x)/; s/int gx = turned ? f->wide - 1 - (y - b.y)/int gx = turned ? (y - b.y)/' away
    broken "he goes away and it plays on" apps/video/video.c 's/v->hide_at = 0, to(v, "pause");/v->hide_at = 0;/' away
    broken "any tap brings the buttons" apps/video/video.c 's/if (!v->controls \&\& near_edge(v, y)) {/if (!v->controls) {/' taps
    broken "Video believes the clock and not him" apps/video/video.c 's/ms >= v->length) v->wants = 0; if (was/ms >= v->length) v->wants = 0; if (runs) v->wants = 1; if (was/; s/^static void to(video \*v, const char \*words) { if (!strcmp(words, "pause")) ink_film_stands(v->a);/static void to(video *v, const char *words) {/' late
    broken "an old word of the clock sets a film going that he has stopped" core/film.c 's/ || (n > 8 \&\& d\[8\] != f->stops \&\& now < f->stopped + OLD_WORD_MS)//' late
    broken "buttons that came with a pause stay" apps/video/video.c 's/else if (v->paused_so) controls(v, 0);//' taps
    broken "a finger that holds the film changes nothing" apps/video/video.c 's/if (v->paces) {/if (0) {/' keys
    broken "Video does not say which film it was" apps/video/video.c 's/if (v->player \&\& v->id\[0\]) snprintf(kept/if (0) snprintf(kept/' away
    broken "the film from Files is forgotten" apps/video/video.c 's/if (ink_file_given(a, path, sizeof path)) {/if (0) {/' given
fi
A=0; B=0
for f in "$T/list" "$T/log"; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || l="1 checks, 1 failed"; A=$((A + ${l%% *})); B=$((B + $(echo "$l" | sed 's/.*, \([0-9]*\) failed.*/\1/'))); done
echo "$((A + N)) checks, $((B + M)) failed"
[ $((B + M)) = 0 ]
