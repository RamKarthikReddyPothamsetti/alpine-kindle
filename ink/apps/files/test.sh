#!/bin/sh
# Files: the rules of the drive without Ink (test/rules.c), then the real program in the real Ink on a pretend screen (test/test_files.py), then broken copies, to prove that the tests notice.
# Last line: "N checks, M failed". Made-up drives in temporary folders; nothing outside them is touched.
#   ./test.sh                  all of it
#   ./test.sh kindle           times on the Kindle: a program in /tmp there that only computes, on made-up files in /tmp
#   python3 test/test_files.py FOLDER pictures PICTURES [scenes]    pictures of every page, light and dark, to look at (FOLDER: where the programs were built)
cd "$(dirname "$0")" || exit 2
. ../../turns.sh
F="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../../app -I../../kit -g"
SAFE="-fsanitize=address,undefined -fno-sanitize-recover=all"
PUFF=../../../third_party/puff/puff.c
KIT=$(ls ../../kit/*.c)
if [ "$1" = kindle ]; then
    Z=../../../tools/zig-aarch64-macos-0.17.1; O=$(mktemp -d) && trap 'rm -rf "$O"' EXIT
    ZIG_GLOBAL_CACHE_DIR="$Z/../zig-cache" ZIG_LOCAL_CACHE_DIR="$Z/../zig-cache" "$Z/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s -D_GNU_SOURCE= -I../../kit -o "$O/files-bench" test/bench.c fsys.c $KIT -lm || exit 1
    ssh kindle-usb 'cat > /tmp/files-bench && chmod +x /tmp/files-bench && /tmp/files-bench; rm -rf /tmp/files-bench' < "$O/files-bench"
    exit
fi
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
sh ../../core/build.sh mac "$T/bin" > "$T/log" 2>&1
[ -x "$T/bin/sim" ] && [ -x "$T/bin/files" ] && [ -x "$T/bin/start" ] && [ -x "$T/bin/list" ] || { cat "$T/log"; echo "1 checks, 1 failed"; exit 1; }
cc $F $SAFE -o "$T/rules" test/rules.c fsys.c picture.c $PUFF $KIT -lm || { echo "1 checks, 1 failed"; exit 1; }
Z=../../../tools/zig-aarch64-macos-0.17.1/zig # the program of the Kindle must at least build for it
if [ -x "$Z" ]; then ZIG_GLOBAL_CACHE_DIR="$T/zc" ZIG_LOCAL_CACHE_DIR="$T/zc" "$Z" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static $F -o "$T/kindle-files" *.c $PUFF ../../text/text.c ../../app/app.c ../../app/wire.c $KIT -lm || { echo "1 checks, 1 failed"; exit 1; }; fi
"$T/rules" > "$T/1" 2>&1 &
python3 test/test_files.py "$T/bin" > "$T/2" 2>&1 &
sh ../turned/check.sh files > "$T/3" 2>&1 &
N=0
broken_rules() { # what is broken, the file, the sed command
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/test" && cp ./*.c ./*.h "$D/" && cp test/rules.c "$D/test/"
        sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cc -std=c11 -D_GNU_SOURCE= -w -g -O1 -I../../app -I../../kit -o "$D/rules" "$D/test/rules.c" "$D/fsys.c" "$D/picture.c" $PUFF $KIT -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        "$D/rules" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
broken_app() { # what is broken, the file, the sed command, the test that must notice
    N=$((N + 1))
    turn; (
        D="$T/b$N"; mkdir -p "$D/ink/apps/files" "$D/bin" && cp ./*.c ./*.h "$D/ink/apps/files/" && cp ../../box.h "$D/ink/" && cp -R ../../text ../../app ../../kit "$D/ink/" && ln -s "$T"/bin/* "$D/bin/" && rm "$D/bin/files"
        sed "$3" "$2" > "$D/ink/apps/files/$2"
        if cmp -s "$2" "$D/ink/apps/files/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        cc -std=c11 -D_GNU_SOURCE= -w -O1 -I"$D/ink/app" -I"$D/ink/kit" -o "$D/bin/files" "$D"/ink/apps/files/*.c $PUFF "$D/ink/text/text.c" "$D/ink/app/app.c" "$D/ink/app/wire.c" "$D"/ink/kit/*.c -lm > "$D/log" 2>&1 || { echo "FAILED: does not build: $1"; exit; }
        python3 test/test_files.py "$D/bin" "$4" > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
}
wait # the two runs first: the broken ones need the processor for their own timing
broken_rules "a taken name is written over" fsys.c 's/if (!taken(dir, wanted, own, self))/if (1)/'
broken_rules "a link is followed" fsys.c 's/if (lstat(at, &st) || S_ISLNK(st.st_mode)) return 0;/if (lstat(at, \&st)) return 0;/'
broken_rules "the system's things can be changed" fsys.c 's/return fs_locked(f, dir, name) || tree_locked(f, at, 0) ? FS_LOCKED : FS_OK;/return FS_OK;/'
broken_rules "a folder with a key in it can be changed" fsys.c 's/ || tree_locked(f, at, 0) ? FS_LOCKED/ ? FS_LOCKED/'
broken_rules "deleted for good" fsys.c 's/if (rename(from, to)) ids\[i\]\[0\] = 0; else moved++;/if (unlink(from)) ids[i][0] = 0; else moved++;/'
broken_rules "emptying the trash follows a link" fsys.c 's/if (lstat(path, &st)) return errno == ENOENT/if (stat(path, \&st)) return errno == ENOENT/'
broken_rules "put back writes over" fsys.c 's/if (!free_name(where, name, S_ISDIR(st.st_mode), 0, 0, out)) return 0;/snprintf(out, FS_NAME, "%s", name);/'
broken_rules "a folder goes into itself" fsys.c 's/if (under(to_dir, a)) return FS_ELSEWHERE;//'
broken_rules "hidden things show" fsys.c 's/ || hidden(name) || strlen/ || strlen/'
broken_rules "folders do not come first" fsys.c 's/return x->kind == KIND_FOLDER ? -1 : 1;/return x->kind == KIND_FOLDER ? 1 : -1;/'
broken_rules "a name with a slash is good" fsys.c 's/strchr("\/\\\\:\*?\\"<>|", \*c)/strchr("\\\\:*?\\"<>|", *c)/'
broken_rules "a full drive keeps him from deleting" fsys.c 's/else if (strlen(names\[i\]) < FS_ID \&\&/else if (0 \&\&/'
broken_rules "an interlaced picture is guessed" picture.c 's/!w || !h || interlaced ||/!w || !h ||/'
broken_app "delete without asking" files.c 's/else if (act == ACT_DELETE) ask_open(n, ASK_DELETE, row_thing(n, row), row);/else if (act == ACT_DELETE) delete_do(n, row);/' delete
broken_app "undo brings nothing back" files.c 's/fs_trash_back(&n->fs, ids, n->undone_n, &elsewhere)/(elsewhere = 0)/' delete
broken_app "emptying the trash without asking" files.c 's/else ask_open(n, ASK_EMPTY, header_thing(n, 3), -1);/else empty_trash(n);/' delete
broken_app "back from a folder forgets the row" files.c 's/place = i > 0 ? (i - 1) \* KIT.row_two : 0;/place = 0;/' place
broken_app "a key is opened" files.c 's/else if (fs_secret(it->name)) tell(/else if (0) tell(/' open
broken_app "new files are not noticed" files.c 's/if (n->page == LIST \&\& fs_stamp(n->dir) != n->stamp) list_show/if (0) list_show/' arrive
broken_app "the list moves while he chooses" files.c 's/if (n->over || n->choosing || n->swiped >= 0) return;/if (n->over || n->swiped >= 0) return;/' arrive
broken_app "a folder is shared without a word" files.c 's/if (folders) tell(n, "Only files can be shared, not folders.");/if (0) tell(n, "");/' share
broken_app "a swiped system folder shows Delete" draw.c 's/(it->locked ? 1 : 2)/2/' protected
broken_app "a picture is not fitted" picture.c 's/wide ? (int)((long long)h \* on->w \/ w) : on->h;/wide ? h : on->h;/' picture
broken_app "only what fits on the page is sent" files.c 's/.text_n = (int)got/.text_n = got < READ_MOST ? (int)got : READ_MOST/' send
wait
cat "$T"/broken*
cat "$T/1" "$T/2" "$T/3" | grep -v '^[0-9]* checks, ' | head -30
C=0; M=0
for f in "$T/1" "$T/2" "$T/3"; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || { C=$((C + 1)); M=$((M + 1)); continue; }; C=$((C + ${l%% *})); M=$((M + $(echo "$l" | sed 's/.*, \([0-9]*\) failed/\1/'))); done
M=$((M + $(cat "$T"/broken* | grep -c '^FAILED')))
C=$((C + N))
echo "$C checks, $M failed"
[ "$M" = 0 ]
