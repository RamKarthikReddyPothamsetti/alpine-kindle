"""A pretend wpa_supplicant for the tests: the same control socket and the same words, with made-up networks.
   python3 pretend_wpa.py SOCKET FOLDER WORLD.json
   WORLD: {"nets": [{"ssid_hex", "level", "flags", "psk" | "identity"+"nt", "mode": "ok"|"silent"|"noaddr"}], "saved": [{"ssid_hex", "psk"}], "current": id or null}
   FOLDER holds: conf.json (what SAVE_CONFIG wrote: the pretend file), wpa.log (every command), and the flag files: no-save (SAVE_CONFIG fails), gone (commands get no answer).
   Besides the real commands it knows TEST_STATE (the saved list, as JSON) and TEST_WORLD <json> (the air changes)."""
import json, os, socket, sys, time

path, folder, world_path = sys.argv[1:4]
world = json.load(open(world_path))
conf_path = os.path.join(folder, 'conf.json')
if not os.path.exists(conf_path): json.dump(world.get('saved', []), open(conf_path, 'w'))
saved = [dict(s, id=i) for i, s in enumerate(json.load(open(conf_path)))]
current = world.get('current')
attempt = None            # (id, started)
disconnected = False
away = None               # the network he was on when Wi-Fi was turned off
log = open(os.path.join(folder, 'wpa.log'), 'a', buffering=1)

def escape(raw):
    out = ''
    for b in raw:
        c = chr(b)
        if c in '"\\': out += '\\' + c
        elif b == 27: out += '\\e'
        elif c in '\n\r\t': out += '\\' + 'nrt'['\n\r\t'.index(c)]
        elif b < 32 or b >= 127: out += '\\x%02x' % b
        else: out += c
    return out

def net_of(s): return next((n for n in world['nets'] if n['ssid_hex'] == s['ssid_hex']), None)
def good_login(s, n):
    if 'psk' in n: return s.get('psk') == n['psk']
    if 'nt' in n: return s.get('identity') == n.get('identity') and s.get('password') == 'hash:' + n['nt']
    return True               # an open network

def state():
    """(wpa_state, id or None, has_ip). Time decides how far a join has come."""
    global current, attempt
    if disconnected: return 'DISCONNECTED', None, False
    if attempt:
        i, t0 = attempt
        s = next((x for x in saved if x['id'] == i), None)
        n = net_of(s) if s else None
        if not n or n.get('mode') == 'silent': return 'SCANNING', None, False
        dt = time.monotonic() - t0 - n.get('delay', 0)   # a slow network answers late
        if dt < .3: return 'ASSOCIATING', None, False
        if not good_login(s, n):
            if dt < 1.5: return '4WAY_HANDSHAKE', None, False
            s['temp'] = True
            return 'DISCONNECTED', None, False
        if dt < .6: return '4WAY_HANDSHAKE', None, False
        current = i
        return 'COMPLETED', i, n.get('mode') != 'noaddr' and dt > 1.0
    if current is not None: return 'COMPLETED', current, True
    return 'DISCONNECTED', None, False

def status():
    st, i, ip = state()
    out = 'wpa_state=%s\n' % st
    if st == 'COMPLETED':
        s = next(x for x in saved if x['id'] == i)
        out = 'bssid=02:00:00:00:00:01\nssid=%s\nid=%d\nwpa_state=COMPLETED\n' % (escape(bytes.fromhex(s['ssid_hex'])), i) + ('ip_address=10.0.0.7\n' if ip else '')
    return out

def listing():
    st, cur, _ = state()
    out = 'network id / ssid / bssid / flags\n'
    for s in saved:
        flags = ('[CURRENT]' if st == 'COMPLETED' and cur == s['id'] else '') + ('[DISABLED]' if s.get('disabled') else '') + ('[TEMP-DISABLED]' if s.get('temp') else '')
        out += '%d\t%s\tany\t%s\n' % (s['id'], escape(bytes.fromhex(s['ssid_hex'])), flags)
    return out

