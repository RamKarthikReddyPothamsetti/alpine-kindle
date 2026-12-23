#!/bin/sh
# The computer's side of "Ask", with a stand-in for `claude`; then broken copies, to prove that the test notices. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1
python3 test/test_ask.py "$T/all" 2> "$T/err" | grep -v '^ok ' > "$T/log"
grep -v 'checks, ' "$T/log"; set -- $(tail -1 "$T/log"); N=${1:-1} F=${3:-1}
broken() { # what is broken, the file, the sed command
    N=$((N + 1)); rm -rf "$T/b"; mkdir -p "$T/b/host" && cp -R . "$T/b/host/ask" && cp -R ../../line "$T/b/line"
    sed "$3" "$2" > "$T/b/host/ask/$2"
    if cmp -s "$2" "$T/b/host/ask/$2"; then echo "FAILED: nothing was broken: $1"; F=$((F + 1)); return; fi
    if python3 "$T/b/host/ask/test/test_ask.py" "$T/one" > "$T/b/log" 2>&1; then echo "FAILED: not noticed: $1"; F=$((F + 1)); else echo "noticed: $1"; fi
}
broken "a mark goes out before it is one" light.py 's/^        sure = .*/        sure = self.line.rstrip()/'
broken "stars in a sum are taken for marks" light.py 's/ and (c == "_" or end - i == 1) / and c == "_"/'
broken "code is read as Markdown" light.py 's/return "    " + s if s else ""/return "    " + words(s)/'
broken "Claude lives on after Stop" answer.py 's/try: os.killpg(p.pid, signal.SIGKILL)/try: pass/; s/^        p.wait()$/        pass/'
broken "the picture does not go along" answer.py 's/ if picture else \[\]/ if 0 else []/'
broken "a question is asked twice" talks.py 's/if n.get("ask") != ask: continue/continue/'
broken "half an answer counts as whole" talks.py 's/if n.pop("why", None):/if 0:/'
broken "Remove deletes" talks.py 's/^            os.replace(old, new)/            os.unlink(old)/'
broken "old talks come back at every start" talks.py 's/if os.path.exists(done) or /if /'
broken "bad old talks are not counted" talks.py 's/else: bad += 1/else: pass/'
echo "$N checks, $F failed"
[ "$F" = 0 ]
