#!/usr/bin/env python3
"""How many black flashes does swiping through a page like X's timeline cost? The real companion/service.py with a hidden Chrome and a throw-away profile,
sim-web (apps/build.sh simapp web) on the Mac's own clock, and a page from this script: an endless list that keeps only the rows near the view, a sticky bar,
pictures, silent videos (blob:, as on X) and GIFs that begin in view and stop outside it, counters that count, an address that changes by replaceState.
No Kindle, no net. Self-written.   xscroll.py [--swipes N] [--rest SECONDS] [--save FILE] [--only text] [--temp DEGREES]   Last line: "N checks, M failed"."""
import argparse, collections, http.server, json, os, re, shutil, socket, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); APPS = os.path.dirname(HERE); ROOT = os.path.dirname(APPS)
sys.path[:0] = [os.environ.get('XS_MAC') or os.path.join(ROOT, 'companion')]   # XS_MAC, SIM_WEB: another version, to compare
import live, service  # noqa: E402
ap = argparse.ArgumentParser(); ap.add_argument('--swipes', type=int, default=30); ap.add_argument('--rest', type=float, default=12); ap.add_argument('--save'); ap.add_argument('--only', default=''); ap.add_argument('--temp', default='31')
A = ap.parse_args()
TMP = os.path.join(ROOT, '.tmp'); os.makedirs(TMP, exist_ok=True)
D = tempfile.mkdtemp(prefix='xs-', dir=TMP)
clock = lambda: time.clock_gettime(time.CLOCK_MONOTONIC) * 1000   # ms, the same clock as SIM_LOG's
events = []                                                        # (ms, who, text)
note = lambda who, text: events.append((clock(), who, text))


def ffmpeg(name, *what): subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', *what, f'{D}/{name}'], check=True); return open(f'{D}/{name}', 'rb').read()


