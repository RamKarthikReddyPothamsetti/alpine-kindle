#!/usr/bin/env python3
"""Both halves of Web together on this Mac: sim-web (apps/build.sh simapp web) and the real companion/service.py with a hidden Chrome.
Throw-away profile, pages from this script only, no Kindle, no network. Self-written. --shots DIR keeps the screens."""
import http.server, json, os, re, socket, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); APPS = os.path.dirname(HERE); ROOT = os.path.dirname(APPS)
sys.path[:0] = [os.path.join(ROOT, 'companion'), os.path.join(APPS, 'tests')]
os.environ.setdefault("ALPINE_SIZE", "2")   # these pages count with 2 dots for a px
import service  # noqa: E402
service.browser.REACH = 0   # swipes move the page by exactly their length, so that places can be compared
from test_harness import load_pgm, write_png_grey  # noqa: E402
PARTS = [a for a in sys.argv[1:] if a in ('front', 'type', 'article', 'ahead', 'coast', 'stand', 'inner')]
if not PARTS:   # each by itself, side by side: one starts on the page where the one before it ended
    sys.exit(any([p.wait() for p in [subprocess.Popen([sys.executable, __file__, a, *sys.argv[1:]]) for a in ('front', 'type', 'article', 'ahead', 'coast', 'stand', 'inner')]]))
SHOTS = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
D = tempfile.mkdtemp(prefix='joint-', dir='/tmp'); n = bad = 0
V = '<meta name=viewport content="width=device-width">'   # so one CSS unit is 2 dots
PAGES = {'/': V + '<title>Front</title><h1>Front page</h1><a href="/long" style="position:absolute;top:200px;left:50px;font-size:30px">The long article</a>'
              '<form action="/found"><input name=q style="position:absolute;top:300px;left:50px;width:300px;height:40px"></form>',
         '/stripes': V + '<title>Stripes</title><style>body { margin: 0; height: 12000px; background: repeating-linear-gradient(#fff 0, #fff 28px, #000 28px, #000 30px) }</style>',   # a black line every 60 dots: a white run over 70 rows is a hole
         '/long': V + '<title>A long article</title><article><h1>A long article</h1>' + ''.join(f'<p>Paragraph {i}. ' + 'The quick brown fox jumps over the lazy dog. ' * 6 + '</p>' for i in range(40)) + '</article>'}
STICK = 'position:sticky;z-index:9;background:#fff;'   # as YouTube's page: its bar, the player and, once they are there, the buttons stand still; the list goes on under them
PAGES['/tube'] = V + '<title>Tube</title><style>body { margin: 0; font: 20px Georgia }</style><div style="' + STICK + 'top:0;height:48px">Bar</div><div style="' + STICK + 'top:48px;height:302px;background:#000"></div><div style="height:260px">About the film</div>' \
    '<div style="' + STICK + 'top:350px;height:48px;border-bottom:1px solid"><b style="background:#000;color:#fff;padding:8px">All</b> From the series</div>' + ''.join(f'<div style="height:150px;border-bottom:3px solid">Film number {i} <b style="font-size:60px">{i * 37}</b></div>' for i in range(60))
PAGES['/inner'] = V + '<title>Inner</title><style>body { margin: 0; overflow: hidden; font: 20px Georgia }</style><div style="height:300px;background:#000"></div><div style="height:424px;overflow-y:auto">' + ''.join(f'<div style="height:90px;border-bottom:3px solid">Comment {i} <b style="font-size:50px">{i * 37}</b></div>' for i in range(60)) + '</div>'
hits = []


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        hits.append(self.path); b = PAGES.get(self.path.split('?')[0], '<title>Found</title><h1>You typed: ' + self.path.split('=')[-1] + '</h1>').encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass


def check(what, ok, got=''):
    global n, bad
    n += 1
    if not ok: bad += 1; print('FAIL', what, str(got)[:400], flush=True)


