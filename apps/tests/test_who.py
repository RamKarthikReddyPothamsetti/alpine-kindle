#!/usr/bin/env python3
"""Tests for the title-line figures (apps/who.h, apps/handui.h, apps/hand_pics.h and the "who" lines of apps/inkshell.h).

    python3 apps/tests/test_who.py [NAME ...]     only groups whose name contains NAME

Needs the Mac stand-ins sim-books, sim-notes, sim-files, sim-settings, sim-ai, sim-wifi, sim-video (built with
cd apps && sh build.sh simapp NAME). Also writes one strip per figure, all its pictures side by side, to shots/who-NAME.png.
Standard library only. Prints each failed check, then "N checks, M failed".
"""
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib

import common

ROOT = common.ROOT
APPS = common.APPS
SIM = common.SIM_DIR
WORK = common.work_dir('who')
SHELL = common.shell_copy(WORK, 'shell')
SHOTS = os.path.join(ROOT, 'shots')
W, H, BAR = common.W, common.H, 40
CHECKS, FAILS = 0, []
SERIAL = 0

FIG_NAMES = ['who_Books', 'who_Notes', 'who_Files', 'who_Settings', 'who_AI', 'who_Web',
             'who_WiFi', 'who_Video', 'who_Battery', 'who_Kindle']
STRIP_NAMES = {'who_Books': 'Books', 'who_Notes': 'Notes', 'who_Files': 'Files', 'who_Settings': 'Settings',
               'who_AI': 'AI', 'who_Web': 'Web', 'who_WiFi': 'WiFi', 'who_Video': 'Video',
               'who_Battery': 'Battery', 'who_Kindle': 'Kindle'}
# The title-line still pictures as they were before the move: their visible dots and white masks, relative to hand_put().
OLD_STILL = {
    'who_Books': 'bc4d1b9584e2fffb23510fbc63ae238b010ecfa6214afdcbe2604e36f7268f66',
    'who_Notes': '2306cb2b227e42b7e90122b3bc1fb7cd64d5d91dd35ddd88259c474c08ddf791',
    'who_Files': 'af6a1743c6ac3c24e12ba170553eb01ebfb791b077de45ba1dea15ade903c362',
    'who_Settings': 'f82ecf0fa1bd7be7d5e7fd2240391a1d071e43775b9e51910aee33d29468e454',
    'who_AI': 'c0cb9476881099002f126548fdb8c3da55bb413cf5f992ed0d26230f3dfb9b90',
    'who_Web': '96c2f198d4624e59b679655715734bdaf81ea50877160ddbecb78f34ef830a47',
    'who_WiFi': 'ce6ee8ddc509d673ba09859a38235ddb6b1c0554f45e0fb10d27c8d682120608',
    'who_Video': '2f01dfd6a2822590aab9add4b7b8edd2d9ca5661cd80f708989c2b6306c26640',
    'who_Battery': '0939927a21e30fadcfed02afab12f654bd4293e42485d5bea66b5b6347c0cfc0',
    'who_Kindle': 'd00c38552b989becf2fe2ae32c7d0d60040f53c47b319db4cec8b9a569b44ac4',
}
# Where each app puts its figure on the title line, in app px (hand_head / hand_put).
PLACE = {
    'who_Books': (944, 145), 'who_Notes': (610, 145), 'who_Files': (900, 145), 'who_Settings': (890, 145),
    'who_AI': (640, 145), 'who_WiFi': (600, 145), 'who_Video': (670, 145), 'who_Battery': (900, 145),
    'who_Kindle': (930, 145), 'who_Web': (900, 209),
}


