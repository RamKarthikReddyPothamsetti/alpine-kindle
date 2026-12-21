#!/usr/bin/env python3
"""Black-box tests of the Illusions app under More (apps/illusions/illusions.c, apps/SPEC-illusions.md).

Drives the Mac stand-in apps/out/sim-illusions (cd apps && sh build.sh simapp illusions) with a script on
stdin and checks its screen dumps and refresh lines. Standard library only.

    python3 apps/tests/test_illusions.py
"""
import math
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402

APPS = common.APPS
SIM = common.SIM_DIR
EXE = os.path.join(SIM, 'sim-illusions')
MORE = os.path.join(SIM, 'sim-more')
SHELL = common.shell_copy(common.work_dir('illusions-shell'), 'shell')
WORK = common.work_dir('illusions')
W, H = 1072, 1448
BAR = 40
PIC_W, PIC_H = 1072, 1448
SW, SH = 900, 700
STRIPES_BASE_X, STRIPES_BASE_Y = (W - SW) // 2, (H - SH) // 2
LIST_TOP, ROW_H = 150 + 38, 112
CHECKS, FAILS = 0, []


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if ok:
        print(f'ok   {name}', flush=True)
    else:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


def row_y(i):
    return BAR + LIST_TOP + i * ROW_H + ROW_H // 2


def pgm_bytes(w, h, px):
    return f'P5\n{w} {h}\n255\n'.encode() + bytes(px)


def grey_picture(seed):
    row = bytes(((x * 7 + seed) & 255) for x in range(PIC_W))
    out = bytearray()
    for y in range(PIC_H):
        shift = (y * 11 + seed * 3) & 255
        out.extend(bytes((v + shift) & 255 for v in row[:PIC_W - 64]))
        out.extend(row[PIC_W - 64:])
    return bytes(out[:PIC_W * PIC_H])


def make_stripes_files():
    frames = []
    for k in range(6):
        fr = bytearray([255]) * (SW * SH)
        x0 = 120 + 70 * k
        for y in range(100, 500):
            off = y * SW + x0
            fr[off:off + 95] = bytes([0]) * 95
        for y in range(620, 650):
            fr[y * SW + 40:y * SW + 300] = bytes([127]) * 260  # below 128: black
        for y in range(650, 680):
            fr[y * SW + 40:y * SW + 300] = bytes([128]) * 260  # 128 or more: white
        frames.append(bytes(fr))
    return frames


def make_root(name, files=None, default_dir=False):
    root = tempfile.mkdtemp(prefix=name + '-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root/apps', 'root/desk', 'mnt/us/linux'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    img = os.path.join(root, 'root', 'apps', 'illusions.d') if default_dir else os.path.join(root, 'imgs')
    os.makedirs(img, exist_ok=True)
    for n, data in (files or {}).items():
        p = os.path.join(img, n)
        with open(p, 'wb') as f:
            f.write(data)
    env = {k: v for k, v in os.environ.items() if not k.startswith('INK_') and k != 'SIM_ROOT'}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, INK_SHOT_DIR=os.path.join(root, 'tmp'),
               SIM_TEMP='32', TZ='Asia/Kolkata')
    if not default_dir:
        env['INK_ILLUSIONS'] = img
    return root, img, env


REFRESH_RE = re.compile(r'^refresh top=(\d+) bottom=(\d+) left=(\d+) right=(\d+) wf=(A2|DU|GC16|GL16) full=([01]) wait=([01])$')


def refreshes(lines):
    out = []
    for l in lines:
        m = REFRESH_RE.match(l)
        if m:
            out.append({'top': int(m[1]), 'bottom': int(m[2]), 'left': int(m[3]), 'right': int(m[4]),
                        'wf': m[5], 'full': int(m[6]), 'wait': int(m[7]), 'line': l})
    return out


def run(env, script, timeout=60):
    lines = script if isinstance(script, list) else script.strip().splitlines()
    p = subprocess.run([EXE], input='\n'.join(lines) + '\n', text=True, capture_output=True, env=env, timeout=timeout)
    bad = any(x in p.stderr for x in ('AddressSanitizer', 'UndefinedBehaviorSanitizer', 'runtime error:', 'ERROR:'))
    check('no sanitizer report', not bad, 'clean stderr', p.stderr[-300:])
    return p, p.stdout.splitlines()


def load_dump(path):
    d = common.load_pgm(path)
    return None if d is None else (d.w, d.h, d.px)


