#!/bin/sh
# Tests both ends on this machine, without a Kindle. ./test.sh: about a minute, the last line is "N checks, M failed".
# ./test.sh all: 1000 random runs, every place where a program can die, three networks, a long run, and broken copies that must be noticed (about 10 minutes).
cd "$(dirname "$0")" || exit 1
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1
W="-std=c11 -Wall -Wextra -Werror"
clang $W -O1 -g -DLINE_TEST -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/k" test/kindle_end.c line.c keep.c || exit 1
clang $W -O2 -o "$T/quick" test/kindle_end.c line.c keep.c || exit 1
N=0 F=0
count() { # adds up the last line of a log and shows the rest
    [ -n "$2" ] && echo "-- $2"
    grep -v '^ok ' "$1" | sed '$d'
    set -- $(tail -1 "$1")
    case "$2" in checks,) N=$((N + $1)) F=$((F + $3)) ;; *) echo "FAILED: it did not reach its end"; F=$((F + 1)) ;; esac
}
R=100 E=24 S=short
[ "$1" = all ] && R=1000 E=1 S=
python3 test/program.py "$T/k" "$T/p" > "$T/program" 2>&1 & A=$!
python3 test/wire.py "$T/k" "$T/i" > "$T/wire" 2>&1; count "$T/wire" "the Kindle's end against strangers"
python3 test/ways.py > "$T/ways" 2>&1; count "$T/ways" "one way silent, the next one wrong"
python3 test/run.py "$T/k" "$T/r" random $R > "$T/random" 2>&1; count "$T/random" "random breaks"
python3 test/run.py "$T/k" "$T/c" crash $E > "$T/crash" 2>&1; count "$T/crash" "an end at any step"
python3 test/pages.py "$T/pages" > "$T/page" 2>&1; count "$T/page" "a page he sent"
python3 test/run.py "$T/k" "$T/o" odd > "$T/odd" 2>&1; count "$T/odd" "a half file that somebody touched"
wait $A; count "$T/program" "the real program, as a Mac and as Linux"
python3 test/run.py "$T/quick" "$T/f" flow $S > "$T/flow" 2>&1; count "$T/flow" "a key beside a film"
if [ "$1" = all ]; then
    python3 test/run.py "$T/quick" "$T/l" long 120 > "$T/long" 2>&1; count "$T/long" "a long run"
    broken() { # what it breaks, files, sed command, test
        rm -rf "$T/m"; mkdir "$T/m"; cp -R ./*.c ./*.h ./*.py line test "$T/m/"; for f in $2; do sed "$3" "$f" > "$T/m/$f"; done; N=$((N + 1))
        if for f in $2; do cmp -s "$f" "$T/m/$f" && break; done; then echo "FAILED: nothing was broken: $1"; F=$((F + 1)); return; fi
        clang -std=c11 -w -O1 -g -DLINE_TEST -o "$T/m/k" "$T/m/test/kindle_end.c" "$T/m/line.c" "$T/m/keep.c"
        if [ "$4" = pages ]; then python3 "$T/m/test/pages.py" "$T/m/w"; else python3 "$T/m/test/run.py" "$T/m/k" "$T/m/w" $4; fi > "$T/m/log" 2>&1
        case "$(tail -1 "$T/m/log")" in *" 0 failed") echo "FAILED: not noticed: $1"; F=$((F + 1)) ;; *) echo "noticed: $1" ;; esac
    }
    echo "-- broken copies"
    broken "the Kindle forgets what is done" keep.c 's/if (is_done(k, c->id))/if (0)/' "crash 3"
    broken "it says DONE before the file has its name" keep.c 's/^    step(); if (fsync(c->fd)) {/    reply(k, i, c->id, SAFE); usleep(30000); step(); if (fsync(c->fd)) {/' "crash 1"
    broken "no note before the new name" keep.c "s/note(k, 'I', c->id, name);//" "crash 1"
    broken "nobody looks whether the beginning is the same" "keep.py keep.c" 's/ or o.crc != o.want: o.at/: o.at/; s/ || o->crc != o->want//; s/ and struct.unpack_from("<I", d, 8).0. == t.crc//; s/ \&\& get32(d + 8) == c->crc//' "odd"
    broken "the computer forgets what is done" keep.py 's/if t.id in self.done:/if 0:/' "crash 1"
    broken "no limit for what is under way" line.py 's/way + n > self.window if/False if/' "flow short"
    broken "a page is there twice after a crash" keep.py 's/^            if named in self.half.*/            continue/' pages
    broken "an old picture takes the clipboard" keep.py 's/self.into\[FILE\].age > OLD_CLIP or //' pages
    broken "half a file stays when the disk is full" keep.py 's/if os.path.lexists(new): os.unlink(new)/pass/' pages
    broken "words that come later are overtaken by a picture" keep.py 's/t.f.seek(0); self.shown(); /t.f.seek(0); /' pages
fi
echo "$N checks, $F failed"
[ "$F" = 0 ]
