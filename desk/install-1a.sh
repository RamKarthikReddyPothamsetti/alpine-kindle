#!/bin/sh
# Puts Desk in /root/desk and our apps in /root/apps on the Kindle.
#   APPS="term notes" before it: which apps (default: term)
#   desk/install-1a.sh          copy, compare checksums, swap in. Keeps /root/desk.prev and /root/apps/NAME.prev.
#   desk/install-1a.sh wait     the same, but if Desk or an app is open the Kindle waits (up to 2 hours) and swaps when it closes
#   desk/install-1a.sh undo     swap the .prev versions back (the first Terminal had no .prev: then Desk uses /root/term-small/term again)
# Without "wait" it stops without changing anything if Desk or the Terminal runs. Inkwell's own files are never touched.
set -e
cd "$(dirname "$0")/.."
APPS=${APPS:-term}
HOST=${HOST:-kindle-usb}
K() { ssh -o BatchMode=yes -o ConnectTimeout=8 "$HOST" "$@"; }
# By the program file, not by the text of ps: that would find this very command. Inkwell's own apps do not count, and neither
# does a hidden Terminal (a child of init, apps/SPEC-session.md): it keeps the old program until its shell ends.
BUSY='busy() { for x in /proc/[0-9]*/exe; do case "$(readlink $x 2>/dev/null)" in /root/desk/desk|/root/term-small/term|/root/apps/*) [ "$(awk "/^PPid/ {print \$2}" ${x%/exe}/status 2>/dev/null)" = 1 ] || return 0;; esac; done; return 1; }'
IDLE="$BUSY; if busy; then echo 'Desk or an app is running: nothing changed' >&2; exit 3; fi"

if [ "$1" = undo ]; then
    K "set -e; $IDLE
       [ -d /root/desk.prev ] || { echo 'no /root/desk.prev: nothing to undo' >&2; exit 1; }
       rm -rf /root/desk.undone; mv /root/desk /root/desk.undone; mv /root/desk.prev /root/desk
       for a in $APPS; do mv /root/apps/\$a /root/apps/\$a.undone; [ ! -f /root/apps/\$a.prev ] || mv /root/apps/\$a.prev /root/apps/\$a; done
       sync; echo 'undone (the new files are kept as /root/desk.undone and /root/apps/NAME.undone)'"
    exit 0
fi

FILES="desk home-morning.bit home-afternoon.bit home-evening.bit home-night.bit news.bit table.bit note.bit asleep.bit panel.bit font.json"
[ ! -s desk/out/glance.bit ] || FILES="$FILES glance.bit"
for f in $FILES; do [ -s "desk/out/$f" ] || { echo "desk/out/$f is missing" >&2; exit 1; }; done
for a in $APPS; do [ -s "apps/out/$a" ] || { echo "apps/out/$a is missing" >&2; exit 1; }; done
GATE=$IDLE
[ "$1" != wait ] || GATE="$BUSY; n=0; while busy; do n=\$((n + 1)); [ \$n -lt 18000 ] || { echo 'Desk was not closed: nothing changed' >&2; exit 4; }; sleep 0.4; done"
K "set -e; $([ "$1" = wait ] || echo "$IDLE;") rm -rf /root/desk.new /root/apps.new; mkdir /root/desk.new /root/apps.new"
COPYFILE_DISABLE=1 tar -C desk/out -cf - $FILES | K 'tar -C /root/desk.new -xf -' &
P=$!
COPYFILE_DISABLE=1 tar -C apps/out -cf - $APPS | K 'tar -C /root/apps.new -xf -'
wait $P
HERE=$( (cd desk/out && shasum -a 256 $FILES; cd ../../apps/out && shasum -a 256 $APPS) | awk '{print $1}')
THERE=$(K "cd /root/desk.new && sha256sum $FILES; cd /root/apps.new && sha256sum $APPS" | awk '{print $1}')
[ -n "$HERE" ] && [ "$HERE" = "$THERE" ] || { K 'rm -rf /root/desk.new /root/apps.new'; echo "checksums differ, nothing was put in place" >&2; exit 1; }
[ "$1" != wait ] || echo "staged, checksums match; waiting until Desk is closed"
K "set -e
   chown -R root:root /root/desk.new /root/apps.new; chmod 755 /root/desk.new/desk /root/apps.new/*
   $GATE
   rm -rf /root/desk.prev; mv /root/desk /root/desk.prev; mv /root/desk.new /root/desk
   mkdir -p /root/apps
   for a in $APPS; do [ ! -f /root/apps/\$a ] || mv /root/apps/\$a /root/apps/\$a.prev; mv /root/apps.new/\$a /root/apps/\$a; done
   rmdir /root/apps.new; sync
   ls -l /root/desk /root/apps | awk 'NF > 8 {print \$5, \$9}'"
echo "installed, checksums match"
