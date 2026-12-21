#!/usr/bin/env python3
"""Black-box tests of fingers on a film, hidden controls, the little speed/jump box and the even play head
(apps/video/video.c), upright and sideways, against the Mac stand-in as test_video_app.py does.

    python3 apps/tests/test_video_film.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_video_app as tv

W, H = tv.W, tv.H
CHECKS, FAILS = 0, []


def check(rule, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if ok:
        print('ok   ' + rule, flush=True)
    else:
        msg = rule if expected is None and got is None else f'{rule} | expected: {tv.short(expected)} | got: {tv.short(got)}'
        print('FAIL ' + msg, flush=True)
        FAILS.append(msg)
    return bool(ok)


def run(script, handler=None, timeout=30, **kw):
    env = {'SIM_SOCK_MS': '1'}
    if kw.get('env_extra'):
        env.update(kw.pop('env_extra'))
    return tv.run_with(script, handler, timeout=timeout, env_extra=env, **kw)


def pmac(length=60000, place=0, paused=0):
    p = tv.PlayMac(length=length)
    p.place, p.paused = place, paused
    return p


TURN = ['wait 300', tv.TAP_ROW1, 'wait 200', tv.TAP_TURN, 'wait 500']
KEY = lambda i: 'tap %d %d' % (52, 32 + i * 134 + 59)  # sideways key i (raw screen px)


def dark_controls(pic, turned=False):
    if pic is None:
        return -1
    if turned:
        return tv.dark(pic, 0, 0, 150, H - 1)
    return tv.dark(pic, 0, 1121, W - 1, H - 1)


def line_ink(pic):
    if pic is None:
        return -1
    return sum(1 for x in range(W) if pic.at(x, 1145) < 128)


def upper_dark(pic, x0=60, x1=W - 60, y0=50, y1=400):
    return tv.dark(pic, x0, y0, x1, y1) if pic else -1


def dark_bbox(pic, x0, y0, x1, y1):
    pts = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1) if pic is not None and pic.at(x, y) < 128]
    if not pts:
        return None
    return min(x for x, y in pts), min(y for x, y in pts), max(x for x, y in pts), max(y for x, y in pts), len(pts)


def knob_x(pic):
    if pic is None:
        return None
    xs = [x for x in range(W) if pic.at(x, 1134) < 128]
    if not xs:
        return None
    runs, s, p = [], xs[0], xs[0]
    for x in xs[1:]:
        if x > p + 1:
            runs.append((s, p)); s = x
        p = x
    runs.append((s, p))
    s, p = max(runs, key=lambda ab: ab[1] - ab[0])
    return (s + p) / 2.0


def knob_y_side(pic):
    if pic is None:
        return None
    ys = [y for y in range(170, H) if pic.at(127, y) < 128]
    if not ys:
        return None
    runs, s, p = [], ys[0], ys[0]
    for y in ys[1:]:
        if y > p + 1:
            runs.append((s, p)); s = y
        p = y
    runs.append((s, p))
    s, p = max(runs, key=lambda ab: ab[1] - ab[0])
    return (s + p) / 2.0


def t_controls_hidden_shown_gone():
    scr = ['wait 300', tv.TAP_ROW1, 'wait 400', 'dump hidden',
           'tap 536 760', 'wait 300', 'dump shown',
           'wait 4200', 'dump gone', 'wait 50']
    r = run(scr, pmac())
    hid, sho, gon = r.pics.get('hidden'), r.pics.get('shown'), r.pics.get('gone')
    check('upright: controls hidden when the film starts playing', dark_controls(hid) < 50 and line_ink(hid) == 0,
          'no controls', (dark_controls(hid), line_ink(hid)))
    check('upright: the title beside the film stays as before', tv.dark(hid, 0, 860, W - 1, 930) > 300,
          'title ink', None if hid is None else tv.dark(hid, 0, 860, W - 1, 930))
    check('upright: a tap near the film\'s bottom edge shows the controls', line_ink(sho) > 500 and dark_controls(sho) > 10000,
          'line and keys', (line_ink(sho), dark_controls(sho)))
    check('upright: the controls go 4 s after the last touch', dark_controls(gon) < 50 and line_ink(gon) == 0,
          'hidden again', (dark_controls(gon), line_ink(gon)))
    check('hidden/shown session clean', r.rc == 0 and r.clean(), 'exit 0 clean', (r.rc, r.err[-120:]))


def t_controls_touch_resets_and_work():
    # Show them, touch a button within 4 s (resets), still there after 3 s, gone 2 s later.
    scr = ['wait 300', tv.TAP_ROW1, 'wait 300', 'tap 536 760', 'wait 200',
           'tap 190 1370', 'wait 3000', 'dump still', 'wait 2200', 'dump gone', 'wait 50']
    r = run(scr, pmac())
    still, gone = r.pics.get('still'), r.pics.get('gone')
    check('a touch on the controls resets their 4 s', line_ink(still) > 500 and dark_controls(gone) < 50,
          'shown at 3 s, hidden later', (line_ink(still), dark_controls(gone)))
    check('the mute key works while the controls show', [l for l in r.lines if l.startswith('mute ')] == ['mute 1'],
          ['mute 1'], [l for l in r.lines if l.startswith('mute ')])
    r2 = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'tap 536 760', 'wait 200',
              'tap 279 1270', 'wait 200', 'tap 279 1270', 'wait 300'],
             pmac())
    ev = [l for l in r2.lines if l in ('pause', 'play')]
    check('the play/pause button works while the controls show', ev[:2] == ['pause', 'play'], ['pause', 'play'], ev)


def t_hidden_controls_press_nothing():
    for name, tap in (('mute key', 'tap 190 1370'), ('film line', 'tap 800 1145')):
        r = run(['wait 300', tv.TAP_ROW1, 'wait 400', tap, 'wait 300', 'dump shown', 'wait 50'], pmac())
        said = [l for l in r.lines if l.split()[0] in ('mute', 'seek', 'play', 'pause')]
        check(f'a tap where the hidden {name} is only shows the controls', not said and line_ink(r.pics.get('shown')) > 500, 'shown, nothing said', said)


def t_film_fingers_upright():
    r = run(['wait 300', tv.TAP_ROW1, 'wait 200', 'tap 536 400', 'wait 200', 'tap 536 400', 'wait 300'], pmac())
    ev = [l for l in r.lines if l in ('pause', 'play')]
    check('a tap in the middle of the film pauses and goes on', ev[:2] == ['pause', 'play'], ['pause', 'play'], ev)

    # A tap on the side waits for a second one (320 ms): still playing at 150 ms, paused after 500 ms.
    r2 = run(['wait 300', tv.TAP_ROW1, 'wait 200', 'tap 120 400', 'wait 150', 'dump early',
              'wait 400', 'dump late', 'wait 50'], pmac())
    check('a single tap on the side acts only after the double-tap wait',
          dark_controls(r2.pics.get('early')) < 50 and dark_controls(r2.pics.get('late')) > 10000 and
          'pause' in r2.lines, 'no pause at 150 ms, paused later', None)
    p = pmac(place=10000, paused=1)
    r3 = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'tap 120 400', 'wait 120', 'tap 120 400', 'wait 500', 'wait 50'], p)
    seeks = [l for l in r3.lines if l.startswith('seek ')]
    check('double tap on the left side goes 10 s back with one seek', seeks == ['seek 0'], ['seek 0'], seeks)
    p = pmac(place=10000, paused=1)
    r4 = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'tap 900 400', 'wait 120', 'tap 900 400',
              'wait 120', 'tap 900 400', 'wait 500', 'wait 50'], p)
    seeks = [l for l in r4.lines if l.startswith('seek ')]
    check('three quick taps on the right side add up to one seek 20 s on', seeks == ['seek 30000'], ['seek 30000'], seeks)

    # The panel joins two quick taps into one touch of 226 to 295 ms: it counts as two.
    p = pmac(place=10000, paused=1)
    rj = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'down 900 400', 'wait 260', 'up', 'wait 200', 'dump box', 'wait 1000', 'dump gone', 'wait 50'], p)
    seeks = [l for l in rj.lines if l.startswith('seek ')]
    check('two taps joined into one touch of 260 ms: 10 s on, no play or pause', seeks == ['seek 20000'] and not [l for l in rj.lines if l in ('play', 'pause')], ['seek 20000'], rj.lines[-5:])
    check('its box shows and goes', upper_dark(rj.pics.get('box')) > 100 and upper_dark(rj.pics.get('gone')) == 0, 'shown, then gone',
          (upper_dark(rj.pics.get('box')), upper_dark(rj.pics.get('gone'))))

    p = pmac(place=10000, paused=0)
    r5 = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'tap 900 400', 'wait 120', 'tap 900 400', 'wait 500', 'wait 100'], p)
    seeks = [l for l in r5.lines if l.startswith('seek ')]
    check('quick taps while playing send one seek about 10 s on',
          len(seeks) == 1 and 19000 <= int(seeks[0].split()[1]) <= 22000, 'one seek near 20000', seeks)

    # A finger that moves off before it rests is no film finger: a swipe from the left edge still closes.
    p = pmac(paused=0)
    r6 = run(['wait 300', tv.TAP_ROW1, 'wait 300', 'swipe 60 500 600 500 250', 'wait 400'], p)
    check('a finger moved off before it rests is a plain finger (swipe closes)', 'close' in r6.lines and
          not any(l.startswith('seek ') for l in r6.lines), 'close, no seek', r6.lines[-5:])


def t_speed_box_upright_and_sideways():
    for side in (False, True):
        base = TURN if side else ['wait 300', tv.TAP_ROW1, 'wait 200']
        if side:
            p = pmac(paused=1)
            scr = base + ['wait 300', 'dump before', 'down 600 700', 'wait 600', 'dump rest',
                          'move 600 860', 'wait 150', 'dump moved', 'up', 'wait 800', 'dump still', 'wait 400', 'dump gone', 'wait 50']
            x0, y0, x1, y1 = 800, 400, 1055, 1000
        else:
            p = pmac(paused=1)
            scr = base + ['wait 300', 'dump before', 'down 536 400', 'wait 600', 'dump rest',
                          'move 696 400', 'wait 150', 'dump moved', 'up', 'wait 800', 'dump still', 'wait 400', 'dump gone', 'wait 50']
            x0, y0, x1, y1 = 200, 80, 872, 340
        r = run(scr, p)
        before, rest, moved, still, gone = (r.pics.get(k) for k in ('before', 'rest', 'moved', 'still', 'gone'))
        sp = [l for l in r.lines if l.startswith('speed ')]
        label = 'sideways' if side else 'upright'
        check(f'{label}: a resting finger shows the speed and moving right makes it faster',
              sp == ['speed 1.5'] and upper_dark(rest, x0, x1, y0, y1) > 150 and upper_dark(moved, x0, x1, y0, y1) > 150,
              'speed 1.5 and box ink', (sp, upper_dark(rest, x0, x1, y0, y1)))
        check(f'{label}: the speed box stays 1 s after the lift, then goes',
              upper_dark(still, x0, x1, y0, y1) > 150 and upper_dark(gone, x0, x1, y0, y1) == 0,
              'still, then gone', (upper_dark(still, x0, x1, y0, y1), upper_dark(gone, x0, x1, y0, y1)))
        b = dark_bbox(moved, x0, y0, x1, y1)
        if not side:
            check('upright: the speed box is in the upper middle of the film',
                  b is not None and abs((b[0] + b[2]) / 2 - W / 2) < 80 and b[3] < 500, 'upper middle', b)
        else:
            # Held orientation: upper middle of the film is near the glass's right edge, in the upper film rows of the held view.
            check('sideways: the speed box is in the upper middle of the film as he holds it',
                  b is not None and b[0] > 900 and 500 < (b[1] + b[3]) / 2 < 950, 'upper middle held', b)
        check(f'{label}: speed box session clean', r.rc == 0 and r.clean(), 'exit 0 clean', (r.rc, r.err[-120:]))


def t_jump_box_and_fields():
    for label, xpos in (('left', 120), ('right', 900)):
        p = pmac(place=10000, paused=1)
        scr = ['wait 300', tv.TAP_ROW1, 'wait 300', f'tap {xpos} 400', 'wait 120', f'tap {xpos} 400',
               'wait 120', 'dump jump', 'wait 550', 'dump up', 'wait 300', 'dump gone', 'wait 50']
        r = run(scr, p)
        b = dark_bbox(r.pics.get('jump'), 40, 40, W - 41, 400)
        check(f'jump {label}: a "+/-10 s" box appears in the upper film on the side of the tap',
              b is not None and b[3] < 500 and ((b[0] + b[2]) / 2 < W / 2 if label == 'left' else (b[0] + b[2]) / 2 > W / 2),
              f'upper {label}', b)
        check(f'jump {label}: the box stays 700 ms after the lift, then goes',
              upper_dark(r.pics.get('up')) > 100 and upper_dark(r.pics.get('gone')) == 0,
              'still, then gone', (upper_dark(r.pics.get('up')), upper_dark(r.pics.get('gone'))))

    # Fields arriving under the box must not draw over it (four fields and whole pictures).
    for fields, rate in ((4, 2100), (1, 1600)):
        def h(mac, conn, line, fields=fields, rate=rate):
            if line == 'list':
                conn.send(tv.msg_list(tv.LIST_TWO))
            elif line.startswith('open '):
                gen, w, hh, x, y = 1, 1072, 804, 0, 40
                conn.send(tv.msg_m(gen, fields, 1, 0, x, y, w, hh, rate, 0, 60000, 'First Film'))
                conn.send(tv.msg_c(gen, 0, 0))
                if fields == 4:
                    sz = (w // 16) * (hh // 2)
                    for f in range(4): conn.send(tv.msg_f(gen, f, 0, b'\xff' * sz))
                    for f in range(4): conn.send(tv.msg_f(gen, f, 2000, b'\x00' * sz))
                else:
                    sz = (w // 8) * hh
                    conn.send(tv.msg_f(gen, 0, 0, b'\xff' * sz))
                    conn.send(tv.msg_f(gen, 0, 2000, b'\x00' * sz))
        scr = ['wait 300', tv.TAP_ROW1, 'wait 500', 'dump black', 'down 536 400', 'wait 600', 'dump ov1',
               'wait 2200', 'dump ov2', 'up', 'wait 1000', 'dump gone', 'wait 50']
        r = run(scr, h)
        blk, ov1, ov2, gone = (r.pics.get(k) for k in ('black', 'ov1', 'ov2', 'gone'))
        # Black film then white film; the white box on black and the black frame/letters on white must stay, then go.
        d = lambda pic: upper_dark(pic, 200, 872, 80, 340)
        check(f'fields={fields}: film fields do not draw over the speed box',
              blk is not None and ov1 is not None and ov2 is not None and gone is not None and
              d(ov1) < d(blk) - 500 and d(ov2) > 500 and d(gone) == 0,
              'box survives both pictures', (d(blk), d(ov1), d(ov2), d(gone)))


def t_playhead_even_upright_and_sideways():
    for side in (False, True):
        base = TURN if side else ['wait 300', tv.TAP_ROW1, 'wait 200']
        # Keep the controls up with a bottom-edge tap every 3 s; sample the head every 0.5 s over 4 s.
        scr = base + ['wait 200', 'tap 300 700' if side else 'tap 536 760', 'wait 100']
        for i in range(8):
            scr += ['wait 500', f'dump d{i}']
            if i == 5:
                scr += ['tap 300 700' if side else 'tap 536 760', 'wait 20']
        scr += ['wait 50']
        p = pmac(length=60000, place=0, paused=0)
        r = run(scr, p)
        vals = []
        for i in range(8):
            pic = r.pics.get(f'd{i}')
            vals.append((knob_y_side(pic) if side else knob_x(pic)))
        good = all(v is not None for v in vals)
        diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)] if good else []
        label = 'sideways' if side else 'upright'
        check(f'{label}: the play head is in view and steps forward evenly (~7.7 dots per 0.5 s)',
              good and all(4 <= d <= 12 for d in diffs) and max(diffs) - min(diffs) <= 4 and all(vals[i + 1] >= vals[i] for i in range(len(vals) - 1)),
              'about 7-8 dots each 0.5 s, no backwards', vals)
        # Its own small box is refreshed while it steps, not the whole progress line.
        if side:
            prog = [x for x in r.refreshes() if x.get('left', 9999) <= 145 and x.get('right', 0) >= 95]
            small = [x for x in prog if x['left'] >= 95 and x['right'] <= 145 and (x['bottom'] - x['top']) < 80]
        else:
            prog = [x for x in r.refreshes() if x.get('top', 9999) <= 1202 and x.get('bottom', 0) >= 1121]
            small = [x for x in prog if x['left'] > 0 and x['right'] < W - 1 and (x['right'] - x['left']) < 80]
        check(f'{label}: the play head refreshing uses only its own small box', len(small) >= 10,
              'many small boxes', (len(small), len(prog)))
        check(f'{label}: play head session clean', r.rc == 0 and r.clean(), 'exit 0 clean', (r.rc, r.err[-120:]))


def t_controls_and_fingers_sideways():
    # Hidden while playing; a tap in the bottom band of the film (glass left side, when sideways) shows them; a key works; they go.
    scr = TURN + ['wait 200', 'dump hidden', 'tap 300 700', 'wait 300', 'dump shown',
                  KEY(1), 'wait 250', 'dump paused', 'wait 4200', 'dump gone', 'wait 50']
    p = pmac(paused=0)
    r = run(scr, p)
    hid, sho, gon = r.pics.get('hidden'), r.pics.get('shown'), r.pics.get('gone')
    check('sideways: controls hidden while the film plays', dark_controls(hid, True) < 50, 'no controls in the strip', dark_controls(hid, True))
    check('sideways: a tap near the bottom edge of the film shows the controls', dark_controls(sho, True) > 10000,
          'controls in the strip', dark_controls(sho, True))
    check('sideways: a key works while shown', 'pause' in r.lines, 'pause', [l for l in r.lines if l in ('pause', 'play')])
    check('sideways: controls go 4 s after the last touch', dark_controls(gon, True) < 50, 'hidden again', dark_controls(gon, True))

    # Double tap sideways: our right is larger screen y.
    p = pmac(place=10000, paused=1)
    r2 = run(TURN + ['wait 300', 'tap 600 900', 'wait 120', 'tap 600 900', 'wait 500', 'wait 50'], p)
    check('sideways: double tap on his right side goes 10 s on', [l for l in r2.lines if l.startswith('seek ')] == ['seek 20000'],
          ['seek 20000'], [l for l in r2.lines if l.startswith('seek ')])
    p = pmac(place=10000, paused=1)
    r3 = run(TURN + ['wait 300', 'tap 600 300', 'wait 120', 'tap 600 300', 'wait 500', 'wait 50'], p)
    check('sideways: double tap on his left side goes 10 s back', [l for l in r3.lines if l.startswith('seek ')] == ['seek 0'],
          ['seek 0'], [l for l in r3.lines if l.startswith('seek ')])


TESTS = [t_controls_hidden_shown_gone, t_controls_touch_resets_and_work, t_hidden_controls_press_nothing, t_film_fingers_upright,
         t_speed_box_upright_and_sideways, t_jump_box_and_fields,
         t_playhead_even_upright_and_sideways, t_controls_and_fingers_sideways]


def main():
    for t in TESTS:
        print('-- ' + t.__name__, flush=True)
        try:
            t()
        except Exception as e:
            check(t.__name__ + ' raised', False, 'no exception', repr(e))
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
