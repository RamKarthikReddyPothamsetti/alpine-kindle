#!/bin/sh
# Sketch: the pen and the steps back (test/canvas_test.c), its files (test/store_test.c, test/store_kill.py), then the whole app in the real Ink on a pretend screen
# (test/test_sketch.py), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
QUICK=1 sh ../../core/build.sh mac "$T/bin" > "$T/build.log" 2>&1 || { cat "$T/build.log"; echo "1 checks, 1 failed"; exit 1; }
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -g -I. -I../../app -I../../kit"
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
KIT=$(ls ../../kit/*.c)
APP="*.c ../notes/files.c ../../text/text.c ../../text/note.c ../../png/png.c ../../app/app.c ../../app/wire.c $KIT -lm"
{
    cc $W $SAFE -o "$T/bin/sketch" $APP &
    cc $W $SAFE -o "$T/canvas_test" test/canvas_test.c canvas.c $KIT -lm &
    cc $W $SAFE -o "$T/store_test" test/store_test.c store.c canvas.c $KIT -lm &
    cc $W -O2 -o "$T/store_fast" test/store_test.c store.c canvas.c $KIT -lm &
    cc $W -o "$T/bin/home" test/home.c ../../app/app.c ../../app/wire.c $KIT -lm &
    wait
} > "$T/cc.log" 2>&1
[ -x "$T/bin/sketch" ] && [ -x "$T/canvas_test" ] && [ -x "$T/store_test" ] && [ -x "$T/store_fast" ] && [ -x "$T/bin/home" ] || { cat "$T/cc.log"; echo "1 checks, 1 failed"; exit 1; }
export INK_FONTS="$(cd ../../../third_party/inkwell-1.2.0/fonts && pwd)" BASE_FOLDER="$T/base"
mkdir "$T/base"
python3 test/test_sketch.py "$T/bin" none > /dev/null 2>&1 # the two pages of a new drawing, for all
"$T/canvas_test" > "$T/c1" 2>&1 &
"$T/store_test" > "$T/c2" 2>&1 &
python3 test/store_kill.py "$T/store_fast" > "$T/c3" 2>&1 &
python3 test/test_sketch.py "$T/bin" soak,new,cancel,tools,tap_moves > "$T/a1" 2>&1 &
python3 test/test_sketch.py "$T/bin" kill,disk,dark,squares,list > "$T/a2" 2>&1 &
python3 test/test_sketch.py "$T/bin" import,trash_share,place,draw,nowhere,sleep,spare > "$T/a3" 2>&1 &
python3 test/test_sketch.py "$T/bin" turned,turned_undo > "$T/a4" 2>&1 &
sh ../turned/check.sh sketch > "$T/a5" 2>&1 &
N=0; HERE=$(pwd)
broken() { # what is broken, the file, the sed command, who must notice: a test of the app (its name), canvas, store or kill
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/ink/apps/notes" "$D/bin" && cp -R . "$D/ink/apps/sketch" && cp ../notes/*.c ../notes/*.h "$D/ink/apps/notes/" && cp ../../box.h "$D/ink/" && cp -R ../../text ../../app ../../kit ../../png "$D/ink/" && cp "$T"/bin/* "$D/bin/" 2> /dev/null
        cd "$D/ink/apps/sketch" || exit
        sed "$3" "$2" > "$2.new" && mv "$2.new" "$2"
        if cmp -s "$2" "$HERE/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        case "$4" in
        canvas) cc $W -w -O1 -o "$D/t" test/canvas_test.c canvas.c $KIT -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
                "$D/t" > "$D/log" 2>&1 ;;
        store) cc $W -w -O1 -o "$D/t" test/store_test.c store.c canvas.c $KIT -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
                "$D/t" > "$D/log" 2>&1 ;;
        kill) cc $W -w -O2 -o "$D/t" test/store_test.c store.c canvas.c $KIT -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
                python3 test/store_kill.py "$D/t" > "$D/log" 2>&1 ;;
        *) cc $W -w -O1 -o "$D/bin/sketch" $APP > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
                python3 test/test_sketch.py "$D/bin" "$4" > "$D/log" 2>&1 ;;
        esac && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken "taking a step back puts the new dots in" canvas.c 's/unpack(p + 6 + (newer ? old : 0), newer ? n : old/unpack(p + 6 + (newer ? old : 0), newer ? old : n/' canvas
broken "a line that is cancelled stays" canvas.c 's/        unpack(c->pend + at + 4, old, tile_at(c, t), b.w, b.h, CANVAS_W);/        (void)b;/' canvas
broken "the pen is too wide" canvas.c 's/{1.5f, 3.5f, 8, 24}/{1.5f, 4.5f, 8, 24}/' canvas
broken "only 30 steps are kept" canvas.c 's/RECS = 600/RECS = 30/' canvas
broken "white on black lays itself over the squares" canvas.c 's/if (ink > to\[x\]) to\[x\] = ink;/to[x] = ink;/' dark
broken "a file is written in place, not beside" store.c 's|"%s/.%s.part", dir, file|"%s/%s", dir, file|' kill
broken "the check number is not looked at" store.c 's/check(s->work, from + length) != get32(s->work + from + length)/0/' store
broken "a failed write leaves its half file" store.c 's/if (why) { unlink(tmp); return why; }/if (why) return why;/' store
broken "the old Sketch palette is read wrong" store.c 's/pal\[4 \* i\] + 150 \* pal\[4 \* i + 1\] + 77 \* pal\[4 \* i + 2\]/pal[4 * i + 3] + 150 * pal[4 * i + 3] + 77 * pal[4 * i + 3]/' import
broken "it saves only when he leaves" sketch.c 's/now + SAVE_MS/now + 600000/' draw
broken "a thumb at the side draws" sketch.c 's/ || thumb(n, n->down_x);/;/' draw
broken "a button that is pressed with a moving finger is no tap" sketch.c 's/if (m->kind == WIRE_DRAG_END \&\& hypot(m->at.w, m->at.h) < TAP_DOTS) tapped(a, n->down_x, n->down_y, -1);//' tap_moves
broken "a second finger does not cancel the line" sketch.c 's/else if (m->kind == WIRE_CANCEL \&\& n->pen)/else if (m->kind == WIRE_CANCEL \&\& n->pen \&\& 0)/' cancel
broken "Remove does not ask" sketch.c 's/if (row >= 0 \&\& which) {.*return; }/if (row >= 0 \&\& which) { menu_away(n), remove_row(n, row); return; }/' trash_share
broken "the copy that waits is not looked at" sketch.c 's/int kept = spare_load(n, file, \&it)/int kept = 0/' spare
broken "Remove deletes for good" sketch.c 's|int gone = trash_put(n->trash, n->dir, (const char \*const\[\]){name}, 1);|char at[400]; snprintf(at, sizeof at, "%s/%s", n->dir, name); int gone = !unlink(at);|' trash_share
broken "he leaves although nothing is safe" sketch.c 's/if (!save(n)) { alarm_set(n); return 0; }/save(n);/' nowhere
broken "no copy when the drive is full" files.c 's/if (store_save(&n->st, dir, n->file, canvas_dots(n->c), n->time, n->flags)) return 0;/return 0;/' disk
broken "the picture to share is cut" files.c 's/CANVAS_W, CANVAS_H, CANVAS_W)/CANVAS_W, CANVAS_H - 1, CANVAS_W)/' trash_share
broken "on a turned page lines lie beside the finger" sketch.c 's/n->last_x = m->at.x - at.x/n->last_x = m->at.x/' turned
broken "the squares move under the drawing" sketch.h 's/LOWER = 8 \* 48/LOWER = 376/' turned
broken "Undo at the other end is not seen" sketch.c 's/if (box_empty(on_page(n, b))) other_end(n);//' turned_undo
wait
cat "$T/c1" "$T/c2" "$T/c3" "$T/a1" "$T/a2" "$T/a3" "$T/a4" "$T/a5" | grep -E 'FAILED|checks,|Error|Traceback' | grep -v '^noticed'
TOTAL=0; BAD=0
for f in "$T/c1" "$T/c2" "$T/c3" "$T/a1" "$T/a2" "$T/a3" "$T/a4" "$T/a5"; do
    set -- $(grep -E '^[0-9]+ checks, [0-9]+ failed' "$f" | tail -1)
    [ -n "$1" ] || { echo "FAILED: no result in $f"; tail -5 "$f"; TOTAL=$((TOTAL + 1)); BAD=$((BAD + 1)); continue; }
    TOTAL=$((TOTAL + $1)); BAD=$((BAD + $3))
done
cat "$T"/broken*
B=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$((TOTAL + N)) checks, $((BAD + B)) failed"
[ $((BAD + B)) = 0 ]