def check(name, ok, exp=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if exp is None and got is None else f'{name}: expected {str(exp)[:220]}; got {str(got)[:300]}'
        FAILS.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


# ---- the generated pictures ------------------------------------------------------------------------------------------

def parse_header(path=None):
    path = path or os.path.join(APPS, 'hand_pics.h')
    h = open(path).read()
    m = re.search(r'static const unsigned char hand_bits\[\] = \{(.*?)\};', h, re.S)
    bits = [int(x) for x in re.findall(r'\d+', m.group(1))]
    pics, by_off = {}, {}
    for mm in re.finditer(r'static const hand_pic (\w+) PEN_U = \{(-?\d+), (-?\d+), (\d+), (\d+), hand_bits \+ (\d+)\};', h):
        name = mm.group(1)
        x, y, w, hh, off = map(int, mm.groups()[1:])
        pics[name] = (x, y, w, hh, off)
        by_off[off] = name
    moves = {}
    for mm in re.finditer(r'static const unsigned char \*const (\w+)_moves\[\] = \{([^}]*)\};', h):
        offs = [int(x) for x in re.findall(r'hand_bits \+ (\d+)', mm.group(2))]
        moves[mm.group(1)] = [by_off[o] for o in offs]
    table = {}
    for mm in re.finditer(r'\{\s*&(\w+)\s*,\s*(\w+)_moves\s*,\s*(\d+)\s*\}', h):
        table[mm.group(1)] = (moves[mm.group(2)], int(mm.group(3)))
    return bits, pics, table


def pic_grid(bits, pic):
    x, y, w, h, off = pic
    ink = bits[off:off + w * h]
    mask = bits[off + w * h:off + 2 * w * h]
    Wp = w * 8
    px = bytearray([255]) * (Wp * h)
    for j in range(h):
        for i in range(w):
            m, ik = mask[j * w + i], ink[j * w + i]
            if not m:
                continue
            for k in range(8):
                b = 128 >> k
                if m & b:
                    px[j * Wp + i * 8 + k] = 0 if ik & b else 255
    return Wp, h, px


def write_png(path, w, h, px):
    raw = bytearray()
    rb = (w + 7) // 8
    for y in range(h):
        raw.append(0)
        row = bytearray(rb)
        base = y * w
        for x in range(w):
            if px[base + x] > 127:
                row[x >> 3] |= 1 << (7 - (x & 7))
        raw += row
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' +
        chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 1, 0, 0, 0, 0)) +
        chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))


def figure_box(bits, pics, name, place=None):
    """The real screen box of a figure's common picture box, top and bottom included."""
    x, y, w, h, _ = pics[name]
    ox, oy = place or PLACE[name]
    left, top = ox + x, BAR + oy + y
    return left, top, left + w * 8 - 1, top + h - 1


