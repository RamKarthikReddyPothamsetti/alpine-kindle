#!/bin/sh
# Books: the real program and the real MuPDF in the real Ink on a pretend screen (test/test_books.py), then broken copies, to prove that the tests notice. Last line: "N checks, M failed".
# Made-up books in temporary folders (test/files.py). It needs a `mutool` of the Mac: from the PATH, $MUTOOL, or built from the source of MuPDF 1.27 (make HAVE_X11=no HAVE_GLUT=no build/release/mutool).
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
sh ../../core/build.sh mac "$T/bin" > "$T/log" 2>&1 || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -I../../app -I../../kit"
A="../../../third_party/puff/puff.c ../notes/files.c ../../text/text.c ../../text/note.c ../../app/app.c ../../app/wire.c"
N=0
cc $W -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/dict" test/dict.c dict.c ../../../third_party/puff/puff.c && python3 -c 'import sys; sys.path.insert(0, "test"); import files; files.dictionary(sys.argv[1] + "/words/small")' "$T" && "$T/dict" "$T/words" > "$T/dictionary" 2>&1 || echo "FAILED: the dictionary" >> "$T/dictionary"
mkdir "$T/marks" && cc $W -g -O1 -fsanitize=address,undefined -fno-sanitize-recover=all -o "$T/keep" test/keep.c keep.c -lm && "$T/keep" "$T/marks" >> "$T/dictionary" 2>&1 || echo "FAILED: the file of a book" >> "$T/dictionary"
broken() { # what is broken, the file, the sed command, the test that must notice
    N=$((N + 1))
    turn; (
        D="$T/$N"; mkdir -p "$D/ink/apps" "$D/bin" "$D/third_party" && ln -s "$PWD/../../app" "$PWD/../../kit" "$PWD/../../text" "$PWD/../../box.h" "$D/ink/" && ln -s "$PWD/../notes" "$D/ink/apps/" && mkdir "$D/ink/apps/books" && cp ./*.c ./*.h render.js "$D/ink/apps/books/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/books" "$D/bin/books.js"
        ln -s "$PWD/../../../third_party/puff" "$D/third_party/"
        sed "$3" "$2" > "$D/ink/apps/books/$2"
        if cmp -s "$2" "$D/ink/apps/books/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cd "$D/ink/apps/books" && cp render.js "$D/bin/books.js" && cc $W -w -O1 -o "$D/bin/books" ./*.c $A ../../kit/*.c -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        cd "$OLDPWD" && python3 test/test_books.py "$D/bin" "$4" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
python3 test/test_books.py "$T/bin" > "$T/all" 2>&1 &
sh ../turned/check.sh books > "$T/turned" 2>&1 &
broken "every page is cut by itself" page.c 's/if (c->w > 0 \&\& same_size(p, c->w, c->h)) {/if (0) {/' cut
broken "a highlight is kept only in memory" books.c 's/if (what \& 2) save(n); else if/if/' marks
broken "a deleted book is gone for good" books.c 's/int gone = trash_put(.*;/int gone = !remove(path);/' delete
broken "the file does not remember that it lay sideways" books.c 's/n->k.h.look.turned = n->a->turned, //' turned
broken "what was removed comes back from the old Books" keep.c 's/long long seen = .*;/long long seen = -1;/' before
broken "no page is drawn ahead" page.c '/for (int i = 0; i < 2; i++) if (book_next(n, i/d' pages
broken "he leaves although his marks are not safe" books.c 's/if (!save(n) \&\& n->unsaved \& 2) return/if (!save(n) \&\& 0) return/' locked
broken "the grey does not follow his finger" books.c 's/if (r.b != old.b) part_new/if (0) part_new/' words
broken "a column is left after its first screen" page.c 's/for (float y = c.y0; many < PARTS; y += on) {/for (float y = c.y0; many < 1; y += on) {/' test_columns
broken "rows that came later are not painted" page.c 's/if (book_scrolls(n) \&\& !b->laid \&\& s->at.y < b->want_hi/if (0 \&\& s->at.y < b->want_hi/; s/STRIP_MS = 100/STRIP_MS = 0/' _scroll
broken "Ask only shares" books.c 's/if (what == DO_ASK) ink_ask(n->a, n->work, k);/if (what == DO_ASK) ink_share(n->a, n->work, k, 0);/' test_ask
broken "other letters lose his place" keep.c 's/if (!same) h->page = kept_page(h, h->share);/if (!same) h->page = 0;/' test_letters
broken "Back does not know where a link was" books.c 's/else if (n->where == READ \&\& n->wases) .*/else if (0) {}/' links
broken "of a long chapter only the beginning is sent" sends.c 's/n->sends.next = next;/n->sends.next = n->sends.to;/' test_send
broken "sections in a chapter are taken for chapters" sends.c 's/while (j < c->chapters \&\& .*) j++;/;/' test_send
wait
cat "$T/dictionary" "$T/all" "$T/turned" "$T"/broken*
set -- $(tail -1 "$T/all") $(tail -1 "$T/turned")
B=$(cat "$T/dictionary" "$T"/broken* | grep -c '^FAILED')
echo "$(($1 + $5 + N + 2)) checks, $(($3 + $7 + B)) failed"
[ $(($3 + $7 + B)) = 0 ]
