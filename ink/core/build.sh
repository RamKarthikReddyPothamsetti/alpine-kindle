#!/bin/sh
# Builds Ink, its stand-in for the Mac, the starter, the example app and the test apps into a folder.
#   ./build.sh mac FOLDER       with address and undefined-behaviour checks
#   ./build.sh kindle FOLDER    static 32-bit ARM (and the real Ink, which the Mac cannot build)
set -e
cd "$(dirname "$0")"
OUT=${2:?where to}
mkdir -p "$OUT"
KIT=$(ls ../kit/*.c)
GLASS="../glass/glass.c ../glass/glass_rules.c ../glass/glass_send.c ../glass/glass_dots.c ../glass/glass_jobs.c ../glass/glass_film.c"
W="-std=c11 -D_GNU_SOURCE= -Wall -Wextra -Werror -I../app -I../kit"
CORE="ink.c apps.c ring.c film.c half.c near.c mouse.c power.c zoom.c view.c turn.c look.c roll.c ask.c panel.c typing.c share.c sonnet.c sight.c ../png/png.c ../line/line.c ../line/keep.c ../text/text.c ../text/draw.c ../text/talk.c $(ls ../keys/*.c) ../app/wire.c $GLASS ../touch/touch.c $KIT"
APP="../app/app.c ../app/wire.c $KIT -lm"
case "$1" in
mac) CC="cc $W -g -O1"; [ "$QUICK" ] || CC="$CC -fsanitize=address,undefined -fno-sanitize-recover=all" ;; # QUICK: for test.sh
kindle)
    T=$(cd ../../tools && pwd)
    export ZIG_GLOBAL_CACHE_DIR="$T/zig-cache" ZIG_LOCAL_CACHE_DIR="$T/zig-cache"
    zig() { "$T/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s "$@"; }
    CC="zig $W" ;;
*) echo "usage: ./build.sh mac|kindle FOLDER" >&2; exit 2 ;;
esac
# Four at a time; if one does not build, the whole does not. ONLY="home books": only these programs.
BAD=$(mktemp -u)
wanted() { [ -z "$ONLY" ] || case " $ONLY " in *" $1 "*) ;; *) return 1 ;; esac; }
go() {
    for word in "$@"; do [ "$before" != -o ] || into=${word##*/}; before=$word; done
    wanted "${into%%-*}" || return 0
    while [ "$(jobs -r | wc -l)" -ge 4 ]; do sleep .1; done
    ("$@" || : > "$BAD") &
}
go $CC -o "$OUT/sim" sim.c power_pretend.c $CORE -lm
go $CC -o "$OUT/starter" starter.c
[ "$1" = mac ] || install -m 755 begin address "$OUT/"
go $CC -o "$OUT/list" ../app/example/list.c $APP
go $CC -o "$OUT/start" ../apps/start.c $APP
[ ! -f ../apps/notes/notes.c ] || go $CC -o "$OUT/notes" ../apps/notes/*.c ../text/text.c ../text/draw.c ../text/note.c $APP
[ ! -f ../apps/files/files.c ] || [ ! -f ../../third_party/puff/puff.c ] || go $CC -o "$OUT/files" ../apps/files/*.c ../../third_party/puff/puff.c ../text/text.c $APP # Files; its pictures are inflated by third_party/puff
B=../apps/books; P=../../third_party/puff/puff.c # Books: its other half, MuPDF, is the program `mutool`; books.js tells it what to do. The trash is that of Notes
[ ! -f $B/books.c ] || [ ! -f $P ] || { go $CC -o "$OUT/books" $B/*.c $P ../apps/notes/files.c ../text/text.c ../text/note.c $APP; cp $B/render.js "$OUT/books.js"; }
S=../apps/sketch; [ ! -f $S/sketch.c ] || go $CC -o "$OUT/sketch" $S/*.c ../apps/notes/files.c ../text/text.c ../text/note.c ../png/png.c $APP # Sketch: the trash is that of Notes, its pictures are PNG
B=../apps/web; [ ! -f $B/web.c ] || go $CC -o "$OUT/web" $B/*.c ../text/text.c $APP
[ ! -f ../apps/sonnet/sonnet.c ] || go $CC -o "$OUT/sonnet" ../apps/sonnet/*.c ../crab/crab.c ../text/text.c ../text/draw.c ../text/talk.c $APP # Sonnet
[ ! -f ../apps/sonnet/test/home.c ] || go $CC -o "$OUT/sonnet-home" ../apps/sonnet/test/home.c $APP # a Home for its tests
H=../apps/home
if [ -f ../../desk/pen.h ]; then # Home still draws with the pen of today; a copy of ink/ alone (test.sh) does without
    go $CC -o "$OUT/home" $H/home.c $H/house.c $H/words.c $H/facts.c $APP
    sh $H/home.sh && cp $H/build/home.bin $H/build/home-wide.bin "$OUT/" # its drawings lie beside it
fi
[ ! -f ../apps/illusions/illusions.c ] || go $CC -o "$OUT/illusions" ../apps/illusions/illusions.c ../apps/illusions/art.c $APP # Illusions: the pictures are rules
Ch=../apps/chess; if [ -f $Ch/chess.c ] && wanted chess; then # Chess; its nets and its engine are made once, by chess/get.sh. The net is reckoned in quick, rough numbers: only that file
    ONLY= go $CC -ffast-math -c $Ch/people.c -o "$OUT/chess-people.o"; wait
    go $CC -o "$OUT/chess" $Ch/chess.c $Ch/look.c $Ch/rules.c $Ch/kept.c $Ch/fish.c "$OUT/chess-people.o" $APP
fi
[ ! -f ../apps/games/games.c ] || go $CC -I../apps/chess -I../apps/play -o "$OUT/games" ../apps/games/games.c $Ch/look.c $Ch/rules.c $Ch/kept.c $APP # Games: what there is to play
for g in cows boxes barrier ludo tictac; do [ ! -f ../apps/play/$g.c ] || go $CC -I../apps/play -o "$OUT/$g" ../apps/play/$g.c ../apps/play/table.c $APP; done # the games for two, against the Kindle too
[ ! -f ../apps/clock/clock.c ] || go $CC -o "$OUT/clock" ../apps/clock/clock.c ../apps/clock/rules.c ../crab/crab.c $APP # Clock: the rules of alarms and the page
[ ! -f ../apps/clock/test/home.c ] || go $CC -o "$OUT/clock-home" ../apps/clock/test/home.c $APP # a Home for its tests
Wi=../apps/wifi; if [ "$1" = mac ]; then DHCP=pretend; else DHCP=kindle; fi # Wi-Fi: the Mac gets a pretend address client
[ ! -f $Wi/wifi.c ] || go $CC -I../text -o "$OUT/wifi" $Wi/wifi.c $Wi/draw.c $Wi/rules.c $Wi/wpa.c $Wi/join.c $Wi/campus.c $Wi/store.c $Wi/dhcp_$DHCP.c ../text/text.c $APP
[ ! -d $Wi/login ] || { mkdir -p "$OUT/login" && cp $Wi/login/login.py $Wi/login/net.py $Wi/login/page.py $Wi/login/link.py "$OUT/login/"; } # the login service is Python 3: it is copied, not built
[ ! -f $Wi/test/home.c ] || go $CC -o "$OUT/wifi-home" $Wi/test/home.c $APP # a Home for its tests
[ ! -f ../apps/video/video.c ] || go $CC -o "$OUT/video" ../apps/video/video.c $APP # Video: the pictures come from host/film
S=../apps/settings; if [ "$1" = mac ]; then W2=$S/world_pretend.c; else W2=$S/world_kindle.c; fi; go $CC -o "$OUT/settings" $S/settings.c $W2 $APP # Settings: the Mac gets a made-up Kindle
V=../apps/terminal; VT=$V/third/libvterm
if [ -f $V/terminal.c ] && { wanted terminal || wanted shells; }; then # the Terminal, and the keeper of its shells. libvterm is somebody else's: it is built by itself, without our warnings
    for f in $VT/src/*.c; do ONLY= go $CC -w -I$VT/include -c "$f" -o "$OUT/vterm-$(basename "$f" .c).o"; done; wait
    go $CC -I$VT/include -o "$OUT/shells" $V/shells.c $V/vt.c $V/world.c ../app/wire.c "$OUT"/vterm-*.o
    go $CC -o "$OUT/terminal" $V/terminal.c $V/draw.c ../text/text.c $APP
fi
go $CC -o "$OUT/nasty" test/nasty.c $APP
go $CC -o "$OUT/roll_test" test/roll_test.c roll.c -lm
go $CC -o "$OUT/power_test" test/power_test.c power_pretend.c $CORE -lm
go $CC -I../glass -o "$OUT/leave_test" test/leave_test.c ../glass/glass_sim.c power_pretend.c $CORE -lm
go $CC -I../glass -o "$OUT/mouse_test" test/mouse_test.c ../glass/glass_sim.c power_pretend.c $CORE -lm
go $CC -o "$OUT/bench" test/bench.c film.c half.c near.c mouse.c ${GLASS#* } zoom.c view.c turn.c look.c roll.c ../png/png.c ../app/wire.c $KIT -lm
[ "$1" = mac ] || go $CC -o "$OUT/last" ../last/last.c ${GLASS} ../glass/glass_fb.c -lm # the last screen before a restart or a shutdown; its pictures: last/last.sh
[ "$1" = mac ] || go $CC -o "$OUT/ink" kindle.c world.c power_kindle.c $CORE ../glass/glass_fb.c ../touch/touch_dev.c -lm
wait
rm -f "$OUT"/vterm-*.o "$OUT"/chess-people.o
[ ! -e "$BAD" ] || { rm -f "$BAD"; exit 1; }