def group_pictures():
    bits, pics, table = parse_header()
    check('ten title-line figures have moving pictures', set(table) == set(FIG_NAMES), sorted(FIG_NAMES), sorted(table))
    total = len(bits)
    check('the whole picture table is under 400 KB', total < 400 * 1024, '< 409600', total)
    print(f'table: {len(pics)} pictures, {total} bytes', flush=True)
    for name in FIG_NAMES:
        if name not in table:
            continue
        frames, n = table[name]
        check(f'{name}: 5 to 8 moving pictures', 5 <= n <= 8 and len(frames) == n, '5..8', (n, len(frames)))
        sb = pics[name]
        check(f'{name}: every picture shares the still box', all(pics[f][:4] == sb[:4] for f in frames),
              sb[:4], [pics[f][:4] for f in frames])
        grids = [pic_grid(bits, pics[name])] + [pic_grid(bits, pics[f]) for f in frames]
        check(f'{name}: the moving pictures differ and do not all repeat the still',
              len(set(bytes(g[2]) for g in grids)) == len(grids), 'all different', len(set(bytes(g[2]) for g in grids)))
        # The still picture, bit for bit as before: its mask pixels and their ink, relative to the place.
        x, y, w, h, off = sb
        ink, mask = bits[off:off + w * h], bits[off + w * h:off + 2 * w * h]
        sig = []
        for j in range(h):
            for i in range(w):
                m, ik = mask[j * w + i], ink[j * w + i]
                for k in range(8):
                    b = 128 >> k
                    if m & b:
                        sig.append(f'{x + i * 8 + k},{y + j},{1 if ik & b else 0}')
        got = hashlib.sha256(';'.join(sig).encode()).hexdigest()
        check(f'{name}: default still picture is bit for bit as before', got == OLD_STILL[name], OLD_STILL[name], got)
        # One strip per figure, all its pictures side by side, black on white.
        os.makedirs(SHOTS, exist_ok=True)
        gap, border = 12, 8
        Wt = border * 2 + sum(g[0] for g in grids) + gap * (len(grids) - 1)
        Ht = border * 2 + max(g[1] for g in grids)
        sheet = bytearray([255]) * (Wt * Ht)
        x0 = border
        for gw, gh, gp in grids:
            for j in range(gh):
                sheet[(border + j) * Wt + x0:(border + j) * Wt + x0 + gw] = gp[j * gw:(j + 1) * gw]
            x0 += gw + gap
        path = os.path.join(SHOTS, f'who-{STRIP_NAMES[name]}.png')
        write_png(path, Wt, Ht, sheet)
        d, _ = common.read_png(path)
        check(f'{name}: strip shots/who-{STRIP_NAMES[name]}.png is black on white with all {len(grids)} pictures',
              d.w == Wt and d.h == Ht and len(set(d.px)) == 2, (Wt, Ht, 2), (d.w, d.h, len(set(d.px))))
    node = shutil.which('node')
    if node:
        out = os.path.join(WORK, 'generated')
        os.makedirs(out, exist_ok=True)
        p = subprocess.run([node, os.path.join(ROOT, 'design/inkos/round2/src/kindle-kit.js'), out],
                           capture_output=True, text=True, timeout=60)
        same = p.returncode == 0 and open(os.path.join(out, 'hand_pics.h'), 'rb').read() == open(os.path.join(APPS, 'hand_pics.h'), 'rb').read()
        check('apps/hand_pics.h is what kindle-kit.js writes', same, 'the same bytes', (p.returncode, p.stderr[-200:]))
        check('kindle-kit.js prints the table size', 'bytes' in p.stdout and str(total) in p.stdout, f'... {total} bytes', p.stdout[-160:])


# ---- driving a stand-in ---------------------------------------------------------------------------------------------

REFRESH = re.compile(r'^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(\w+) full=(\d+) wait=(\d+)')


