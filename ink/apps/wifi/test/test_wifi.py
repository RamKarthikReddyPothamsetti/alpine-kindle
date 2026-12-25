"""Wi-Fi inside the real Ink on a pretend screen (core/sim.c), talking to a pretend wpa_supplicant (pretend_wpa.py) with made-up networks. Tests what he can do and what
   is done to wpa_supplicant and to the files, not the picture; the pictures are written to OUT.
   python3 test_wifi.py BIN_FOLDER OUT_FOLDER GROUP      GROUP: pages join odd fail forget campus settings   ends with "N checks, M failed" """
import json, os, shutil, signal, socket, struct, subprocess, sys, tempfile, time, zlib

BIN, OUT, GROUP = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ['INK_FONTS'] = os.path.join(HERE, '../../../../third_party/inkwell-1.2.0/fonts')
W, H = 1072, 1448
checks = failed = 0
os.makedirs(OUT, exist_ok=True)

def ok(good, what):
    global checks, failed
    checks += 1
    if not good: failed += 1; print('FAILED:', what, flush=True)

def png(path, grey):
    raw = b''.join(b'\0' + grey[y * W:(y + 1) * W] for y in range(H))
    def chunk(n, d): return struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))

def hexof(name): return name.encode('utf-8').hex()
def net(name, level, flags='[WPA2-PSK-CCMP][ESS]', **kw): return dict(ssid_hex=hexof(name), level=level, flags=flags, **kw)
NT_PASSWORD = '8846f7eaee8fb117ad06bdd830b7586c'   # the NT hash of "password"
TRICKY_NAME = 'W\u00fct "x"\\'                                       # umlaut, quote marks, a backslash
TRICKY_PASS = ('p\u00e4ss"w\\rd \'' + 'x' * 60)[:63 - 1]
while len(TRICKY_PASS.encode()) > 63: TRICKY_PASS = TRICKY_PASS[:-1]
WORLD = dict(nets=[net('Home', -48, psk='homepass1'), net('Quiet', -50, psk='quietpass1', mode='silent'), net('Cafe', -60, '[ESS]'), net('Neighbour', -66, psk='neighbour-pass'),
                   net(TRICKY_NAME, -70, psk=TRICKY_PASS), net('Campus', -76, '[WPA2-EAP-CCMP][ESS]', identity='student', nt=NT_PASSWORD),
                   net('Hidden one', -60, psk='hidden-pass1', hidden=True)],
             saved=[dict(ssid_hex=hexof('Home'), psk='homepass1')], current=0)

class Ask:  # talks to the pretend wpa_supplicant like a client would
    def __init__(self, sock, dir):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); self.mine = dir + '/test-client'; self.s.bind(self.mine); self.s.connect(sock); self.s.settimeout(3)
    def __call__(self, cmd): self.s.send(cmd.encode()); return self.s.recv(65536).decode('utf-8', 'surrogateescape')
    def state(self): return json.loads(self('TEST_STATE'))

