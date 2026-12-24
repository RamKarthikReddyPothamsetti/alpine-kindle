#!/bin/sh
# Notes: the real program in the real Ink on a pretend screen (test/test_notes.py), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
# Made-up notes in temporary folders; one of them is a small FAT drive that is full.
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
sh ../../core/build.sh mac "$T/bin" > "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -I../../app -I../../kit"
N=0
broken() { # what is broken, the file, the sed command, the test that must notice
    N=$((N + 1))
    turn; (
        D="$T/$N"; mkdir -p "$D/ink/apps/notes" "$D/bin" && cp ./*.c ./*.h "$D/ink/apps/notes/" && cp ../../box.h "$D/ink/" && cp -R ../../text ../../app ../../kit "$D/ink/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/notes"
        sed "$3" "$2" > "$D/ink/apps/notes/$2"
        if cmp -s "$2" "$D/ink/apps/notes/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cc $W -w -O1 -o "$D/bin/notes" "$D"/ink/apps/notes/*.c "$D/ink/text/text.c" "$D/ink/text/note.c" "$D/ink/text/draw.c" "$D/ink/app/app.c" "$D/ink/app/wire.c" "$D"/ink/kit/*.c -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        python3 test/test_notes.py "$D/bin" "$4" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
python3 test/test_notes.py "$T/bin" > "$T/all" 2>&1 &
sh ../turned/check.sh notes > "$T/turned" 2>&1 &
broken "it saves only when he pauses" notes.c 's/if (!n->unsaved || !n->save_at || n->save_at > at) n->save_at = at;/n->save_at = at;/' kill
broken "a tap on the empty header leaves the keys open" notes.c 's/\*free = (box){0, 0, ink_all(a).w, TOP}/*free = (box){0, 0, 0, 0}/' typing
broken "the row the cursor left is not painted" notes.c 's/from = from < n->cur_from ? from : n->cur_from, to = to > n->cur_to ? to : n->cur_to, //' typing
broken "deleted for good" files.c 's/gone += !rename(from, to);/gone += !unlink(from);/' list
broken "no copy when the drive is full" files.c 's/if (note_keep(/if (1 || note_keep(/' disk
broken "of several notes only the last is shared" notes.c 's/share_note(n, n->item\[i\].file, n->item\[i\].title, --more);/if (!--more) share_note(n, n->item[i].file, n->item[i].title, 0);/' share
broken "undo knows only the text" notes.c 's/if (!r || r->body != body) {/if (!r) {/' undo
broken "Ask only shares" outside.c 's/if (!asks) send/if (1) send/' ask
broken "Cmd+X only copies" notes.c 's/{"Cmd+x", CUT}/{"Cmd+x", COPY}/' computer_keys
broken "his place in the note is not kept" notes.c 's/n->on == \&n->body, n->body.cur, n->title.cur, n->keys/1, 0, 0, 0/' place
broken "he leaves although nothing is safe" notes.c 's/    return kept;/    return 1;/' nowhere
broken "somebody else changed it: not looked at" notes.c 's/(time == n->disk_time \&\& size == n->disk_size)) return;/1) return;/' other
broken "the note is sent without what he has not seen" outside.c 's/text_read(t, 0, t->len, b, t->len + 1) + 1/text_read(t, 0, to, b, t->len + 1) + 1/' send
wait
cat "$T/all" "$T/turned" "$T"/broken*
set -- $(tail -1 "$T/all") $(tail -1 "$T/turned")
B=$(cat "$T"/broken* | grep -vc '^noticed')
echo "$(($1 + $5 + N)) checks, $(($3 + $7 + B)) failed"
[ $(($3 + $7 + B)) = 0 ]
