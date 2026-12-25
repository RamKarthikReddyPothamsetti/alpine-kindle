#!/bin/sh
# get.sh: fetches and makes what Chess plays with, once: build/kindle and build/mac, each with stockfish and 1100.net to 1900.net (some two minutes; needs curl, python3, zig, c++).
#   Stockfish 11 (18 Jan 2020): github.com/official-stockfish/Stockfish, GPL-3.0. The last one without a neural net: that is too slow for the Kindle's processor.
#   Maia (McIlroy-Young, Sen, Kleinberg, Anderson, 2020): github.com/CSSLab/maia-chess, GPL-3.0. Nets that have learned from the games of people of one rating; people.py turns them into what people.c reads.
# Both are used as they are, only compiled and converted. The programs of others stay out of our repository; this file says where they come from and that they are the ones we know.
cd "$(dirname "$0")" || exit 2
mkdir -p build/from build/kindle build/mac
same() { [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$2" ] || { echo "get.sh: $1 is not the file we know"; exit 1; }; }
load() { [ -s "$1" ] || curl -fsSL --max-time 90 -o "$1" "$2" || exit 1; same "$1" "$3"; }
S=build/from/Stockfish-sf_11/src
load build/from/sf_11.tar.gz https://github.com/official-stockfish/Stockfish/archive/refs/tags/sf_11.tar.gz 802261cc601b67bed00c0ef7d21e2125959630f0852a06db9fc9bd74f440b199
[ -d "$S" ] || tar xzf build/from/sf_11.tar.gz -C build/from || exit 1
FILES="benchmark bitbase bitboard endgame evaluate main material misc movegen movepick pawns position psqt search syzygy/tbprobe thread timeman tt uci ucioption"
make_one() { # make_one FOLDER COMPILER...
    out=$1; shift
    [ ! -s "build/$out/stockfish" ] || return 0
    "$@" -std=c++11 -O3 -DNDEBUG -DUSE_PTHREADS -fno-exceptions -fno-rtti -w -o "build/$out/stockfish.new" $(for f in $FILES; do echo "$S/$f.cpp"; done) -lpthread && mv "build/$out/stockfish.new" "build/$out/stockfish"
}
T=$(cd ../../../tools && pwd); Z=$(ls -d "$T"/zig-aarch64-macos-*/zig 2>/dev/null | tail -1) # as core/build.sh
export ZIG_GLOBAL_CACHE_DIR="$T/zig-cache" ZIG_LOCAL_CACHE_DIR="$T/zig-cache"
make_one kindle "${Z:-zig}" c++ -target arm-linux-musleabihf -mcpu=cortex_a9 -static -s & a=$!
make_one mac c++ -DIS_64BIT & b=$!
while read -r n sum; do
    load "build/from/maia-$n.pb.gz" "https://github.com/CSSLab/maia-chess/raw/master/maia_weights/maia-$n.pb.gz" "$sum"
    [ -s "build/$n.net" ] || { python3 people.py "build/from/maia-$n.pb.gz" "build/$n.net.new" && mv "build/$n.net.new" "build/$n.net"; } || exit 1
done <<END
1100 e1cf1cd0c96b8a4fa6a275f4b9fd54ed1ffebf9fe44641b9fceded310e9619c4
1300 36195f87bf4761834baa0bf87472b18509a7261a9d7d6f1a8443261369a733f2
1500 35ab6f20421d59e1df3b17c5a5016947af4c6761368ef84044a9a9c7619a9a00
1700 d277eacd792d340a30abb464dc65127254e65cac57abca17facc469889b96478
1900 e2f565f42d7cd9f122557e6dc4eb84e5bbaedceda1d404dc485d3611c7c97a12
END
for d in kindle mac; do ln -f build/*.net build/$d/; done # one folder for each: what the app looks into (INK_CHESS)
wait $a && wait $b && ls -la build/kindle/stockfish build/mac/stockfish build/*.net
