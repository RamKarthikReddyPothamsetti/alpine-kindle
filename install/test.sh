#!/bin/sh
# test.sh ZIP [SHELL]: installs, updates, breaks and removes InkOS in made-up folders; nothing real is touched. Last line: "N checks, M failed".
# On the Kindle too: MOMENTS="1 2 3 5" test.sh FOLDER "busybox sh", with the unpacked zip as FOLDER, runs it with Amazon's own tools.
HERE=$(cd "$(dirname "$0")" && pwd) FROM=$1 SH=${2:-sh}
T=$(mktemp -d) || exit 2
trap 'rm -rf "$T"' EXIT
N=0 F=0
ok() { N=$((N + 1)); if [ "$2" = "$3" ]; then echo "ok      $1"; else F=$((F + 1)); echo "FAILED: $1: '$2', not '$3'"; fi; }
yes() { if eval "$2"; then ok "$1" 1 1; else ok "$1" no yes; fi; }
if [ -d "$FROM" ]; then Z=$FROM; else Z=$T/zip; mkdir "$Z" && unzip -q "$FROM" -d "$Z" || exit 2; fi
mkdir "$T/bin"; printf '#!/bin/sh\n' > "$T/bin/eips"; chmod +x "$T/bin/eips"
# A busybox may run its own `reboot`, whatever PATH says. So the copies that are tested do not have that word any more.
mkdir "$T/doc"; for p in install remove; do
    sed 's/^reboot$/echo reboot >> "$TOLD"/' "$Z/documents/InkOS - $p.sh" > "$T/doc/$p.sh"
    grep -v '^ *#' "$T/doc/$p.sh" | sed 's/echo reboot >>//' | grep -qw 'reboot\|poweroff\|halt' && { echo "a real restart is left in $p.sh: not run"; exit 2; }
done
export TOLD="$T/told" INKOS_TEST=1 INKOS_WAIT=0; REAL=$PATH

new() { # a Kindle with Inkwell 1.2.0 that has run, and our folders copied onto its drive
    rm -rf "$T/d" "$T/r"; : > "$TOLD"; D=$T/d/linux R=$T/r PATH=$T/bin:$REAL; export PATH INKOS_LINUX="$D"
    mkdir -p "$D" "$R/sbin" "$R/root" "$R/usr/local/bin"; echo x > "$D/alpine.img"; echo "alpine: clean" > "$D/boot.log"
    cp "$HERE/inkwell/boot.sh" "$D/"; cp "$HERE/inkwell/own-init" "$R/sbin/"; chmod 755 "$R/sbin/own-init"
    cp -r "$Z/linux/inkos" "$D/"
}
tap() { $SH "$T/doc/$1.sh" > "$T/out" 2>&1; }
start() { [ ! -f "$D/inkos/do" ] || $SH "$D/inkos/apply.sh" "$D" "$R" > "$T/out" 2>&1; } # what boot.sh does with it
all_there() { (cd "$R/root" && sha256sum -c "$Z/linux/inkos/files.sha256" > /dev/null 2>&1); }
as_inkwell() { cmp -s "$HERE/inkwell/boot.sh" "$D/boot.sh" && cmp -s "$HERE/inkwell/own-init" "$R/sbin/own-init"; }

new; tap install; ok "install asks for a restart" "$(grep -c reboot "$TOLD")" 1; ok "and leaves a word" "$(cat "$D/inkos/do")" install
yes "the next start is ours" '[ -f "$D/BOOT_OWN" ] && cmp -s "$D/boot.sh" "$Z/linux/inkos/boot.sh"'; yes "the old start file is kept" 'cmp -s "$D/boot.sh.inkwell" "$HERE/inkwell/boot.sh"'
start; yes "every file is in the image, letter for letter" all_there; yes "InkOS is the home screen" 'cmp -s "$R/sbin/own-init" "$Z/linux/inkos/own-init" && [ -x "$R/sbin/own-init" ]'
yes "Inkwell's start file is kept" 'cmp -s "$R/sbin/own-init.inkwell" "$HERE/inkwell/own-init"'; yes "it is done once" '[ ! -e "$D/inkos/do" ] && [ ! -e "$R/root/.inkos-new" ]'
yes "programs can be started" '[ -x "$R/root/chalk/ink" ] && [ -x "$R/root/chalk/starter" ] && [ -x "$R/root/chalk/begin" ] && [ -x "$R/root/chalk/last/last" ] && [ -x "$R/root/chalk/chess.d/stockfish" ]'
yes "every app of the list is there" '[ -z "$(sed "/^#/d" "$R/root/chalk/apps.txt" | awk "{print \$3}" | while read -r p; do [ -x "$R$p" ] || echo "$p"; done)" ]'

