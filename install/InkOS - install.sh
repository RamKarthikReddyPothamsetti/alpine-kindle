#!/bin/sh
# Name: InkOS: install
# Author: github.com/RamKarthikReddyPothamsetti/alpine-kindle
# DontUseFBInk
# Runs in Amazon's own system. It checks the files, swaps in our boot.sh (the old one stays as boot.sh.inkwell), leaves
# the word "install" in linux/inkos/do and restarts. The next start does the rest (linux/inkos/apply.sh).
D=${INKOS_LINUX:-/mnt/us/linux}
I=$D/inkos
say() {
    eips -c >/dev/null 2>&1
    eips 2 30 "$1" >/dev/null 2>&1
    eips 2 32 "$2" >/dev/null 2>&1
}
no() { say "InkOS: $1" "$2"; exit 1; }
sum() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }
INKWELL=aa3b5eab7c27a23c3e7dd0ff9656f975b57f5d48c700d418df0113b8290a6429   # boot.sh of Inkwell 1.2.0

say "InkOS: checking the files..." "Nothing is changed yet."
[ -f "$D/alpine.img" ] && [ -f /etc/upstart/ownlinux.conf ] || [ -n "$INKOS_TEST" ] || no "Inkwell is not installed." "Install Inkwell 1.2.0 first and start it once."
grep -qs "alpine: " "$D/boot.log" || no "Inkwell has not run yet." "Start it once, then come back here."
[ -f "$I/SUMS" ] || no "linux/inkos is missing." "Copy the linux folder to the Kindle first."
(cd "$I" && sha256sum -c SUMS >/dev/null 2>&1) || no "a file is damaged or missing." "Copy the linux folder again."
if ! grep -q 'changes for InkOS' "$D/boot.sh"; then
    [ "$(sum "$D/boot.sh")" = $INKWELL ] || no "this is not Inkwell 1.2.0." "Other versions do not work yet."
    cp "$D/boot.sh" "$D/boot.sh.inkwell" && [ "$(sum "$D/boot.sh.inkwell")" = $INKWELL ] || no "the drive cannot be written to." "Nothing was changed."
fi
cp "$I/boot.sh" "$D/boot.sh.next" && cmp -s "$I/boot.sh" "$D/boot.sh.next" || no "the drive is full." "Nothing was changed."
mv "$D/boot.sh.next" "$D/boot.sh"
rm -f "$D/STOCK_ONCE" "$D/BOOT_OWN.trying" "$I/failed.txt"
echo install > "$I/do"
touch "$D/BOOT_OWN"
sync
say "Installing InkOS..." "The Kindle restarts in a moment."
sleep "${INKOS_WAIT:-2}"
reboot