FILES = {'/film.mp4': ('video/mp4', ffmpeg('film.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=636x358:r=30:d=20', '-f', 'lavfi', '-i', 'sine=440:d=20', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-c:a', 'aac')),
         '/loop.mp4': ('video/mp4', ffmpeg('loop.mp4', '-f', 'lavfi', '-i', 'testsrc=s=480x270:r=15:d=3', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p')),
         '/pic.jpg': ('image/jpeg', ffmpeg('pic.jpg', '-f', 'lavfi', '-i', 'mandelbrot=s=800x500', '-frames:v', '1'))}
PAGE = r"""<!DOCTYPE html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Home</title><style>
body { margin: 0; font: 15px/20px system-ui; } header, nav { position: sticky; top: 0; height: 50px; background: #fff; border-bottom: 1px solid #ccc; z-index: 5; font-weight: bold; padding: 14px; box-sizing: border-box; }
nav { position: fixed; top: auto; bottom: 0; left: 0; right: 0; border-top: 1px solid #ccc; }
#list { position: relative; } article { position: absolute; left: 0; right: 0; border-bottom: 1px solid #ddd; padding: 10px 14px 10px 60px; box-sizing: border-box; }
article::before { content: ''; position: absolute; left: 10px; top: 10px; width: 40px; height: 40px; border-radius: 50%; background: #789; }
video, img { display: block; width: 100%; border-radius: 14px; margin-top: 8px; background: #000; object-fit: cover; }</style>
<header>For you &nbsp; Following</header><div id=list></div><nav>Home &nbsp; Search &nbsp; Post</nav><script>
const ONLY = 'ONLY_', list = document.getElementById('list'), heights = [], rows = new Map(), films = {};
const kind = i => ONLY === 'text' ? 't' : ['t', 'film', 't', 'pic', 'loop', 't', 'film', 'pic', 't', 'loop'][i % 10];
const guess = i => heights[i] || 150, put = (e, y) => { e.style.transform = `translateY(${y}px)`; };
const seen = new IntersectionObserver(all => { for (const x of all) { const v = x.target; if (x.intersectionRatio >= .5) v.play().catch(() => {}); else if (!v.paused) v.pause(); } }, { threshold: [0, .5, 1] });
const blob = async name => films[name] ??= await (await fetch(name)).blob();
const row = i => {
  const e = document.createElement('article'), k = kind(i);
  e.innerHTML = `<b>Person ${i}</b> @p${i} · ${i + 1}m<div>${('Post number ' + i + ' says something of some length about nothing. ').repeat(1 + i * 7 % 5)}</div>`;
  if (k === 'pic') { const m = new Image(); m.src = '/pic.jpg?' + i; m.style.height = '260px'; e.append(m); }
  if (k === 'film' || k === 'loop') { const v = document.createElement('video'); v.muted = v.playsInline = true; v.loop = k === 'loop'; v.style.height = '250px'; e.append(v);
    if (k === 'loop') v.src = '/loop.mp4'; else blob('/film.mp4').then(b => { v.src = URL.createObjectURL(b); }); seen.observe(v); }
  const n = document.createElement('div'); n.className = 'n'; n.textContent = `${i} replies   ${i * 13} likes`; e.append(n);
  return e;
};
let last = -1;
const lay = () => {   // only the rows near the view are in the page
  const top = scrollY - 500, end = scrollY + innerHeight + 900; let y = 0, want = new Map(), i = 0;
  for (; y < end; i++) { const h = guess(i); if (y + h > top) want.set(i, y); y += h; }
  for (const [k, e] of rows) if (!want.has(k)) { e.querySelectorAll('video').forEach(v => { v.pause(); seen.unobserve(v); }); e.remove(); rows.delete(k); }
  for (const k of want.keys()) if (!rows.has(k)) { const e = row(k); rows.set(k, e); list.append(e); heights[k] = e.offsetHeight; }
  y = 0; for (let k = 0; k < i; k++) { if (rows.has(k)) put(rows.get(k), y); y += guess(k); }
  list.style.minHeight = Math.max(parseFloat(list.style.minHeight) || 0, y + 1500) + 'px';
  const page = Math.floor(scrollY / 3000); if (page !== last) { last = page; history.replaceState({}, '', page ? '/home?at=' + page : '/home'); }
};
addEventListener('scroll', lay, { passive: true }); lay(); setTimeout(lay, 300);
setInterval(() => { for (const e of rows.values()) if (Math.random() < .3) { const n = e.querySelector('.n'); n.textContent = n.textContent.replace(/(\d+) likes/, (_, a) => +a + 1 + ' likes'); } }, 2500);
</script>""".replace('ONLY_', A.only)


class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def do_GET(self):
        kind, b = FILES.get(self.path.split('?')[0], ('text/html', PAGE.encode())); code, more = 200, {}
        m = re.match(r'bytes=(\d+)-(\d*)', self.headers.get('Range', ''))
        if m: a, z = int(m[1]), min(int(m[2] or len(b) - 1), len(b) - 1); more, b, code = {'Content-Range': f'bytes {a}-{z}/{len(b)}'}, b[a:z + 1], 206
        self.send_response(code)
        for k, v in {'Content-Type': kind, 'Content-Length': str(len(b)), 'Accept-Ranges': 'bytes', **more}.items(): self.send_header(k, v)
        self.end_headers()
        try: self.wfile.write(b)
        except OSError: pass
    def log_message(self, *a): pass


class Quiet(http.server.ThreadingHTTPServer):
    def handle_error(self, *a): pass


def pump(a, b, told=None):
    buf, skip = b'', 0
    try:
        while (x := a.recv(65536)):
            b.sendall(x)
            if not told: continue
            buf += x
            while buf:   # the lines only, without the dots
                if skip: k = min(skip, len(buf)); buf, skip = buf[k:], skip - k; continue
                line, end, rest = buf.partition(b'\n')
                if not end: break
                buf = rest; t = line.decode('utf-8', 'replace')
                if t.startswith('frame '): skip = int(t.split()[-1])
                note(told, t)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


def door(sock, mac=None, app=None):
    ear = socket.create_server(('127.0.0.1', 0))
    def run():
        while True:
            try: c, _ = ear.accept(); u = socket.socket(socket.AF_UNIX); u.connect(sock)
            except OSError: return
            c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for p in ((c, u, app), (u, c, mac)): threading.Thread(target=pump, args=p, daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return ear.getsockname()[1]


real = service.Client.clean
def clean(self, boxes): note('why', 'clean from %s: %s' % ({'see': 'a video that ended', 'move': 'a GIF at rest'}.get(sys._getframe(1).f_code.co_name, '?'), boxes)); real(self, boxes)
service.Client.clean = clean

web = Quiet(('127.0.0.1', 0), Web); threading.Thread(target=web.serve_forever, daemon=True).start()
json.dump({'url': f'http://127.0.0.1:{web.server_port}/home', 'y': 0}, open(f'{D}/state.json', 'w'))
S = service.Service(f'{D}/web.sock', f'{D}/profile', f'{D}/state.json', log=lambda t: note('service', t), save=lambda n, d: n,
                    flags=['--mute-audio', '--use-mock-keychain', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--disable-background-networking', '--disable-component-update', *live.FLAGS])
# 30 swipes as one reads: most of them quick ones, up; some slow ones; now and then one back; and between them he looks, for 0.4 to 3.5 s
LOOKS, WAYS = (900, 1500, 400, 2500, 700, 3500, 1200), ((1150, 560, 180), (1100, 700, 160), (1200, 500, 450), (1150, 650, 170), (600, 900, 200))
script = ['wait 6000']
for i in range(A.swipes): y, to, ms = WAYS[i % 5]; script += [f'swipe 520 {y} 540 {to} {ms}', f'wait {LOOKS[i % 7]}']
script += [f'wait {int(A.rest * 1000)}', f'dump {D}/rest.pgm']
try:
    S.start(); port, lport = door(f'{D}/web.sock', 'mac', 'app'), door(S.live.sock)
    for d in ('tmp', 'mnt/us/documents', 'mnt/us/linux', 'run', 'bin'): os.makedirs(f'{D}/root/{d}')
    r = subprocess.run([os.environ.get('SIM_WEB') or APPS + '/out/sim-web'], input='\n'.join(script) + '\n', capture_output=True, text=True, timeout=400,
                       env={**os.environ, 'SIM_ROOT': D + '/root', 'INK_SHELL_DIR': ROOT + '/desk/out', 'INK_SHOT_DIR': D, 'INK_WEB_PORT': str(port), 'INK_LIVE_PORT': str(lport),
                            'SIM_REALTIME': '1', 'SIM_SOCK_MS': '0', 'SIM_TEMP': A.temp, 'SIM_LOG': D + '/sim.log'})
    gifs = len(S.page.moving.items) if S.page else 0
finally:
    S.stop(); web.shutdown()

for l in open(D + '/sim.log'): _, t, text = l.rstrip('\n').split(' ', 2); events.append((float(t), 'panel', text))
events.sort(key=lambda e: e[0])
lifts = [t for t, who, x in events if who == 'app' and x.startswith('swipe ')]
start, end = events[0][0], (lifts or [0])[-1]
if A.save: open(A.save, 'w').write(''.join('%8.0f %-7s %s\n' % (t - start, w, x) for t, w, x in events))
n = bad = 0
def check(what, ok, got=''):
    global n, bad
    n += 1; bad += not ok
    print(('ok    ' if ok else 'FAIL  ') + what, '' if ok else str(got)[:600], flush=True)


kinds, flashes, WHOLE = collections.Counter(), [], re.compile(r'refresh top=(0|40) bottom=1383 ')   # 0: the bar hides while he reads
first = min([t for t, w, x in events if w == 'app' and x.startswith('drag ')] or [0])   # the first swipe; what came before is the page that opens
for t, who, x in events:
    if who != 'panel' or not x.startswith(('refresh', 'finish')) or t < first: continue
    m = re.match(r'(\w+) top=(\d+) bottom=(\d+) wf=(\w+) full=(\d)', x); after = t > end + 4000
    kinds[(m[1], m[4], m[5], 'resting' if after else 'swiping')] += 1
    if m[5] != '1': continue
    why = next((w for s, who2, w in reversed(events) if who2 == 'why' and s <= t), '?').split(':')[0] if not WHOLE.match(x) else 'the whole view'
    flashes.append((t, after, why, f'{m[2]}..{m[3]}', (t - max([s for s in lifts if s <= t] or [t])) / 1000))
for k, v in sorted(kinds.items()): print('  %-8s %-5s full=%s %-8s %d' % (*k, v))
for t, after, why, box, since in flashes: print('  flash at %.1f s, rows %s, %.1f s after a lift: %s' % ((t - start) / 1000, box, since, why))
during = [f for f in flashes if not f[1]]
print(f'{len(lifts)} swipes, {len(during)} flashes while he swipes ({len(during) / max(1, len(lifts)):.2f} a swipe): {dict(collections.Counter(f[2] for f in during))}; {len(flashes) - len(during)} once he rests')
check('the app ends well, no complaint from the sanitizers', r.returncode == 0 and 'anitizer' not in r.stderr and 'runtime error' not in r.stderr, r.stderr[-600:])
check(f'all {A.swipes} swipes went out', len(lifts) == A.swipes, len(lifts))
if A.only != 'text': check('films and GIFs moved', sum(w == 'mac' and x.startswith('live ') and x != 'live 0 0 0 0' for _, w, x in events) > 3 and gifs, gifs)
check('no flash while he swipes', not during, during)
pale = max([t for t, w, x in events if w == 'panel' and WHOLE.match(x) and 'wf=A2' in x] or [0]); done = [t for t, w, x in events if w == 'panel' and x.startswith('finish') and t > pale]
check('once he rests, what the fast mode left pale is finished, all of it, without a flash', done and done[0] - pale < 3000, (pale - start, [t - start for t in done]))
gaps = [(a, b) for a, b in zip(lifts, lifts[1:] + [end + A.rest * 1000]) if b - a > 2500]; print('  pauses over 2.5 s in which the page was finished: %d of %d' % (sum(any(w == 'panel' and x.startswith('finish') and a < t < b for t, w, x in events) for a, b in gaps), len(gaps)))
shutil.rmtree(D, ignore_errors=True)
print(f'{n} checks, {bad} failed (self-written)'); sys.exit(bad > 0)
