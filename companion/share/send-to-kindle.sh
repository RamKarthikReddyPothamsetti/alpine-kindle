#!/bin/sh
# Send to Kindle: for a Finder Quick Action (Automator: "Run Shell Script", input "files or folders" / "text" / "URLs", pass input "as arguments").
# NOT installed. To use it: make the Quick Action in Automator, paste `/path/to/companion/share/send-to-kindle.sh "$@"`.
# Files go to the Kindle's documents (as `alpine send FILE...`), a web address opens in its browser, other text becomes a note there.
ALPINE="$(cd "$(dirname "$0")/.." && pwd)/alpine"
[ $# -gt 0 ] || { echo "send-to-kindle: nothing was given" >&2; exit 2; }
status=0
for a in "$@"; do
    case "$a" in
        http://*|https://*) python3 "$ALPINE" send "$a" || status=1 ;;
        *) if [ -f "$a" ]; then python3 "$ALPINE" send "$a" || status=1
           else printf '%s\n' "$a" | python3 "$ALPINE" send - || status=1; fi ;;
    esac
done
exit $status
