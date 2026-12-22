#!/bin/sh
# Builds the kit on the Mac, checks its rules and its pictures, then breaks copies of it to prove that the tests notice. Last line: "N checks, M failed".
#   ./test.sh          all of it
#   ./test.sh keep     after a wanted change: look at the pictures in FOLDER (it says where), then this makes them the new ones, and kit.png
#   ./test.sh kindle   times on the Kindle: a program in /tmp there that only computes
cd "$(dirname "$0")" || exit 2
FONTS="$(cd ../.. && pwd)/third_party/inkwell-1.2.0/fonts"
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror"
if [ "$1" = kindle ]; then
    T=$(cd ../../tools && pwd) && O=$(mktemp -d) && trap 'rm -rf "$O"' EXIT
    export ZIG_GLOBAL_CACHE_DIR="$T/zig-cache" ZIG_LOCAL_CACHE_DIR="$T/zig-cache"
    "$T/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s $W -o "$O/kit-bench" test/bench.c ./*.c -lm || exit 1
    ssh kindle-usb 'cat > /tmp/kit-bench && chmod +x /tmp/kit-bench && /tmp/kit-bench /usr/share/fonts/inkwell; rm -f /tmp/kit-bench' < "$O/kit-bench"
    exit
fi
O=$(mktemp -d) && trap '[ "$1" = keep ] || rm -rf "$O"' EXIT
build() { # folder of the kit, where to
    (cd "$1" && C="cc $W -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all" && for t in kit_test shot; do $C "-DFONTS=\"$FONTS\"" -o "$2-$t" test/$t.c ./*.c -lm || exit 1; done)
}
pictures() { # program, where to: every part, a list, the panel over it, an empty page; by day and dark
    for l in 0 1; do for s in 0 1 2 3; do "$1" $l "$2-$l-$s.pgm" $s || return 1; done; done
}
build . "$O/kit" || { echo "1 checks, 1 failed"; exit 1; }
pictures "$O/kit-shot" "$O/pic" || { echo "1 checks, 1 failed"; exit 1; }
if [ "$1" = keep ]; then
    echo "the pictures are in $O"
    for l in 0 1; do for s in 0 1 2 3; do python3 test/pic.py keep "$O/pic-$l-$s.pgm" test/pic-$l-$s.png; done; done
    "$O/kit-shot" 2 "$O/pen.pgm" && python3 test/pic.py beside kit.png "$O/pic-0-0.pgm" "$O/pic-1-0.pgm" "$O/pen.pgm"
    exit
fi
"$O/kit-kit_test" > "$O/out" 2>&1
cat "$O/out"
set -- $(grep '^kit: ' "$O/out" | sed 's/kit: //') 
N=${1:-1} M=${3:-1}
for l in 0 1; do for s in 0 1 2 3; do
    N=$((N + 1)) D=$(python3 test/pic.py same "$O/pic-$l-$s.pgm" test/pic-$l-$s.png)
    [ "$D" -ge 0 ] && [ "$D" -lt 200 ] || { M=$((M + 1)); echo "FAILED: picture $l-$s: $D dots differ"; } # another compiler may round a dot at an edge
done; done
B=0
broken() { # what is broken, the file, the sed command
    B=$((B + 1))
    (
        D="$O/$B/a/ink"; mkdir -p "$D/kit" "$O/$B/a/apps" && cp ../box.h "$D/" && cp ../../apps/hand_pics.h "$O/$B/a/apps/" && cp -R ./*.c ./*.h test third "$D/kit/"
        sed "$3" "$2" > "$D/kit/$2"
        if cmp -s "$2" "$D/kit/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cc -std=c11 -D_GNU_SOURCE= -w -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all "-DFONTS=\"$FONTS\"" -o "$D/t" "$D/kit/test/kit_test.c" "$D"/kit/*.c -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        "$D/t" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$O/broken$B" &
}
broken "a line runs over the right edge of the clip" pen.c 's/if (b >= c.x + c.w) b = c.x + c.w - 1;//'
broken "the grain hangs on the clip, not on the paper" pen.c 's/kit_grain\[(j + k->from) \& 255\]/kit_grain[(j - c.y) \& 255]/'
broken "the squares do not move with the page" board.c 's/long row = y + from;/long row = y;/'
broken "chalk in the buttons" parts.c 's/\.button = 0/.button = 1/'
broken "the page behind shows through what is not available" pen.c 's/q\[i\] = look->inside; continue;/continue;/'
broken "the store grows over its own letters" type.c 's/^    while (it.many .*none begins before.*$//'
broken "a letter is drawn beyond the clip" type.c 's/y < Y + l->h \&\& y < c.y + c.h/y < Y + l->h/'
broken "text ends elsewhere than it is measured" type.c 's/        x += by, t = next/        x += p ? 0 : by, t = next/'
broken "a menu lies over its thing" parts.c 's/int y = below ? thing.y + thing.h + KIT.menu_away/int y = below ? thing.y + thing.h - 20/'
broken "a finger hits what is not available" parts.c 's/if (n < 0 || (n \&\& h->state\[n - 1\] == KIT_NOT)) return -1;/if (n < 0) return -1;/'
broken "the blur is too wide" blur.c 's/N = 5, PAD = 4, WHITE = 25/N = 5, PAD = 4, WHITE = 20/'
broken "the squares stay in the blur" blur.c 's/vbslq_u8(vtstq_u8(near, near), vld1q_u8(me + x), g)/vld1q_u8(me + x)/'
wait
cat "$O"/broken*
F=$(cat "$O"/broken* | grep -vc '^noticed')
echo "$((N + B)) checks, $((M + F)) failed"
[ $((M + F)) = 0 ]