mkdir -p "$R/root/chalk/sonnet-own"; echo mine > "$R/root/chalk/sonnet-own/talk"; echo 3 > "$R/root/chalk/alarms"; echo old > "$R/root/chalk/ink"
tap install; start; yes "installed again: whole" all_there; ok "what he wrote stays" "$(cat "$R/root/chalk/sonnet-own/talk" "$R/root/chalk/alarms" | tr '\n' ' ')" "mine 3 "
yes "and the kept start files are still Inkwell's" 'cmp -s "$R/sbin/own-init.inkwell" "$HERE/inkwell/own-init" && cmp -s "$D/boot.sh.inkwell" "$HERE/inkwell/boot.sh"'

tap remove; ok "remove leaves its word" "$(cat "$D/inkos/do")" remove; start; yes "Inkwell is back as it was" as_inkwell
ok "only what he wrote is left" "$(cd "$R/root" && find . -type f | sort | tr '\n' ' ')" "./chalk/alarms ./chalk/sonnet-own/talk "; yes "and no old copies" '[ ! -e "$R/sbin/own-init.inkwell" ] && [ ! -e "$D/boot.sh.inkwell" ]'
: > "$TOLD"; tap remove; ok "removing twice does nothing" "$(grep -c reboot "$TOLD")" 0; tap install; start; yes "and it can be installed again" all_there

untouched() { yes "$1: Inkwell's start file is as it was" 'cmp -s "$HERE/inkwell/own-init" "$R/sbin/own-init"'; yes "$1: nothing is left in the image" '[ -z "$(ls -A "$R/root")" ]'; }
refused() { ok "$1: no restart" "$(grep -c reboot "$TOLD")" 0; yes "$1: Inkwell is as it was" as_inkwell; untouched "$1"; }
new; echo "# mine" >> "$D/boot.sh"; tap install; ok "another Inkwell: no restart" "$(grep -c reboot "$TOLD")" 0; untouched "another Inkwell"
new; printf x >> "$D/inkos/files.tar.gz"; tap install; refused "a damaged file"
new; rm "$D/inkos/apply.sh"; tap install; refused "a missing file"
new; rm "$D/boot.log"; tap install; refused "Inkwell never ran"
new; rm "$D/alpine.img"; mv "$D/inkos" "$D/x"; tap install; refused "nothing is there"
new; tap install; dd if=/dev/zero of="$D/inkos/files.tar.gz" bs=1 seek=900000 count=9000 conv=notrunc 2>/dev/null; start; untouched "damaged after the check"; yes "and it says why" '[ -s "$D/inkos/failed.txt" ] && [ ! -e "$D/inkos/do" ]'
new; tap install; echo "# mine" >> "$R/sbin/own-init"; start; yes "a changed start file is left alone" 'tail -1 "$R/sbin/own-init" | grep -q mine && [ -z "$(ls -A "$R/root")" ] && [ -s "$D/inkos/failed.txt" ]'
new; tap install; export INKOS_NEEDS=2000000000; start; unset INKOS_NEEDS; untouched "too little space"; yes "and it says so" 'grep -q "space" "$D/inkos/failed.txt"'

# The power goes in the middle: apply.sh is killed at different moments, then he taps install again.
for after in ${MOMENTS:-0.05 0.2 0.5 1}; do
    new; tap install; $SH "$D/inkos/apply.sh" "$D" "$R" > /dev/null 2>&1 & P=$!; sleep $after; kill -9 $P 2>/dev/null; wait $P 2>/dev/null
    yes "stopped after $after s: the start file is one of the two, whole" 'cmp -s "$R/sbin/own-init" "$HERE/inkwell/own-init" || { cmp -s "$R/sbin/own-init" "$Z/linux/inkos/own-init" && all_there; }'
    tap install; start; yes "stopped after $after s: again, and it is whole" 'all_there && cmp -s "$R/sbin/own-init" "$Z/linux/inkos/own-init" && cmp -s "$R/sbin/own-init.inkwell" "$HERE/inkwell/own-init"'
done
yes "both start files read well" '$SH -n "$Z/linux/inkos/boot.sh" && $SH -n "$Z/linux/inkos/own-init"'
yes "nothing private is in it" '[ -z "$(cd "$Z" && find . -name "*.conf" -o -name "*authorized*" -o -name "learned*" -o -name "pairs.bin" -o -name "._*")" ]'
echo "$N checks, $F failed"; [ $F = 0 ]
