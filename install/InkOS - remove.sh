#!/bin/sh
# Name: InkOS: remove
# Author: github.com/RamKarthikReddyPothamsetti/alpine-kindle
# DontUseFBInk
# Runs in Amazon's own system. The next start takes InkOS out of the image and puts Inkwell's start files back
# (linux/inkos/apply.sh). Your notes and sketches on the drive stay, and so does what InkOS has written in /root/chalk.
D=${INKOS_LINUX:-/mnt/us/linux}
I=$D/inkos
say() {
    eips -c >/dev/null 2>&1
    eips 2 30 "$1" >/dev/null 2>&1
    eips 2 32 "$2" >/dev/null 2>&1
}
grep -q 'changes for InkOS' "$D/boot.sh" 2>/dev/null && [ -f "$I/apply.sh" ] || { say "InkOS is not installed." "Nothing was changed."; exit 1; }
rm -f "$D/STOCK_ONCE" "$D/BOOT_OWN.trying" "$I/failed.txt"
echo remove > "$I/do"
touch "$D/BOOT_OWN"
sync
say "Removing InkOS..." "The Kindle restarts into Inkwell."
sleep "${INKOS_WAIT:-2}"
reboot
