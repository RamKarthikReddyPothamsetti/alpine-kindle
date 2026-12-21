#!/usr/bin/env python3
"""Joint test: the Wi-Fi app's Campus login page (stand-in sim-wifi) starts the REAL apps/campus/campus.py, which logs in to a
practice login page (a firewall of ours, HTTPS with a certificate of our own CA, on this Mac only). Checks the states the page
shows, the network name in wpa_cli's escaped form on both sides, the "service did not start" words, and that the password is
never in a log, a process's arguments, the state file, the token file or any other file.
Build first: cd apps && ./build.sh simapp wifi. Run: python3 tests/test_campus_joint.py [case ...]
Written by the author of the code under test (self-written); the portal is a small stand-in written from campus/CONTRACT.md.
The real service is stood in front of by a shell script as `python3`: it turns the Kindle's paths into the stand-in's folder and adds
only --probe, --ca, --resolve and --scale (tests), exactly as CONTRACT.md allows. Nothing leaves this Mac (127.0.0.1)."""
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import common
import test_wifi as tw
from wpa_ctrl import control

HERE = Path(__file__).resolve().parent
CAMPUS = HERE.parent / 'campus' / 'campus.py'
HOST, USER, SECRET, SCALE = 'portal.example', 'student9f3a', 'S3cretPass7b2c', 20
TZ_MIN = 330  # the page's default time zone
WRAP = r'''#!/bin/sh
# python3 for the stand-in: records how the page started it, then runs the real service on the stand-in's folder.
[ -n "$NO_SERVICE" ] && exit 127
echo $$ > "$SIM_ROOT/campus.pid"
printf '%s\n' "$@" > "$SIM_ROOT/campus.argv"
# the stand-in has already put its folder in front of /root and /run, but not /var/log
exec env PATH="$SIM_ROOT/svc:$PATH" "$REAL_PY" "$1" "$2" "$3" "$4" "$5" "$6" "$SIM_ROOT$7" \
    --probe "http://$HOST:$HTTP_PORT/generate_204" ${CA_FILE:+--ca "$CA_FILE"} --resolve "$HOST=127.0.0.1" --scale "$SCALE"
'''
WPA = r'''#!/bin/sh
# the only wpa_cli call of both sides is "status"; the name is printed as wpa_cli prints it (escaped)
while [ "$1" = -p ] || [ "$1" = -i ]; do shift 2; done
[ "$1" = status ] && [ -n "$CONNECTED" ] && printf 'wpa_state=COMPLETED\nid=0\nssid=%s\nip_address=192.0.2.1\n' "$CONNECTED"
exit 0
'''


