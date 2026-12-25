#!/bin/sh
# make.sh [FOLDER]: builds InkOS out of the last commit (never out of files that are not in git) and packs it: FOLDER/InkOS-VERSION.zip
# Needs a Mac with what the README names, and once before: sh ink/apps/chess/get.sh. Takes about a minute.
set -e
cd "$(dirname "$0")/.."
ROOT=$PWD OUT=${1:-$ROOT/install/out}
VERSION=${VERSION:-prototype-1}
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
mkdir -p "$OUT" "$T/src"
git archive "${COMMIT:-HEAD}" | tar -xf - -C "$T/src"
for z in "$ROOT"/tools/zig*; do ln -s "$z" "$T/src/tools/"; done
[ -s ink/apps/chess/build/kindle/stockfish ] || { echo "First, once: sh ink/apps/chess/get.sh"; exit 1; }
cd "$T/src"
# The favourites of the page Web begins with, without the sites that only its maker needs.
for f in ink/apps/web/favs.c apps/web/favs.h; do
    sed -E -e '/^    \{"(Nalanda|AUGSD|SSMS|StudyDeck)",/d' -e 's/^static void (fav_(nalanda|academic|ssms|studydeck)\()/__attribute__((unused)) static void \1/' $f > f.new && mv f.new $f
done
(sh ink/core/build.sh kindle "$T/k" > "$T/ink.log" 2>&1 || echo bad > "$T/bad") &
(cd apps && ./build.sh app web > "$T/web.log" 2>&1 || echo bad > "$T/bad") &
(sh ink/last/last.sh "$T/last" > "$T/last.log" 2>&1 || echo bad > "$T/bad") &
wait
[ ! -e "$T/bad" ] || { tail -5 "$T"/*.log; exit 1; }

F=$T/files C=$T/files/chalk; mkdir -p "$C/chess.d" "$C/fonts" "$C/words" "$C/last" "$C/login" "$F/apps"
for p in ink starter begin address home home.bin home-wide.bin list notes books books.js web sonnet files settings clock terminal shells sketch wifi video illusions games chess cows boxes barrier ludo tictac; do cp "$T/k/$p" "$C/"; done
cp ink/core/apps.txt "$C/"
cp "$T/k/login/"*.py "$C/login/"
cp "$T/k/last" "$C/last/last"; cp "$T/last/"*.bin "$C/last/"
cp third_party/inkwell-1.2.0/fonts/* "$C/fonts/"
cp apps/words/words.txt apps/words/LICENSE "$C/words/"      # not pairs.bin: its source states no licence
cp "$ROOT"/ink/apps/chess/build/kindle/* "$C/chess.d/"      # Stockfish 11 and Maia, GPL-3.0: get.sh says where their source is
cp "$ROOT"/ink/apps/chess/build/from/Stockfish-sf_11/Copying.txt "$C/chess.d/LICENCE-GPL3.txt"
cp ink/apps/chess/get.sh "$C/chess.d/SOURCE.txt"
cp apps/out/web "$F/apps/web"
cp LICENSE "$C/LICENSE.txt"

Z=$T/zip I=$T/zip/linux/inkos; mkdir -p "$I" "$Z/documents"
(cd "$F" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | while read -r f; do shasum -a 256 "$f"; done) > "$I/files.sha256"
(cd "$F" && COPYFILE_DISABLE=1 tar --format ustar --uid 0 --gid 0 --uname root --gname root -cf - *) | gzip -9n > "$I/files.tar.gz"
cp install/boot.sh install/own-init install/apply.sh "$I/"
echo "InkOS $VERSION ($(cd "$ROOT" && git rev-parse --short HEAD))" > "$I/VERSION"
(cd "$I" && shasum -a 256 apply.sh boot.sh files.sha256 files.tar.gz own-init VERSION > SUMS)
cp "install/InkOS - install.sh" "install/InkOS - remove.sh" "$Z/documents/"
cp install/README.md "$Z/READ ME FIRST.md"
find "$Z" -name '._*' -delete
Zip=$OUT/InkOS-$VERSION.zip; rm -f "$Zip"; (cd "$Z" && zip -qrX "$Zip" .)
echo "$(du -h "$Zip" | cut -f1)  $Zip"
echo "in the image: $(du -sk "$F" | cut -f1) kB, $(wc -l < "$I/files.sha256" | tr -d ' ') files"
