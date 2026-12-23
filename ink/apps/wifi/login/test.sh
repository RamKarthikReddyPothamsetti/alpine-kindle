#!/bin/sh
# The login service (Python 3): its pieces (page, net), then the whole of it against a made-up firewall, a made-up wpa_supplicant and a made-up clock, then the real program
# as a process, then broken copies, to prove that the tests notice. Last line: "N checks, M failed". Needs python3 and openssl; nothing outside temporary folders is touched.
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"; pkill -f "$T" 2> /dev/null' EXIT
P=test
python3 $P/test_page.py > "$T/r-page" 2>&1 &
python3 $P/test_net.py > "$T/r-net" 2>&1 &
python3 $P/test_process.py > "$T/r-process" 2>&1 &
for g in "A B" "C D" "E W" "F" "G H I J"; do python3 $P/test_login.py $g > "$T/r-login-${g%% *}" 2>&1 & done
wait
N=0
broken() { # what is broken, the file, the sed command, which test file, which groups of it
    N=$((N + 1))
    (
        D="$T/b$N"; mkdir -p "$D" && cp ./*.py "$D/" && sed "$3" "$2" > "$D/$2"
        if cmp -s "$2" "$D/$2"; then echo "FAILED: nothing was broken: $1"; exit; fi
        LOGIN_DIR="$D" python3 $P/$4 $5 > "$D/log" 2>&1 && echo "FAILED: not noticed: $1" || echo "noticed: $1"
    ) > "$T/broken$N" 2>&1 &
    [ $((N % 4)) = 0 ] && wait
}
broken "the password goes to any server" login.py 's/ and host == self.conf.host/ and True/' test_login.py A
broken "the password goes over plain http" login.py 's/return u.scheme == "https" and/return u.scheme in ("http", "https") and/' test_login.py A
broken "a form that came by plain http is used" login.py '/self.allow(form_page.url)/d' test_login.py B
broken "a form with method GET is used" login.py 's/if form.method != "post":/if False:/' test_login.py B
broken "a refused password is tried for ever" login.py 's/^TRIES = 3 /TRIES = 99 /' test_login.py C
broken "a refused password is tried again at once" login.py 's/^RETRY = 300 /RETRY = 1 /' test_login.py C
broken "no answer to the password counts as a refusal" login.py 's/^            self.silent()$/            self.refused("unclear")/' test_login.py C
broken "a certificate that is not valid is trusted" net.py 's/if sha != self.pin:/if False:/' test_net.py
broken "the address of the logout is in the log" login.py 's/self.files.log("logging out to log in again")/self.files.log("logging out " + s.logout)/' test_login.py E
broken "no quiet time after waking" login.py 's/if now < max(self.quiet, self.down + BLIP):/if False:/' test_login.py F
broken "the network is not looked at before the password" login.py 's/raise Changed()/pass/' test_login.py H
broken "the Kindle sleeps and the end does not move" login.py 's/self.session.older(jump)/pass/' test_login.py E
broken "the end is never found by the number on the page" login.py 's/if self.act_at() > now + SOON:/if True:/' test_login.py E
broken "a login that the server ends early is not learned" login.py 's/self.cap = min(self.cap or lived, lived)/pass/' test_login.py D
broken "the name of the Wi-Fi is not unescaped" login.py 's/ssid=link.unescape(values\["ssid"\].encode())/ssid=values["ssid"].encode()/' test_login.py H
broken "an answer that is too long is read whole" net.py 's/answer.read(self.size + 1)/answer.read(self.size * 100000)/' test_login.py F
broken "a request has no limit of time" net.py 's/threading.Timer(self.limit, self.cut)/threading.Timer(1000, self.cut)/' test_net.py
broken "a cookie goes to plain http" net.py 's/self.jar.setdefault((host, secure), {})/self.jar.setdefault(host, {})/' test_net.py
broken "the file 'now' stays" login.py 's/            self.files.drop(self.now_path)/            pass/' test_process.py
broken "two copies run" login.py 's/fcntl.LOCK_EX | fcntl.LOCK_NB/fcntl.LOCK_SH | fcntl.LOCK_NB/' test_process.py
broken "a file is written in place" login.py 's/os.replace(path + ".tmp", path)/open(path, "w").write(text)/' test_login.py J
wait
cat "$T"/broken*
cat "$T"/r-* | grep -v '^[0-9]* checks, ' | head -40
C=0; M=0
for f in "$T"/r-*; do l=$(grep '^[0-9]* checks, ' "$f" | tail -1); [ -n "$l" ] || { C=$((C + 1)); M=$((M + 1)); continue; }; C=$((C + ${l%% *})); M=$((M + $(echo "$l" | sed 's/.*, \([0-9]*\) failed/\1/'))); done
M=$((M + $(cat "$T"/broken* | grep -c '^FAILED')))
echo "$C checks, $M failed"
[ "$M" = 0 ]