def openssl(*a):
    subprocess.run(['openssl', *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_certs(d):
    d = Path(d)
    key = ['-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes']
    openssl('req', '-x509', *key, '-keyout', d / 'ca.key', '-out', d / 'ca.pem', '-days', '30', '-subj', '/CN=Joint Test CA',
            '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
    openssl('req', *key, '-keyout', d / 'leaf.key', '-out', d / 'leaf.csr', '-subj', '/CN=' + HOST)
    (d / 'leaf.ext').write_text(f'subjectAltName=DNS:{HOST}\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n')
    openssl('x509', '-req', '-in', d / 'leaf.csr', '-CA', d / 'ca.pem', '-CAkey', d / 'ca.key', '-CAcreateserial', '-out', d / 'leaf.pem',
            '-days', '30', '-extfile', d / 'leaf.ext')
    der = ssl.PEM_cert_to_DER_cert((d / 'leaf.pem').read_text())
    return hashlib.sha256(der).hexdigest()


class Portal:
    """The practice firewall: plain HTTP answers every address with the login page's address (probe: 204 once logged in); HTTPS shows the form."""

    def __init__(self, certs, password=SECRET):
        self.magic, self.token, self.password = secrets.token_hex(8), None, password
        self.posts, self.requests, self.logged_in, self.lock = [], [], False, threading.Lock()
        portal = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.0'

            def log_message(self, *a):
                pass

            def send(self, code, body=b'', head=()):
                self.send_response(code)
                for k, v in head:
                    self.send_header(k, v)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                with portal.lock:
                    portal.requests.append(self.path)
                    if not self.server.secure:
                        if portal.logged_in:
                            return self.send(204)
                        return self.send(302, b'', [('Location', f'https://{HOST}:{portal.https.server_port}/fgtauth?{portal.magic}')])
                    u = urlsplit(self.path)
                    if u.path == '/fgtauth' and u.query == portal.magic:
                        form = (f'<form method="post" action="https://{HOST}:{portal.https.server_port}/"><input type="hidden" name="4Tredir" value="/">'
                                f'<input type="hidden" name="magic" value="{portal.magic}"><input type="text" name="username">'
                                '<input type="password" name="password"></form>')
                        return self.send(200, form.encode(), [('Content-Type', 'text/html')])
                    if u.path == '/logout' and u.query == portal.token:
                        portal.logged_in = False
                        return self.send(200, b'bye')
                    self.send(404)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
                f = {k: v[0] for k, v in parse_qs(body).items()}
                with portal.lock:
                    portal.posts.append(f)
                    good = f.get('username') == USER and f.get('password') == portal.password and f.get('magic') == portal.magic
                    if good:
                        portal.logged_in, portal.token = True, secrets.token_hex(8)
                        page = f'<script>window.location="https://{HOST}:{portal.https.server_port}/keepalive?{portal.token}"</script>'
                    else:
                        page = '<p>Authentication failed. Please try again.</p>'
                    self.send(200, page.encode(), [('Content-Type', 'text/html')])

        class Server(http.server.ThreadingHTTPServer):
            def handle_error(self, *a):  # a client that refuses the certificate ends the handshake: that is part of the tests
                pass
        self.http = Server(('127.0.0.1', 0), H)
        self.https = Server(('127.0.0.1', 0), H)
        self.http.secure, self.https.secure = False, True
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(Path(certs) / 'leaf.pem', Path(certs) / 'leaf.key')
        self.https.socket = ctx.wrap_socket(self.https.socket, server_side=True)
        for s in (self.http, self.https):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    def stop(self):
        for s in (self.http, self.https):
            s.shutdown()
            s.server_close()


def run(name, o):
    work = Path(tw.WORK) / ('j-' + name)
    certs = work / 'certs'
    certs.mkdir(parents=True)
    fp = make_certs(certs)
    portal = Portal(certs, o.get('portal_password', SECRET))
    root = work / 'root'
    for d in ('bin', 'tmp', 'etc', 'run/own', 'proc', 'sys', 'mnt/us/linux', 'root/apps', 'var/log'):
        (root / d).mkdir(parents=True)
    shutil.copy(CAMPUS, root / 'root/apps/campus.py')
    for cmd in ('wpa_cli', 'ip', 'iw', 'udhcpc'):  # the app's helpers: the Wi-Fi tests' own stand-in
        (root / 'bin' / cmd).write_text(tw.FAKE)
        (root / 'bin' / cmd).chmod(0o700)
    (root / 'bin/python3').write_text(WRAP)
    (root / 'bin/python3').chmod(0o700)
    (root / 'svc').mkdir()  # what the service finds as wpa_cli (it needs the one call "status")
    (root / 'svc/wpa_cli').write_text(WPA)
    (root / 'svc/wpa_cli').chmod(0o700)
    (root / 'scan').write_text('bssid / frequency / signal level / flags / ssid\n02:00:00:00:00:01\t2412\t-35\t[WPA2-PSK-CCMP][ESS]\tCafe\n')
    (root / 'mnt/us/linux/wifi.conf').write_bytes(tw.OLD)
    conf = root / 'root/.campus.conf'
    base = dict(tw.GOOD, ssid=o.get('ssid', 'Cafe'), host=HOST, user=USER, password=SECRET)
    if o.get('conf', True):
        conf.write_text(json.dumps(dict(base, **o.get('over', {}))) + '\n')
        conf.chmod(0o600)
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=tw.SHELL, SSID='Cafe', HASH='', FAULT='', MODE='', IDENT='', NTHASH='',
               SIM_REALTIME='1', CONNECTED=o.get('connected', o.get('ssid', 'Cafe')), REAL_PY=sys.executable, HOST=HOST, HTTP_PORT=str(portal.http.server_port),
               CA_FILE='' if o.get('no_ca') else str(certs / 'ca.pem'), SCALE=str(SCALE))
    env.pop('INK_NO_SHELL', None)
    if o.get('no_service'):
        env['NO_SERVICE'] = '1'
    script = ['wait 5000', 'tap 850 117', 'wait 700'] + o['script'] + o.get('end', ['tap 70 110', 'wait 500'] * 2)
    seen_args, stop = [], threading.Event()

    def watch():  # every process's argument line that names the service (a password there would show)
        while not stop.is_set():
            ps = subprocess.run(['ps', '-axww', '-o', 'args='], capture_output=True, text=True).stdout
            seen_args.extend(l for l in ps.splitlines() if 'campus.py' in l and str(root) in l)
            time.sleep(0.25)
    threading.Thread(target=watch, daemon=True).start()
    pid = None
    try:
        with control(env) as fds, subprocess.Popen([tw.APP], env=env, cwd=root, pass_fds=fds, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                   stderr=subprocess.PIPE, start_new_session=True) as p:
            try:
                out, err = p.communicate(('\n'.join(script) + '\n').encode(), timeout=60)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                out, err = p.communicate()
                out += b'\nTIMEOUT'
        time.sleep(0.4)
        stop.set()
        pidfile = root / 'campus.pid'
        if pidfile.exists():  # the service lives on after the app, as on the Kindle: end it as the system would (SIGTERM)
            pid = int(pidfile.read_text())
        res = types.SimpleNamespace(root=root, out=out.decode(errors='replace'), err=err.decode(errors='replace'), rc=p.returncode, portal=portal,
                                    fp=fp, conf=conf, state=root / 'run/own/campus', seen_args=seen_args, pid=pid, work=work,
                                    log=(root / 'var/log/campus.log').read_text() if (root / 'var/log/campus.log').exists() else '',
                                    argv=(root / 'campus.argv').read_text().splitlines() if (root / 'campus.argv').exists() else None)
        res.state_text = res.state.read_text().strip() if res.state.exists() else None
        res.stopped_ok = None
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
                for _ in range(100):
                    os.kill(pid, 0)
                    time.sleep(0.1)
                res.stopped_ok = False
            except ProcessLookupError:
                res.stopped_ok = True
            if res.stopped_ok is False:
                os.kill(pid, signal.SIGKILL)
        res.final_state = res.state.read_text().strip() if res.state.exists() else None
        return name, verify(name, o, res)
    finally:
        stop.set()
        portal.stop()


def until_text(res):
    """The page's words for the state file's "in UNTIL" (the page adds its time zone)."""
    n = int(res.state_text.split()[1]) + 60 * TZ_MIN
    return 'Logged in until %02d:%02d' % (n // 3600 % 24, n // 60 % 60)


def verify(name, o, res):
    errors = []

    def check(ok, msg):
        if not ok:
            errors.append(msg)
    lines = res.out.splitlines()
    states = [l[len('campus state '):] for l in lines if l.startswith('campus state ')]
    check(res.rc == 0 and 'exit 0' in lines and 'TIMEOUT' not in res.out, f'the app did not leave (rc {res.rc})')
    check(not re.search('Sanitizer|runtime error', res.err), 'sanitizer')
    # --- the password and the user name: nowhere but the config and the portal ---
    allowed = {res.conf, *(res.root / 'root').glob('.campus.conf.bad*')}
    for f in res.root.rglob('*'):
        if f.is_file() and f not in allowed and f.name not in ('leaf.key', 'ca.key'):
            data = f.read_bytes()
            check(SECRET.encode() not in data, 'the password is in ' + str(f.relative_to(res.root)))
    check(SECRET not in res.out + res.err + res.log, 'the password is in the app output or the service log')
    check(not any(SECRET in a for a in res.seen_args), 'the password is in a process argument')
    check(not res.argv or not any(SECRET in a or USER in a for a in res.argv), 'secret in the arguments the page gave')
    # --- how the page started the service (CONTRACT.md: only paths) ---
    if o.get('no_service'):
        check(res.argv is None, 'a service that cannot be started was seen running')
        check('Starting...' in states and states[-1] == 'The service did not start' and states.index('Starting...') < len(states) - 1, f'states {states}')
        check(res.portal.posts == [], 'login without a service')
        return errors
    kindle_argv = [a.replace(str(res.root), '', 1) if a.startswith(str(res.root)) else a for a in res.argv or []]  # the stand-in puts its folder in front
    check(kindle_argv == ['/root/apps/campus.py', '--config', '/root/.campus.conf', '--state', '/run/own/campus', '--log', '/var/log/campus.log'],
          f'arguments {kindle_argv}')
    check(res.pid is not None and res.seen_args, 'the service never ran')
    check(res.stopped_ok is True, 'the service did not end on SIGTERM')
    check(res.final_state == 'off', f'state after SIGTERM {res.final_state!r}')
    if res.state.exists():
        check(res.state.stat().st_mode & 0o777 in (0o600, 0o644, 0o666 & ~0o22), 'state file mode')
    tok = res.root / 'run/own/campus.token'
    if tok.exists():
        check(tok.stat().st_mode & 0o777 == 0o600, 'token file mode')
    o['check'](res, check, states)
    return errors


def logged_in(res, check, states):
    check(len(res.portal.posts) == 1, f'{len(res.portal.posts)} logins instead of 1')
    if res.portal.posts:
        p = res.portal.posts[0]
        check(p.get('username') == USER and p.get('password') == SECRET and p.get('magic') == res.portal.magic and p.get('4Tredir') == '/', 'the form fields')
    check(res.state_text and res.state_text.startswith('in '), f'state {res.state_text!r}')
    if res.state_text and res.state_text.startswith('in '):
        check(until_text(res) in states, f'the page never said "{until_text(res)}"; it said {states}')
    check(res.portal.logged_in, 'the portal was not logged in')
    check(not any(SECRET in r for r in res.portal.requests), 'the password in an address')


def refused(res, check, states):
    check(res.portal.posts and all(p.get('password') == SECRET for p in res.portal.posts), 'it must try the password once')
    check(len(res.portal.posts) == 1, f'{len(res.portal.posts)} tries within the 15 s wait (the next one comes after 5 min / scale)')
    check('Refused, trying again' in states, f'the page never showed the refusal: {states}')
    check(not any('Logged in' in s for s in states), 'logged in with a wrong password')


def away(res, check, states):
    check(res.portal.posts == [] and not res.portal.requests, 'it acted on another network')
    check('Not on this network' in states, f'states {states}')


def badcert(res, check, states):
    check(res.state_text is not None, 'no state')
    check('The certificate is not valid' in states, f'the page never said the certificate is bad: {states}')
    check(res.portal.posts == [], 'the password was sent to a certificate that is not trusted')


def accepted(res, check, states):
    check('The certificate is not valid' in states, f'states {states}')
    check(json.loads(res.conf.read_text()).get('pin') == res.fp, 'the pin is not the certificate of the portal')
    check('campus message Certificate accepted' in res.out, 'no confirmation')
    logged_in(res, check, states)
    check(len(states) > 2 and 'Logged' in states[-1], f'after the pin: {states}')


ON, NETWORK, ACCEPT = tw.at('on'), tw.at('network'), tw.at('accept')
WAIT = ['wait 7000']


def cases():
    yield 'happy', dict(script=ON + WAIT, check=logged_in)
    # the network name: the page keeps what wpa_cli prints (escaped); the service compares the same form
    yield 'name-plain', dict(ssid='', over=dict(ssid=''), connected='Cafe', script=NETWORK + ON + WAIT, check=logged_in)
    yield 'name-utf8', dict(ssid='', over=dict(ssid=''), connected='Caf\\xc3\\xa9', script=NETWORK + ON + WAIT, check=logged_in)
    yield 'name-quote', dict(ssid='', over=dict(ssid=''), connected='a\\"b\\\\c d', script=NETWORK + ON + WAIT, check=logged_in)
    yield 'name-typed', dict(ssid='Caf\\xc3\\xa9', connected='Caf\\xc3\\xa9', script=ON + WAIT, check=logged_in)
    yield 'other-network', dict(ssid='Other', connected='Cafe', script=ON + ['wait 4000'], check=away)
    yield 'wrong-password', dict(portal_password='another', script=ON + ['wait 6000'], check=refused)
    yield 'no-service', dict(no_service=True, script=ON + ['wait 12500'])
    yield 'bad-certificate', dict(no_ca=True, script=ON + ['wait 6000'], check=badcert)
    yield 'accept-certificate', dict(no_ca=True, script=ON + ['wait 5000'] + ACCEPT + ['wait 6000'], check=accepted)


if __name__ == '__main__':
    if not tw.APP.exists():
        sys.exit('build first: cd apps && ./build.sh simapp wifi')
    todo = [(n, o) for n, o in cases() if not sys.argv[1:] or n in sys.argv[1:]]
    if not todo:
        sys.exit('unknown case')
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda c: run(*c), todo))
    bad = 0
    for n, errors in results:
        if errors:
            bad += 1
            print('FAIL', n, '; '.join(errors), ' repeat: python3 tests/test_campus_joint.py', n)
    print(len(results), 'cases,', bad, 'failed')
    sys.exit(bool(bad))