class Sim:
    def __init__(self, world=None, panel=False, env=None, via_settings=False, files=()):
        self.dir = tempfile.mkdtemp(prefix='wf', dir='/tmp'); d = self.dir
        self.world = json.loads(json.dumps(world or WORLD)); json.dump(self.world, open(d + '/world.json', 'w'))
        for name, content in files: open(d + '/' + name, 'w').write(content)
        self.wpa = subprocess.Popen([sys.executable, HERE + '/pretend_wpa.py', d + '/wpa.sock', d, d + '/world.json'], stderr=open(d + '/wpa.err', 'w'))
        for _ in range(200):
            if os.path.exists(d + '/wpa.sock'): break
            time.sleep(.01)
        self.ask = Ask(d + '/wpa.sock', d)
        os.symlink(BIN + ('/start' if via_settings else '/wifi-home'), d + '/home'); os.symlink(BIN + '/wifi', d + '/wifi'); os.symlink(BIN + '/settings', d + '/settings')
        if panel: open(d + '/panel', 'w').close()
        open(d + '/apps.txt', 'w').write('home new %s/home\nwifi new %s/wifi\nsettings new %s/settings\n' % (d, d, d))
        e = dict(os.environ, INK_WIFI_SOCKET=d + '/wpa.sock', INK_WIFI_DIR=d, INK_WIFI_OFF=d + '/wifi.off', INK_WIFI_DHCP=d + '/dhcp', INK_WIFI_PROBE='127.0.0.1:1',
                 INK_CAMPUS_SETTINGS=d + '/campus.conf', INK_CAMPUS_STATE=d + '/campus-state', INK_CAMPUS_PROGRAM=d + '/campus-stub.py', INK_CAMPUS_LOG=d + '/campus.log')
        e.update(env or {})
        open(d + '/campus-stub.py', 'w').write('import sys\nopen(%r, "w").write(" ".join(sys.argv[1:]))\n' % (d + '/campus-started'))
        self.p = subprocess.Popen([BIN + '/sim', d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(d + '/err', 'a'), text=True, bufsize=1, env=e)
    def say(self, line): self.p.stdin.write(('at %.3f\n' % (time.monotonic() * 1000) if line[:2] in ('do', 'mo', 'up') else '') + line + '\n')
    def state(self):
        self.say('state'); line = self.p.stdout.readline()
        if not line: raise EOFError('Ink has gone: ' + open(self.dir + '/err').read()[-2000:])
        s = dict(w.split('=', 1) for w in line.split())
        for k in s:
            if k not in ('front', 'open'): s[k] = int(s[k])
        return s
    def until(self, good, what, seconds=6.0):
        end = time.time() + seconds
        while True:
            s = self.state()
            if good(s): ok(True, what); return s
            if time.time() > end: ok(False, what + ': ' + str(s)); return s
            time.sleep(.01)
    def wait(self, good, what, seconds=8.0):  # something outside Ink: a file, the pretend wpa_supplicant
        end = time.time() + seconds
        while time.time() < end:
            if good(): ok(True, what); return True
            time.sleep(.05)
        ok(False, what); return False
    def tap(self, x, y, wait=.45): time.sleep(wait); self.say('down %d %d' % (x, y)); time.sleep(.07); self.say('up'); time.sleep(.35)
    def hold(self, x, y): time.sleep(.45); self.say('down %d %d' % (x, y)); time.sleep(.9); self.say('up'); time.sleep(.5)
    def swipe(self, x0, y0, x1, y1, ms=120):
        self.say('down %d %d' % (x0, y0))
        for i in range(1, 9): time.sleep(ms / 8000); self.say('move %d %d' % (x0 + (x1 - x0) * i // 8, y0 + (y1 - y0) * i // 8))
        self.say('up')
    def front(self, name, what=None): return self.until(lambda s: s['front'] == name and s['whole'] and not s['due'], what or name + ' is in front')
    def dump(self, what='page'):
        path = self.dir + '/dump.pgm'; self.say('%s %s' % (what, path)); self.p.stdout.readline()
        return open(path, 'rb').read()[-W * H:]
    def settled(self): time.sleep(.7); return self.dump()
    def start(self): self.front('home'); time.sleep(.4); self.tap(500, 700); self.front('wifi'); return self.settled()
    def type(self, words):
        data = words.encode()
        for i in range(0, len(data), 60):
            cut = min(i + 60, len(data))
            while cut < len(data) and (data[cut] & 0xc0) == 0x80: cut -= 1
            self.say('text ' + data[i:cut].decode()); time.sleep(.15)
    def log(self): return [eval(l) for l in open(self.dir + '/wpa.log')]
    def commands(self, word): return [c for c in self.log() if c.split(' ')[0] == word]
    def end(self):
        try: self.say('end')
        except OSError: pass
        ok(self.p.wait(8) == 0, 'Ink ends')
        self.gone()
    def gone(self):
        err = open(self.dir + '/wpa.err').read()
        if err: ok(False, 'the pretend wpa_supplicant failed: ' + err[-600:])
        self.wpa.kill()
        for l in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
            if self.dir + '/' in l:
                try: os.kill(int(l.split()[0]), signal.SIGKILL)
                except OSError: pass
        shutil.rmtree(self.dir, ignore_errors=True)

def inked(p, y0, y1): return sum(1 for v in p[y0 * W:y1 * W] if v < 100)
def mean(x): return sum(x) / len(x)
def part(p, x0, y0, x1, y1): return b''.join(p[y * W + x0:y * W + x1] for y in range(y0, y1))
BACK, CANCEL, JOIN, TOOL_A, TOOL_B = (90, 120), (790, 120), (950, 120), (700, 120), (915, 120)   # the header
SWITCH = (930, 312)
def row_y(kinds, i):
    """Where the middle of row i is on the screen, for a list of 'h' (a heading) and 'n' (a network)."""
    y = 456
    for k in range(i): y += 80 if kinds[k] == 'h' else 112
    return y + (40 if kinds[i] == 'h' else 56)
FIELD = [(500, 354), (500, 544)]

def pictures(s, name, a=None):
    p = s.settled(); png(OUT + '/' + name + '.png', p); return p

def test_pages():
    s = Sim(panel=True, env=dict(INK_WIFI_PROBE=''))
    a = s.start(); png(OUT + '/list-light.png', a)
    ok(mean(part(a, 0, 480, W, 1448)) < 252 and mean(a) > 200, 'the list has networks on it, and is mostly white (mean %.0f)' % mean(a))
    ok(len(s.commands('STATUS')) and len(s.commands('SCAN_RESULTS')) and len(s.commands('LIST_NETWORKS')), 'it asked what is there and what is saved')
    ok(not os.path.exists(s.dir + '/wifi.off'), 'Wi-Fi is on')
    # known first, then the others, strongest first, each once: Home | Quiet Cafe Neighbour Tricky Campus
    kinds = 'hnhnnnnn'
    s.say('down 500 %d' % row_y(kinds, 1)); time.sleep(.15); q = s.dump(); s.say('up')
    ok(q != a and part(q, 0, 0, W, 440) == part(a, 0, 0, W, 440), 'a finger on a row turns only that row dark')
    time.sleep(.5)
    n0 = len(s.commands('SCAN'))
    time.sleep(11); ok(len(s.commands('SCAN')) > n0, 'it searches again every 10 seconds while the page is open: %d to %d' % (n0, len(s.commands('SCAN'))))
    # switch off and on
    s.tap(*SWITCH); s.wait(lambda: os.path.exists(s.dir + '/wifi.off'), 'off: the flag is written'); time.sleep(.6)
    ok(any(c == 'DISCONNECT' for c in s.log()), 'off: wpa_supplicant is told to disconnect'); off = s.settled(); png(OUT + '/list-off-light.png', off)
    base = inked(off, 440, 1448); ok(base < 11000 and base > 9000, 'off: no networks are shown, only the squares of the paper (%d dots)' % base)
    ok(os.stat(s.dir + '/wifi.off').st_size == 0 and not os.path.exists(s.dir + '/wifi.off.tmp'), 'the flag is whole and leaves nothing beside it')
    n0 = len(s.commands('SCAN')); time.sleep(11); ok(len(s.commands('SCAN')) == n0, 'off: it does not search')
    s.tap(*SWITCH); s.wait(lambda: not os.path.exists(s.dir + '/wifi.off'), 'on: the flag is gone'); s.wait(lambda: 'RECONNECT' in s.log(), 'on: it reconnects'); time.sleep(1.5)
    ok(inked(s.settled(), 440, 1448) > base + 5000, 'on: the networks are back')
    # leaving: no more searches, and the connection stays
    n0 = len(s.commands('SCAN')); s.tap(*BACK); s.front('home'); time.sleep(11)
    ok(len(s.commands('SCAN')) == n0, 'when he has left, it does not search'); ok(s.ask.state()['current'] == 0 and 'DISCONNECT' not in s.log()[-3:], 'and leaving did not cut the connection')
    s.tap(500, 700); s.front('wifi'); s.settled()
    # dark
    s.swipe(900, 30, 900, 400); s.until(lambda t: t['sheet'] and not t['due'], 'the panel is open'); time.sleep(.3); s.tap(640, 372); time.sleep(.5); s.tap(1000, 700); time.sleep(.8)
    d = s.settled(); png(OUT + '/list-dark.png', d); ok(mean(d) < 70, 'dark: %.0f' % mean(d))
    s.end()

def hold_sim(world, **kw):
    s = Sim(world, **kw); a = s.start(); return s, a

def type_into_form(s, words, field=0):
    s.tap(*FIELD[field]); time.sleep(.3); s.type(words); time.sleep(.5)

def saved_names(s): return [bytes.fromhex(x['ssid_hex']).decode() for x in s.ask.state()['saved']]
def file_names(s): return [bytes.fromhex(x['ssid_hex']).decode() for x in s.ask.state()['file']]

def test_join():
    probe = socket.socket(); probe.bind(('127.0.0.1', 0)); probe.listen(5); probe.settimeout(0)
    s, a = hold_sim(None, env=dict(INK_WIFI_PROBE='127.0.0.1:%d' % probe.getsockname()[1], INK_WIFI_PATIENCE='4000'))
    kinds = 'hnhnnnnn'
    # a wrong password: the page stays what it was, nothing is saved, and he is back on his network
    s.tap(500, row_y(kinds, 5)); time.sleep(.8); form = s.settled(); png(OUT + '/form-password-light.png', form); ok(form != a, 'a locked network asks for the password')
    type_into_form(s, 'wrong-pass99'); typed = s.settled(); ok(typed != form, 'what he types shows')
    s.tap(*JOIN); s.wait(lambda: s.commands('SELECT_NETWORK'), 'wrong password: it tried', 8); time.sleep(1.2); working = s.settled(); png(OUT + '/joining-light.png', working)
    s.wait(lambda: len(s.commands('SELECT_NETWORK')) >= 2, 'wrong password: it went back to his network', 12); time.sleep(1.5)
    st = s.ask.state(); ok(saved_names(s) == ['Home'] and st['file'] == [{'ssid_hex': hexof('Home'), 'psk': 'homepass1'}], 'wrong password: nothing was added and nothing saved')
    ok(any(c.startswith('REMOVE_NETWORK') for c in s.log()) and st['current'] == 0, 'wrong password: the new entry is taken away, he is on Home again'); msg = s.settled(); png(OUT + '/wrong-password-light.png', msg)
    ok(msg != a and part(msg, 0, 440, W, 1448) == part(a, 0, 440, W, 1448), 'wrong password: only the top block tells him, the list is as it was')
    # too short: it stays on the form and asks nothing of wpa_supplicant
    adds = len(s.commands('ADD_NETWORK')); s.tap(500, row_y(kinds, 5)); time.sleep(.8); type_into_form(s, 'short'); s.tap(*JOIN); time.sleep(.8)
    ok(len(s.commands('ADD_NETWORK')) == adds, 'a password that is too short is not tried'); short = s.settled(); png(OUT + '/form-short-light.png', short); ok(short != typed, 'and the form says why')
    s.tap(*CANCEL); time.sleep(.8); ok(s.settled() == msg or part(s.dump(), 0, 456, W, 1448) == part(a, 0, 456, W, 1448), 'Cancel is back at the list')
    # the right password
    s.tap(500, row_y(kinds, 5)); time.sleep(.8); type_into_form(s, 'neighbour-pass'); s.tap(*JOIN)
    s.wait(lambda: 'Neighbour' in file_names(s), 'right password: saved', 14); time.sleep(1.5)
    st = s.ask.state(); n = [x for x in st['file'] if x['ssid_hex'] == hexof('Neighbour')][0]
    ok(n['psk'] == 'neighbour-pass' and st['file'][0]['psk'] == 'homepass1', 'right password: its bytes are exactly those, and Home is as it was')
    ok(st['current'] == 2 or st['current'] == 1, 'right password: he is on it'); ok(open(s.dir + '/dhcp').read().split() == ['other', 'other'], 'a new address is asked for, after the old one is given up: once when the wrong password was taken back, once for the right one')
    time.sleep(1)
    try: probe.accept(); got = True
    except BlockingIOError: got = False
    ok(got, 'it looked whether the internet answers'); png(OUT + '/connected-light.png', s.settled())
    # sequence of commands: nothing printed of the password outside the one SET_NETWORK
    ok(sum('neighbour-pass' in c for c in s.log()) == 1, 'the password went once, in one SET_NETWORK')
    s.end(); probe.close()

def test_odd():
    s, a = hold_sim(None, env=dict(INK_WIFI_PATIENCE='4000')); kinds = 'hnhnnnnn'
    # a name and a password with quote marks, a backslash, umlauts, 63 bytes
    s.tap(500, row_y(kinds, 6)); time.sleep(.8); type_into_form(s, TRICKY_PASS); s.tap(*JOIN)
    s.wait(lambda: TRICKY_NAME in file_names(s), 'odd letters: saved', 14); st = s.ask.state(); n = [x for x in st['file'] if bytes.fromhex(x['ssid_hex']).decode() == TRICKY_NAME][0]
    ok(n['psk'].encode() == TRICKY_PASS.encode() and len(n['psk'].encode()) == 63, 'odd letters: 63 bytes with quote marks, a backslash and umlauts arrive exactly (%d bytes)' % len(n['psk'].encode()))
    ok(n['ssid_hex'] == TRICKY_NAME.encode().hex(), 'odd letters: and so does the name')
    # an open network: no form
    s.end()
    s, a = hold_sim(None, env=dict(INK_WIFI_PATIENCE='4000')); time.sleep(.5)
    s.tap(500, row_y(kinds, 4)); s.wait(lambda: 'Cafe' in file_names(s), 'an open network is joined by one tap', 12)
    ok(any('key_mgmt NONE' in c for c in s.log()), 'and is set to need no key')
    s.end()
    # enterprise
    s, a = hold_sim(None, env=dict(INK_WIFI_PATIENCE='4000'))
    s.tap(500, row_y(kinds, 7)); time.sleep(.8); png(OUT + '/form-login-light.png', s.settled()); type_into_form(s, 'student'); s.tap(*FIELD[1]); time.sleep(.3); s.type('password'); time.sleep(.4)
    s.tap(*JOIN); s.wait(lambda: 'Campus' in file_names(s), 'login network: saved', 14)
    st = s.ask.state(); n = [x for x in st['file'] if x['ssid_hex'] == hexof('Campus')][0]
    ok(n.get('identity') == 'student' and n.get('password') == 'hash:' + NT_PASSWORD and n.get('key_mgmt') == 'WPA-EAP' and n.get('eap') == 'PEAP' and n.get('phase2') == 'auth=MSCHAPV2', 'login network: user name and only the hash of the password: %s' % sorted(n))
    ok(sum('password' in c and not c.startswith('SET_NETWORK') for c in s.log()) == 0, 'login network: the password itself was never sent')
    s.end()
    # hidden network
    s, a = hold_sim(None, env=dict(INK_WIFI_PATIENCE='4000'))
    s.tap(*TOOL_A); time.sleep(.8); png(OUT + '/form-hidden-light.png', s.settled()); type_into_form(s, 'Hidden one'); s.tap(*FIELD[1]); time.sleep(.3); s.type('hidden-pass1'); time.sleep(.4); s.tap(*JOIN)
    s.wait(lambda: 'Hidden one' in file_names(s), 'hidden network: saved', 14)
    ok(any('scan_ssid 1' in c for c in s.log()), 'hidden network: wpa_supplicant is told to ask for it by name')
    s.end()

def test_fail():
    # nothing answers; nothing is saved; he is where he was
    s, a = hold_sim(None, env=dict(INK_WIFI_PATIENCE='3000')); kinds = 'hnhnnnnn'
    s.tap(500, row_y(kinds, 3)); time.sleep(.8); png(OUT + '/form-quiet-light.png', s.settled()); type_into_form(s, 'quietpass1'); s.tap(*JOIN)
    s.wait(lambda: len(s.commands('SELECT_NETWORK')) >= 2, 'no answer: it gave up and went back', 12); time.sleep(1.5)
    ok(saved_names(s) == ['Home'] and s.ask.state()['current'] == 0, 'no answer: nothing added, he is on Home'); png(OUT + '/no-answer-light.png', s.settled())
    # the file cannot be written: the new network is taken away again
    open(s.dir + '/no-save', 'w').close(); s.tap(500, row_y(kinds, 5)); time.sleep(.8); type_into_form(s, 'neighbour-pass'); s.tap(*JOIN)
    s.wait(lambda: len(s.commands('SAVE_CONFIG')) >= 1, 'saving: it tried', 14); time.sleep(2.5)
    st = s.ask.state(); ok(saved_names(s) == ['Home'] and [x['ssid_hex'] for x in st['file']] == [hexof('Home')], 'saving fails: nothing is left half done')
    # he goes back while it works
    os.unlink(s.dir + '/no-save'); s.tap(500, row_y(kinds, 3)); time.sleep(.8); type_into_form(s, 'quietpass1'); s.tap(*JOIN); time.sleep(1.2); wk = s.settled(); png(OUT + '/joining-quiet-light.png', wk)
    adds = len(s.commands('REMOVE_NETWORK')); s.tap(*TOOL_B); s.wait(lambda: len(s.commands('REMOVE_NETWORK')) > adds, 'Cancel while it works: taken back at once', 4); time.sleep(1.5)
    ok(saved_names(s) == ['Home'] and s.ask.state()['current'] == 0, 'Cancel: he is on Home')
    # he leaves while it works
    s.tap(500, row_y(kinds, 3)); time.sleep(.8); type_into_form(s, 'quietpass1'); s.tap(*JOIN); time.sleep(1.0); adds = len(s.commands('REMOVE_NETWORK'))
    s.swipe(536, 1440, 536, 1000); s.front('home'); s.wait(lambda: len(s.commands('REMOVE_NETWORK')) > adds, 'leaving while it works: taken back', 4); time.sleep(1.5)
    ok(saved_names(s) == ['Home'] and s.ask.state()['current'] == 0, 'leaving: he is on Home')
    # no wpa_supplicant
    open(s.dir + '/gone', 'w').close(); s.tap(500, 700); s.front('wifi'); time.sleep(1.5); ok(s.p.poll() is None, 'no answer from wpa_supplicant: the app does not hang'); png(OUT + '/not-running-light.png', s.settled())
    s.end()
    # the network vanishes while he joins it (it is slow, so that there is time)
    slow = json.loads(json.dumps(WORLD)); [n.update(delay=2) for n in slow['nets'] if n['ssid_hex'] == hexof('Neighbour')]
    s, a = hold_sim(slow, env=dict(INK_WIFI_PATIENCE='3000'))
    s.tap(500, row_y(kinds, 5)); time.sleep(.8); type_into_form(s, 'neighbour-pass'); s.tap(*JOIN); time.sleep(.3); adds = len(s.commands('REMOVE_NETWORK'))
    gone = json.loads(json.dumps(slow)); gone['nets'] = [n for n in gone['nets'] if n['ssid_hex'] != hexof('Neighbour')]; s.ask('TEST_WORLD ' + json.dumps(gone))
    s.wait(lambda: len(s.commands('REMOVE_NETWORK')) > adds, 'a network that vanishes while he joins it: given up and taken back', 12); time.sleep(1.5)
    ok(saved_names(s) == ['Home'] and s.ask.state()['current'] == 0, 'vanished: he is on Home')
    s.end()

def test_forget():
    world = json.loads(json.dumps(WORLD)); world['saved'].append(dict(ssid_hex=hexof('Neighbour'), psk='neighbour-pass'))
    s, a = hold_sim(world); kinds = 'hnnhnnnn'                               # Known: Home, Neighbour; Other: Quiet Cafe Tricky Campus
    # the order: Known networks | Home, Neighbour | Other networks | Quiet Cafe ...
    y = row_y(kinds, 2); time.sleep(.5); s.hold(500, y); q = s.settled(); png(OUT + '/forget-ask-light.png', q)
    ok(q != a and part(q, 0, 0, W, 440) == part(a, 0, 0, W, 440), 'a hold on a known network asks beside the row')
    top = y - 56
    cancel, yes = (647, top + 270), (425, top + 270)
    s.tap(*cancel); time.sleep(.6); ok(s.settled() == a and len(saved_names(s)) == 2, 'Cancel: nothing changed')
    s.hold(500, row_y(kinds, 4)); time.sleep(.3); ok(s.dump() == a, 'a hold on a network that is not saved does nothing')
    open(s.dir + '/no-save', 'w').close(); s.hold(500, y); s.tap(*yes); time.sleep(1.2)
    ok(saved_names(s) == ['Home', 'Neighbour'] and file_names(s) == ['Home', 'Neighbour'], 'saving fails: it stays, and the file stays')
    os.unlink(s.dir + '/no-save'); s.hold(500, y); s.tap(*yes); s.wait(lambda: file_names(s) == ['Home'], 'Forget: it is gone from the file', 6); time.sleep(.8)
    ok(saved_names(s) == ['Home'], 'and from wpa_supplicant'); png(OUT + '/forgot-light.png', s.settled())
    s.end()

def test_campus():
    s, a = hold_sim(None); s.tap(*TOOL_B); time.sleep(.9); page = s.settled(); png(OUT + '/campus-light.png', page); ok(page != a, 'Campus login opens its page')
    conf = s.dir + '/campus.conf'
    s.tap(930, 312); time.sleep(.8); ok(not os.path.exists(conf) or json.load(open(conf))['on'] is False, 'it cannot be switched on before it is set up')
    s.tap(500, 440 + 56); time.sleep(.8); ok(os.path.exists(conf) and json.load(open(conf))['ssid'] == 'Home', 'Network takes the one he is on')
    for row, word, key in ((1, 'student', 'user'), (2, 'campus-pw', 'password'), (3, 'login.example', 'host')):
        s.tap(500, 440 + 56 + 112 * row); time.sleep(.9); type_into_form(s, word); s.tap(*JOIN); time.sleep(.9); ok(json.load(open(conf))[key] == word, 'campus: ' + key + ' is saved')
    ok(oct(os.stat(conf).st_mode & 0o777) == '0o600', 'the settings are private (%s)' % oct(os.stat(conf).st_mode & 0o777)); ok(not os.path.exists(conf + '.tmp'), 'and nothing is left beside the file')
    s.tap(930, 312); s.wait(lambda: os.path.exists(s.dir + '/campus-started'), 'switched on: the login service is started', 5); ok(json.load(open(conf))['on'], 'and the switch is kept')
    ok('--config' in open(s.dir + '/campus-started').read() and 'campus-pw' not in open(s.dir + '/campus-started').read(), 'its arguments do not hold the password')
    s.tap(500, 920 + 44); s.wait(lambda: os.path.exists(s.dir + '/campus-state.now'), 'Log in now asks for it', 4)
    # a certificate he must trust
    fp = 'ab' * 32; open(s.dir + '/campus-state', 'w').write('badcert ' + fp + '\n'); time.sleep(2.8); png(OUT + '/campus-cert-light.png', s.settled())
    s.tap(500, 1010 + 44); time.sleep(.8); ok(json.load(open(conf))['pin'] == fp, 'Trust this certificate keeps its 64 digits')
    # a broken file is kept, not lost; a failed write leaves the old file
    s.tap(*BACK); time.sleep(.6); good = open(conf).read(); os.mkdir(conf + '.tmp'); s.tap(*TOOL_B); time.sleep(.9); s.tap(500, 440 + 56 + 112); time.sleep(.9); type_into_form(s, 'x'); s.tap(*JOIN); time.sleep(.9)
    ok(open(conf).read() == good, 'when the write fails (a power cut in the middle), the old file stays'); os.rmdir(conf + '.tmp')
    s.end()

def test_send():
    """Two fingers up while a password can be read on the page: the picture has a black box there."""
    sys.path.insert(0, HERE + '/../../../line/test'); from computer import Computer, free_port; port = free_port(); c = Computer(port); s, a = hold_sim(None, env=dict(INK_LINE_PORT=str(port))); s.tap(500, row_y('hnhnnnnn', 5)); time.sleep(.8); type_into_form(s, 'neighbour-pass')
    note, p = c.sent(s); ok('- app: Wifi' in note and 'neighbour-pass' not in note, 'the plain way: %r' % note); s.tap(120, 250 + 190 + 70 + 24); time.sleep(.6); b = s.settled(); note, p = c.sent(s); d = p[2]; ok(any(b[300 * W + 60:400 * W]) and not any(part(d, 56, 294, 1016, 414)), 'black'); ok(d[:294 * W] == b[:294 * W], 'the rest is there'); ok('neighbour-pass' not in note, 'and no password in the note'); c.end(); s.end()

def test_settings():
    s = Sim(via_settings=True); s.front('home'); time.sleep(.5); s.tap(500, 980); s.front('settings'); time.sleep(.6); s.tap(500, 295); s.front('wifi', 'the Wi-Fi row of Settings opens the new Wi-Fi'); s.settled()
    s.tap(*BACK); s.front('settings', 'its arrow leads back to Settings'); s.end()

GROUPS = dict(settings=test_settings, pages=test_pages, join=test_join, odd=test_odd, fail=test_fail, forget=test_forget, campus=test_campus, send=test_send)
GROUPS[GROUP]()
print('%d checks, %d failed' % (checks, failed))
sys.exit(1 if failed else 0)