class Run:
    def __init__(self, label, sim, script, env=None, args=(), files=None):
        global SERIAL
        SERIAL += 1
        self.dir = os.path.join(WORK, f'{SERIAL:02d}-' + re.sub(r'\W+', '-', label)[:50])
        for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'mnt/us/notes', 'mnt/us/documents',
                  'mnt/us/linux/reader', 'mnt/us/linux/ai', 'mnt/us/linux/video'):
            os.makedirs(os.path.join(self.dir, d), exist_ok=True)
        for rel, data in (files or {}).items():
            p = os.path.join(self.dir, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb' if isinstance(data, bytes) else 'w') as f:
                f.write(data)
            if rel.startswith('bin/'):
                os.chmod(p, 0o755)
        e = dict(os.environ, INK_SHELL_DIR=SHELL, SIM_ROOT=self.dir, INK_SHOT_DIR=os.path.join(self.dir, 'tmp'),
                 TZ='Asia/Kolkata')
        e.pop('INK_NO_SHELL', None)
        if env:
            e.update(env)
        script = script.format(R=self.dir)
        exe = os.path.join(SIM, 'sim-' + sim)
        self.repeat = common.repro(exe, list(args), script.splitlines(), e, self.dir)
        try:
            p = subprocess.run([exe, *args], input=script, text=True, capture_output=True, env=e, timeout=40)
            self.out, self.err, self.code = p.stdout.splitlines(), p.stderr, p.returncode
        except subprocess.TimeoutExpired:
            self.out, self.err, self.code = [], 'timeout', -99
        self.clean = self.code == 0 and not re.search(r'AddressSanitizer|runtime error', self.err)

    def dump(self, name):
        return common.load_pgm(os.path.join(self.dir, 'd_' + name + '.pgm'))

    def refreshes(self):
        out = []
        for l in self.out:
            m = REFRESH.match(l)
            if m:
                v = list(map(int, m.groups()[:4])) + [m.group(5), int(m.group(6)), int(m.group(7))]
                out.append(dict(zip(('top', 'bottom', 'left', 'right', 'wf', 'full', 'wait'), v)))
        return out

    def figure_a2(self, box):
        return [r for r in self.refreshes() if r['wf'] == 'A2' and (r['left'], r['top'], r['right'], r['bottom']) == box]

    def keys(self):
        return [l for l in self.out if l.startswith('key ')]


def wait_a_bit(lines):
    return '\n'.join(lines) + '\n'


def diff_outside(a, b):
    return [i for i, (x, y) in enumerate(zip(a.px, b.px)) if x != y]


def same(a, b):
    return a.px == b.px


# ---- the tap plays and ends as before --------------------------------------------------------------------------------

def one_figure(label, sim, name, place=None, setup=(), env=None):
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, name, place)
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    lines = ['wait 500'] + list(setup) + [f'dump {{R}}/d_before.pgm', f'tap {cx} {cy}', 'wait 400',
             'dump {R}/d_mid.pgm', 'wait 1000', 'dump {R}/d_after.pgm']
    r = Run(label, sim, wait_a_bit(lines), env=env)
    check(f'{label}: the stand-in runs clean', r.clean, 'clean', (r.code, r.err[-200:]))
    a2 = r.figure_a2(box)
    check(f'{label}: plays 7 moving pictures and the still in the figure box ({box})',
          len(a2) == 8 and all(x['full'] == 0 and x['wait'] == 0 for x in a2), 8, len(a2))
    last_touch = max([i for i, l in enumerate(r.out) if l.startswith('touchfile ')] or [-1])
    after_touch = '\n'.join(r.out[last_touch + 1:])
    a2_after = []
    for l in after_touch.splitlines():
        m = REFRESH.match(l)
        if m and m.group(5) == 'A2':
            a2_after.append((int(m.group(3)), int(m.group(1)), int(m.group(4)), int(m.group(2))))
    other = [b for b in a2_after if b != box and not (b[0] == 0 and b[2] == W - 1 and b[1] == 0 and b[3] == BAR - 1)]
    check(f'{label}: A2 only in the figure box', not other, 'none', other[:2])
    before, mid, after = r.dump('before'), r.dump('mid'), r.dump('after')
    check(f'{label}: the pictures are actually drawn (mid differs)', before and mid and not same(before, mid))
    if before and mid:
        diff = diff_outside(before, mid)
        bad = [i for i in diff if not (box[0] <= i % W <= box[2] and box[1] <= i // W <= box[3])]
        check(f'{label}: only dots inside the figure box change while it moves', diff and not bad, 'all inside', bad[:4])
    check(f'{label}: ends dot for dot as before', before and after and same(before, after))


def group_play():
    for label, sim, name, place, setup, env in [
        ('Books play', 'books', 'who_Books', None, [], None),
        ('Notes play', 'notes', 'who_Notes', None, [], None),
        ('Files play', 'files', 'who_Files', None, [], None),
        ('Settings play', 'settings', 'who_Settings', None, [], None),
        ('Sonnet play', 'ai', 'who_AI', None, [], None),
        ('Wi-Fi play', 'wifi', 'who_WiFi', None, [], None),
        ('Video play', 'video', 'who_Video', None, [], None),
        ('Settings Battery play', 'settings', 'who_Battery', None, ['tap 500 461', 'wait 700'], None),
        ('Settings This Kindle play', 'settings', 'who_Kindle', None, ['tap 500 611', 'wait 700'], None),
    ]:
        one_figure(label, sim, name, place, setup, env)
    if os.path.exists(os.path.join(SIM, 'sim-web')):
        one_figure('Web play', 'web', 'who_Web', None, [], None)
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, 'who_Notes')
    r = Run('Notes clean finish', 'notes', 'wait 500\ntap 634 157\nwait 1800\n', env={'SIM_TEMP': '25'})
    finish = [l for l in r.out if l.startswith('finish ')]
    check('with a known panel temperature, panel.h finish follows the final still',
          r.clean and len(r.figure_a2(box)) == 8 and finish, '8 A2 and a finish', (len(r.figure_a2(box)), finish[:1]))


# ---- a tap beside it does what it did; the +12 px edge ---------------------------------------------------------------

def group_beside():
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, 'who_Notes')
    # The button "New note" is beside the figure: it still works and starts no figure move.
    r = Run('Notes New note beside', 'notes', 'wait 500\ntap 888 120\nwait 900\nkeys\n')
    check('New note button handles its tap as before (keys open)',
          r.clean and len(r.keys()) > 20 and not r.figure_a2(box), 'keys, no figure A2', (len(r.keys()), len(r.figure_a2(box))))
    # Just inside the 12 px margin vs just outside it.
    x_in, x_out, y = box[0] - 11, box[0] - 13, box[1] + 60
    r = Run('Notes edge out', 'notes', wait_a_bit(['wait 500', f'dump {{R}}/d_before.pgm', f'tap {x_out} {y}', 'wait 800',
                                                    f'dump {{R}}/d_after.pgm']))
    check('a tap 13 px left of the figure box does nothing to the figure', r.clean and not r.figure_a2(box), 0, len(r.figure_a2(box)))
    check('... and leaves the page as it was', same(r.dump('before'), r.dump('after')))
    r = Run('Notes edge in', 'notes', wait_a_bit(['wait 500', f'dump {{R}}/d_before.pgm', f'tap {x_in} {y}', 'wait 1400',
                                                   f'dump {{R}}/d_after.pgm']))
    check('a tap 11 px left of the figure box is inside its +12 px and plays',
          r.clean and len(r.figure_a2(box)) == 8 and same(r.dump('before'), r.dump('after')), 8, len(r.figure_a2(box)))


