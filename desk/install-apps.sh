#!/bin/sh
# Swaps single apps of ours on the Kindle while Desk stays open: ./install-apps.sh files notes
# (taken from apps/out). Keeps /root/apps/NAME.prev. Refuses while the app itself is open. Undo: ./install-apps.sh undo files
set -e
K=${KINDLE:-kindle-usb}; cd "$(dirname "$0")/../apps/out"
on() { ssh -o BatchMode=yes -o ConnectTimeout=6 "$K" "$1"; }
open='for p in /proc/[0-9]*; do [ "$(readlink $p/exe 2>/dev/null)" = "/root/apps/$a" ] && { echo "$a is open on the Kindle" >&2; exit 1; }; done'
U=; [ "$1" = undo ] && { U=1; shift; }
[ -n "$1" ] || { sed -n 2,3p "$0" >&2; exit 2; }
for a in "$@"; do
    case "$a" in *[!a-z]*|term) echo "not for $a" >&2; exit 2 ;; esac
    if [ -n "$U" ]; then on "a=$a; $open; cd /root/apps && [ -f $a.prev ] && mv $a $a.undone && mv $a.prev $a && sync && echo 'undone: $a'"; continue; fi
    [ -s "$a" ] || { echo "apps/out/$a is missing" >&2; exit 1; }
    s=$(shasum -a 256 "$a" | cut -d' ' -f1)
    on "cat > /root/apps/$a.new" < "$a"
    on "a=$a; cd /root/apps; [ \"\$(sha256sum $a.new | cut -d' ' -f1)\" = $s ] || { rm -f $a.new; echo 'bad copy of $a' >&2; exit 1; }
        chmod 755 $a.new; $open; [ ! -f $a ] || cp -p $a $a.prev; mv $a.new $a; sync; echo 'installed: $a'"
done
