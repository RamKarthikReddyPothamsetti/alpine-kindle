#!/bin/sh
# Builds png.c with checks on the Mac, reads back what it writes, then breaks copies of it to prove that the test notices. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
W="-std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror"
O=$(mktemp -d) && trap 'rm -rf "$O"' EXIT
cc $W -g -fsanitize=address,undefined -fno-sanitize-recover=all -o "$O/t" test/test_png.c png.c || { echo "1 checks, 1 failed"; exit 1; }
cc $W -O2 -o "$O/fast" test/test_png.c png.c || { echo "1 checks, 1 failed"; exit 1; }
python3 test/test_png.py "$O/t" "$O/fast" > "$O/main" 2>&1; code=$?
grep -v '^[0-9]* checks, ' "$O/main"
line=$(grep '^[0-9]* checks, ' "$O/main" | tail -1)
N=0; BAD=0
broken() { # what is broken, the sed command
    N=$((N + 1)); mkdir "$O/b$N"; cp png.h "$O/b$N/"; mkdir "$O/b$N/test"; cp test/test_png.c "$O/b$N/test/"
    sed "$2" png.c > "$O/b$N/png.c"
    if cmp -s png.c "$O/b$N/png.c"; then echo "FAILED: nothing was broken: $1"; BAD=$((BAD + 1)); return; fi
    cc $W -o "$O/b$N/t" "$O/b$N/test/test_png.c" "$O/b$N/png.c" 2>/dev/null || { echo "FAILED: does not build: $1"; BAD=$((BAD + 1)); return; }
    if python3 test/test_png.py "$O/b$N/t" > /dev/null 2>&1; then echo "FAILED: not noticed: $1"; BAD=$((BAD + 1)); else echo "noticed: $1"; fi
}
broken "a match to the row above is one byte too far" 's/match(p, up, len)/match(p, up, len + 1)/'
broken "the crc table is wrong" 's/0xEDB88320u/0xEDB88321u/'
broken "the adler sum forgets the second part" 's/p->b = (p->b + p->a) % 65521;//'
broken "the 2-bit test lets 84 through" 's/if (v % 85)/if (v % 84)/'
broken "a failed write leaves the .part file" 's/remove(part); errno = e;/errno = e;/'
broken "a chunk is cut too late" 's/#define FLUSHAT 60000/#define FLUSHAT 70000/'
broken "a short row is not padded with zeros" 's/(x + i < w ? src\[x + i\] \/ div : 0)/(src[x + i] \/ div)/'
echo "$line" | grep -q ', 0 failed' && [ "$code" = 0 ] && [ "$BAD" = 0 ] && { echo "$line"; exit 0; }
echo "$line" | sed "s/ failed/ failed (code $code, $BAD rules not noticed)/"; exit 1