# ---- safety: another page, a menu/box over the figure ---------------------------------------------------------------

HELPER = r'''#!/usr/bin/env python3
import json, os, sys
root = os.environ['SIM_ROOT']
cfg = json.load(open(root + '/helper.json'))
bk, w, h, em = None, 1072, 1350, 30
def out(*a):
    print('\t'.join(map(str, a)), flush=True)
for line in sys.stdin:
    f = line.rstrip('\n').split('\t')
    if f[0] == 'open':
        bk, w, h, em = cfg.get(os.path.basename(f[1])), int(f[2]), int(f[3]), int(f[4])
        out('ok', bk['pages'], 1, 'Coded', '') if bk else out('err', 'cannot open')
    elif f[0] == 'layout':
        out('ok', bk['pages'])
    elif f[0] == 'bounds':
        out('ok', 612, 792)
    elif f[0] == 'outline':
        out('ok')
    elif f[0] == 'text':
        out('ok', 'Text')
    elif f[0] == 'render':
        o = f[3]
        ww, hh = (w, h) if f[1] == '0' else (w, h)
        px = bytearray([255]) * (ww * hh)
        for y in range(200, 240):
            for x in range(80, 900):
                px[y * ww + x] = 0
        open(o, 'wb').write(b'P5\n%d %d\n255\n' % (ww, hh) + bytes(px))
        out('ok', ww, hh)
    else:
        out('err', 'unknown')
'''
BMP = None


def tiny_bmp():
    w = h = 16
    pix = bytearray()
    for y in range(h):
        for x in range(w):
            v = 0 if (x // 4 + y // 4) % 2 == 0 else 255
            pix += bytes([v, v, v])
    pad = (4 - (w * 3) % 4) % 4
    head = b'BM' + struct.pack('<IHHI', 54 + len(pix) + pad * h, 0, 0, 54)
    head += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(pix) + pad * h, 2835, 2835, 0, 0)
    body = b''.join(bytes(pix[y * w * 3:(y + 1) * w * 3]) + bytes(pad) for y in range(h - 1, -1, -1))
    return head + body