web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Pages); threading.Thread(target=web.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{web.server_port}'
said, saved = [], {}
def save(name, data): saved[name] = data; return name + '.epub'
sock = D + '/web.sock'; json.dump({'url': BASE + ('/stripes' if PARTS in (['ahead'], ['coast']) else '/tube' if PARTS == ['stand'] else '/inner' if PARTS == ['inner'] else '/'), 'y': 0}, open(D + '/state.json', 'w'))
S = service.Service(sock, D + '/profile', D + '/state.json', log=said.append, save=save); S.start()
ear = socket.create_server(('127.0.0.1', 0))


def pump(a, b):
    try:
        while (x := a.recv(65536)): b.sendall(x)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


def door():
    while True:
        c, _ = ear.accept(); u = socket.socket(socket.AF_UNIX); u.connect(sock)
        for p in ((c, u), (u, c)): threading.Thread(target=pump, args=p, daemon=True).start()


threading.Thread(target=door, daemon=True).start()


def run(tag, *steps, code=None, env=None):
    lines, pics = [], {}
    for l in steps:
        if l.startswith('dump '): pics[l[5:]] = f'{D}/{tag}-{l[5:]}.pgm'; l = 'dump ' + pics[l[5:]]
        lines.append(l)
    root = D + '/root'
    for d in ('tmp', 'mnt/us/documents', 'mnt/us/linux', 'run', 'bin'): os.makedirs(f'{root}/{d}', exist_ok=True)
    t = time.time()
    r = subprocess.run([APPS + '/out/sim-web'], input='\n'.join(lines) + '\n', capture_output=True, text=True, timeout=100,
                       env={**os.environ, 'SIM_ROOT': root, 'INK_SHELL_DIR': ROOT + '/desk/out', 'INK_SHOT_DIR': root, 'INK_WEB_PORT': str(ear.getsockname()[1]), 'SIM_SOCK_MS': '700', **(env or {})})
    check(f'{tag}: no complaint from the sanitizers', 'anitizer' not in r.stderr and 'runtime error' not in r.stderr, r.stderr[-500:])
    out = {k: load_pgm(p) for k, p in pics.items()}
    if SHOTS:
        for k, im in out.items(): im and write_png_grey(f'{SHOTS}/{tag}-{k}.png', *im)
    r.pics = {k: im[2] for k, im in out.items()}; print(f'{tag}: {time.time() - t:.1f} s, ends with {r.stdout.split(chr(10))[-2:-1]}', flush=True)
    return r


W = 1072
view = lambda p, a=40, b=1384: p[a * W:b * W]
tool = lambda i: f'tap {int(W * (i + .5) / 7)} 1416'   # Back, Forward, Address, Reader, Save, Zoom, Clean
far = ['wait 700'] * 3
try:
    if 'front' in PARTS:
        r = run('front', *far, *far, 'dump a', 'keys', 'tap 200 480', *far, *far, 'dump b', 'down 500 1100', 'wait 100', 'move 500 800', 'wait 100', 'move 500 500', 'wait 100', 'up', *far, 'dump c',
                'tap 500 1300', *far, 'dump d', tool(0), *far, *far, 'dump e')
        p = r.pics
        check('the saved address opens', '/' in hits and len(set(view(p['a']))) > 1, hits)
        check('a tap on the link opens the article', '/long' in hits, hits)
        k = next((k for k in range(860, 941) if view(p['b'], 40 + k, 1240) == view(p['c'], 40, 1240 - k)), None)
        check('the page follows the swipe by its length (600 px times 1.5, 2 dots at most off)', k and abs(k - 900) <= 2, k)
        check('a tap at the bottom goes on by a page', view(p['d']) != view(p['c']))
        check('Back shows the front page again', view(p['e']) == view(p['a']))
    rest = ['wait 1100']; top = lambda k, b=700: p[k][:b * W]
    def slide(n, by, at=1250):   # a finger that goes up by `by` in n steps, and stays
        return [f'down 500 {at}', 'wait 60'] + [x for i in range(1, n + 1) for x in (f'move 500 {at - by * i // n}', 'wait 60')]
    if 'stand' in PARTS:
        r = run('tube', 'wait 4000', 'dump a', *slide(14, 700), 'dump b', *rest, 'dump c', 'up', 'wait 1800', 'dump d', *slide(10, 500), 'dump e', *rest, 'dump f', 'up', 'wait 1800', 'dump g', *slide(8, -400, 850), 'dump h', *rest, 'up', *rest, 'dump i')
        p = r.pics
        check('bar and player stand still, with the finger down and after it', all(top(k) == top('a') for k in 'bcdefghi'), [k for k in 'bcdefghi' if top(k) != top('a')])
        chip = lambda k: sum(all(v == 0 for v in p[k][y * W + 30:y * W + 40]) for y in range(700, 1448))   # rows of the black button
        check('the row of buttons is there once', all(chip(k) <= chip('d') + 4 for k in 'bcdefgh'), {k: chip(k) for k in 'abcdefghi'})
        check('what he holds is what stays when he lifts', p['c'][800 * W:] == p['d'][800 * W:] and p['f'][800 * W:] == p['g'][800 * W:])
    if 'inner' in PARTS:
        r = run('inner', 'wait 4000', 'dump a', *slide(12, 500), 'dump b', *rest, 'dump c', 'up', 'wait 1800', 'dump d'); p = r.pics
        check('what is above a list in the page stands still', all(top(k, 600) == top('a', 600) for k in 'bcd'), [k for k in 'bcd' if top(k, 600) != top('a', 600)])
        check('the list goes with the finger and stays there', p['b'][600 * W:] != p['a'][600 * W:] and p['c'][600 * W:] == p['d'][600 * W:])
    if 'type' in PARTS:
        r = run('type', *far, *far, 'dump a', 'tap 250 680', *far, 'keys', 'dump k')
        keys = {m[0]: ((int(m[1]) + int(m[3])) // 2, (int(m[2]) + int(m[4])) // 2) for m in re.findall(r'(?m)^key (.+) (\d+) (\d+) (\d+) (\d+)$', r.stdout)}
        check('a tap on the field opens the keys', len(keys) > 30, r.stdout[-600:])
        if len(keys) > 30:
            kn = lambda c: next((v for q, v in keys.items() if q.strip().lower().endswith(c)), None)
            taps = [x for c in 'owl' for x in ('tap %d %d' % kn(c), 'wait 300')]
            ent = next(v for q, v in keys.items() if 'nter' in q or '\u21b5' in q or 'return' in q.lower() or q.strip().lower() in ('go', 'done'))
            r = run('type2', *far, *far, 'tap 250 680', *far, 'dump o', *[x for t in taps[:2] for x in (t,)], 'dump e', *taps[2:], *far, 'dump t', 'tap %d %d' % ent, *far, *far, 'dump f')
            check('no box over the keys; a letter stands in the field, before and after the Mac has it', all(view(r.pics['o'], 40, 740) != view(r.pics[k], 40, 740) and view(r.pics['o'], 760, 878) == view(r.pics[k], 760, 878) for k in 'et'))
            check('what he types arrives, Enter sends it', '/found?q=owl' in hits, (hits[-3:], list(keys)[:60]))
    if 'article' in PARTS:
        r = run('article', *far, *far, 'tap 200 480', *far, *far, 'dump p', tool(3), *far, *far, 'dump r', tool(4), *far, *far, 'dump s')
        check('Reader shows another picture of the article', view(r.pics['p']) != view(r.pics['r']))
        check('Save makes a book', saved and all(v[:2] == b'PK' for v in saved.values()), (list(saved), said[-5:]))
        r = run('again', 'wait 50', 'dump l', *far, 'dump m')
        check('opened again: the last picture is there at once', sum(a != b for a, b in zip(view(r.pics['l'])[::50], view(r.pics['m'])[::50])) < 600)
    if 'ahead' in PARTS:   # rest for 2 s, then three swipes in 1.2 s over about 3 views: how many rows of each picture are white where the page has none
        def holes(im):
            rows = [all(c == 255 for c in im[y * W:(y + 1) * W]) for y in range(40, 1384)]; out = run_ = 0
            for w in rows + [False]:
                if w: run_ += 1
                else: out += run_ if run_ > 70 else 0; run_ = 0
            return out
        steps = [*far, *far, *far, 'dump a']   # three strokes of 1100 px (x 1.5 = 1650 rows each, about 3.7 views in all), each in 400 ms, a picture every 100 ms
        for i in range(3):
            steps += ['down 500 1300', *[x for j in range(4) for x in (f'move 500 {1300 - 275 * (j + 1)}', 'wait 100', f'dump {"bcdefghijklmnopq"[i * 4 + j]}')], 'up', 'wait 20']
        steps += ['wait 300', 'dump r', *far, 'dump s']
        for tag, env in (('before', {'INK_WEB_AHEAD': '0', 'SIM_SOCK_MS': '150'}), ('after', {'SIM_SOCK_MS': '150'})):
            r = run('ahead-' + tag, *steps, env=env); counts = {k: holes(im) for k, im in r.pics.items()}
            print(f'  {tag}: white rows in the pictures: {counts}, in all: {sum(counts.values())}', flush=True)
            if tag == 'after': check('read ahead: no white row in any picture of three swipes', sum(counts.values()) == 0, counts)
            else: print('  (an old Kindle: the Mac answers each drag; what is white until then is counted above, and varies with the Mac\'s speed)', flush=True)
    if 'coast' in PARTS:   # quick strokes that go on by themselves: one, then three in a row, then one up to the top
        stroke = lambda y, to, ms=160: [f'down 500 {y}', *[x for j in range(8) for x in (f'wait {ms // 8}', f'move 500 {y + (to - y) * (j + 1) // 8}')], 'up']
        run('warm', *far, *far, *far); time.sleep(.5)   # Chrome is there and has sent the rows around the page
        r = run('coast', *far, *far, *far, *stroke(1100, 800), *far, 'dump a', *far, *(stroke(1100, 800) + ['wait 150']) * 3, *far, *far, 'dump b', *stroke(400, 1000, 120), *far, *(stroke(400, 1000, 120) + ['wait 150']) * 4, *far, *far, 'dump c',
                env={'SIM_SOCK_MS': '60'})
        got = re.findall(r'web: swipe, (\d+) pictures, ([\d.]+) a second, white rows (\d+) and (\d+), finger to picture (\d+) ms at most, lift at (-?\d+):((?: -?\d+@\d+)+)', r.stderr)
        for g in got: print('  ', g)
        check('coasting: it goes on after the lift', len(got) >= 3 and any(abs(int(g[6].split()[-1].split('@')[0])) > 1200 for g in got), len(got))
        check('coasting: no white row after the lift', all(g[3] == '0' for g in got), [g[:4] for g in got])
        check('coasting: back at the top of the page', S.page.js('scrollY') == 0 if S.page else False)
finally:
    S.stop()
print(f'{n} checks, {bad} failed (self-written)'); sys.exit(bad > 0)
