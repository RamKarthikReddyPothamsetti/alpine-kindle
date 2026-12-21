#!/usr/bin/env python3
"""SPEC-1B 0,3 and SPEC-keys, user name + password networks (EAP) and the Campus login page (work/p-campus/TASK-WIFI.md).
Build simapp wifi, then run test_wifi.py [case ...]. Written by the author of the code, not by a second hand. Under load the real
helper programs answer late: repeat a failed case alone before you believe it."""
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import types
from concurrent.futures import ThreadPoolExecutor

import common

sys.path.insert(0, os.path.join(common.APPS, 'sim'))
from wpa_ctrl import control

APP = Path(common.SIM_DIR) / 'sim-wifi'
os.environ.setdefault('ALPINE_WORK', common.SIM_DIR)
WORK = Path(common.work_dir('wifi'))
SHELL = common.shell_copy(WORK, 'shell')
OLD = b'ctrl_interface=/run/wpa_supplicant\nnetwork={\n ssid="Old"\n key_mgmt=NONE\n}\n'
PASS = 'abc12345'
BACK = ['tap 70 110', 'wait 500']
ROW = ['wait 3000', 'tap 300 490', 'wait 1100']
K1, K2, POS, SPOS, DONE, DONE2 = {}, {}, {}, {}, [], []
KEY1_LINE = b''
FAKE = r'''#!/bin/sh
cd "$SIM_ROOT"
umask 077
cmd=${0##*/}
if [ "$cmd" = wpa_cli ]; then
    while [ "$1" = -p ] || [ "$1" = -i ]; do shift 2; done
    cmd=$1
fi
conf=mnt/us/linux/wifi.conf
if [ "$cmd" = udhcpc ]; then
    while [ ! -f requested ]; do /bin/sleep 0.05; done
fi
echo "$cmd" >> calls
if [ "$cmd" = set_network ]; then
    case "$3" in psk|identity|password) [ "$#" = 3 ] || echo argv >> calls;; esac
fi
if [ "$cmd" = status ] && [ -f run/own/campus.now ]; then # the service sees "Log in now" at the next look
    /bin/rm run/own/campus.now
    printf 'trying\n' > run/own/campus
fi
if [ "$cmd" = status ]; then echo x >> nstatus; fi
if [ "$cmd" = "$FAULT" ]; then
    case "$MODE" in
        restart) exit 11;;
        hang) exec /bin/sleep 30;;
        late) /bin/sleep 0.3;;
        fail) echo FAIL; exit 1;;
        junk) printf '\377bad\n'; exit;;
        cut) : > cut; exec /bin/sleep 30;;
        off) : > mnt/us/linux/wifi.off;;
    esac
fi
case "$cmd" in
scan_results) /bin/cat scan;;
list_networks) if [ -f listnets2 ] && [ -f selected ]; then /bin/cat listnets2; elif [ -f listnets ]; then /bin/cat listnets; else printf 'network id / ssid / bssid / flags\n0\tOld\tany\n'; if [ -f added ]; then printf '1\t%s\tany\n' "$SSID"; fi; fi;;
disable_network) echo "$2" >> disabled; echo OK;;
add_network) : > added; echo 1;;
set_network)
    case "$3" in
    ssid) echo "$4" > target; echo "$2" > id;;
    psk) python3 "$SIM_ROOT/bin/wpa_decode.py" psk | /usr/bin/grep -qx "$HASH" && : > match;;
    key_mgmt) [ "$4" = NONE ] && : > match; [ "$4" = WPA-EAP ] && : > e_key;;
    eap) [ "$4" = PEAP ] && : > e_eap;;
    phase2) [ "$4" = '"auth=MSCHAPV2"' ] && : > e_ph2;;
    identity) python3 "$SIM_ROOT/bin/wpa_decode.py" ident && : > e_id;;
    password) [ "$(/bin/cat)" = "hash:$NTHASH" ] && : > e_pw;;
    esac
    [ -f e_key ] && [ -f e_eap ] && [ -f e_ph2 ] && [ -f e_id ] && [ -f e_pw ] && : > match
    echo OK;;
select_network) echo OK; : > selected;;
remove_network) if [ "$2" = 0 ]; then : > lost; fi; if [ "$2" = 1 ]; then /bin/rm -f added; fi; echo OK;;
status)
    if [ -n "$CONNECTED" ]; then
        printf 'wpa_state=COMPLETED\nid=0\nssid=%s\nip_address=192.0.2.1\n' "$CONNECTED"
    elif [ "$MODE" = nostate ]; then
        :
    elif [ "$MODE" = fallback ] && [ -f selected ]; then
        printf 'wpa_state=COMPLETED\nid=0\nssid=Old\nip_address=192.0.2.1\n'
    elif [ -f selected ] && [ -f match ] && [ "$MODE" != wrong ]; then
        printf 'wpa_state=COMPLETED\nid=%s\nssid=%s\n' "$(/bin/cat id)" "$SSID"
        if [ "$FAULT" = udhcpc ]; then
            : > requested
            [ -f lease ] && /bin/cat lease
        else echo ip_address=192.0.2.2; fi
    else echo wpa_state=DISCONNECTED; fi;;
udhcpc) echo ip_address=192.0.2.2 > lease;;
save_config)
    # Model the daemon's snapshot without keeping the key.
    {
        [ "$(/bin/cat id)" != 0 ] && [ ! -f lost ] && /bin/cat original
        printf 'network={\n ssid=%s\n' "$(/bin/cat target)"
        [ -f match ] && /bin/cat auth
        printf '}\n'
    } > "$conf.new"
    if [ "$MODE" = staged ]; then : > cut; exec /bin/sleep 30; fi
    /bin/mv "$conf.new" "$conf"
    if [ "$MODE" = committed ]; then : > cut; exec /bin/sleep 30; fi
    echo OK;;
*) echo OK;;
esac
'''


