#!/bin/sh
# Compiles for the Kindle, or for a test machine: build.sh armv7|aarch64 FOLDER. FOLDER is that of image.py; what belongs together goes into FOLDER/near-ARCH: front, engine and the two scripts
set -e
cd "$(dirname "$0")"
ARCH=$1; F=$(cd "$2" && pwd); D=$F/dev-$ARCH; T=$(cd ../../tools && pwd)
export ZIG_GLOBAL_CACHE_DIR="$T/zig-cache" ZIG_LOCAL_CACHE_DIR="$T/zig-cache"
case $ARCH in armv7) TO="arm-linux-musleabihf -mcpu=cortex_a9";; aarch64) TO=aarch64-linux-musl;; *) echo "armv7 or aarch64" >&2; exit 2;; esac
I=$D/usr/include; O=$F/near-$ARCH; mkdir -p "$O"
"$T/zig-aarch64-macos-0.17.1/zig" cc -target $TO -O2 -dynamic -std=gnu11 -Wall -Wextra -Wno-deprecated-declarations -Wno-cast-function-type -D_GNU_SOURCE \
    -isystem $I/webkitgtk-4.1 -isystem $I/gtk-3.0 -isystem $I/glib-2.0 -isystem $D/usr/lib/glib-2.0/include -isystem $I/pango-1.0 -isystem $I/cairo -isystem $I/gdk-pixbuf-2.0 -isystem $I/atk-1.0 -isystem $I/harfbuzz -isystem $I/libsoup-3.0 -isystem $I/at-spi2-atk/2.0 \
    -s -o "$O/engine" engine.c paper.c ../host/web/dots.c ../host/web/rows.c -L"$D/usr/lib" -L"$D/lib" -lwebkit2gtk-4.1 -ljavascriptcoregtk-4.1 -lgtk-3 -lgdk-3 -lcairo -lsoup-3.0 -lgio-2.0 -lgobject-2.0 -lglib-2.0 -lm -Wl,-rpath,/usr/lib -Wl,--allow-shlib-undefined
"$T/zig-aarch64-macos-0.17.1/zig" cc -target $TO -O2 -static -s -std=gnu11 -Wall -Wextra -Wno-unused-result -D_GNU_SOURCE -o "$O/front" front.c
cp near.js fonts.conf ../host/web/chrome.js "$O/"