def group_safety():
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, 'who_Files')
    # Another page is up: a full-screen picture in Files covers the title figure; the tap goes to the app (leaves it).
    r = Run('Files picture page', 'files', wait_a_bit([
        'wait 500', 'tap 400 274', 'wait 500', 'tap 400 284', 'wait 700', 'dump {R}/d_pic.pgm',
        'tap 935 122', 'wait 500', 'dump {R}/d_after.pgm']), files={'mnt/us/documents/pic.bmp': tiny_bmp()})
    check('another page up: no figure move plays', r.clean and not r.figure_a2(box), 0, len(r.figure_a2(box)))
    check('another page up: the tap reaches the app (picture closes)', not same(r.dump('pic'), r.dump('after')))
    # Books: the reader page and its menu cover the old title-line box (INK_BAR_STAYS keeps the same memory, so only
    # the saved-picture comparison can stop a move).
    ebox = figure_box(bits, pics, 'who_Books')
    r = Run('Books menu over figure', 'books', wait_a_bit([
        'wait 900', 'dump {R}/d_lib.pgm', 'tap 400 300', 'wait 1500', 'tap 536 100', 'wait 900',
        'dump {R}/d_menu.pgm', 'tap 948 122', 'wait 900', 'dump {R}/d_after.pgm']),
        env={'INK_BAR_STAYS': '1'},
        files={'bin/mutool': HELPER, 'helper.json': '{"b.epub": {"pages": 4}}', 'mnt/us/documents/b.epub': b''})
    check('menu over the figure: the stand-in runs clean', r.clean, 'clean', (r.code, r.err[-200:]))
    check('menu over the figure: nothing plays', not r.figure_a2(ebox), 0, len(r.figure_a2(ebox)))
    check('menu over the figure: the tap reaches the app', not same(r.dump('menu'), r.dump('after')))
    # A sheet over the figure in Notes: no figure move either.
    box = figure_box(bits, pics, 'who_Notes')
    r = Run('Notes sheet over figure', 'notes', 'wait 400\nswipe 900 20 900 320 300\nwait 600\ntap 634 157\nwait 500\n')
    check('sheet over the figure: nothing plays', r.clean and not r.figure_a2(box), 0, len(r.figure_a2(box)))


# ---- a new touch during the movement ends it, is not lost; two quick taps --------------------------------------------

def group_touch():
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, 'who_Notes')
    # During a move, a fast tap on the New note button: the move ends on its still, the button opens the editor.
    r = Run('Notes touch during move', 'notes', 'wait 500\ntap 634 157\nwait 100\ntap 888 120\nwait 500\nkeys\n')
    a2 = r.figure_a2(box)
    check('a touch during the move stops it at once (no full run, a still restore)',
          r.clean and 1 <= len(a2) < 8 and len(r.refreshes()) < 8, '1..7 figure updates', len(a2))
    check('the stopping touch is not lost: New note opens with its keys', len(r.keys()) > 20, 'keys', len(r.keys()))
    # A touch beside the figure ends the move at once, back on the still picture, and draws nothing more.
    r = Run('Notes touch stops at once', 'notes', wait_a_bit([
        'wait 500', 'dump {R}/d_before.pgm', 'tap 634 157', 'wait 100', 'tap 400 150', 'wait 300',
        'dump {R}/d_mid.pgm', 'wait 900', 'dump {R}/d_after.pgm']))
    check('a touch during the move puts the still picture back at once',
          r.clean and same(r.dump('before'), r.dump('mid')) and len(r.figure_a2(box)) <= 4,
          'mid same as before, <= 4 figure updates', (len(r.figure_a2(box)), same(r.dump('before'), r.dump('mid'))))
    check('... and no later picture changes it', same(r.dump('before'), r.dump('after')))
    # Two quick taps on the figure: the second ends the first and starts its own move.
    r = Run('Notes two quick taps', 'notes', wait_a_bit([
        'wait 500', 'dump {R}/d_before.pgm', 'tap 634 157', 'wait 400', 'tap 634 157', 'wait 700',
        'dump {R}/d_mid.pgm', 'wait 800', 'dump {R}/d_after.pgm']))
    a2 = r.figure_a2(box)
    before, mid, after = r.dump('before'), r.dump('mid'), r.dump('after')
    check('two quick taps: the second starts a new move (mid differs after the first would have ended)',
          r.clean and before and mid and not same(before, mid) and len(a2) > 8, '> 8 figure updates', len(a2))
    check('two quick taps: it ends dot for dot as before', before and after and same(before, after))
    # Two fingers that go down together, one of them from the figure: the screenshot, no move, and the page stays.
    r = Run('Notes two fingers', 'notes', wait_a_bit([
        'wait 500', 'dump {R}/d_before.pgm', 'slot 0', 'down 634 157', 'wait 20', 'slot 1', 'down 400 200', 'wait 20',
        'slot 0', 'move 634 290', 'wait 20', 'slot 1', 'move 400 333', 'wait 20', 'slot 0', 'up', 'slot 1', 'up', 'slot 0',
        'wait 1500', 'dump {R}/d_after.pgm', 'tap 634 157', 'wait 1500', 'dump {R}/d_last.pgm']))
    check('two fingers down from the figure: one screenshot, and only the later tap plays',
          r.clean and sum(l.startswith('shot ') for l in r.out) == 1 and len(r.figure_a2(box)) == 8, (1, 8),
          (sum(l.startswith('shot ') for l in r.out), len(r.figure_a2(box))))
    check('... and the page is as before', same(r.dump('before'), r.dump('after')) and same(r.dump('before'), r.dump('last')))


