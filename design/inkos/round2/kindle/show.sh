#!/bin/bash
# show.sh FILE.ink SECONDS [TIMES]: plays a clip on the Kindle when nobody is in an app there. Desk closes itself 5 minutes after the last touch;
# if that would come during the clip, this waits for it and opens Desk fresh.
cd "$(dirname "$0")/../../../.." || exit 2; F=$1; S=$2; N=${3:-1}; K() { perl -e 'alarm 20; exec @ARGV' ssh kindle-usb "$@"; }
on() { K 'ps -o args | grep -E "^/root/|video" | grep -v grep | tr "\n" " "'; }
COPYFILE_DISABLE=1 K "cat > /tmp/ink/new.ink && mv /tmp/ink/new.ink /tmp/ink/$(basename "$F")" < "$F" || exit 3
for i in $(seq 1 80); do A=$(on); [ -z "$A" ] && break; [ "$A" = "/root/desk/desk " ] || { echo "he is in an app: $A"; exit 4; }
  AGE=$(K 'echo $(( $(date +%s) - $(date -r /run/own/touch +%s) ))'); [ $((AGE + S * N + 15)) -lt 300 ] && break; sleep 4; done
if [ -z "$(on)" ]; then python3 desk/tap.py 655,1115 > /dev/null; sleep 3; fi
[ "$(on)" = "/root/desk/desk " ] || { echo "Desk is not in front: $(on)"; exit 5; }
afplay /System/Library/Sounds/Glass.aiff & echo "starts $(date +%T)"
perl -e 'alarm shift; exec @ARGV' $((S * N + 40)) ssh kindle-usb "cd /tmp/ink && ./play2 $(basename "$F") $N; echo exit \$?"; echo "after: $(on) $(date +%T)"