WPA_DECODE = r"""import hashlib, os, sys
v = sys.stdin.read()
if len(v) < 2 or v[0] != '"' or v[-1] != '"':
    sys.exit(1)
out = list(v[1:-1])  # as wpa_supplicant's wpa_config_parse_string: literal from the first to the last quote mark, no escapes
if sys.argv[1] == 'psk':
    print(hashlib.sha256(''.join(out).encode()).hexdigest())
else:
    sys.exit(0 if ''.join(out) == os.environ.get('IDENT', '') else 1)
"""

def tap(x, y):
    return [f'tap {x} {y}', 'wait 150']


def typ(s):
    return typ2(s)


def escaped(raw):
    return ''.join(chr(c) if 32 <= c < 127 and c not in (34, 92) else
                   '\\' + chr(c) if c in (34, 92) else f'\\x{c:02x}' for c in raw)


def py_md4(msg):
    """MD4 as RFC 1320 lists it (not the app's loop). Checked against the RFC's own examples by the md4 case."""
    M = 0xffffffff
    rol = lambda v, n: ((v << n) | (v >> (32 - n))) & M
    f = lambda x, y, z: (x & y) | (~x & M & z)
    g = lambda x, y, z: (x & y) | (x & z) | (y & z)
    h = lambda x, y, z: x ^ y ^ z
    v = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476]
    msg += b'\x80' + b'\0' * ((55 - len(msg)) % 64) + (len(msg) * 8 % 2**64).to_bytes(8, 'little')
    for off in range(0, len(msg), 64):
        x = [int.from_bytes(msg[off + 4 * i:off + 4 * i + 4], 'little') for i in range(16)]
        save = v[:]
        plan = [(f, k, 0, s) for k, s in zip(range(16), [3, 7, 11, 19] * 4)]
        plan += [(g, k, 0x5a827999, s) for k, s in zip([0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15], [3, 5, 9, 13] * 4)]
        plan += [(h, k, 0x6ed9eba1, s) for k, s in zip([0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15], [3, 9, 11, 15] * 4)]
        for i, (fn, k, c, s) in enumerate(plan):
            t = (4 - i % 4) % 4  # abcd, dabc, cdab, bcda
            v[t] = rol((v[t] + fn(v[(t + 1) % 4], v[(t + 2) % 4], v[(t + 3) % 4]) + x[k] + c) & M, s)
        v = [(a + b) & M for a, b in zip(v, save)]
    return b''.join(a.to_bytes(4, 'little') for a in v)


def nt_hash(password):
    return py_md4(password.encode('utf-16-le')).hex()


