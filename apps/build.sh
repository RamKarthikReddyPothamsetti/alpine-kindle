#!/bin/sh
# Builds Inkwell's apps with our top bar and Control Panel (apps/SPEC.md). Copies upstream
# (third_party/inkwell-1.2.0) into build/, applies term-small's keyboard.patch and scroll.patch and our
# eink.patch, space.patch (the Terminal's 2D space-bar trackpad and the tap that opens and closes the keys, apps/SPEC-keys.md), session.patch and termkeys.patch (the Mac's keyboard, apps/SPEC-mackeys.md) there, and compiles. Never edits third_party/, term-small/ or desk/; touches nothing on the Kindle.
#   ./build.sh           out/term: the Terminal, static 32-bit ARM (same flags as term-small/build.sh)
#   ./build.sh sim       out/sim-probe and out/sim-term: the Mac stand-ins (address and undefined-behaviour checks on)
#   ./build.sh preview   out/preview-term.png and out/preview-term-panel.png, drawn by sim-term (needs ffmpeg)
#   ./build.sh app NAME     out/NAME: static 32-bit ARM for any app (default KEY_H=96, his pick of 20 Dec 2026; keyboard + eink + ports/NAME.patch)
#   ./build.sh simapp NAME  out/sim-NAME: Mac stand-in for any app (default KEY_H=96)
#   KEY_H=N ./build.sh ...   keys N px high (72..112, default 72 for term/sim/preview, 96 for app/simapp). With N other
#                        than 72, "preview" writes out/preview-keys-N.png (the Terminal with keys and bar) instead.
# The stand-ins and the preview read the shell's files from desk/out (made by desk/build.sh).
set -e
cd "$(dirname "$0")"
APPS=$(pwd)
ROOT=$(cd .. && pwd)
UP="$ROOT/third_party/inkwell-1.2.0"
ZIG="$ROOT/tools/zig-aarch64-macos-0.17.1/zig"
case "$1" in app|simapp) DEF_KEY_H=96 ;; *) DEF_KEY_H=72 ;; esac
KEY_H=${KEY_H:-$DEF_KEY_H}
case "$KEY_H" in *[!0-9]*|'') KEY_H=0 ;; esac
[ "$KEY_H" -ge 72 ] && [ "$KEY_H" -le 112 ] || { echo "KEY_H must be a whole number from 72 to 112" >&2; exit 2; }
export ZIG_GLOBAL_CACHE_DIR="$ROOT/tools/zig-cache" ZIG_LOCAL_CACHE_DIR="$ROOT/tools/zig-cache"

apply_key_h() { # $1: build dir
    [ "$KEY_H" = 72 ] && return 0
    # term-small's keyboard.patch makes keys 72 px with 6 px gaps and a 64 px extra-keys row (Inkwell: 112, 10, 90).
    # Other heights: gap and extra row on the straight line between those two builds, rounded. Letters keep their size.
    gap=$((6 + ((KEY_H - 72) * 4 + 20) / 40)) extra=$((64 + ((KEY_H - 72) * 26 + 20) / 40))
    sed -i '' -e "s/^#define KB_KEY_H 72\$/#define KB_KEY_H $KEY_H/" -e "s/^#define KB_GAP 6\$/#define KB_GAP $gap/" "$1/src/ui/ui.h"
    sed -i '' -e "s/^#define EXTRA_H 64\$/#define EXTRA_H $extra/" "$1/src/ui/term.c"
    grep -q "^#define KB_KEY_H $KEY_H\$" "$1/src/ui/ui.h" && grep -q "^#define KB_GAP $gap\$" "$1/src/ui/ui.h" \
        && grep -q "^#define EXTRA_H $extra\$" "$1/src/ui/term.c" || { echo "KEY_H: the keyboard's lines were not found" >&2; exit 1; }
}

apply_idle() { # $1: build dir. Sleep after 5 minutes (his, 25 Dec 2026; Inkwell: 15), and never on the charger, where the kernel refuses to sleep
    e="$1/src/ui/eink.h"
    sed -i '' -e 's/^#define IDLE_SECS (15 \* 60)$/#define IDLE_SECS (5 * 60)/' \
        -e 's/^static void idle_check(void) {$/static int idle_held(void) { FILE *f = fopen("\/sys\/class\/power_supply\/max77696-charger\/online", "re"); int c = f ? fgetc(f) : 0; if (f) fclose(f); return c == 49; } \/* 49: the digit 1 *\/\
&/' -e 's/>= IDLE_SECS) { idle_hook(); idle_touch(); }/>= IDLE_SECS) { if (!idle_held()) idle_hook(); idle_touch(); }/' "$e"
    grep -q '^#define IDLE_SECS (5 \* 60)$' "$e" && grep -q '^static int idle_held' "$e" && grep -q 'if (!idle_held()) idle_hook' "$e" || { echo "IDLE: the lines were not found" >&2; exit 1; }
}

