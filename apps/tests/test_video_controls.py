#!/usr/bin/env python3
"""Checks of the Video player's looks, standard controls and remove box (apps/video/video.c).

The Mac half is the pretend one in test_video_app.py (same wire messages).
    python3 apps/tests/test_video_controls.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_video_app as tv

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


def views(r):
    out = []
    for l in r.lines:
        if isinstance(l, str) and l.startswith('view '):
            v = list(map(int, l.split()[1:]))
            out.append(dict(x=v[0], y=v[1], w=v[2], h=v[3], turned=v[4], dot=v[5], rate=v[6], fields=v[7] if len(v) > 7 else 4))
    return out


# real screen places of the controls (app y + BAR 40)
X_BACK, X_PLAY, X_AHEAD, X_SLOW, X_SPEED, X_FAST = 109, 279, 449, 619, 789, 959
Y_TOP = 1264
X_TURN, X_DOTS, X_INK, Y_LOW = 194, 535, 876, 1376
BOX = (826, 80, 1015, 159)   # Notes' Delete box, in real rows (app y 40..120 + BAR)


def t_looks():
    r = tv.run_with(['wait 300', 'tap 300 260', 'wait 300',
                     f'tap {X_DOTS} {Y_LOW}', 'wait 300',
                     f'tap {X_DOTS} {Y_LOW}', 'wait 300',
                     f'tap {X_DOTS} {Y_LOW}', 'wait 300'], tv.PlayMac())
    check('looks: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-200:]))
    v = views(r)
    check('looks: default is Smoother: four fields, dot 1, over 16 a second',
          len(v) >= 1 and v[0]['fields'] == 4 and v[0]['dot'] == 1 and v[0]['rate'] > 16, v[:1])
    check('looks: Clearer sends whole pictures, dot 1, 16 a second',
          len(v) >= 2 and (v[1]['fields'], v[1]['dot'], v[1]['rate']) == (1, 1, 16), v[1:2])
    check('looks: the next tap goes straight back to Smoother (no Coarser dots)',
          len(v) >= 3 and (v[2]['fields'], v[2]['dot'], v[2]['rate']) == (4, 1, v[0]['rate']), v[2:3])
    check('looks: the two looks cycle, and no view asks for 2 x 2 dots',
          len(v) == 4 and (v[3]['fields'], v[3]['dot'], v[3]['rate']) == (1, 1, 16) and all(x['dot'] == 1 for x in v),
          [x['fields'] for x in v], [(x['fields'], x['dot']) for x in v])


def play_handler():
    def h(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list(tv.LIST_TWO))
        elif line.startswith('open '):
            tv.open_film(conn, gen=1, place=0, paused=0, frames=[])
        elif line == 'pause':
            conn.send(tv.msg_c(1, 1, 0))
        elif line == 'play':
            conn.send(tv.msg_c(1, 0, 0))
    return h


def runs_on_row(s):
    runs, on = 0, False
    for v in s:
        d = v < 128
        if d and not on:
            runs += 1
        on = d
    return runs


def t_play_icon():
    r = tv.run_with(['wait 300', 'tap 300 260', 'wait 300', 'dump a',
                     f'tap {X_PLAY} {Y_TOP}', 'wait 250', 'dump b',
                     f'tap {X_PLAY} {Y_TOP}', 'wait 250', 'dump c', 'wait 100'], play_handler())
    check('play: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-200:]))
    ev = [x for x in r.lines if x in ('pause', 'play')]
    check('play: the play/pause control sends pause, then play', ev[:2] == ['pause', 'play'], ['pause', 'play'], ev)
    a, b, c = r.pics.get('a'), r.pics.get('b'), r.pics.get('c')
    x0, y0, x1, y1 = 202, 1216, 355, 1311
    check('play: the drawn control changes when the film pauses',
          a is not None and b is not None and tv.diff_box(a, b, x0, y0, x1, y1)[0] > 100, 'differ', None)
    check('play: after play it is the same drawing again',
          a is not None and c is not None and tv.diff_box(a, c, x0, y0, x1, y1)[0] == 0, 'same', None)
    if a is not None and b is not None:
        row_play = b.row(Y_TOP)[230:330]
        row_pause = a.row(Y_TOP)[230:330]
        check('play: two bars while it plays (two dark runs at mid height)',
              runs_on_row(row_pause) >= 2, '>= 2 dark runs', runs_on_row(row_pause))
        check('play: one filled triangle while it stands',
              runs_on_row(row_play) == 1 and sum(1 for v in row_play if v < 128) > 12,
              'one dark run', (runs_on_row(row_play), sum(1 for v in row_play if v < 128)))


def seek_handler(place, length, paused=1):
    got = []

    def h(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list(tv.LIST_TWO))
        elif line.startswith('open '):
            tv.open_film(conn, gen=1, length_ms=length, place=place, paused=paused, frames=[])
        elif line.startswith('seek '):
            ms = int(line.split()[1])
            got.append(ms)
            conn.send(tv.msg_c(1, paused, ms))
    return h, got


def t_skip_controls():
    h, got = seek_handler(30000, 60000)
    r = tv.run_with(['wait 300', 'tap 300 260', 'wait 250',
                     f'tap {X_BACK} {Y_TOP}', 'wait 250',
                     f'tap {X_AHEAD} {Y_TOP}', 'wait 250'], h)
    check('controls: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-200:]))
    check('controls: the drawn back control seeks 10 s back and ahead seeks 10 s ahead',
          got == [20000, 30000], [20000, 30000], got)
    h, got = seek_handler(5000, 60000)
    r = tv.run_with(['wait 300', 'tap 300 260', 'wait 250',
                     f'tap {X_BACK} {Y_TOP}', 'wait 250',
                     f'tap {X_AHEAD} {Y_TOP}', 'wait 250'], h)
    check('controls: back stops at the start', got[:1] == [0], [0], got)


def speed_handler(place=0, length=60000, paused=1):
    seeks = []

    def h(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list(tv.LIST_TWO))
        elif line.startswith('open '):
            tv.open_film(conn, gen=1, length_ms=length, place=place, paused=paused, frames=[])
        elif line.startswith('seek '):
            ms = int(line.split()[1])
            seeks.append(ms)
            conn.send(tv.msg_c(1, paused, ms))
    return h, seeks


def t_speed_controls():
    h, _ = speed_handler()
    taps = (['wait 300', 'tap 300 260', 'wait 250', 'dump a'] +
            [f'tap {X_SLOW} {Y_TOP}', 'wait 130'] * 3 +
            [f'tap {X_FAST} {Y_TOP}', 'wait 130'] * 6 +
            ['dump b', 'wait 100'])
    r = tv.run_with(taps, h)
    check('speed: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-200:]))
    got = [x for x in r.lines if isinstance(x, str) and x.startswith('speed ')]
    want = ['speed 0.75', 'speed 0.5', 'speed 0.75', 'speed 1', 'speed 1.25', 'speed 1.5', 'speed 2']
    check('speed: Slower/Faster step through 0.5, 0.75, 1, 1.25, 1.5, 2 and stop at the ends',
          got == want, want, got)
    a, b = r.pics.get('a'), r.pics.get('b')
    check('speed: the readout changes (to 2x)', a is not None and b is not None and
          tv.diff_box(a, b, 712, 1216, 865, 1311)[0] > 100, 'readout differs', None)
    # the app's own clock runs at the chosen speed (the Mac answers speed with C in real life)
    h2, seeks = speed_handler(place=10000, length=60000, paused=0)
    script = ['wait 300', 'tap 300 260', 'wait 250',
              f'tap {X_FAST} {Y_TOP}', 'wait 60',
              f'tap {X_FAST} {Y_TOP}', 'wait 60',
              f'tap {X_FAST} {Y_TOP}', 'wait 60', 'wait 1400',
              f'tap {X_AHEAD} {Y_TOP}', 'wait 250']
    r2 = tv.run_with(script, h2)
    check('speed: the app clock advances at 2x (a 10 s jump lands about 23.7 s on)',
          len(seeks) == 1 and 23000 <= seeks[0] <= 25000, 'about 23680', seeks)


def list_text(films):
    return ''.join('%s\t%s\t%d\t%d\n' % (f['id'], f['title'], f['length'], f['place']) for f in films)


def film_box_region(pic, x0, y0, x1, y1):
    return tv.dark(pic, x0, y0, x1, y1)


def t_remove_box():
    films = [dict(id='id-watched', title='Watched Film', length=60000, place=60000),
             dict(id='id-half', title='Half Film', length=60000, place=30000),
             dict(id='id-fresh', title='Fresh Film', length=45000, place=0)]
    lines = []
    src = open(os.path.join(HERE, '..', 'video', 'video.c')).read()

    def h(mac, conn, line):
        lines.append(line)
        if line == 'list':
            conn.send(tv.msg_list(list_text(films)))
        elif line.startswith('forget '):
            fid = line.split(' ', 1)[1]
            films[:] = [f for f in films if f['id'] != fid]
            conn.send(tv.msg_list(list_text(films)))

    row1 = 174 + 176 + 88 + 40
    script = ['wait 800', 'dump pre',
              'down 400 %d' % row1, 'wait 700', 'up', 'wait 250', 'dump a',
              'tap 921 120', 'wait 250', 'dump b',
              'tap 400 %d' % row1, 'wait 250', 'dump c',
              'tap 921 120', 'wait 200', 'tap 921 120', 'wait 600', 'dump d', 'wait 100']
    r = tv.run_with(script, h)
    check('remove: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-300:]))
    pre, a, b, c, d = (r.pics.get(k) for k in ('pre', 'a', 'b', 'c', 'd'))
    if not all((pre, a, b, c, d)):
        check('remove: dumps made', False, 'all', [k for k, v in zip(('pre', 'a', 'b', 'c', 'd'), (pre, a, b, c, d)) if v is None])
        return
    check('remove: the held row no longer draws a Remove pill inside the row',
          tv.diff_box(pre, a, 796, 438, 1015, 517)[0] == 0, 0, tv.diff_box(pre, a, 796, 438, 1015, 517))
    check('remove: the words are Notes\' Delete and Sure?', 'del_armed ? "Sure?" : "Delete"' in src, 'Delete / Sure?', None)
    check('remove: holding a row puts the box at Notes\' Delete box place (app x 826..1016, y 40..120)',
          tv.diff_box(pre, a, 826, 80, 1015, 159)[0] > 1000 and
          tv.diff_box(pre, a, 0, 0, 825, 1447)[0] == 0 and tv.diff_box(pre, a, 1016, 0, 1071, 1447)[0] == 0 and
          tv.diff_box(pre, a, 0, 0, 1071, 79)[0] == 0 and tv.diff_box(pre, a, 0, 160, 1071, 1447)[0] == 0,
          'only rows 80..159, x 826..1015 change', tv.diff_box(pre, a, 826, 80, 1015, 159))
    da, db, dc = film_box_region(a, *BOX), film_box_region(b, *BOX), film_box_region(c, *BOX)
    check('remove: the box is an outline saying Delete (not filled)', 1000 < da < 6500, 'outline only', da)
    check('remove: a tap on Delete turns it to the filled Sure? box', db > da + 4000, 'much more dark', (da, db))
    check('remove: a tap elsewhere puts Sure? back to Delete', abs(dc - da) < 300 and
          tv.diff_box(a, c, *BOX)[0] == 0, 'same Delete box', (da, dc, tv.diff_box(a, c, *BOX)))
    got = [x for x in lines if x.startswith('forget ')]
    check('remove: two taps on the box send forget ID once', got == ['forget id-half'], ['forget id-half'], got)
    check('remove: the film is off the list', all(f['id'] != 'id-half' for f in films), [], films)
    check('remove: the box and the row are gone from the screen',
          tv.diff_box(a, d, *BOX)[0] > 1000 and tv.diff_box(a, d, 56, 390, 1008, 565)[0] > 100,
          'box and row changed', (tv.diff_box(a, d, *BOX), tv.diff_box(a, d, 56, 390, 1008, 565)))
    check('remove: nothing was opened', not any(x.startswith('open ') for x in lines), [], lines)


def t_remove_box_timeout():
    films = [dict(id='id-a', title='Film A', length=60000, place=0),
             dict(id='id-b', title='Film B', length=60000, place=0)]
    got = []

    def h(mac, conn, line):
        if line == 'list':
            conn.send(tv.msg_list(list_text(films)))
        elif line.startswith('forget '):
            got.append(line)
    row0 = 174 + 88 + 40
    script = ['wait 800', 'down 400 %d' % row0, 'wait 700', 'up', 'wait 200',
              'tap 921 120', 'wait 200',
              'wait 5200', 'tap 921 120', 'wait 250', 'dump b',
              'tap 921 120', 'wait 400', 'wait 100']
    r = tv.run_with(script, h)
    check('remove timeout: exit 0 and clean', r.rc == 0 and r.clean(), (r.rc, r.err[-200:]))
    b = r.pics.get('b')
    # the tap after 5.2 s starts Sure? again instead of deleting; the next tap removes
    check('remove timeout: after 5 s a tap re-arms Sure? (filled), it does not delete yet',
          b is not None and film_box_region(b, *BOX) > 4000, 'filled Sure?', None if b is None else film_box_region(b, *BOX))
    check('remove timeout: the last tap removes the film (one forget for the held row)',
          got == ['forget id-a'], ['forget id-a'], got)


def main():
    for t in (t_looks, t_play_icon, t_skip_controls, t_speed_controls, t_remove_box, t_remove_box_timeout):
        print('-- ' + t.__name__, flush=True)
        t()
    print('%d checks, %d failed' % (CHECKS, len(FAILS)), flush=True)
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