def key_boxes(out):
    return {k: (int(l), int(t), int(r), int(b)) for k, l, t, r, b in re.findall(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', out, re.M)}


def keys_of(out):
    return {k: ((l + r) // 2, (t + b) // 2) for k, (l, t, r, b) in key_boxes(out).items()}


def keys_run(script):
    root = WORK / ('learn-' + str(len(list(WORK.glob('learn-*')))))
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux'):
        (root / d).mkdir(parents=True, exist_ok=True)
    p = root / 'bin/wpa_cli'
    p.write_text(FAKE)
    p.chmod(0o700)
    conf = root / 'mnt/us/linux/wifi.conf'
    conf.write_bytes(OLD)
    conf.chmod(0o600)
    (root / 'original').write_bytes(OLD)
    (root / 'scan').write_text('bssid / frequency / signal level / flags / ssid\n'
                              '02:00:00:00:00:00\t2412\t-35\t[WPA2-PSK-CCMP][ESS]\tCafe\n')
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=SHELL)
    env.pop('INK_NO_SHELL', None)
    with control(env) as fds:
        r = subprocess.run([str(APP)], env=env, cwd=root, input=script, text=True, capture_output=True,
                           pass_fds=fds, timeout=30)
    assert r.returncode == 0 and not re.search('Sanitizer|runtime error', r.stderr), (r.returncode, r.stderr[-300:])
    return r.stdout


def learn_keys():
    """Read the key places from the stand-in once: the letters layer and the symbol layer after ?123."""
    global K1, K2, POS, SPOS, DONE, DONE2, KEY1_LINE
    start = 'wait 3000\ntap 300 490\nwait 1100\n'
    out = keys_run(start + 'keys\nwait 100\n')
    boxes = key_boxes(out)
    POS = keys_of(out)
    sx, sy = POS['?123']
    out2 = keys_run(start + f'tap {sx} {sy}\nwait 300\nkeys\nwait 100\n')
    SPOS = keys_of(out2)
    K1 = {c: p for c, p in POS.items() if len(c) == 1}
    K2 = {c: p for c, p in SPOS.items() if len(c) == 1}
    DONE = ['tap %d %d' % POS['Done']]
    DONE2 = ['tap %d %d' % POS['Done'], 'wait 700']
    KEY1_LINE = ('key 1 %d %d %d %d' % boxes['1']).encode()


def typ2(text):
    """Taps for any text of these keys, switching the layer when it must."""
    out, symbols = [], False
    for c in text:
        want = c in K2 and c not in K1
        if want != symbols and not (c in K1 and c in K2):
            out += tap(*(POS['?123'] if not symbols else SPOS['abc']))
            symbols = want
        out += tap(*(K2 if symbols else K1)[c])
    return out


def run(case):
    name, opts = case
    if name == 'md4':
        return md4_case()
    if opts.get('campus'):
        return campus_case(name, opts)
    root = WORK / name
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/linux'):
        (root / d).mkdir(parents=True)
    for cmd in ('wpa_cli', 'ip', 'iw', 'udhcpc'):
        p = root / 'bin' / cmd
        p.write_text(FAKE)
        p.chmod(0o700)
    (root / 'bin/wpa_decode.py').write_text(WPA_DECODE)
    if 'listnets' in opts:
        (root / 'listnets').write_text(opts['listnets'])
    if 'listnets2' in opts:
        (root / 'listnets2').write_text(opts['listnets2'])
    conf = root / 'mnt/us/linux/wifi.conf'
    conf.write_bytes(OLD)
    conf.chmod(0o600)
    (root / 'original').write_bytes(OLD)
    (root / 'run/udhcpc.wlan0.pid').write_text('4242')
    raw = opts.get('ssid', b'Cafe')
    names = opts.get('names', [raw])
    flags = '[ESS]' if opts.get('open') else '[WPA2-EAP-CCMP][ESS]' if opts.get('eap') else '[WPA2-PSK-CCMP][ESS]'
    level = opts.get('signal', -35)
    rows = [f'02:00:00:00:00:{i:02x}\t2412\t{level-i}\t{flags}\t{escaped(s)}\n' for i, s in enumerate(names)]
    (root / 'scan').write_text('bssid / frequency / signal level / flags / ssid\n' + ''.join(rows))
    password = opts.get('password', PASS)
    typed = opts.get('typed', password)
    user = opts.get('user', 'student1')
    nt = nt_hash(password)
    digest = hashlib.sha256(password.encode()).hexdigest()
    auth = b' key_mgmt=NONE\n' if opts.get('open') else b' psk=' + digest.encode() + b'\n'
    if opts.get('eap'):
        auth = (f' key_mgmt=WPA-EAP\n eap=PEAP\n identity="{user}"\n password=hash:{nt}\n phase2="auth=MSCHAPV2"\n').encode()
    (root / 'auth').write_bytes(auth)
    new = OLD + b'network={\n ssid=' + raw.hex().encode() + b'\n' + auth + b'}\n'
    fault, mode = opts.get('fault', ('', ''))
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=SHELL, SSID=escaped(raw),
               HASH=digest, FAULT=fault, MODE=mode, IDENT=user, NTHASH=nt)
    env.pop('INK_NO_SHELL', None)
    edit = opts['edit'] if 'edit' in opts else typ2(user) + DONE2 + typ2(typed) if opts.get('eap') else typ(typed)
    script = opts.get('start', ROW) + ([] if opts.get('open') else edit + DONE)
    script += opts.get('end', ['wait 5000'] + BACK)
    errors = []
    def check(ok, msg):
        if not ok:
            errors.append(msg)
    if opts.get('cancel'):
        script = opts['start'] + BACK
    cutting = mode in ('cut', 'staged', 'committed')
    # The simulator suppresses SIGUSR1. Start the client on the first associated status.
    dhcp = None
    if fault == 'udhcpc':
        dhcp = subprocess.Popen([root/'bin/udhcpc'], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
    with control(env) as fds, subprocess.Popen([APP], env=env, cwd=root, pass_fds=fds,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, start_new_session=True) as p:
        data = ('\n'.join(script)+'\n').encode()
        deadline = time.monotonic() + (6 if mode == 'hang' and not dhcp else 18)
        while True:
            try:
                out, err = p.communicate(data, timeout=0.2)
                check(not cutting, 'kill missed')
                break
            except subprocess.TimeoutExpired:
                data = None
                if not (root/'cut').exists() and time.monotonic() < deadline:
                    continue
                os.killpg(p.pid, signal.SIGKILL)
                out, err = p.communicate()
                check(cutting and (root/'cut').exists(), 'Back blocked')
                break
    if dhcp:
        try:
            reply, log = dhcp.communicate(timeout=0.5)
        except subprocess.TimeoutExpired:
            os.killpg(dhcp.pid, signal.SIGKILL)
            reply, log = dhcp.communicate()
        out += reply
        err += log
    calls = (root / 'calls').read_text().splitlines() if (root / 'calls').exists() else []
    check(not re.search(b'Sanitizer|runtime error', err), 'sanitizer')
    if mode == 'restart':
        check(b'exit 11' in out, 'child exit 11 ignored')
    elif not cutting and not errors:
        check(p.returncode == 0, 'crash')
        if name != 'power':
            check(b'exit 0' in out, 'Back failed')
    check('argv' not in calls, 'password in argv')
    check(password.encode() not in out+err and typed.encode() not in out+err, 'password in output')
    check(nt.encode() not in out+err, 'hash in output')
    for f in root.rglob('*'):
        if f.is_file() and (password.encode() in f.read_bytes() or typed.encode() in f.read_bytes()):
            check(f == conf and not f.stat().st_mode & 0o004 and not opts.get('eap'), 'password in ' + f.name)
    saved = conf.read_bytes() if conf.exists() else b''
    check(saved in (OLD, new), 'lost network or partial save')
    if cutting:
        check(saved == (new if mode == 'committed' else OLD), 'wrong snapshot after kill')
    if fault:
        check(fault in calls, 'fault not reached')
    failed = fault in ('add_network', 'set_network', 'save_config', 'select_network') and mode in ('fail', 'junk')
    if mode in ('wrong', 'fallback', 'off') or opts.get('cancel') or failed or typed != password:
        check(saved == OLD, 'changed configuration')
        if mode != 'off' and fault != 'save_config':
            check('save_config' not in calls, 'saved failed join')
    if name == 'external':
        check('key Done' not in out.decode(errors='replace') and calls[-1] == 'scan', 'off ignored')
    if name == 'last':
        first, last = [common.load_pgm(root / f) for f in ('first', 'last')]
        check(first and last and common.pic_diff(first, last, 440), 'list did not scroll')
    if name == 'eight':
        check(KEY1_LINE in out, 'expected the learned key 1 box')
    if opts.get('cancel'):
        check('select_network' not in calls, 'unexpected connect')
    elif typed != password:
        check('remove_network' in calls and not (root / 'match').exists(), 'no rollback')
    elif not fault or fault == 'udhcpc':
        check((root / 'target').exists() and (root / 'target').read_text().strip() == raw.hex(), 'wrong target')
        check((root / 'match').exists(), 'password or key management mismatch')
        if not mode or mode == 'late' and not dhcp:
            check(saved == new, 'not saved')
    if opts.get('eap'):
        check(b"Certificate can't be checked" in out, 'no certificate line before the questions')
    if mode == 'wrong':
        check('remove_network' in calls, 'no rollback')
    if name == 'connectback':
        check(calls.count('status') < 6, 'Back ignored during connect')
    if name == 'power':
        check(b'sleep' in out, 'no sleep')
    if name == 'toggle':
        check('disconnect' in calls and 'reconnect' in calls and not (root/'mnt/us/linux/wifi.off').exists(), 'toggle')
    if name == 'keep-on-enable-fail':
        check(saved == new and 'save_config' in calls, 'working join rolled back when enable_others failed')
    if name == 'daemon-disabled':
        dis = (root / 'disabled').read_text().split() if (root / 'disabled').exists() else []
        check('0' not in dis, 'a daemon-disabled saved network was disabled again after a join')
    if name == 'external-remove':
        check(saved == new and 'save_config' in calls, 'unrelated removal rolled back a good join')
    if name == 'nostate':
        import test_ai_app as A
        dump = str(root / 'toast.pgm')
        oldt = A.find_text_boxes(dump, A.FONT_BOLD, 40, "Couldn't read saved networks")
        newt = A.find_text_boxes(dump, A.FONT_BOLD, 40, "Wi-Fi isn't running")
        check(oldt == [] and newt is not None and len(newt) >= 1, f'no-state join gives the right reason: old={len(oldt or [])} new={len(newt or [])}')
    return name, errors


def md4_case():
    """The app's MD4 and NT hash, compiled alone, against the RFC's examples and against py_md4 (which must pass the same examples)."""
    errors = []
    rfc = [(b'', '31d6cfe0d16ae931b73c59d7e0c089c0'), (b'a', 'bde52cb31de33e46245e05fbdbd6fb24'),
           (b'abc', 'a448017aaf21d8525fc10ae87aa6729d'), (b'message digest', 'd9130a8164549fe818874806e1c7014b'),
           (b'abcdefghijklmnopqrstuvwxyz', 'd79e1c308aa5bbcdeea8ed63df412da9'),
           (b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', '043f8582f241db351ce627e153e7f0e4'),
           (b'1234567890' * 8, 'e33b4ddc9c38f2199c3e7b164fcc0536')]
    nts = [('', '31d6cfe0d16ae931b73c59d7e0c089c0'), ('password', '8846f7eaee8fb117ad06bdd830b7586c'),
           ('clientPass', '44ebba8d5312b8d611474411f56989ae'), ('123456', '32ed87bdb5fdc5e9cba88547376818d4')]
    for msg, want in rfc:
        if py_md4(msg).hex() != want:
            errors.append('py_md4 itself is wrong for ' + repr(msg[:12]))
    text = (Path(common.APPS) / 'build/simapp-wifi/src/ui/wifi.c').read_text()
    part = text[text.index('/* md4 begin'):text.index('/* md4 end */')]
    d = WORK / 'md4'
    d.mkdir()
    (d / 'md4.c').write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n'
        'static void mem_wipe(void *p, size_t n) { volatile unsigned char *v = p; while (n--) *v++ = 0; }\n' + part + r"""
int main(void) {
    char line[2048];
    while (fgets(line, sizeof line, stdin)) {
        unsigned char b[1024] = {0}, h[16];
        size_t n = 0;
        for (char *p = line + 2; p[0] && p[0] != '\n' && n < 1000; p += 2) { unsigned v; sscanf(p, "%2x", &v); b[n++] = (unsigned char)v; }
        if (line[0] == 'm') {
            md4(b, n, h);
            for (int i = 0; i < 16; i++) printf("%02x", h[i]);
            puts("");
        } else {
            char hex[33];
            puts(nt_hash((char *)b, hex) ? hex : "BAD");
        }
    }
}
""")
    r = subprocess.run(['cc', '-std=gnu11', '-O1', '-Wall', '-Werror', '-fsanitize=address,undefined', '-o', d / 'md4', d / 'md4.c'],
                       capture_output=True)
    if r.returncode:
        return 'md4', ['compile: ' + r.stderr.decode()[:300]]
    asks, want = [], []
    for msg, w in rfc:
        asks.append('m ' + msg.hex()), want.append(w)
    for msg in [bytes(range(1, 256))[:n] for n in (54, 55, 56, 57, 63, 64, 65, 119, 120, 121, 127, 128, 200, 254)]:
        asks.append('m ' + msg.hex()), want.append(py_md4(msg).hex())
    for pw, w in nts:
        if nt_hash(pw) != w:
            errors.append('py nt_hash is wrong for ' + repr(pw))
        asks.append('n ' + pw.encode().hex()), want.append(w)
    for pw in ['Passw0rd!', 'p\u00e4ssw\u00f6rd', '\u65e5\u672c\u8a9e', 'x\U0001f600y', 'a' * 127, '\u20ac' * 80, '\U0001f600' * 31]:
        asks.append('n ' + pw.encode().hex()), want.append(nt_hash(pw))
    for bad in (b'\xff', b'ab\xc3', b'\xed\xa0\x80', b'\xf4\x90\x80\x80', b'\xe2\x82', b'\x80'):
        asks.append('n ' + bad.hex()), want.append('BAD')
    r = subprocess.run([d / 'md4'], input='\n'.join(asks) + '\n', capture_output=True, text=True, timeout=20)
    got = r.stdout.split()
    if r.stderr or len(got) != len(want):
        errors.append('harness: ' + r.stderr[:200] + f' {len(got)} answers for {len(want)}')
    for a, g, w in zip(asks, got, want):
        if g != w:
            errors.append(f'{a[:20]}..: {g} instead of {w}')
    return 'md4', errors


PY = r"""#!/usr/bin/env python3
# Stands in for python3 (the app starts "python3 /root/apps/campus.py ..."): it takes the lock as campus.py does, records how it was started, lives a while.
import fcntl, json, os, sys, time
root = os.environ['SIM_ROOT']
fds = sorted(int(x) for x in os.listdir('/dev/fd'))
lock = open(root + '/run/own/campus.lock', 'w')
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    sys.exit(3)
info = dict(args=sys.argv[1:], sid=os.getsid(0), fds=fds,
            null=[os.path.samestat(os.fstat(i), os.stat('/dev/null')) for i in (0, 1, 2)])
open(root + '/py.json.tmp', 'w').write(json.dumps(info))
os.rename(root + '/py.json.tmp', root + '/py.json')
time.sleep(float(os.environ.get('PY_LIFE', '2')))
"""
USER, SECRET = 'student1', 'practice-password'
ROWS = dict(on=456, network=568, user=680, password=792, host=904)
BTN = dict(now=(288, 310), accept=(784, 310))
GOOD = {'on': False, 'ssid': 'Cafe', 'user': USER, 'password': SECRET, 'host': 'fw.test', 'pin': ''}
FP = '0123456789abcdef' * 4


def conf_bytes(**kw):
    return (json.dumps(dict(GOOD, **kw)) + '\n').encode()


def at(row):
    x, y = BTN[row] if row in BTN else (536, ROWS[row])
    return [f'tap {x} {y}', 'wait 700']


def entry(row, text):
    return at(row) + typ2(text) + DONE2


def campus_run(name, o):
    """One run of the Wi-Fi app with the Campus login page opened; returns what the checks need."""
    root = WORK / name
    for d in ('bin', 'tmp', 'etc', 'run/own', 'proc', 'sys', 'mnt/us/linux', 'root/apps'):
        (root / d).mkdir(parents=True)
    for cmd in ('wpa_cli', 'ip', 'iw', 'udhcpc'):
        (root / 'bin' / cmd).write_text(FAKE)
        (root / 'bin' / cmd).chmod(0o700)
    if not o.get('nopy'):
        (root / 'bin/python3').write_text(PY)
        (root / 'bin/python3').chmod(0o700)
    (root / 'mnt/us/linux/wifi.conf').write_bytes(OLD)
    (root / 'scan').write_text('bssid / frequency / signal level / flags / ssid\n02:00:00:00:00:01\t2412\t-35\t[WPA2-PSK-CCMP][ESS]\tCafe\n')
    conf, state = root / 'root/.campus.conf', root / 'run/own/campus'
    if o.get('conf') is not None:
        conf.write_bytes(o['conf'])
        conf.chmod(0o600)
    for extra, data in o.get('files', {}).items():
        (root / extra).write_bytes(data)
    if o.get('state') is not None:
        state.write_text(o['state'])
    if o.get('readonly'):
        (root / 'root').chmod(0o500)
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=SHELL, SSID='Cafe', HASH='', FAULT='', MODE='', IDENT='', NTHASH='',
               CONNECTED=o.get('connected', 'Cafe'), PY_LIFE=str(o.get('life', 2)))
    env.pop('INK_NO_SHELL', None)
    script = ['wait 3000', 'tap 850 117', 'wait 700'] + o.get('script', []) + o.get('end', ['tap 70 110', 'wait 500'] * 2)
    lock = None
    if o.get('lock'):
        lock = open(root / 'run/own/campus.lock', 'w')
        fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        with control(env) as fds, subprocess.Popen([APP], env=env, cwd=root, pass_fds=fds, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE, start_new_session=True) as p:
            try:
                out, err = p.communicate(('\n'.join(script) + '\n').encode(), timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                out, err = p.communicate()
                out += b'\nTIMEOUT'
    finally:
        if lock:
            lock.close()
        (root / 'root').chmod(0o700)
    py = root / 'py.json'
    for _ in range(40 if o.get('starts') else 8):
        if py.exists():
            break
        time.sleep(0.05)
    return types.SimpleNamespace(root=root, out=out.decode(errors='replace'), err=err.decode(errors='replace'), rc=p.returncode, pid=p.pid,
                                 conf=conf, state=state, py=json.loads(py.read_text()) if py.exists() else None,
                                 calls=(root / 'calls').read_text().splitlines() if (root / 'calls').exists() else [],
                                 nstatus=len((root / 'nstatus').read_text().split()) if (root / 'nstatus').exists() else 0)


def campus_case(name, o):
    c = campus_run(name, o)
    errors = []

    def check(ok, msg):
        if not ok:
            errors.append(msg)
    lines = c.out.splitlines()
    check(c.rc == 0 and 'exit 0' in lines and 'TIMEOUT' not in c.out, f'did not leave (rc {c.rc})')
    check(not re.search('Sanitizer|runtime error', c.err), 'sanitizer')
    check('campus page' in lines, 'the page did not open')
    check(SECRET not in c.out + c.err and USER not in c.out + c.err, 'secret in output')
    check(not c.py or not any(SECRET in x or USER in x for x in c.py['args']), 'secret in an argument')
    allowed = {c.conf, *(c.root / 'root').glob('.campus.conf.bad*'), *(c.root / f for f in o.get('files', {}))}
    for f in c.root.rglob('*'):
        if f.is_file() and f not in allowed:
            check(SECRET.encode() not in f.read_bytes(), 'password in ' + f.name)
    check(not (c.root / 'root/.campus.conf.tmp').exists(), 'temporary file left')
    if c.conf.exists():
        check(c.conf.stat().st_mode & 0o777 == 0o600, 'config mode ' + oct(c.conf.stat().st_mode & 0o777))
    o['check'](c, check)
    return name, errors


def saved(c):
    return json.loads(c.conf.read_text()) if c.conf.exists() else None


def states():
    until = int(datetime.datetime(2026, 12, 20, 9, 5, tzinfo=datetime.timezone.utc).timestamp())
    for k, (state, words) in enumerate([(f'in {until}', 'Logged in until 14:35'), ('away', 'Not on this network'),
                         ('online', 'Online, not logged in by the Kindle'), ('trying', 'Logging in...'),
                         ('refused 1', 'Refused, trying again'), ('stopped', 'Stopped: check the password'),
                         ('unclear', 'The login page was not understood'), ('badcert ' + FP, 'The certificate is not valid'),
                         ('noanswer', 'No answer'), ('off', 'Starting...'), ('', 'Starting...'), ('sideways 7', 'Unknown state'),
                         ('in 0', 'Logged in')]):
        yield f'c-state-{k}', dict(campus=True, conf=conf_bytes(on=True), state=state + '\n' if state else None,
              check=lambda c, check, w=words: check(f'campus state {w}' in c.out.splitlines(), f'state line is not "{w}"'))
    yield 'c-state-off', dict(campus=True, conf=conf_bytes(), state='in 5\n',
          check=lambda c, check: check('campus state Off' in c.out.splitlines(), 'a switched-off config must say Off'))
    yield 'c-state-long', dict(campus=True, conf=conf_bytes(on=True), state='badcert ' + 'f' * 5000 + '\n',
          check=lambda c, check: check('campus state The certificate is not valid' in c.out.splitlines(), 'long state line'))


def campus_cases():
    def opened(c, check):
        check('campus state Off' in c.out.splitlines() and not c.conf.exists() and not c.py, 'opening the page must change nothing')
    yield 'c-open', dict(campus=True, check=opened)

    def setup(c, check):
        check(saved(c) == dict(GOOD, on=True), f'config {saved(c)}')
        started(c, check)
    def started(c, check):
        check(c.py is not None, 'service not started')
        if c.py:
            a = [x.replace(str(c.root), '') for x in c.py['args']]
            check(a == ['/root/apps/campus.py', '--config', '/root/.campus.conf', '--state', '/run/own/campus', '--log', '/var/log/campus.log'], f'arguments {a}')
            check(c.py['sid'] != c.pid and c.py['sid'] > 1, 'not in its own session')
            check(len([f for f in c.py['fds'] if f > 2]) <= 1 and c.py['null'] == [True] * 3, f'open files {c.py["fds"]} {c.py["null"]}')
    yield 'c-setup', dict(campus=True, starts=True, script=at('network') + entry('user', USER) + entry('password', SECRET) + entry('host', 'fw.test') + at('on'), check=setup)
    yield 'c-on', dict(campus=True, starts=True, conf=conf_bytes(), script=at('on'), check=setup)
    yield 'c-lock', dict(campus=True, lock=True, conf=conf_bytes(), script=at('on'),
                         check=lambda c, check: check(saved(c)['on'] is True and c.py is None, 'a held lock must stop the start'))
    yield 'c-off', dict(campus=True, conf=conf_bytes(on=True), state='trying\n', script=at('on'),
                        check=lambda c, check: check(saved(c) == GOOD and c.py is None, 'switching off'))

    def needs(c, check):
        check([l for l in c.out.splitlines() if l.startswith('campus message')] ==
              ['campus message Choose the network first', 'campus message Enter the user name first'], 'messages')
        check(saved(c) == dict(GOOD, user='', password='', host='fw.example'), f'config {saved(c)}')
    yield 'c-needs', dict(campus=True, script=at('on') + ['wait 2000'] + at('network') + at('on'), check=needs)
    yield 'c-needs-host', dict(campus=True, conf=conf_bytes(host='fw.example'), script=at('on'),
          check=lambda c, check: check('campus message Set the login server first' in c.out and saved(c)['on'] is False and not c.py, 'default server'))
    yield 'c-badhost', dict(campus=True, conf=conf_bytes(), script=entry('host', 'a_b'),
          check=lambda c, check: check('campus message Use a name like fw.example' in c.out and saved(c) == GOOD, 'bad host name'))
    yield 'c-pin', dict(campus=True, conf=conf_bytes(pin=FP), script=entry('host', 'x'),
          check=lambda c, check: check(saved(c) == dict(GOOD, host='fw.testx', pin=''), f'pin must go with the host: {saved(c)}'))
    yield 'c-quote', dict(campus=True, conf=conf_bytes(), script=entry('user', 'a"b\\c#'),
          check=lambda c, check: check(saved(c) == dict(GOOD, user='student1a"b\\c#'), f'quotes and backslash: {saved(c)}'))
    yield 'c-unicode', dict(campus=True, conf=conf_bytes(user='st\u00fcdent\U0001f600', ssid='Caf\\xc3\\xa9'), script=entry('host', 'x'),
          check=lambda c, check: check(saved(c) == dict(GOOD, user='st\u00fcdent\U0001f600', ssid='Caf\\xc3\\xa9', host='fw.testx'), f'escapes: {saved(c)}'))
    broken = b'{"on": tru'
    def bad(c, check):
        check((c.root / 'root/.campus.conf.bad').read_bytes() == broken if (c.root / 'root/.campus.conf.bad').exists() else False, 'broken file not kept')
        check(saved(c) is not None and saved(c)['ssid'] == 'Cafe', f'config {saved(c)}')
    yield 'c-bad', dict(campus=True, conf=broken, script=at('network'), check=bad)
    def bad2(c, check):
        check((c.root / 'root/.campus.conf.bad').read_bytes() == b'old', 'the older .bad was touched')
        kept = [f for f in (c.root / 'root').glob('.campus.conf.bad.*') if f.read_bytes() == broken]
        check(len(kept) == 1 and saved(c)['ssid'] == 'Cafe', 'the broken file was not kept beside the older one')
    yield 'c-bad2', dict(campus=True, conf=broken, files={'root/.campus.conf.bad': b'old'}, script=at('network'), check=bad2)
    yield 'c-empty', dict(campus=True, conf=b'', script=at('network'),
          check=lambda c, check: check((c.root / 'root/.campus.conf.bad').exists() and saved(c)['ssid'] == 'Cafe', 'empty file'))
    yield 'c-readonly', dict(campus=True, conf=conf_bytes(ssid='Other'), readonly=True, script=at('network') + ['wait 2000'],
          check=lambda c, check: check('campus message Couldn\'t save' in c.out and saved(c)['ssid'] == 'Other', 'a failed write must leave the old file'))
    ok = [b'{"on":true,"ssid":"Cafe","user":"u","password":"p","host":"fw.test","pin":""}',
          b'\n{\n  "host": "fw.test", "extra": 5, "other": null, "flag": false, "num": -1.5e3, "on": true\n}\n',
          b'{"on": true, "user": "a\\/b\\u0041\\n"}']
    for k, text in enumerate(ok):  # read as they are: "on" is true, so the page does not say Off
        yield f'c-json-ok{k}', dict(campus=True, conf=text, check=lambda c, check, text=text: check(
            'campus state Starting...' in c.out.splitlines() and c.conf.read_bytes() == text, 'a good config was not read, or opening wrote it'))
    bads = [b'{"on": true,}', b'{"on": true} x', b'{"on": {"a": 1}}', b'{"user": "a\x01b"}', b'{"user": "\\ud800"}', b'{"user": "\\q"}', b'[1, 2]',
            b'{"on" true}', b'{"on": true', b'{"password": "' + b'x' * 200 + b'"}', b'{"user": "' + b'x' * 3000 + b'"}', b'{"user": "\xff"}x', b'{"on": tru}']
    for k, text in enumerate(bads):  # not read: defaults, and the file is kept when the page writes
        yield f'c-json-bad{k}', dict(campus=True, conf=text, script=at('network'),
              check=lambda c, check, text=text: check((c.root / 'root/.campus.conf.bad').exists() and (c.root / 'root/.campus.conf.bad').read_bytes() == text
                                                      and saved(c)['ssid'] == 'Cafe', 'a broken file was not kept'))
    yield 'c-nonet', dict(campus=True, connected='', script=at('network'),
          check=lambda c, check: check('campus message Join the campus Wi-Fi first' in c.out and not c.conf.exists(), 'no network in use'))

    def now(c, check):
        check((c.root / 'run/own/campus.now').exists() is False, 'the stand-in service did not see campus.now')
        check('campus message Logging in...' in c.out and 'campus state Logging in...' in c.out.splitlines(), 'the page did not follow the state file')
        check(c.py is None, 'started a second copy while the lock is held')
    yield 'c-now', dict(campus=True, lock=True, conf=conf_bytes(on=True), state='stopped\n', script=at('now') + ['wait 4000'], check=now)
    yield 'c-now-start', dict(campus=True, starts=True, conf=conf_bytes(on=True), state='noanswer\n', script=at('now') + ['wait 500'], check=lambda c, check: started(c, check))
    yield 'c-now-off', dict(campus=True, conf=conf_bytes(), script=at('now'),
          check=lambda c, check: check('campus message Switch it on first' in c.out and not (c.root / 'run/own/campus.now').exists(), 'Log in now while off'))
    yield from states()

    def accept(c, check):
        check(saved(c) == dict(GOOD, on=True, pin=FP) and 'campus message Certificate accepted' in c.out, f'pin {saved(c)}')
    yield 'c-accept', dict(campus=True, conf=conf_bytes(on=True), state='badcert ' + FP + '\n', script=at('accept'), check=accept)
    for tag, state in (('c-noaccept', 'trying\n'), ('c-shortprint', 'badcert ' + FP[1:] + '\n'), ('c-upperprint', 'badcert ' + FP.upper() + '\n')):
        yield tag, dict(campus=True, conf=conf_bytes(on=True), state=state, script=at('accept'),
                        check=lambda c, check: check(saved(c) == dict(GOOD, on=True) and 'campus message Certificate accepted' not in c.out, 'no button, no pin'))
    def nostart(c, check):
        lines = c.out.splitlines()
        check('campus state Starting...' in lines and 'campus state The service did not start' in lines, 'no python3: Starting..., then the plain words after 10 s')
        check(lines.index('campus state Starting...') < lines.index('campus state The service did not start'), 'order')
    yield 'c-nostart', dict(campus=True, nopy=True, conf=conf_bytes(on=True), script=['wait 12500'], check=nostart)
    yield 'c-swipe', dict(campus=True, conf=conf_bytes(), script=['swipe 100 700 400 700 300', 'wait 500'], end=['tap 70 110', 'wait 500'],
          check=lambda c, check: check(c.out.count('campus page') == 1, 'swipe right = back'))
    yield 'c-power', dict(campus=True, conf=conf_bytes(), script=['wake 100', 'power', 'wait 1500'],
          check=lambda c, check: check('sleep' in c.out and 'wake' in c.out, 'the power button on the page'))


def cases():
    yield 'toggle', dict(start=['wait 3000','tap 850 340','wait 500','tap 850 340','wait 3000'], cancel=True)
    yield 'external', dict(fault=('scan','off'), start=ROW + ['keys'], cancel=True)
    yield 'scanback', dict(start=['wait 400'], cancel=True)
    yield 'connectback', dict(fault=('', 'wrong'), end=['wait 250']+BACK)
    yield 'fallback', dict(fault=('', 'fallback'))
    for cmd in ('add_network','set_network','save_config'):
        for mode in ('fail','junk','cut'):
            yield cmd+'-'+mode, dict(fault=(cmd,mode))
    yield 'weak', dict(signal=-91)
    yield 'child', dict(fault=('scan','restart'), start=['wait 3000'], cancel=True)
    for mode in ('staged','committed'):
        yield mode, dict(fault=('save_config',mode))
    yield 'eight', dict(start=ROW + ['keys'])
    yield 'long', dict(password='a'*63)
    yield 'symbols', dict(password='abc1"\\#$')
    yield 'open', dict(open=True)
    yield 'wrong', dict(fault=('', 'wrong'), end=['wait 22000'] + BACK)
    yield 'keep-on-enable-fail', dict(fault=('enable_network', 'fail'))
    yield 'daemon-disabled', dict(listnets='network id / ssid / bssid / flags\n0\tOld\tany\t[DISABLED]\n', listnets2='network id / ssid / bssid / flags\n0\tOld\tany\t[DISABLED]\n1\tCafe\tany\n')
    yield 'external-remove', dict(listnets='network id / ssid / bssid / flags\n0\tOld\tany\n', listnets2='network id / ssid / bssid / flags\n1\tCafe\tany\n')
    yield 'nostate', dict(open=True, fault=('status', 'nostate'), start=['wait 3000', 'tap 300 490'], end=['wait 1100', 'dump toast.pgm', 'wait 100'] + BACK)
    sx, sy = POS['space']
    yield 'cursor', dict(edit=typ('abc1245') + [f'down {sx} {sy}', 'wait 100', f'move {sx - 48} {sy}', 'wait 100', 'up', 'wait 150'] + typ('3'))
    dx, dy = POS['del']
    yield 'delete', dict(edit=typ(PASS+'xxx') + [f'down {dx} {dy}', 'wait 600', 'up'])
    yield 'leave', dict(start=ROW + typ('abc') + ['swipe 100 700 400 700 300','wait 500'], cancel=True)
    yield 'empty', dict(names=[], start=['wait 5000','tap 300 490'], cancel=True)
    yield 'hidden', dict(names=[b'', b'Cafe'])
    yield 'duplicate', dict(names=[b'Cafe']*2)
    for k,s in enumerate([b'a b', b'a"b', b'a\\b', b'a#$b', '🍵'.encode(), b'a\xffb', b'a'*32]):
        yield f'name{k}', dict(ssid=s)
    names = [f'ap{i:02}'.encode() for i in range(60)]
    yield 'last', dict(names=names, ssid=names[-1], open=True, start=['wait 3000', 'dump first'] +
                       ['swipe 500 1320 500 450 600','wait 500']*9 + ['dump last', 'tap 300 1350', 'wait 600'])
    for cmd in ('scan_results', 'select_network', 'udhcpc'):
        for mode in ('hang','fail','junk','late'):
            yield cmd+'-'+mode, dict(fault=(cmd,mode), end=['wait 1300']+BACK,
                 **(dict(start=['wait 5000'], cancel=True) if cmd == 'scan_results' else {}))
    yield 'power', dict(fault=('','wrong'), end=['wait 1400','power','wait 1500']+BACK)
    # user name and password networks (PEAP, MSCHAPV2): the answers are checked against py_md4's hash
    yield 'md4', {}
    yield 'eap', dict(eap=True, password='practice-password')
    yield 'eap-digits', dict(eap=True, password='abc12', user='ab1')
    yield 'eap-symbols', dict(eap=True, password='a"b\\c#$1', user='a"b\\c')
    yield 'eap-wrong', dict(eap=True, password='abc12345', typed='abc12344', end=['wait 22000'] + BACK)
    yield 'eap-cancel-user', dict(eap=True, start=ROW + ['tap 70 110', 'wait 500'], cancel=True)
    yield 'eap-cancel-password', dict(eap=True, start=ROW + typ2('abc') + DONE2 + ['tap 70 110', 'wait 500'], cancel=True)
    yield 'eap-no-user', dict(eap=True, start=ROW + DONE2, cancel=True)
    for cmd in ('add_network', 'set_network', 'save_config'):
        yield 'eap-' + cmd, dict(eap=True, fault=(cmd, 'fail'))
    yield 'eap-select_network', dict(eap=True, fault=('select_network', 'junk'), end=['wait 1300'] + BACK)
    yield from campus_cases()


if __name__ == '__main__':
    if not APP.exists():
        sys.exit(2)
    learn_keys()
    todo = [(n,o) for n,o in cases() if not sys.argv[1:] or n in sys.argv[1:]]
    if not todo:
        sys.exit('unknown case')
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, todo))
    bad = 0
    for n, errors in results:
        if errors:
            bad += 1
            print('FAIL', n, ', '.join(errors), ' repeat: python3 tests/test_wifi.py', n)
    print(len(results), 'cases,', bad, 'failed')
    sys.exit(bool(bad))
