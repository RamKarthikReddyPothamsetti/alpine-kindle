#!/bin/sh
# Puts Desk on the Kindle, or takes it off again.
#   ./install.sh [HOST]          copy desk/out to /root/desk, add the Desk icon to Inkwell's home screen
#   ./install.sh files [HOST]    copy the files only (after a rebuild)
#   ./install.sh undo [HOST]     remove the icon line and /root/desk
# The icon shows up after the next restart of the Kindle. The app list is backed up once, as /etc/own/apps.before-desk.
set -e
cd "$(dirname "$0")"
MODE=install
case "$1" in files|undo) MODE=$1; shift;; esac
HOST=${1:-kindle-usb}
# KINDLE_SSH_OPTS: extra ssh options, for example when the Kindle's Wi-Fi address has changed:
#   KINDLE_SSH_OPTS="-o HostName=NEW_ADDRESS -o HostKeyAlias=OLD_ADDRESS" ./install.sh files kindle
K() { ssh -o BatchMode=yes -o ConnectTimeout=8 $KINDLE_SSH_OPTS "$HOST" "$@"; }
LINE='Desk|cube|/root/desk/desk'

if [ "$MODE" = undo ]; then
    K 'set -e
       if grep -q "^Desk|" /etc/own/apps; then grep -v "^Desk|" /etc/own/apps > /etc/own/apps.new && cat /etc/own/apps.new > /etc/own/apps && rm /etc/own/apps.new; echo "icon line removed"; fi
       if [ -d /root/desk ]; then rm -r /root/desk; echo "/root/desk removed"; fi'
    echo "Undone. The icon disappears after the next restart."
    exit 0
fi

FILES="desk home-morning.bit home-afternoon.bit home-evening.bit home-night.bit news.bit table.bit note.bit asleep.bit panel.bit font.json"
for f in $FILES; do
    [ -s "out/$f" ] || { echo "out/$f is missing: run ./build.sh first" >&2; exit 1; }
done
# Copy into a fresh folder, compare checksums, and only then swap it in.
K 'rm -rf /root/desk.new && mkdir /root/desk.new'
tar -C out -cf - $FILES | K 'tar -C /root/desk.new -xf -'
HERE=$(cd out && shasum -a 256 $FILES | sort -k2)
THERE=$(K "cd /root/desk.new && sha256sum $FILES | sort -k2")
[ "$(echo "$HERE" | awk '{print $1}')" = "$(echo "$THERE" | awk '{print $1}')" ] || { echo "checksums differ, nothing was put in place" >&2; K 'rm -r /root/desk.new'; exit 1; }
K 'set -e; chmod 755 /root/desk.new/desk; rm -rf /root/desk.old; [ -d /root/desk ] && mv /root/desk /root/desk.old; mv /root/desk.new /root/desk; rm -rf /root/desk.old'
echo "files in /root/desk, checksums match:"; K 'ls -l /root/desk | sed 1d | awk "{print \$5, \$9}"'
[ "$MODE" = files ] && exit 0

K "set -e
   if grep -q '^Desk|' /etc/own/apps; then echo 'the icon line is already there'
   else
       [ -e /etc/own/apps.before-desk ] || cp -p /etc/own/apps /etc/own/apps.before-desk
       echo '$LINE' >> /etc/own/apps
       echo 'icon line added (backup: /etc/own/apps.before-desk)'
   fi
   tail -3 /etc/own/apps"
echo "Installed. Restart the Kindle to see the Desk icon."
