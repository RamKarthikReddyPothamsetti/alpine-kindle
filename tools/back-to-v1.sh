#!/bin/sh
# One command back to v1.0 (the version frozen on 22 Dec 2026), on the Kindle and in the Mac half.
#   tools/back-to-v1.sh check   changes nothing, says what is different now
#   tools/back-to-v1.sh go      brings it back; what was there is kept (Kindle: /root/before-back-DATE, Mac: git)
set -e
cd "$(dirname "$0")/.."
case "$1" in check|go) ;; *) sed -n 2,5p "$0"; exit 2 ;; esac
if [ "$1" = go ] && [ -n "$(git status --porcelain companion)" ]; then
    echo "companion/ has changes that are not in git yet. Commit them first; nothing changed."; exit 1
fi
ssh -o BatchMode=yes -o ConnectTimeout=6 "${KINDLE:-kindle-usb}" "sh /root/v1.0/back $1"
# InkOS starts by itself while this file is there (24 Dec 2026); without it the Kindle starts Desk again.
[ "$1" = check ] || ssh -o BatchMode=yes -o ConnectTimeout=6 "${KINDLE:-kindle-usb}" "rm -f /mnt/us/linux/inkos.on"
n=$(git diff --name-only v1.0 -- companion | wc -l | tr -d ' ')
if [ "$1" = check ]; then echo "The Mac half: $n files different from v1.0."; exit 0; fi
[ "$n" = 0 ] || { git checkout -q v1.0 -- companion; echo "The Mac half is back too ($n files). Start it again: companion/alpine off, then companion/alpine on."; }