# ---- timers of the app are not held up -------------------------------------------------------------------------------

def group_timer():
    bits, pics, table = parse_header()
    box = figure_box(bits, pics, 'who_Settings')
    r = Run('Settings timer during move', 'settings', wait_a_bit([
        'wait 400', 'dump {R}/d_before.pgm', 'tap 200 790', 'wait 4300', 'tap 897 125', 'wait 1400',
        'dump {R}/d_after.pgm']))
    check('timer check runs clean', r.clean, 'clean', (r.code, r.err[-200:]))
    a2 = r.figure_a2(box)
    check('the figure moves in its box while the timer runs', len(a2) == 8, 8, len(a2))
    # The Restart button asks "Sure?" and disarms after 5 s (Settings SURE_MS). The figure tap starts ~4.3 s later;
    # the disarm refresh (GL16 in the Restart button box) must come between the figure's A2 pictures, not after them.
    restart = (56, BAR + 706, 519, BAR + 706 + 88 - 1)
    lines = []
    for l in r.out:
        m = REFRESH.match(l)
        if m and m.group(5) == 'GL16' and (int(m.group(3)), int(m.group(1)), int(m.group(4)), int(m.group(2))) == restart:
            lines.append('disarm')
        elif m and m.group(5) == 'A2' and (int(m.group(3)), int(m.group(1)), int(m.group(4)), int(m.group(2))) == box:
            lines.append('frame')
    if 'disarm' in lines:
        at = len(lines) - 1 - lines[::-1].index('disarm')
        before_n, after_n = lines[:at].count('frame'), lines[at + 1:].count('frame')
    else:
        before_n = after_n = -1
    check('the 5 s timer fires in the middle of the move (not held up to the end)',
          4 <= before_n <= 6 and after_n >= 1, '4..6 frames before, rest after', (before_n, after_n))
    check('the timer check ends dot for dot as before', same(r.dump('before'), r.dump('after')))


GROUPS = [('pictures', group_pictures), ('play', group_play), ('beside', group_beside),
          ('safety', group_safety), ('touch', group_touch), ('timer', group_timer)]


def main():
    want = sys.argv[1:]
    for name, fn in GROUPS:
        if want and not any(w in name for w in want):
            continue
        try:
            fn()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f'{name}: group finished', False, 'no exception', repr(e))
    if FAILS:
        common.keep_work(WORK)
        print('outputs in ' + WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
