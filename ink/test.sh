#!/bin/sh
# All parts of the system, one line each: what must always be green (FOUNDATION.md, step 3). ./test.sh [part ...], such as core or apps/notes
cd "$(dirname "$0")" || exit 2
[ $# -gt 0 ] || set -- $(ls -d */ apps/*/ | sed 's,/$,,')
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
for p in "$@"; do [ -f "$p/test.sh" ] && mkdir -p "$D/$p" && (sh "$p/test.sh" > "$D/$p/log" 2>&1; echo $? > "$D/$p/code") & done
wait
bad=0
for p in "$@"; do
    [ -f "$D/$p/code" ] || continue
    code=$(cat "$D/$p/code"); line=$(grep -E '^[0-9]+ checks, [0-9]+ failed' "$D/$p/log" | tail -1)   # not the lines about rules broken on purpose
    if [ "$code" = 0 ] && echo "$line" | grep -q ', 0 failed'; then echo "ok    $p: $line"
    else bad=1; echo "FAIL  $p (code $code): $line"; { grep -E '^ *FAIL' "$D/$p/log" | head -5; tail -3 "$D/$p/log"; } | cut -c1-300 | sed 's/^/      /'; fi
done
exit $bad
