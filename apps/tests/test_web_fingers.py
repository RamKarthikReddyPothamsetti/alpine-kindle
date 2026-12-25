#!/usr/bin/env python3
"""Independent tests of the finger features of the Kindle web app, from companion/SPEC.md.

Runs the stand-in sim-web and plays the Mac on 127.0.0.1:18080.  Standard library only.
--only NAME repeats one group; --seed picks the random finger scripts' seed.
"""
import os
import re
import random
import sys

import test_web as tw

VW, VH, SW = tw.VW, tw.VH, tw.SW
WHITE_RAW = bytes(VW // 8 * VH)
STATE = b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0 scale=100\n'
STATE200 = b'ok\nstate back=1 forward=1 reader=0 canread=1 zoom=2.0 loading=0 scale=200\n'
SOCK_MS = '30'


# ---- helpers -------------------------------------------------------------------------------------------------------

def new_root():
    r = tw.new_root()
    os.makedirs(os.path.join(r, 'shots'), exist_ok=True)
    return r


def _up(script):
    """These scripts were written for a view 40 rows down (real y = view y + 40); the view starts at tw.VY now: every place moves up."""
    d = 40 - tw.VY
    out = []
    for ln in script.split('\n'):
        p = ln.split()
        if d and p and p[0] in ('down', 'move', 'tap') and len(p) >= 3:
            p[2] = str(int(p[2]) - d if int(p[2]) < 1000 else int(p[2]))  # the keys and the toolbar stay where they were
        elif d and p and p[0] == 'swipe' and len(p) >= 5:
            p[2], p[4] = str(int(p[2]) - d), str(int(p[4]) - d)
        out.append(' '.join(p) if d and p else ln)
    return '\n'.join(out)


def run_sim(script, srv=None, root=None, listen=True, timeout=8.0, extra=None):
    script = _up(script)
    env = {'SIM_SOCK_MS': SOCK_MS, 'INK_SHOT_DIR': os.path.join(root or tw.WORK, 'shots')}
    if extra:
        env.update(extra)
    return tw.run_sim(script, srv, root=root, listen=listen, timeout=timeout, env_extra=env)


def state_with(scale):
    return STATE.replace(b'scale=100', f'scale={scale}'.encode())


def open_mac(listener, stop, res, reply=STATE, raw=None, wait=True):
    """Accepts a connection, does hello/reply/look, and sends frame 1 when raw is given."""
    c = tw.accept_conn(listener, 2, stop)
    if not c:
        return None
    res['hello'] = c.line(1, stop)
    c.send(reply)
    res['look'] = c.line(1, stop)
    if raw is not None:
        c.send(tw.raw_frame(1, 0, 0, VW, VH, raw))
        if wait:
            res['shown1'] = tw.wait_shown(c, 1, 2, stop)
    c.c.settimeout(0.004)
    return c


def pump(c, stop, lines, on_line=None, tick=None):
    """Reads protocol lines until EOF/stop, calling on_line(line) and tick() between reads."""
    while not stop.is_set():
        try:
            l = c.line(0.004, stop)
        except TimeoutError:
            l = b''
        if l is None:
            break
        if l:
            lines.append(l)
            if on_line is not None and on_line(l):
                break
        if tick is not None and tick():
            break


def raw_of(rects=()):
    b = bytearray(VW // 8 * VH)
    rb = VW // 8
    for x0, y0, w, h in rects:
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                b[y * rb + x // 8] |= 0x80 >> (x % 8)
    return bytes(b)


def bits_of(rects=(), raw=None):
    return tw.unpack_bits(raw_of(rects) if raw is None else raw, VW, VH)


def pixels_of(bits):
    return bytes(bits).translate(tw.EXPECTED_TABLE)


def shift_bits(bits, dx, dy):
    out = bytearray(VW * VH)
    for y in range(VH):
        sy = y - dy
        if sy < 0 or sy >= VH:
            continue
        x0, x1 = max(0, dx), min(VW, VW + dx)
        if x1 > x0:
            out[y * VW + x0:y * VW + x1] = bits[sy * VW + x0 - dx:sy * VW + x1 - dx]
    return bytes(out)


def view_px(path):
    return tw.view_of(tw.pgm(path))


def dark_box(px):
    pts = [(i % VW, i // VW) for i, v in enumerate(px) if v < 128]
    if not pts:
        return None
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts), len(pts)


def square_ok(px, cx, cy, side):
    b = dark_box(px)
    if not b:
        return False, None
    x0, y0, x1, y1, n = b
    w, h = x1 - x0 + 1, y1 - y0 + 1
    ok = (abs(w - side) <= 2 and abs(h - side) <= 2 and n == w * h and
          abs((x0 + x1) / 2.0 - cx) <= 2 and abs((y0 + y1) / 2.0 - cy) <= 2)
    return ok, b


def lines_text(lines):
    return [l.decode('utf-8', 'replace') for l in lines]


def is_swipe(line, x, y, ux, uy, ms=None):
    p = line.split()
    if len(p) != 6 or p[0] != 'swipe':
        return False
    try:
        if tuple(map(int, p[1:5])) != (x, y, ux, uy):
            return False
        return ms is None or abs(int(p[5]) - ms) <= 60 or (ms < 300 <= int(p[5]))  # a quick swipe is told with MS 300 at least
    except ValueError:
        return False


class Suite:
    def __init__(self):
        self.checks = 0
        self.fails = []
        self.group = ''
        self.seed = 1

    def begin(self, g):
        self.group = g

    def check(self, label, ok, detail=''):
        self.checks += 1
        if not ok:
            self.fails.append((self.group, label, str(detail)))

    def case_ok(self, res, extra_ok=True, extra=''):
        ok = (res['rc'] == 0 and not res['timeout'] and 'handler_err' not in res and
              'AddressSanitizer' not in res['err'] and 'runtime error' not in res['err'] and
              'sim:' not in res['err'] and extra_ok)
        detail = extra
        if not ok:
            detail += f" rc={res['rc']} timeout={res['timeout']} err={res['err'][-300:]!r} h={res.get('handler_err')}"
        return ok, detail


# ---- touch and mark ------------------------------------------------------------------------------------------------

def _gain_ok():
    m = re.search(r'GAIN\s*=\s*(\d+)', open(os.path.join(tw.ROOT, 'apps', 'web', 'web.c')).read())
    return m is not None and int(m.group(1)) == 150


def t_touch_mark(S):
    S.check('web.c GAIN is 150 (the finger moves written here are scaled for it: 20 px tells 30)', _gain_ok())
    S.begin('touch_mark')
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    marked = bits_of([(100, 100, 40, 40), (480, 440, 40, 40)])
    # Mark stays black while held, after lift, and is gone about a second after the lift.
    root = new_root()
    try:
        d = [os.path.join(root, 'dumps', f'm{i}.pgm') for i in range(4)]
        script = (f'wait 1000\ndown 500 500\nwait 200\ndump {d[0]}\nwait 100\ndump {d[1]}\n'
                  f'wait 100\nup\nwait 300\ndump {d[2]}\nwait 1400\ndump {d[3]}\nwait 100\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'touch '):
                    c.send(b'mark 480 440 40 40\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('touch reports the landing in view coordinates', lines[:1] == [b'touch 500 460'], lines[:3])
        S.check('mark is a black box while the finger is down (after 450 ms he marks words: selftest_web.py copy_paste)',
                os.path.exists(d[0]) and view_px(d[0]) == pixels_of(marked) and
                view_px(d[1]) == pixels_of(marked))
        S.check('mark stays after lift, then returns about a second later',
                view_px(d[2]) == pixels_of(marked) and view_px(d[3]) == pixels_of(base))
        ok, det = S.case_ok(x)
        S.check('mark timeout session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # A swipe clears the mark.
    root = new_root()
    try:
        d = [os.path.join(root, 'dumps', f's{i}.pgm') for i in range(3)]
        script = (f'wait 1000\ndown 100 500\nwait 200\ndump {d[0]}\nwait 50\nmove 400 500\n'
                  f'wait 400\ndump {d[1]}\nwait 50\nup\nwait 300\ndump {d[2]}\nwait 100\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'touch '):
                    c.send(b'mark 480 440 40 40\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('mark is black before the swipe, back to the picture after the swipe',
                view_px(d[0]) == pixels_of(marked) and view_px(d[1]) == pixels_of(base) and
                view_px(d[2]) == pixels_of(base) and b'back' in lines, lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('mark swipe session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # Next picture clears the mark (small partial frame and full frame).
    for kind, rects, box in [('small partial frame', [(8, 8, 8, 8)], (8, 8, 8, 8)),
                             ('full frame', [(200, 200, 40, 40)], None)]:
        root = new_root()
        try:
            d0 = os.path.join(root, 'dumps', 'mark.pgm')
            d1 = os.path.join(root, 'dumps', 'next.pgm')
            new_bits = bits_of([(100, 100, 40, 40), box] if box else [(200, 200, 40, 40)])
            script = f'wait 1000\ndown 500 500\nwait 200\ndump {d0}\nwait 100\nup\nwait 500\ndump {d1}\nwait 100\n'
            lines = []
            def srv(listener, rootp, res, stop):
                c = open_mac(listener, stop, res, raw=base_raw)
                if not c:
                    return
                def on(l):
                    if l.startswith(b'touch '):
                        c.send(b'mark 480 440 40 40\n')
                    elif l.startswith(b'tap '):
                        if box:
                            bx, by, bw, bh = box
                            c.send(tw.raw_frame(2, bx, by, bw, bh, b'\xff' * (bw // 8 * bh)))
                        else:
                            c.send(tw.raw_frame(2, 0, 0, VW, VH, raw_of([(200, 200, 40, 40)])))
                pump(c, stop, lines, on)
            x = run_sim(script, srv, root=root)
            S.check(f'mark is black before the {kind}, and the next picture replaces it',
                    view_px(d0) == pixels_of(marked) and view_px(d1) == pixels_of(new_bits), lines_text(lines))
            ok, det = S.case_ok(x)
            S.check(f'mark next picture ({kind}) exits cleanly', ok, det)
        finally:
            tw.drop_roots([root])

    # Nonsense boxes are ignored, the connection stays, and a later valid mark works.
    root = new_root()
    try:
        d0 = os.path.join(root, 'dumps', 'bad.pgm')
        d1 = os.path.join(root, 'dumps', 'good.pgm')
        script = (f'wait 1000\ndown 500 500\nwait 200\ndump {d0}\nwait 50\nup\nwait 150\n'
                  f'down 500 500\nwait 200\ndump {d1}\nwait 50\nup\nwait 100\n')
        bad = (b'mark -8 440 40 40\nmark 480 -8 40 40\nmark 480 440 0 40\nmark 480 440 40 0\n'
               b'mark 480 440 -40 40\nmark 1040 440 40 40\nmark 480 1424 40 40\n'
               b'mark 1072 0 8 8\nmark 0 1448 8 8\nmark 0 0 99999 99999\nmark a b c d\nmark 480 440 40\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            n = [0]
            def on(l):
                if l.startswith(b'touch '):
                    n[0] += 1
                    c.send(bad if n[0] == 1 else b'mark 480 440 40 40\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('nonsense mark boxes are ignored; a later valid mark still draws',
                view_px(d0) == pixels_of(base) and view_px(d1) == pixels_of(marked) and
                len([l for l in lines if l.startswith(b'touch ')]) == 2, lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('nonsense mark session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


# ---- drag, at, at end ----------------------------------------------------------------------------------------------

def t_drag_follow(S):
    S.begin('drag_follow')
    raw = tw.pattern(VW // 8 * VH, 42)
    base = bits_of(raw=raw)
    # Vertical drag down and up at scale 100: exact shift, un-sent area white.
    for dy, label in [(30, 'down'), (-30, 'up')]:
        root = new_root()
        try:
            dp = os.path.join(root, 'dumps', 'drag.pgm')
            y0, y1 = (500, 500 + dy)
            dy = dy * 3 // 2  # the app tells 1.5 times the finger's way (GAIN, web.c)
            script = (f'wait 1000\ndown 500 {y0}\nwait 50\nmove 500 {y1}\nwait 500\ndump {dp}\nwait 50\nup\nwait 250\n')
            lines = []
            def srv(listener, rootp, res, stop):
                c = open_mac(listener, stop, res, raw=raw)
                if not c:
                    return
                sent = [False]
                def on(l):
                    if l.startswith(b'drag ') and not sent[0] and os.path.exists(dp):
                        sent[0] = True
                        c.send(b'at 0 0\n')
                    elif l.startswith(b'swipe '):
                        c.send(b'at end 0\n')
                def tick():
                    if not sent[0] and os.path.exists(dp):
                        sent[0] = True
                        c.send(b'at 0 0\n')
                pump(c, stop, lines, on, tick)
            x = run_sim(script, srv, root=root)
            S.check(f'drag {label}: screen follows finger exactly with white where nothing was sent',
                    view_px(dp) == pixels_of(shift_bits(base, 0, dy)), f'dy={dy}')
            drags = [l for l in lines if l.startswith(b'drag ')]
            want = f'drag 500 460 {dy}'.encode()
            S.check(f'drag {label}: drag line is {want!r} without E at scale 100',
                    drags[:1] == [want], lines_text(lines))
            ok, det = S.case_ok(x)
            S.check(f'drag {label} session exits cleanly', ok, det)
        finally:
            tw.drop_roots([root])

    # Horizontal drag at scale 200 follows right with white left.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'h.pgm')
        script = f'wait 1000\ndown 500 500\nwait 50\nmove 530 500\nwait 500\ndump {dp}\nwait 50\nup\nwait 250\n'
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, reply=STATE200, raw=raw)
            if not c:
                return
            sent = [False]
            def on(l):
                if l.startswith(b'drag '):
                    c.send(b'at 0 0 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        px = view_px(dp)
        S.check('horizontal drag at scale 200 follows finger with white on the left',
                px == pixels_of(shift_bits(base, 32, 0)), dark_box(px))  # whole 8-dot steps when zoomed in: known, left as it is (lead, 20 Dec)
        S.check('horizontal drag at scale 200 sends E', b'drag 500 460 0 30' in lines, lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('horizontal drag session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


def t_drag_one_unanswered(S):
    S.begin('drag_one_unanswered')
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    root = new_root()
    try:
        d1 = os.path.join(root, 'dumps', 'd1.pgm')
        d2 = os.path.join(root, 'dumps', 'd2.pgm')
        script = (f'wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 250\nmove 500 560\n'
                  f'wait 500\ndump {d1}\nwait 500\nmove 500 590\nwait 500\ndump {d2}\n'
                  f'wait 50\nup\nwait 300\n')
        lines, before = [], {}
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            answered = [False]
            def on(l):
                if l.startswith(b'drag ') and answered[0]:
                    c.send(b'at 0 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            def tick():
                if not answered[0] and os.path.exists(d1):
                    before['lines'] = [x for x in lines if x.startswith(b'drag ')]
                    answered[0] = True
                    c.send(b'at 0 0\n')
            pump(c, stop, lines, on, tick)
        x = run_sim(script, srv, root=root)
        S.check('at most one drag is unanswered while the finger keeps moving',
                before.get('lines') == [b'drag 500 460 45'], before)
        S.check('screen follows the latest finger while one drag is unanswered',
                view_px(d1) == pixels_of(shift_bits(base, 0, 90)))
        drags = [l.decode().split()[3] for l in lines if l.startswith(b'drag ')]
        S.check('after the answer, a later move sends an updated drag', '45' in drags and '135' in drags, drags)
        S.check('screen follows the finger to the latest drag', view_px(d2) == pixels_of(shift_bits(base, 0, 135)))
        ok, det = S.case_ok(x)
        S.check('unanswered drag session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


def t_drag_at_end(S):
    S.begin('drag_at_end')
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    frame2_raw = raw_of([(100, 350, 40, 40)])
    # at D F: F=1 announces a following frame; that frame is drawn where the finger is.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'f1.pgm')
        script = (f'wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 900\ndump {dp}\n'
                  f'wait 50\nup\nwait 250\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    c.send(b'at 20 1\n')
                    c.send(tw.raw_frame(2, 0, 0, VW, VH, frame2_raw))
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('at D 1: the next frame is drawn shifted where the finger is (residual 45-20=25)',
                view_px(dp) == pixels_of(bits_of([(100, 375, 40, 40)])),
                lines_text(lines))
        S.check('the F=1 frame gets shown 2', b'shown 2' in lines, lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('at D 1 session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # at D F: F=0 with D equal to the drag offset leaves the picture that is there.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'f0.pgm')
        script = f'wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 900\ndump {dp}\nwait 50\nup\nwait 250\n'
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    c.send(b'at 45 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('at 45 0: F=0 leaves the picture that is there',
                view_px(dp) == pixels_of(base), lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('at D 0 session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # at D F [E]: horizontal residual 32-16=16 places the following frame where the finger is.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'e1.pgm')
        frame2e = raw_of([(300, 350, 40, 40)])
        script = f'wait 1000\ndown 500 500\nwait 50\nmove 532 500\nwait 900\ndump {dp}\nwait 50\nup\nwait 250\n'
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, reply=STATE200, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    c.send(b'at 0 1 16\n')
                    c.send(tw.raw_frame(2, 0, 0, VW, VH, frame2e))
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        px = view_px(dp)
        S.check('at D F E: a following F=1 frame is drawn where the finger is horizontally',
                b'drag 500 460 0 32' in lines and b'shown 2' in lines and
                px == pixels_of(bits_of([(316, 350, 40, 40)])), dark_box(px))
        ok, det = S.case_ok(x)
        S.check('at D F E session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # at end F after a drag and a F=1 frame with residual 10.
    for end_f, want_y in [(0, 350), (1, 375)]:
        root = new_root()
        try:
            dp = os.path.join(root, 'dumps', 'end.pgm')
            script = (f'wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 900\ndump {root}/dumps/pre.pgm\n'
                      f'wait 50\nup\nwait 700\ndump {dp}\nwait 150\n')
            lines = []
            def srv(listener, rootp, res, stop):
                c = open_mac(listener, stop, res, raw=base_raw)
                if not c:
                    return
                def on(l):
                    if l.startswith(b'drag '):
                        c.send(b'at 20 1\n')
                        c.send(tw.raw_frame(2, 0, 0, VW, VH, frame2_raw))
                    elif l.startswith(b'swipe '):
                        c.send(f'at end {end_f}\n'.encode())
                pump(c, stop, lines, on)
            x = run_sim(script, srv, root=root)
            S.check(f'at end {end_f}: the picture stands where the page stands now',
                    view_px(dp) == pixels_of(bits_of([(100, want_y, 40, 40)])), lines_text(lines))
            ok, det = S.case_ok(x)
            S.check(f'at end {end_f} session exits cleanly', ok, det)
        finally:
            tw.drop_roots([root])


# ---- state scale ---------------------------------------------------------------------------------------------------

def t_scale_state(S):
    S.begin('scale_state')
    root = new_root()
    try:
        lines = []
        script = ('wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 100\nup\nwait 150\n'
                  'down 500 500\nwait 50\nmove 530 500\nwait 100\nup\nwait 150\n')
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=WHITE_RAW)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    c.send(b'at 0 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        tx = lines_text(lines)
        drags = [l for l in tx if l.startswith('drag ')]
        S.check('at scale 100 vertical drag sends D without E, horizontal move sends no drag',
                drags[:1] == ['drag 500 460 45'] and not any(d.split()[3:4] == ['0'] for d in drags), tx)  # more drags follow while the page glides
        ok, det = S.case_ok(x)
        S.check('scale 100 session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    root = new_root()
    try:
        lines = []
        script = ('wait 1000\n'
                  'down 500 500\nwait 50\nmove 500 530\nwait 100\nup\nwait 150\n'
                  'down 500 500\nwait 50\nmove 530 500\nwait 100\nup\nwait 150\n'
                  'down 500 500\nwait 50\nmove 530 530\nwait 100\nup\nwait 150\n'
                  'swipe 500 400 680 400 100\nwait 150\n'
                  'swipe 600 450 420 450 100\nwait 1500\n')  # the last one is told when the page has come to rest
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, reply=STATE200, raw=WHITE_RAW)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    p = l.split()
                    c.send(b'at 0 0 0\n' if len(p) == 5 else b'at 0 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        tx = lines_text(lines)
        drags = [l for l in tx if l.startswith('drag ')]
        S.check('at scale 200 a finger moves in every direction: D and E in drag lines',
                'drag 500 460 30 0' in drags and 'drag 500 460 0 30' in drags and
                drags.count('drag 500 460 30 0') >= 2, drags)  # a diagonal finger (30/30) goes only up and down now: the up/down lock of web.c (main's own test still expected 30 30)
        swipes = [l for l in tx if l.startswith('swipe ')]
        S.check('at scale 200 sideways swipes are swipes, not Back/Forward',
                'back' not in tx and 'forward' not in tx and
                any(is_swipe(l, 500, 360, 680, 360, 100) for l in swipes) and
                any(is_swipe(l, 600, 410, 420, 410, 100) for l in swipes), tx)
        ok, det = S.case_ok(x)
        S.check('scale 200 session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


# ---- pinch ---------------------------------------------------------------------------------------------------------

def _pinch_run(S, name, start, moves, want_pinch=None, want_side=None, want_center=(500, 460), save_after=False):
    base_raw = raw_of([(480, 440, 40, 40)])
    base = bits_of(raw=base_raw)
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'during.pgm')
        da = os.path.join(root, 'dumps', 'after.pgm')
        parts = [f'wait 1000\nslot 0\ndown {start[0][0]} {start[0][1]}\nwait 20\n'
                 f'slot 1\ndown {start[1][0]} {start[1][1]}\nwait 20\n']
        for slot, x, y in moves:
            parts.append(f'slot {slot}\nmove {x} {y}\nwait 20\n')
        parts.append(f'wait 700\ndump {dp}\nwait 50\nslot 1\nup\nwait 250\ndump {da}\nwait 50\nslot 0\nup\nwait 150\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'pinch '):
                    c.send(b'at end 0\n')
                elif l.startswith(b'swipe '):
                    c.send(b'at end 0\n')
            pump(c, stop, lines, on)
        x = run_sim(''.join(parts), srv, root=root)
        tx = lines_text(lines)
        pinches = [tuple(map(int, l.split()[1:])) for l in tx if l.startswith('pinch ')]
        if want_pinch is not None:
            ok = len(pinches) == 1 and all(abs(a - b) <= 1 for a, b in zip(pinches[0], want_pinch))
            S.check(f'{name}: pinch line is {want_pinch}', ok, tx)
            px = view_px(dp)
            if want_side is None:
                S.check(f'{name}: picture unchanged', px == pixels_of(base), dark_box(px))
            else:
                okb, b = square_ok(px, want_center[0], want_center[1], want_side)
                S.check(f'{name}: picture scales at once around the fingers ({want_side} px square)',
                        okb, b)
            bad = [l for l in tx if not (l.startswith('touch ') or l.startswith('pinch '))]
            S.check(f'{name}: nothing else is told (no tap, no swipe)', bad == [], tx)
            if save_after:
                S.check(f'{name}: after the pinch ends the local picture returns until the sharp frame',
                        view_px(da) == pixels_of(base))
        else:
            S.check(f'{name}: no pinch line', len(pinches) == 0, tx)
        ok, det = S.case_ok(x)
        S.check(f'{name}: exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


def t_pinch_gestures(S):
    S.begin('pinch_gestures')
    # Two fingers apart, symmetric: separation 200 -> 300, F=1500, no drift.
    _pinch_run(S, 'apart', [(400, 500), (600, 500)], [(0, 350, 500), (1, 650, 500)],
               (500, 460, 1500, 0, 0), 60, (500, 460), save_after=True)
    # Apart vertically and moving down: DY=+20, F=1500.
    _pinch_run(S, 'apart moving down', [(500, 400), (500, 600)], [(0, 500, 370), (1, 500, 670)],
               (500, 460, 1500, 0, 20), 60, (500, 480))
    # Together: separation 200 -> 100 clamps at 100 %, picture unchanged.
    _pinch_run(S, 'together', [(400, 500), (600, 500)], [(0, 450, 500), (1, 550, 500)],
               (500, 460, 1000, 0, 0), None)
    # One resting: only one finger moves, 60 % larger (the app wants 110 px of change when one finger rests: INK_PINCH_ONE), midpoint moves left 60.
    _pinch_run(S, 'one resting', [(400, 500), (600, 500)], [(0, 280, 500)],
               (500, 460, 1600, -60, 0), 64, (440, 460))
    # Limits: huge spread clamps at 500 %, midpoint drift 35.
    _pinch_run(S, 'limit 500 percent', [(400, 500), (600, 500)], [(0, 0, 500), (1, 1071, 500)],
               (500, 460, 5000, 35, 0), 200, (535.5, 460))


# ---- what is no pinch ----------------------------------------------------------------------------------------------

def t_no_pinch(S):
    S.begin('no_pinch')
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    # Two fingers both going down at least 60 px: screenshot, no pinch.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'after.pgm')
        script = ('wait 1000\nslot 0\ndown 400 500\nwait 20\nslot 1\ndown 600 500\nwait 20\n'
                  'slot 0\nmove 400 565\nwait 20\nslot 1\nmove 600 565\nwait 100\n'
                  'slot 0\nmove 400 600\nwait 20\nslot 1\nmove 600 600\nwait 100\n'
                  f'slot 0\nup\nwait 20\nslot 1\nup\nwait 700\ndump {dp}\nwait 100\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            pump(c, stop, lines)
        x = run_sim(script, srv, root=root)
        shots = os.listdir(os.path.join(root, 'shots'))
        S.check('two fingers down 60 px is the screenshot, not a pinch',
                not any(l.startswith(b'pinch ') for l in lines) and 'shot ' in x['out'] and
                'shot failed' not in x['out'] and len(shots) == 1 and
                view_px(dp) == pixels_of(base), lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('screenshot down gesture exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # Two resting fingers are no pinch and no scaling.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'rest.pgm')
        script = (f'wait 1000\nslot 0\ndown 400 500\nwait 20\nslot 1\ndown 600 500\nwait 100\n'
                  f'slot 1\nup\nwait 20\nslot 0\nup\nwait 300\ndump {dp}\nwait 100\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            pump(c, stop, lines)
        x = run_sim(script, srv, root=root)
        S.check('two resting fingers are no pinch and do not scale',
                not any(l.startswith(b'pinch ') for l in lines) and view_px(dp) == pixels_of(base),
                lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('resting fingers session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # Two thumbs on the open keyboard type both keys, no pinch.
    root = new_root()
    try:
        script = ('wait 700\nslot 0\ndown 634 1078\nwait 20\nslot 1\ndown 789 984\nwait 20\n'
                  'slot 0\nup\nwait 30\nslot 1\nup\nwait 250\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, reply=b'ok\nfield 1 text\n')
            if not c:
                return
            pump(c, stop, lines)
        x = run_sim(script, srv, root=root)
        tx = lines_text(lines)
        S.check('two thumbs on the open keyboard type both keys and are no pinch',
                'type h' in tx and 'type i' in tx and not any(l.startswith('pinch ') for l in tx), tx)
        ok, det = S.case_ok(x)
        S.check('two thumbs session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


# ---- cuts and silent Mac -------------------------------------------------------------------------------------------

def t_cuts(S):
    S.begin('cuts')
    offline = tw.view_of(tw._offline_ref(None))
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    # Cut in the middle of a drag.
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'cutdrag.pgm')
        script = (f'wait 1000\ndown 500 500\nwait 50\nmove 500 530\nwait 100\n'
                  f'move 500 580\nwait 100\nup\nwait 500\ndump {dp}\nwait 400\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def on(l):
                if l.startswith(b'drag '):
                    c.c.close()
                    res['cut'] = True
                    return True
                return False
            pump(c, stop, lines, on)
        x = run_sim(script, srv, root=root)
        S.check('cut in the middle of a drag survives and shows the offline page',
                x.get('cut') is True and any(l.startswith(b'drag ') for l in lines) and
                os.path.exists(dp) and view_px(dp) == offline)
        ok, det = S.case_ok(x)
        S.check('cut drag session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])

    # Cut in the middle of a pinch while both fingers are down.
    root = new_root()
    try:
        marker = os.path.join(root, 'dumps', 'marker.pgm')
        dp = os.path.join(root, 'dumps', 'cutpinch.pgm')
        script = (f'wait 1000\nslot 0\ndown 400 500\nwait 20\nslot 1\ndown 600 500\nwait 20\n'
                  f'slot 0\nmove 350 500\nwait 20\nslot 1\nmove 650 500\nwait 50\ndump {marker}\nwait 100\n'
                  f'slot 0\nmove 300 500\nwait 50\nslot 1\nmove 700 500\nwait 100\n'
                  f'slot 1\nup\nwait 30\nslot 0\nup\nwait 500\ndump {dp}\nwait 400\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            def tick():
                if os.path.exists(marker):
                    c.c.close()
                    res['cut'] = True
                    return True
                return False
            pump(c, stop, lines, tick=tick)
        x = run_sim(script, srv, root=root)
        S.check('cut in the middle of a pinch survives and shows the offline page',
                x.get('cut') is True and os.path.exists(dp) and view_px(dp) == offline, lines_text(lines))
        ok, det = S.case_ok(x)
        S.check('cut pinch session exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


def t_silent_mac(S):
    S.begin('silent_mac')
    base_raw = raw_of([(100, 100, 40, 40)])
    base = bits_of(raw=base_raw)
    root = new_root()
    try:
        dp = os.path.join(root, 'dumps', 'silent.pgm')
        script = ('wait 1000\n'
                  'down 500 500\nwait 50\nmove 500 530\nwait 200\nup\nwait 250\n'
                  'down 500 500\nwait 50\nmove 500 530\nwait 200\nup\nwait 250\n'
                  'tap 500 600\nwait 250\n'
                  'slot 0\ndown 400 500\nwait 20\nslot 1\ndown 600 500\nwait 20\n'
                  'slot 0\nmove 350 500\nwait 20\nslot 1\nmove 650 500\nwait 20\n'
                  'slot 1\nup\nwait 50\nslot 0\nup\nwait 250\n'
                  f'dump {dp}\nwait 100\n')
        lines = []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=base_raw)
            if not c:
                return
            pump(c, stop, lines)  # never sends anything after frame 1
        x = run_sim(script, srv, root=root)
        tx = lines_text(lines)
        S.check('a Mac that never answers does not block later touches, drags, swipes or pinches',
                sum(1 for l in tx if l.startswith('touch ')) >= 3 and
                any(l.startswith('drag 500 460 45') for l in tx) and
                sum(1 for l in tx if l.startswith('swipe ')) >= 2 and
                'tap 500 560' in tx and any(l.startswith('pinch 500 460 1500 0 0') for l in tx), tx)
        ok, det = S.case_ok(x)
        S.check('silent Mac session exits cleanly without hang', ok, det)
    finally:
        tw.drop_roots([root])


# ---- frames while fingers are down ---------------------------------------------------------------------------------

BOXES = [
    (0, 0, 8, 1), (1064, 0, 8, 1), (8, 1343, 8, 1), (1064, 1343, 8, 1),
    (0, 1, 16, 1), (1064, 16, 8, 2), (8, 16, 24, 5), (64, 32, 32, 7),
    (0, 128, 8, 64), (128, 128, 64, 8), (200, 200, 136, 3), (600, 300, 16, 17),
    (1064, 500, 8, 100), (800, 900, 56, 33), (0, 1200, 1072, 1),
    (0, 1210, 1072, 4), (0, 1310, 8, 34), (1064, 1240, 8, 104),
    (0, 0, 8, VH), (1064, 0, 8, VH), (0, VH - 1, 1072, 1),
    (0, 760, 128, 16), (0, 790, 256, 4), (0, 800, 512, 3), (0, 810, 1024, 2),
    (0, 830, 8, 128), (1064, 750, 8, 256), (0, 720, 16, 256), (8, 720, 32, 32),
]


def _frames_down(S, label, script_prefix, boxes):
    root = new_root()
    try:
        marker = os.path.join(root, 'dumps', 'marker.pgm')
        dp = os.path.join(root, 'dumps', 'final.pgm')
        expected = bytearray(VW * VH)
        frames = []
        n = 1
        for i, (x, y, w, h) in enumerate(boxes):
            for code in ('raw', 'pb'):
                n += 1
                raw = tw.pattern(w // 8 * h, 300 + i * 2 + (code == 'pb'))
                tw.apply_box(expected, x, y, w, h, raw)
                frames.append((n, x, y, w, h, code, raw, (i + (code == 'pb')) % 3 == 0))
        script = script_prefix + f'\nwait 100\ndump {marker}\nwait 50000\ndump {dp}\nwait 100\n'
        shown, lines = [], []
        def srv(listener, rootp, res, stop):
            c = open_mac(listener, stop, res, raw=WHITE_RAW)
            if not c:
                return
            idx = [0]
            started = [False]
            def send_next():
                N, x, y, w, h, code, raw, skip = frames[idx[0]]
                idx[0] += 1
                if code == 'raw':
                    c.send(tw.raw_frame(N, x, y, w, h, raw))
                else:
                    c.send(tw.pb_frame(N, x, y, w, h, raw, skip))
            def on(l):
                if l.startswith(b'shown '):
                    shown.append(l)
                    if idx[0] < len(frames):
                        send_next()
            def tick():
                if not started[0] and os.path.exists(marker):
                    started[0] = True
                    send_next()
            pump(c, stop, lines, on, tick)
        x = run_sim(script, srv, root=root, timeout=12)
        want_shown = [f'shown {f[0]}'.encode() for f in frames]
        S.check(f'{label}: every raw/pb box size gets shown N in order', shown == want_shown,
                (len(shown), len(want_shown), shown[:3]))
        S.check(f'{label}: the screen shows exactly the accumulated frames',
                os.path.exists(dp) and view_px(dp) == pixels_of(expected))
        ok, det = S.case_ok(x)
        S.check(f'{label}: exits cleanly', ok, det)
    finally:
        tw.drop_roots([root])


def t_frames_down(S):
    S.begin('frames_while_down')
    one = 'wait 1000\ndown 500 500\nwait 50\n'
    _frames_down(S, 'one finger down', one, BOXES)
    two = ('wait 1000\nslot 0\ndown 400 500\nwait 50\nslot 1\ndown 600 500\nwait 50\n')
    _frames_down(S, 'two fingers down', two, BOXES[:8] + BOXES[-2:])


# ---- random finger scripts -----------------------------------------------------------------------------------------

def _random_script(rng, max_fingers, n_events):
    active = {}
    parts = ['wait 1000\n']
    for _ in range(n_events):
        choice = rng.random()
        if not active or (choice < 0.30 and len(active) < max_fingers):
            free = [s for s in range(max_fingers) if s not in active]
            s = rng.choice(free)
            x = rng.randrange(20, VW - 20)
            y = rng.randrange(70, 1360)  # real screen y, inside the view
            active[s] = (x, y)
            parts.append(f'slot {s}\ndown {x} {y}\nwait {rng.randrange(10, 50)}\n')
        elif choice < 0.85 and active:
            s = rng.choice(list(active))
            x = rng.randrange(20, VW - 20)
            y = rng.randrange(70, 1360)
            active[s] = (x, y)
            parts.append(f'slot {s}\nmove {x} {y}\nwait {rng.randrange(10, 50)}\n')
        elif active:
            s = rng.choice(list(active))
            del active[s]
            parts.append(f'slot {s}\nup\nwait {rng.randrange(10, 50)}\n')
    for s in list(active):
        parts.append(f'slot {s}\nup\nwait 20\n')
    return ''.join(parts)


def t_random_fingers(S):
    S.begin('random_fingers')
    for maxf in (1, 2, 3):
        seed = S.seed * 100 + maxf
        rng = random.Random(seed)
        root = new_root()
        try:
            marker = os.path.join(root, 'dumps', 'marker.pgm')
            dp = os.path.join(root, 'dumps', 'final.pgm')
            finger_script = _random_script(rng, maxf, 36)
            script = finger_script + f'\nwait 50\ndump {marker}\nwait 5000\ndump {dp}\nwait 100\n'
            final_raw = tw.pattern(VW // 8 * VH, rng.randrange(1, 100000))
            final_bits = bits_of(raw=final_raw)
            lines = []
            state = {'shown': False, 'n': None}
            def srv(listener, rootp, res, stop, seed=seed):
                c = open_mac(listener, stop, res, raw=WHITE_RAW)
                if not c:
                    return
                r2 = random.Random(seed * 7 + 13)
                next_n = [1]
                def on(l):
                    if l.startswith(b'touch '):
                        if r2.random() < 0.35:
                            p = l.split()
                            x = max(0, min(VW - 8, (int(p[1]) // 8) * 8))
                            y = max(0, min(VH - 8, int(p[2])))
                            w = r2.choice([8, 16, 24])
                            h = r2.choice([8, 16, 24])
                            if x + w <= VW and y + h <= VH:
                                c.send(f'mark {x} {y} {w} {h}\n'.encode())
                    elif l.startswith(b'drag '):
                        p = l.split()
                        D = int(p[3])
                        if len(p) == 5:
                            E = int(p[4])
                            c.send(f'at {D} 0 {E}\n'.encode())
                        else:
                            c.send(f'at {D} 0\n'.encode())
                    elif l.startswith(b'swipe ') or l.startswith(b'pinch '):
                        c.send(b'at end 0\n')
                    elif l.startswith(b'shown '):
                        if state['n'] is not None and l == f"shown {state['n']}".encode():
                            state['shown'] = True
                def tick():
                    if state['n'] is None and os.path.exists(marker):
                        next_n[0] += 1
                        state['n'] = next_n[0]
                        code = r2.choice(['raw', 'pb'])
                        if code == 'raw':
                            c.send(tw.raw_frame(state['n'], 0, 0, VW, VH, final_raw))
                        else:
                            c.send(tw.pb_frame(state['n'], 0, 0, VW, VH, final_raw, r2.random() < 0.5))
                pump(c, stop, lines, on, tick)
            x = run_sim(script, srv, root=root, timeout=10)
            ok0, det = S.case_ok(x)
            S.check(f'random fingers {maxf} seed {seed}: no crash or hang', ok0, det)
            S.check(f'random fingers {maxf} seed {seed}: whole frame after all fingers are up is exact',
                    state['shown'] and os.path.exists(dp) and view_px(dp) == pixels_of(final_bits),
                    (state, lines_text(lines)[-8:]))
        finally:
            tw.drop_roots([root])


GROUPS = [
    ('touch_mark', t_touch_mark),
    ('drag_follow', t_drag_follow),
    ('drag_one_unanswered', t_drag_one_unanswered),
    ('drag_at_end', t_drag_at_end),
    ('scale_state', t_scale_state),
    ('pinch_gestures', t_pinch_gestures),
    ('no_pinch', t_no_pinch),
    ('cuts', t_cuts),
    ('silent_mac', t_silent_mac),
    ('frames_while_down', t_frames_down),
    ('random_fingers', t_random_fingers),
]


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', action='append', default=[], help='run only groups containing this name')
    ap.add_argument('--seed', type=int, default=1)
    args = ap.parse_args(argv)
    S = Suite()
    S.seed = args.seed
    selected = [(n, f) for n, f in GROUPS if not args.only or any(o in n for o in args.only)]
    for name, fn in selected:
        try:
            fn(S)
        except Exception as e:
            S.begin(name)
            S.check('test group did not finish', False, repr(e))
    for g, label, detail in S.fails:
        cmd = f'python3 apps/tests/test_web_fingers.py --only {g} --seed {args.seed}'
        print(f'FAIL [{g}] {label}: {detail}')
        print(f'  repeat: {cmd}')
    print(f'{S.checks} checks, {len(S.fails)} failed')
    return 1 if S.fails else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