def scan():
    out = 'bssid / frequency / signal level / flags / ssid\n'
    for k, n in enumerate(world['nets']):
        if n.get('hidden'): continue
        out += '02:00:00:00:01:%02x\t2412\t%d\t%s\t%s\n' % (k, n['level'], n.get('flags', '[ESS]'), escape(bytes.fromhex(n['ssid_hex'])))
    return out

def command(line):
    global current, attempt, disconnected, saved, world, away
    word, _, rest = line.partition(' ')
    if word == 'STATUS': return status()
    if word == 'SCAN': return 'OK\n'
    if word == 'SCAN_RESULTS': return scan()
    if word == 'LIST_NETWORKS': return listing()
    if word == 'ADD_NETWORK':
        saved.append({'id': max([s['id'] for s in saved] + [-1]) + 1})
        return '%d\n' % saved[-1]['id']
    if word == 'SET_NETWORK':
        i, key, value = rest.split(' ', 2)
        s = next((x for x in saved if x['id'] == int(i)), None)
        if not s: return 'FAIL\n'
        if value.startswith('"'): value = value[1:value.rindex('"')]
        elif key == 'psk' and (len(value) != 64 or any(c not in '0123456789abcdefABCDEF' for c in value)): return 'FAIL\n'   # unquoted: only a 64 digit key
        s['ssid_hex' if key == 'ssid' else key] = value
        return 'OK\n'
    if word == 'SELECT_NETWORK':
        if not any(x['id'] == int(rest) for x in saved): return 'FAIL\n'
        for s in saved: s['disabled'] = s['id'] != int(rest)
        for s in saved: s.pop('temp', None) if s['id'] == int(rest) else None
        attempt, disconnected = (int(rest), time.monotonic()), False
        if current == int(rest): attempt = None
        elif current is not None and state()[0] == 'COMPLETED': current = None
        return 'OK\n'
    if word == 'ENABLE_NETWORK':
        for s in saved: s.pop('disabled', None)
        return 'OK\n'
    if word == 'REMOVE_NETWORK':
        if not any(x['id'] == int(rest) for x in saved): return 'FAIL\n'
        saved = [s for s in saved if s['id'] != int(rest)]
        if current == int(rest): current = None
        if attempt and attempt[0] == int(rest): attempt = None
        return 'OK\n'
    if word == 'SAVE_CONFIG':
        if os.path.exists(os.path.join(folder, 'no-save')): return 'FAIL\n'
        json.dump([{k: v for k, v in s.items() if k not in ('id', 'temp', 'disabled')} for s in saved], open(conf_path, 'w'))
        return 'OK\n'
    if word == 'RECONFIGURE':
        saved = [dict(s, id=i) for i, s in enumerate(json.load(open(conf_path)))]
        return 'OK\n'
    if word == 'DISCONNECT': disconnected, attempt, away, current = True, None, current if current is not None else away, None; return 'OK\n'
    if word == 'RECONNECT': disconnected, current, away = False, away, None; return 'OK\n'
    if word == 'TEST_STATE': return json.dumps({'saved': saved, 'current': current, 'file': json.load(open(conf_path)), 'attempt': attempt is not None})
    if word == 'TEST_WORLD': world = json.loads(rest); return 'OK\n'
    return 'FAIL\n'

try: os.unlink(path)
except OSError: pass
sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
sock.bind(path)
sock.settimeout(1); parent = os.getppid()
while os.getppid() == parent:      # it ends with the test, also when that is cut off
    try: data, peer = sock.recvfrom(4096)
    except TimeoutError: continue
    line = data.decode('utf-8', 'surrogateescape')
    log.write(repr(line) + '\n')
    if os.path.exists(os.path.join(folder, 'gone')): continue
    reply = command(line).encode('utf-8', 'surrogateescape')
    try:
        if peer: sock.sendto(reply, peer)
    except OSError: pass     # the one who asked has gone