def dump_line(path):
    return f'dump {path}'


# ---- independent pictures of the two toys ----------------------------------------------------------------------

def stripes_screen(frames, g):
    """The interleaved six frames under the 5 gap / 25 black grating at offset g."""
    out = bytearray(b'\xff') * (W * H)
    gap = [((x - g) % 30) < 5 for x in range(SW)]
    for y in range(SH):
        row = bytearray(SW)
        iy = y * SW
        for x in range(SW):
            if not gap[x]:
                row[x] = 0
            else:
                k = (x // 5) % 6
                row[x] = 0 if frames[k][iy + x] < 128 else 255
        o = (STRIPES_BASE_Y + y) * W + STRIPES_BASE_X
        out[o:o + SW] = row
    return bytes(out)


def ring_bitmap(cx, cy):
    out = bytearray(W * H)
    for y in range(H):
        base = y * W
        dy2 = (y - cy) * (y - cy)
        for x in range(W):
            dx = x - cx
            r = math.isqrt(dx * dx + dy2)
            out[base + x] = 0 if (r & 7) < 3 else 255
    return out


def ripples_fixed():
    return ring_bitmap(W // 2, H // 2)


def ripples_screen(fixed, cx, cy):
    out = bytearray(fixed)
    for y in range(H):
        base = y * W
        dy2 = (y - cy) * (y - cy)
        for x in range(W):
            dx = x - cx
            r = math.isqrt(dx * dx + dy2)
            if (r & 7) < 3:
                out[base + x] = 0
    return bytes(out)


def diff_box(a, b):
    minx, maxx, miny, maxy = W, -1, H, -1
    for y in range(H):
        ra, rb = a[y * W:(y + 1) * W], b[y * W:(y + 1) * W]
        if ra == rb:
            continue
        if y < miny:
            miny = y
        maxy = y
        for x in range(W):
            if ra[x] != rb[x]:
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                break
        for x in range(W - 1, -1, -1):
            if ra[x] != rb[x]:
                if x > maxx:
                    maxx = x
                break
    if maxx < minx:
        return None
    return minx, miny, maxx - minx + 1, maxy - miny + 1


def box_of_refresh(r):
    return r['left'], r['top'], r['right'] - r['left'] + 1, r['bottom'] - r['top'] + 1


def toy_refreshes(rs):
    return [r for r in rs if r['top'] == 0 and r['bottom'] == H - 1 and r['left'] == 0 and r['right'] == W - 1]


# ---- tests -------------------------------------------------------------------------------------------------------

def t_list_and_pictures():
    files = {'1-carved-a.pgm': pgm_bytes(PIC_W, PIC_H, grey_picture(1)),
             '2-sky-line.pgm': pgm_bytes(PIC_W, PIC_H, grey_picture(80)),
             '3-end.pgm': pgm_bytes(PIC_W, PIC_H, grey_picture(160))}
    root, img, env = make_root('pictures', files)
    paths = [os.path.join(root, f'd{i}.pgm') for i in range(16)]
    script = [
        'wait 300', dump_line(paths[0]),
        f'tap 500 {row_y(0)}', 'wait 900', dump_line(paths[1]),
        'tap 900 700', 'wait 900', dump_line(paths[2]),          # next
        'tap 900 700', 'wait 900', dump_line(paths[3]),          # next
        'tap 100 700', 'wait 900', dump_line(paths[4]),          # before
        'tap 536 700', 'wait 900', dump_line(paths[5]),          # middle: list
        f'tap 500 {row_y(1)}', 'wait 900', dump_line(paths[6]),
        'swipe 60 700 500 700 200', 'wait 300', dump_line(paths[7]),  # Back gesture
        f'tap 500 {row_y(2)}', 'wait 900', dump_line(paths[8]),
        'down 900 0', 'wait 20', 'move 900 120', 'wait 20', 'up', 'wait 300', dump_line(paths[9]),
        'tap 500 1000', 'wait 900', dump_line(paths[10]),        # sheet gone: picture whole
        'tap 536 700', 'wait 900', dump_line(paths[11]),         # list again
        'tap 500 284', 'wait 900', dump_line(paths[12]),         # row 0 opens the first picture
        'tap 536 700', 'wait 900', 'tap 68 115', 'wait 400']
    p, lines = run(env, script)
    check('pictures run exits 0', p.returncode == 0, 0, p.returncode)
    rs = refreshes(lines)
    l0 = load_dump(paths[0])
    check('list dump size', l0 is not None and l0[0] == W and l0[1] == H, (W, H), None if l0 is None else l0[:2])
    if l0:
        px = l0[2]
        dark = [sum(1 for y in range(BAR + LIST_TOP + i * ROW_H, BAR + LIST_TOP + (i + 1) * ROW_H)
                    for x in range(50, W - 50) if px[y * W + x] < 128) for i in range(4)]
        check('list has four rows (three pictures and Ripples)', all(n > 35 for n in dark), 'ink in rows 0..3', dark)
    for i, src in enumerate((grey_picture(1), grey_picture(80), grey_picture(160))):
        d = load_dump((paths[1], paths[2], paths[3])[i])
        check(f'picture {i} dot for dot', d is not None and d[2] == src, 'source pixels', None if d is None else common.pic_diff(common.Dump(*d), common.Dump(PIC_W, PIC_H, src)))
    check('before goes back a picture', load_dump(paths[4]) and load_dump(paths[4])[2] == grey_picture(80))
    check('middle tap returns to the list', load_dump(paths[5]) and load_dump(paths[5])[2] == l0[2])
    check('swipe from the left edge returns to the list', load_dump(paths[7]) and load_dump(paths[7])[2] == l0[2])
    check('second picture opened from list', load_dump(paths[6]) and load_dump(paths[6])[2] == grey_picture(80))
    check('third picture dot for dot', load_dump(paths[8]) and load_dump(paths[8])[2] == grey_picture(160))
    sheet = load_dump(paths[9])
    check('sheet covers the picture', sheet is not None and sheet[2] != grey_picture(160))
    check('after the sheet the picture is back whole', load_dump(paths[10]) and load_dump(paths[10])[2] == grey_picture(160))
    check('list after the sheet is the same page', load_dump(paths[11]) and load_dump(paths[11])[2] == l0[2])
    check('row 0 opens the first picture again', load_dump(paths[12]) and load_dump(paths[12])[2] == grey_picture(1))
    flashes = [r for r in rs if r['wf'] == 'GC16' and r['full'] == 1 and r['top'] == 0 and r['bottom'] == H - 1]
    check('every picture is shown with one full GC16 flash', len(flashes) >= 5, '>= 5 full flashes', len(flashes))
    check('picture refreshes cover the whole screen', all(r['left'] == 0 and r['right'] == W - 1 for r in flashes))
    # a default folder also works and names lose the number prefix and turn dashes into spaces
    root2, _, env2 = make_root('names', {'1-carved-a.pgm': files['1-carved-a.pgm']})
    root3, _, env3 = make_root('default', {'9-Carved a.pgm': files['1-carved-a.pgm']}, default_dir=True)
    p2, l2 = run(env2, ['wait 300', dump_line(os.path.join(root2, 'l.pgm'))])
    p3, l3 = run(env3, ['wait 300', dump_line(os.path.join(root3, 'l.pgm'))])
    d2, d3 = load_dump(os.path.join(root2, 'l.pgm')), load_dump(os.path.join(root3, 'l.pgm'))
    check('default folder and derived name give a list', p2.returncode == 0 and p3.returncode == 0 and d2 and d3)
    if d2 and d3:
        check('leading number and dash are left out of the name', d2[2] == d3[2])


def t_no_pictures_and_wrong():
    root, _, env = make_root('empty')
    d0, d1 = os.path.join(root, 'a.pgm'), os.path.join(root, 'b.pgm')
    p, lines = run(env, ['wait 300', dump_line(d0), 'tap 500 284', 'wait 300', dump_line(d1),
                         'tap 500 396', 'wait 700', 'dump ' + os.path.join(root, 'toy.pgm'),
                         'swipe 60 700 500 700 200', 'wait 300', 'tap 68 115', 'wait 300'])
    check('empty folder: runs and exits 0', p.returncode == 0, 0, p.returncode)
    a, b = load_dump(d0), load_dump(d1)
    check('empty folder: the No pictures yet row is not a picture', a and b and a[2] == b[2])
    rs = refreshes(lines)
    check('empty folder: Ripples row opens the toy', any(r['wf'] == 'GC16' and r['full'] == 0 and r['top'] == 0 and r['bottom'] == H - 1 for r in rs))
    check('empty folder: no picture full flash', not any(r['wf'] == 'GC16' and r['full'] == 1 and r['top'] == 0 for r in rs))

    good = grey_picture(17)
    files = {
        '1-good.pgm': pgm_bytes(PIC_W, PIC_H, good),
        '2-wrong-size.pgm': pgm_bytes(100, 100, bytes(100 * 100)),
        '3-junk.pgm': b'not a picture at all\n',
        '4-short.pgm': b'P5\n1072 1448\n255\n' + b'\x00' * 100,
        '5-max.pgm': b'P5\n1072 1448\n127\n' + bytes(PIC_W * PIC_H),
    }
    root2, _, env2 = make_root('wrong', files)
    dlist, dnone, dgood = (os.path.join(root2, f'{n}.pgm') for n in ('list', 'none', 'good'))
    p, lines = run(env2, ['wait 300', dump_line(dlist), f'tap 500 {row_y(1)}', 'wait 700', 'dump ' + os.path.join(root2, 't.pgm'),
                          'swipe 60 700 500 700 200', 'wait 300', f'tap 500 {row_y(2)}', 'wait 300', dump_line(dnone),
                          f'tap 500 {row_y(0)}', 'wait 900', dump_line(dgood), 'tap 536 700', 'wait 300', 'tap 68 115', 'wait 300'])
    check('wrong files: runs and exits 0', p.returncode == 0, 0, p.returncode)
    rs = refreshes(lines)
    l = load_dump(dlist)
    check('wrong files are left out: row 1 is Ripples', any(r['top'] == 0 and r['bottom'] == H - 1 and r['wf'] == 'GC16' and r['full'] == 0 for r in rs))
    check('wrong files: only the good picture flashed', len([r for r in rs if r['full'] == 1 and r['top'] == 0]) == 1,
          1, len([r for r in rs if r['full'] == 1 and r['top'] == 0]))
    check('wrong files: tap on absent row 2 does nothing', load_dump(dnone) and l and load_dump(dnone)[2] == l[2])
    check('wrong files: the one good picture is exact', load_dump(dgood) and load_dump(dgood)[2] == good)

    # one bad stripes frame leaves the Stripes toy out of the list entirely
    frames = make_stripes_files()
    sf = {f'stripes-{i + 1}.pgm': pgm_bytes(SW, SH, frames[i]) for i in range(5)}
    sf['stripes-6.pgm'] = pgm_bytes(100, 100, bytes(100 * 100))
    root4, _, env4 = make_root('bad-stripes', sf)
    da, db = os.path.join(root4, 'a.pgm'), os.path.join(root4, 'b.pgm')
    p, lines = run(env4, ['wait 300', dump_line(da), f'tap 500 {row_y(2)}', 'wait 300', dump_line(db),
                          f'tap 500 {row_y(1)}', 'wait 700', 'swipe 60 700 500 700 200', 'wait 300',
                          'tap 68 115', 'wait 300'])
    check('bad stripes frame: runs and exits 0', p.returncode == 0, 0, p.returncode)
    check('bad stripes frame: Stripes is not listed (row 2 is empty)', load_dump(da) and load_dump(db) and load_dump(da)[2] == load_dump(db)[2])


def t_stripes():
    frames = make_stripes_files()
    files = {f'stripes-{i + 1}.pgm': pgm_bytes(SW, SH, frames[i]) for i in range(6)}
    root, _, env = make_root('stripes', files)
    d0, d1, d2, d3 = (os.path.join(root, f's{i}.pgm') for i in range(4))
    script = ['wait 300', f'tap 500 {row_y(1)}', 'wait 800', dump_line(d0),
              'down 200 800', 'wait 10', 'move 205 800', 'wait 300', dump_line(d1),
              'move 255 800', 'wait 300', dump_line(d2), 'up', 'wait 1200', dump_line(d3),
              'swipe 60 700 500 700 200', 'wait 300', 'tap 68 115', 'wait 300']
    p, lines = run(env, script)
    check('stripes: exits 0', p.returncode == 0, 0, p.returncode)
    rs = refreshes(lines)
    exp0, exp1, exp2 = stripes_screen(frames, 0), stripes_screen(frames, 5), stripes_screen(frames, 25)
    for i, exp in enumerate((exp0, exp1, exp2)):
        d = load_dump((d0, d1, d2)[i])
        ok = d is not None and d[2] == exp
        check(f'stripes: screen {i} is the computed dots', ok, 'exact', None if d is None else f'{sum(1 for a, b in zip(d[2], exp) if a != b)} dots differ')
    # A2 steps and only the changed box
    toy = [r for r in rs if r['top'] >= STRIPES_BASE_Y - 2 and r['bottom'] <= STRIPES_BASE_Y + SH + 2]
    a2 = [r for r in toy if r['wf'] == 'A2']
    boxes = [box_of_refresh(r) for r in a2[:2]]
    want = [diff_box(exp0, exp1), diff_box(exp1, exp2)]
    check('stripes: each move is an A2 of only the changed box', boxes == want, want, boxes)
    check('stripes: each A2 is partial, not flashed', all(r['full'] == 0 for r in a2))
    clean = [r for r in rs if r['wf'] == 'GC16' and r['full'] == 0 and r['top'] == 0 and r['bottom'] == H - 1]
    check('stripes: one clean partial refresh after the finger rests', len(clean) == 2, 2, len(clean))
    check('stripes: no black flash in the toy', not any(r['full'] == 1 and r['top'] == 0 for r in rs))
    check('stripes: idle dump is still the last picture', load_dump(d3) and load_dump(d3)[2] == exp2)

    # newest finger place counts, and queued places make one step
    root2, _, env2 = make_root('stripes-coalesce', files)
    dc, dc2 = os.path.join(root2, 'c.pgm'), os.path.join(root2, 'c2.pgm')
    p, lines = run(env2, ['wait 300', f'tap 500 {row_y(1)}', 'wait 800', 'down 300 800',
                          'move 305 800', 'move 320 800', 'move 325 800', 'wait 300', dump_line(dc),
                          'up', 'wait 1200', 'swipe 60 700 500 700 200', 'wait 300', 'tap 68 115', 'wait 300'])
    check('stripes coalesce: exits 0', p.returncode == 0, 0, p.returncode)
    rs2 = refreshes(lines)
    a2c = [r for r in rs2 if r['wf'] == 'A2' and r['top'] >= STRIPES_BASE_Y - 2 and r['bottom'] <= STRIPES_BASE_Y + SH + 2]
    check('stripes coalesce: one A2 for queued moves', len(a2c) == 1, 1, [r['line'] for r in a2c])
    check('stripes coalesce: newest place decides the dots', load_dump(dc) and load_dump(dc)[2] == stripes_screen(frames, 25))

    # refresh spacing: moves sooner than the panel takes make no more refreshes than it can show
    root3, _, env3 = make_root('stripes-spacing', files)
    ds = os.path.join(root3, 's.pgm')
    lines_s = ['wait 300', f'tap 500 {row_y(1)}', 'wait 800', 'down 300 800']
    for i in range(1, 6):
        lines_s += [f'move {300 + i} 800', 'wait 20']
    lines_s += ['wait 300', dump_line(ds), 'up', 'wait 1200', 'swipe 60 700 500 700 200', 'wait 300', 'tap 68 115', 'wait 300']
    p, lines = run(env3, lines_s)
    rs3 = refreshes(lines)
    a2s = [r for r in rs3 if r['wf'] == 'A2' and r['top'] >= STRIPES_BASE_Y - 2 and r['bottom'] <= STRIPES_BASE_Y + SH + 2]
    check('stripes spacing: at most what the panel takes (2 A2 in 80 ms)', 1 <= len(a2s) <= 2, '1..2', len(a2s))
    check('stripes spacing: final dots use the newest place', load_dump(ds) and load_dump(ds)[2] == stripes_screen(frames, 5))


def t_ripples():
    root, _, env = make_root('ripples')
    # rows: 0 No pictures yet, 1 Ripples
    d0, d1, d2, d3 = (os.path.join(root, f'r{i}.pgm') for i in range(4))
    p, lines = run(env, ['wait 300', f'tap 500 {row_y(1)}', 'wait 700', dump_line(d0),
                         'down 400 800', 'move 430 820', 'wait 300', dump_line(d1),
                         'move 450 840', 'wait 300', dump_line(d2), 'up', 'wait 1200', dump_line(d3),
                         'swipe 60 700 500 700 200', 'wait 300', 'tap 68 115', 'wait 300'])
    check('ripples: exits 0', p.returncode == 0, 0, p.returncode)
    fixed = ripples_fixed()
    exp0 = ripples_screen(fixed, W // 2 + 120, H // 2 + 80)
    exp1 = ripples_screen(fixed, 430, 820)
    exp2 = ripples_screen(fixed, 450, 840)
    for i, exp in enumerate((exp0, exp1, exp2)):
        d = load_dump((d0, d1, d2)[i])
        ok = d is not None and d[2] == exp
        check(f'ripples: screen {i} is the computed dots', ok, 'exact', None if d is None else f'{sum(1 for a, b in zip(d[2], exp) if a != b)} dots differ')
    rs = refreshes(lines)
    toy_a2 = [r for r in rs if r['wf'] == 'A2' and r['top'] == 0 and r['bottom'] == H - 1]
    check('ripples: two A2 moves', len(toy_a2) == 2, 2, len(toy_a2))
    want = [diff_box(exp0, exp1), diff_box(exp1, exp2)]
    check('ripples: each A2 is only the changed box', [box_of_refresh(r) for r in toy_a2] == want, want, [box_of_refresh(r) for r in toy_a2])
    check('ripples: partial A2, no flash', all(r['full'] == 0 for r in toy_a2))
    clean = [r for r in rs if r['wf'] == 'GC16' and r['full'] == 0 and r['top'] == 0 and r['bottom'] == H - 1]
    check('ripples: one clean partial refresh after 1 s', len(clean) == 2, 2, len(clean))
    check('ripples: no black flash', not any(r['full'] == 1 and r['top'] == 0 for r in rs))
    check('ripples: idle dump still the last picture', load_dump(d3) and load_dump(d3)[2] == exp2)


def t_more_entry():
    if not os.path.isfile(MORE):
        print('note: sim-more is missing; More entry not checked here', flush=True)
        return
    root = tempfile.mkdtemp(prefix='more-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root/apps', 'root/desk'):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    log = os.path.join(root, 'start.log')
    with open(os.path.join(root, 'bin', 'illusions'), 'w') as f:
        f.write(f'#!/bin/sh\necho illusions >> "{log}"\nexit 0\n')
    os.chmod(os.path.join(root, 'bin', 'illusions'), 0o755)
    os.makedirs(os.path.join(root, 'root/apps'), exist_ok=True)
    marker = os.path.join(root, 'root/apps/illusions')
    open(marker, 'w').close()
    os.chmod(marker, 0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith('INK_') and k != 'SIM_ROOT'}
    env.update(SIM_ROOT=root, INK_SHELL_DIR=SHELL, TZ='Asia/Kolkata')
    p = subprocess.run([MORE], input='wait 300\ntap 500 400\nwait 800\ntap 68 115\nwait 300\n',
                       text=True, capture_output=True, env=env, timeout=30)
    started = open(log).read().split() if os.path.exists(log) else []
    check('More: the Illusions row starts /root/apps/illusions', p.returncode == 0 and started == ['illusions'], ['illusions'], (p.returncode, started, p.stdout[-200:]))
    # all four apps installed: the five rows fit the screen and the fourth starts Illusions
    root2 = tempfile.mkdtemp(prefix='more4-', dir=WORK)
    for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root/apps', 'root/desk'):
        os.makedirs(os.path.join(root2, d), exist_ok=True)
    log2 = os.path.join(root2, 'start.log')
    for n in ('sketch', 'wifi', 'video', 'illusions'):
        open(os.path.join(root2, 'bin', n), 'w').write(f'#!/bin/sh\necho {n} >> "{log2}"\nexit 0\n')
        os.chmod(os.path.join(root2, 'bin', n), 0o755)
        marker = os.path.join(root2, 'root/apps', n)
        open(marker, 'w').close()
        os.chmod(marker, 0o755)
    env2 = dict(env, SIM_ROOT=root2)
    p2 = subprocess.run([MORE], input='wait 300\ntap 500 1207\nwait 800\ntap 68 115\nwait 300\n',
                        text=True, capture_output=True, env=env2, timeout=30)
    started2 = open(log2).read().split() if os.path.exists(log2) else []
    check('More with all apps: the fourth row starts Illusions', p2.returncode == 0 and started2 == ['illusions'], ['illusions'], (p2.returncode, started2))


def main():
    if not os.path.isfile(EXE):
        print(f'{EXE} is missing: run apps/build.sh simapp illusions')
        print('0 checks, 1 failed')
        sys.exit(2)
    for fn in (t_list_and_pictures, t_no_pictures_and_wrong, t_stripes, t_ripples, t_more_entry):
        fn()
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
