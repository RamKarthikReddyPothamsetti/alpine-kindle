#!/bin/sh
# Web's half on the computer, in about a minute: the paper by itself, what stands and what moves, what goes on by itself, his picks, films, made-up pages turned into dots, pages by chance, and a short run of the whole chain. Last line: "N checks, M failed".
# Everything (about an hour): test_web.py all; test_hands.py; test_films.py; SEEDS=20-120 test_films.py chance; RUNS=3000 test_moves.py; test_chance.py 0 250; chance.py 0 300; RUNS=1000 test_paper.py; RUNS=2000 test_lay.py
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
run() { n=$1; shift; "$@" > "$T/$n" 2>&1; echo $? > "$T/$n.code"; }
run take python3 test/take.py "$T/pages" "$T/shots"      # one Chrome at a time
[ "$(cat "$T/take.code")" = 0 ] || cat "$T/take"
run dots python3 test/test_dots.py "$T/shots" & run paper python3 test/test_paper.py & run lay python3 test/test_lay.py & run picks python3 test/test_picks.py & run moves python3 test/test_moves.py & run memory sh -c 'cc -g -O1 -std=c11 -fsanitize=address,undefined -o "$0" test/memory.c colours.c -lm && "$0"' "$T/guarded" &
run web python3 test/test_web.py short; run hands python3 test/test_hands.py given lists; run films python3 test/test_films.py short; run chance python3 test/test_chance.py 0 1; run letters python3 test/chance.py 0 3
wait; all=0 failed=0
for n in paper lay moves memory picks dots web hands films chance letters; do
    cat "$T/$n"; set -- $(grep -E '^[0-9]+ checks, [0-9]+ failed' "$T/$n" | tail -1)
    if [ -z "$1" ]; then echo "FAILED: $n ended before its time: $(tail -1 "$T/$n")"; set -- 1 checks, 1; fi
    all=$((all + $1)); failed=$((failed + $3))
done
echo "$all checks, $failed failed"
[ $failed = 0 ] && [ "$(cat "$T"/*.code | sort -u)" = 0 ]