if [ "$1" = app ] || [ "$1" = simapp ]; then
    NAME=$2
    case "$NAME" in ''|*/*|*..*) echo "usage: ./build.sh $1 NAME" >&2; exit 2 ;; esac
    B="build/$1-$NAME"
    rm -rf "$B"
    mkdir -p "$B" out
    cp -R "$UP/src" "$UP/third_party" "$B/"
    (cd "$B" && patch -p1 -s -N < "$ROOT/term-small/keyboard.patch" && patch -p1 -s -N < "$APPS/eink.patch" && patch -p1 -s -N < "$APPS/keys.patch")
    if [ -f "$APPS/ports/$NAME.patch" ]; then
        (cd "$B" && patch -p1 -s -N < "$APPS/ports/$NAME.patch")
    fi
    [ "$HAND" = 0 ] || (cd "$B" && patch -p1 -s -N < "$APPS/hand.patch") # the drawn look (hand.h, handui.h); HAND=0: Inkwell's old one, to compare
    apply_key_h "$B"
    apply_idle "$B"
    if [ ! -f "$B/src/ui/$NAME.c" ] && [ -f "$APPS/$NAME/$NAME.c" ]; then
        cp "$APPS/$NAME/$NAME.c" "$B/src/ui/$NAME.c"
    fi
    [ -f "$B/src/ui/$NAME.c" ] || { echo "unknown app: $NAME" >&2; exit 2; }
    INC="-I. -I../desk -Ibooks -I$B/src/ui -I$B/third_party/stb"
    KEYS="" # an app with an inkkeys.c has InkOS's keyboard and Control Panel (inkpanel.c) instead of Inkwell's: InkOS's own files, as they are
    [ ! -f "$NAME/inkkeys.c" ] || KEYS="-D_GNU_SOURCE= -I../ink/kit $NAME/inkkeys.c $NAME/inkpanel.c $NAME/inkwords.c ../ink/text/text.c ../ink/core/turn.c ../ink/core/panel.c ../ink/core/ask.c ../ink/touch/touch.c $(ls ../ink/keys/*.c ../ink/kit/*.c | tr '\n' ' ')"
    [ -z "$KEYS" ] || [ "$1" != app ] || KEYS="$KEYS ../ink/core/world.c" # the Kindle's own light and Wi-Fi
    if [ "$1" = app ]; then
        "$ZIG" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s -Wall -Wno-unused-function \
            $INC -o "out/$NAME" "$B/src/ui/$NAME.c" $KEYS -lm
        ls -l "out/$NAME"
    else
        cc -std=gnu11 -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Wno-unused-function \
            -DINK_SIM_FONT_DIR="\"$UP/fonts\"" -DINK_APP="\"$NAME.c\"" -DINK_APP_NAME="\"$NAME\"" \
            -Isim/shim $INC -o "out/sim-$NAME" sim/sim-app.c $KEYS -lm
        ls -l "out/sim-$NAME"
    fi
    exit 0
fi

rm -rf build/src build/third_party
mkdir -p build out
cp -R "$UP/src" "$UP/third_party" build/
(cd build && patch -p1 -s -N < "$ROOT/term-small/keyboard.patch" && patch -p1 -s -N < "$ROOT/term-small/scroll.patch" \
    && patch -p1 -s -N < "$APPS/eink.patch" && patch -p1 -s -N < "$APPS/space.patch" && patch -p1 -s -N < "$APPS/session.patch" \
    && patch -p1 -s -N < "$APPS/termkeys.patch" && { [ "$HAND" = 0 ] || { patch -p1 -s -N < "$APPS/hand.patch" && patch -p1 -s -N < "$APPS/term-hand.patch"; }; })
apply_key_h build
INC="-I. -I../desk -Ibuild/src/ui -Ibuild/third_party/stb" # inkshell.h, shell.h, upstream (relative: the path has spaces)

if [ -z "$1" ]; then
    # Same flags as Inkwell's tools/kcc build (-Wall, -Wno-unused-function, -s, static), with zig's musl.
    "$ZIG" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s -Wall -Wno-unused-function \
        $INC -o out/term build/src/ui/term.c
    ls -l out/term
    exit 0
fi

sim() { # $1: the stand-in's name, $2: where it goes (default out/$1)
    cc -std=gnu11 -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Wno-unused-function \
        -DINK_SIM_FONT_DIR="\"$UP/fonts\"" -Isim/shim $INC -o "${2:-out/$1}" "sim/$1.c" -lm
}
if [ "$1" = sim ]; then
    sim sim-probe
    sim sim-term
    ls -l out/sim-probe out/sim-term
    exit 0
fi

[ "$1" = preview ] || { echo "usage: ./build.sh [sim|preview|app NAME|simapp NAME]" >&2; exit 2; }
if [ "$KEY_H" != 72 ]; then
    # The same session as preview-term.png, with these keys. The stand-in goes to build/, so out/sim-term stays.
    sim sim-term build/sim-term-keys
    printf '%s\n' 'out ~ # uname -m' 'out armv7l' 'out ~ # ls /' 'out bin   dev  home  media  opt   root  sbin  sys  usr' \
        'out boot  etc  lib   mnt    proc  run   srv   tmp  var' 'wait 3000' "dump build/preview-keys-$KEY_H.pgm" |
        INK_SHELL_DIR="$ROOT/desk/out" build/sim-term-keys > build/preview-keys.txt 2> build/preview-keys-err.txt
    ffmpeg -v error -y -i "build/preview-keys-$KEY_H.pgm" "out/preview-keys-$KEY_H.png"
    ls -l "out/preview-keys-$KEY_H.png"
    exit 0
fi
sim sim-term # always fresh: the patches may have changed
# A few lines of a shell session, then the swipe down from the top right that opens the Control Panel.
INK_SHELL_DIR="$ROOT/desk/out" out/sim-term > build/preview.txt 2> build/preview-err.txt <<EOF
out ~ # uname -m
out armv7l
out ~ # ls /
out bin   dev  home  media  opt   root  sbin  sys  usr
out boot  etc  lib   mnt    proc  run   srv   tmp  var
wait 3000
dump build/preview-term.pgm
swipe 900 20 900 320 300
wait 1500
dump build/preview-term-panel.pgm
EOF
for p in preview-term preview-term-panel; do ffmpeg -v error -y -i "build/$p.pgm" "out/$p.png"; done
ls -l out/preview-term.png out/preview-term-panel.png
