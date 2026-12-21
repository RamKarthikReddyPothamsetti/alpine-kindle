#!/bin/sh
# Builds Inkwell's terminal with a shorter keyboard and finger scrollback
# (out/term-small) and, for comparison, the unpatched terminal (out/term-orig),
# as static 32-bit ARM binaries. Copies the upstream files from
# ../third_party/inkwell-1.2.0 into build/, applies keyboard.patch and then
# scroll.patch to one copy, and compiles. Never edits
# third_party/ and touches nothing on the Kindle.
#   ./build.sh            both binaries
#   ./build.sh preview    also Mac preview pictures in out/ (needs Apple cc and ffmpeg)
#   ./build.sh test       also the Mac scrollback tests, and their pictures in out/
set -e
cd "$(dirname "$0")"
ROOT=$(cd .. && pwd)
UP="$ROOT/third_party/inkwell-1.2.0"
ZIG="$ROOT/tools/zig-aarch64-macos-0.17.1/zig"
export ZIG_GLOBAL_CACHE_DIR="$ROOT/tools/zig-cache" ZIG_LOCAL_CACHE_DIR="$ROOT/tools/zig-cache"

rm -rf build
mkdir -p build/orig build/small out
for v in orig small; do cp -R "$UP/src" "$UP/third_party" "build/$v/"; done
(cd build/small && patch -p1 -s -N < ../../keyboard.patch && patch -p1 -s -N < ../../scroll.patch)

# Same flags as Inkwell's tools/kcc build (-Wall, -Wno-unused-function, -s, static),
# with zig's musl in place of Inkwell's Alpine sysroot.
kcc() {
    "$ZIG" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s \
        -Wall -Wno-unused-function -I"build/$1/third_party/stb" -o "$2" "build/$1/src/ui/term.c"
}
kcc orig out/term-orig
kcc small out/term-small
ls -l out/term-orig out/term-small

if [ "$1" = test ]; then
    # Runs the real terminal code against a scripted touch panel and shell output.
    cc -O1 -w -Ipreview/shim -Ibuild/small/src/ui -Ibuild/small/third_party/stb -o build/test-small test/test.c -lm
    build/test-small "$UP/fonts" build
    for p in scroll-before scroll-after; do ffmpeg -v error -y -i "build/$p.pgm" "out/$p.png"; done
    exit 0
fi
[ "$1" = preview ] || exit 0
# The preview includes term.c unchanged and draws into memory instead of /dev/fb0.
for v in orig small; do
    cc -O1 -w -Ipreview/shim -I"build/$v/src/ui" -I"build/$v/third_party/stb" -o "build/preview-$v" preview/preview.c -lm
    for k in 1 0; do
        name=$([ $k = 1 ] && echo keys || echo nokeys)
        "build/preview-$v" "build/preview-$v-$name.pgm" $k "$UP/fonts" > "out/preview-$v-$name.txt"
        ffmpeg -v error -y -i "build/preview-$v-$name.pgm" "out/preview-$v-$name.png"
    done
done
cat out/preview-*-keys.txt
