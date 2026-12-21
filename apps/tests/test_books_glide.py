#!/usr/bin/env python3
"""Checks for the Books glide in scroll mode and the remove boxes (Notes' "Sure?" box).

    python3 apps/tests/test_books_glide.py
Standard library only. Exit code 0 all passed, 1 some failed, 2 the stand-in is missing.
"""
import ctypes
import os
import re
import subprocess
import sys
import time

os.environ.setdefault('INK_BAR_STAYS', '1')

import common
from common import SIM_DIR, W, H, BAR
import test_books as tb
import test_books_new as tbn

APP = os.path.join(SIM_DIR, 'sim-books')
CHECKS, FAILS = 0, []


def dots(a, b):
    if a is None or b is None:
        return -1
    return sum(1 for x, y in zip(a.px, b.px) if x != y)


def state_name(doc):
    h = 2166136261
    mask = (1 << (ctypes.sizeof(ctypes.c_ulong) * 8)) - 1
    for b in doc.encode('utf-8'):
        h = ((h ^ b) * 16777619) & mask
    return f'{h:08x}.txt'


def check(name, ok, expected=None, got=None, run=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg + (f'\n     repeat: {run.repeat}' if run else ''), flush=True)
    return bool(ok)


ENV = {'INK_BAR_STAYS': '1'}
COAST = {k: float(v) for k, v in re.findall(r'^#define COAST_([A-Z]+)\s+([0-9.]+)', open(os.path.join(common.APPS, 'coast.h')).read(), re.M)}
A2_MS = 204  # the stand-in panel's A2 refresh, desk/panel.h at its default temperature
BOOK = {'b.epub': {'pages': 20, 'content': (1350,)}}
STRIP = tb.strip(20, (1350,))
VIEW = H - BAR - 58


def top(r, shot='a'):
    return tb.where(STRIP, r.rows(shot))


def test_glide_speed_and_stop():
    # A slow finger does not glide: it stays exactly where it was let go.
    r = tb.Run('gl-slow', ['wait 900', 'look a', 'swipe 500 1200 500 1000 1000', 'wait 1500', 'look b', 'wait 100'],
               BOOK, scroll=1, env=ENV)
    check('scroll glide: a slow drag stays where the finger let go', r.clean and top(r, 'a') == 0 and top(r, 'b') == 200,
          200, (top(r, 'a'), top(r, 'b')), r)

    # A fast flick keeps moving, slows down, and ends at rest with one clean picture.
    r = tb.Run('gl-fast', ['wait 900', 'look a', 'swipe 500 1300 500 300 200', 'wait 250', 'look b',
                           'wait 600', 'look c', 'wait 3000', 'look d', 'wait 1500', 'look e', 'wait 100'],
               BOOK, scroll=1, env=ENV)
    a, b, c, d, e = (top(r, x) for x in 'abcde')
    v = 1000.0 / 200.0               # the swipe's speed: 1000 px in 200 ms
    want = 1000 + (v - COAST['END'] / A2_MS) * COAST['T']
    check('scroll glide: after a fast flick the strip glides on for COAST_T and stops', r.clean and a == 0 and d is not None and abs(d - want) <= 5,
          f'{want:.0f} (COAST_T {COAST["T"]:.0f}, COAST_END {COAST["END"]:.0f})', (a, d), r)
    check('scroll glide: the picture moves on and stops before the next rest', r.clean and
          dots(r.shots['a'], r.shots['b']) > 0 and dots(r.shots['b'], r.shots['c']) > 0 and d == e, 'a,b,c differ; d == e', (d, e), r)
    i = r.out.index('touchfile 500 300')
    refs = [l for l in r.out[i + 1:] if l.startswith('refresh') and 'bottom=1447' in l]
    a2 = [l for l in refs if 'wf=A2' in l]
    gc = [l for l in refs if 'wf=GC16' in l]
    check('scroll glide: pictures while it moves are A2, full=0, waited', len(a2) >= 3 and all('full=0 wait=1' in l for l in a2),
          '>=3 A2 full=0 wait=1', len(a2), r)
    check('scroll glide: it settles with GC16 full=0', gc and 'full=0 wait=0' in gc[-1], gc[-1:] if gc else None, r)
    # Speed comes from the finger's last ~100 ms: a finger that rests before lifting does not glide.
    r = tb.Run('gl-rest', ['wait 900', 'down 500 1300', 'move 500 800', 'wait 250', 'up', 'wait 1500', 'look a', 'wait 100'],
               BOOK, scroll=1, env=ENV)
    check('scroll glide: a finger that rests before the lift does not glide', r.clean and top(r, 'a') == 500,
          500, top(r, 'a'), r)

    # A tap stops it and does nothing else (no menu, no page jump).
    full = tb.Run('gl-full', ['wait 900', 'swipe 500 1300 500 300 200', 'wait 3000', 'look a', 'wait 100'],
                  BOOK, scroll=1, env=ENV)
    r = tb.Run('gl-stop', ['wait 900', 'swipe 500 1300 500 300 200', 'wait 250', 'tap 500 700', 'wait 3000', 'look a',
                           'wait 1000', 'look b', 'wait 100'], BOOK, scroll=1, env=ENV)
    check('scroll glide: a tap stops it before its natural end', r.clean and top(r, 'a') is not None and top(full, 'a') is not None
          and top(r, 'a') < top(full, 'a') - 200, f'< {top(full, "a") - 200 if top(full, "a") else "?"}', top(r, 'a'), r)
    check('scroll glide: the tap opens no menu and moves no page', tb.menu(r.shots.get('a')) is None and r.rows('a') == r.rows('b'), run=r)
    after = [l for l in r.out[r.out.index('touchfile 500 700') + 1:] if l.startswith('refresh') and 'bottom=1447' in l]
    check('scroll glide: after it stopped no fast picture comes any more', not any('wf=A2' in l for l in after),
          'no A2', after, r)

    # Page mode stays taps only: a swipe neither turns the page nor glides.
    r = tb.Run('pg-swipe', ['wait 900', 'look a', 'swipe 500 1300 500 300 200', 'wait 3000', 'look b', 'wait 100'],
               BOOK, scroll=0, env=ENV)
    check('page mode: a fast swipe turns no page and glides nowhere', r.clean and r.state().get('page') == 0 and r.rows('a') == r.rows('b'),
          0, r.state(), r)


def test_remove_highlight():
    notes = ('# Inkwell highlights: h, place, time added, text and note\ntitle Coded\nauthor Auth\n'
             'h\t0.100000000\t1797588700\talpha beta\tmy note\n')
    base = ['wait 700', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800', 'tap 400 390', 'wait 800']
    r = tbn.Run('hl-rm-box', base + ['dump {ROOT}/tmp/before.pgm', 'tap 861 252', 'wait 400', 'dump {ROOT}/tmp/box.pgm',
                                     'tap 871 465', 'wait 500', 'dump {ROOT}/tmp/after.pgm', 'wait 100'], notes=notes)
    before, box, after = (r.shot(x) for x in ('before', 'box', 'after'))
    check('remove box: highlight Delete opens the box with Remove and Cancel', r.clean and before and box and dots(before, box) > 500,
          '> 500 dots differ', dots(before, box), r)
    check('remove box: Cancel closes the box and keeps the highlight', before and after and dots(before, after) == 0,
          'same picture', dots(before, after), r)
    r = tbn.Run('hl-rm-stays', base + ['tap 861 252', 'wait 400', 'dump {ROOT}/tmp/box.pgm', 'wait 5500',
                                       'dump {ROOT}/tmp/still.pgm', 'tap 871 465', 'wait 500', 'dump {ROOT}/tmp/after.pgm', 'wait 100'], notes=notes)
    box, still, after = (r.shot(x) for x in ('box', 'still', 'after'))
    check('remove box: the highlight box stays after 5 s, with no time limit', r.clean and box and still and dots(box, still) == 0,
          'same box after 5 s', dots(box, still), r)
    left = [l for l in r.notes().splitlines() if l.startswith('h\t')]
    check('remove box: waiting 5 s and Cancel delete nothing', len(left) == 1, 1, len(left), r)
    r = tbn.Run('hl-rm-remove', base + ['tap 861 252', 'wait 400', 'tap 649 465', 'wait 800', 'dump {ROOT}/tmp/gone.pgm', 'wait 100'], notes=notes)
    check('remove box: Remove in the box deletes the highlight', r.clean and not [l for l in r.notes().splitlines() if l.startswith('h\t')],
          'no highlight', r.notes(), r)

    # A tap elsewhere closes the box and leaves the highlight; Delete only opens the box again.
    r = tbn.Run('hl-rm-away', ['wait 700', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800', 'tap 400 390', 'wait 800',
                               'dump {ROOT}/tmp/before.pgm', 'tap 861 252', 'wait 400', 'tap 400 1000', 'wait 400',
                               'dump {ROOT}/tmp/closed.pgm', 'tap 861 252', 'wait 400', 'dump {ROOT}/tmp/box.pgm', 'wait 100'], notes=notes)
    before, closed, box = (r.shot(x) for x in ('before', 'closed', 'box'))
    left = [l for l in r.notes().splitlines() if l.startswith('h\t')]
    check('remove box: a tap elsewhere closes it, and Delete only asks again', r.clean and len(left) == 1 and
          before and closed and dots(before, closed) == 0 and box and dots(before, box) > 500, 1, (len(left), dots(before, closed)), r)

    # A drag off the box does not confirm.
    r = tbn.Run('hl-rm-drag', ['wait 700', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800', 'tap 400 390', 'wait 800',
                               'tap 861 252', 'wait 400', 'swipe 861 252 861 520 200', 'wait 400', 'wait 100'], notes=notes)
    left = [l for l in r.notes().splitlines() if l.startswith('h\t')]
    check('remove box: a finger that drags off the box deletes nothing', r.clean and len(left) == 1, 1, len(left), r)

    # The Highlights list row has the same box after a long press.
    r = tbn.Run('hl-rm-list', ['wait 700', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 800', 'dump {ROOT}/tmp/a.pgm',
                               'down 400 380', 'wait 700', 'dump {ROOT}/tmp/b.pgm', 'up', 'wait 300',
                               'tap 649 669', 'wait 800', 'dump {ROOT}/tmp/c.pgm', 'wait 100'], notes=notes)
    check('remove box: a long press on a Highlights list row asks, then Remove removes it',
          r.clean and dots(r.shot('a'), r.shot('b')) > 500 and not [l for l in r.notes().splitlines() if l.startswith('h\t')],
          'no highlight', r.notes(), r)


def test_remove_bookmark():
    tb.NAMES['/mnt/us/documents/b.epub'] = state_name('/mnt/us/documents/b.epub')
    st = tb.state_of(0, 20, (3, 10, 15))
    base = ['wait 600', 'tap 536 100', 'wait 900', 'tap 412 346', 'wait 900']
    press = ['down 400 280', 'wait 700']
    r = tb.Run('bm-rm', base + ['look a'] + press + ['look box', 'up', 'wait 300', 'tap 649 571', 'wait 900', 'look c', 'wait 100'],
               {'b.epub': {'pages': 20}}, st, 0, env=ENV)
    check('remove box: a long press on a bookmark asks before it goes', r.clean and r.shots['a'] and r.shots['box'] and
          dots(r.shots['a'], r.shots['box']) > 500, '>500 dots', r.state(), r)
    check('remove box: Remove in the box removes that bookmark only', r.state().get('marks') == [10, 15], [10, 15], r.state(), r)
    r = tb.Run('bm-stays', base + ['look a'] + press + ['look box', 'up', 'wait 300', 'wait 5500', 'look c', 'wait 100'],
               {'b.epub': {'pages': 20}}, st, 0, env=ENV)
    check('remove box: a bookmark box stays after 5 s and changes nothing',
          r.clean and r.state().get('marks') == [3, 10, 15] and r.shots['box'] and r.shots['c'] and
          dots(r.shots['box'], r.shots['c']) == 0, 'same box, same list', r.state(), r)
    r = tb.Run('bm-away', base + ['look a'] + press + ['up', 'wait 300', 'tap 400 700', 'wait 400', 'look c', 'wait 100'],
               {'b.epub': {'pages': 20}}, st, 0, env=ENV)
    check('remove box: a tap elsewhere closes the bookmark box and keeps it', r.clean and r.state().get('marks') == [3, 10, 15] and
          r.shots['a'] and r.shots['c'] and dots(r.shots['a'], r.shots['c']) == 0, [3, 10, 15], r.state(), r)


def test_remove_book():
    books = {'a.epub': {'pages': 20, 'title': 'Alpha'}, 'b.epub': {'pages': 20, 'title': 'Beta'}}
    press = ['down 400 280', 'wait 700']
    r = tb.Run('bk-rm-one', ['wait 700', 'look a'] + press + ['look box', 'up', 'wait 300', 'look b', 'wait 100'],
               books, scroll=0, args=(), env=ENV)
    docs = os.path.join(r.dir, 'mnt/us/documents')
    check('remove box: a book asks before it goes and the first tap deletes nothing',
          r.clean and os.path.exists(os.path.join(docs, 'a.epub')) and os.path.exists(os.path.join(docs, 'b.epub'))
          and r.shots.get('a') and r.shots.get('box') and dots(r.shots['a'], r.shots['box']) > 500
          and r.shots.get('b') and dots(r.shots['box'], r.shots['b']) == 0, 'both books, box stays', os.listdir(docs), r)
    r = tb.Run('bk-rm-two', ['wait 700', 'look a'] + press + ['up', 'wait 300', 'tap 649 571', 'wait 900', 'look c', 'wait 100'],
               books, scroll=0, args=(), env=ENV)
    docs = os.path.join(r.dir, 'mnt/us/documents')
    tr = r.at('mnt/us/.trash')
    ids = [n for n in os.listdir(tr) if not n.startswith('.')] if os.path.isdir(tr) else []
    check('remove box: Remove in the box moves that book to the Trash and off the shelf',
          r.clean and not os.path.exists(os.path.join(docs, 'a.epub')) and os.path.exists(os.path.join(docs, 'b.epub'))
          and len(ids) == 1 and os.path.exists(os.path.join(tr, ids[0])) and dots(r.shots['a'], r.shots['c']) > 500,
          'a in the Trash, b kept', (os.listdir(docs), ids), r)
    r = tb.Run('bk-stays', ['wait 700', 'look a'] + press + ['look box', 'up', 'wait 300', 'wait 5500', 'look c', 'wait 100'],
               books, scroll=0, args=(), env=ENV)
    docs = os.path.join(r.dir, 'mnt/us/documents')
    check('remove box: a book box stays after 5 s and deletes nothing',
          r.clean and os.path.exists(os.path.join(docs, 'a.epub')) and r.shots['box'] and r.shots['c'] and
          dots(r.shots['box'], r.shots['c']) == 0, 'same box, both books', os.listdir(docs), r)

TESTS = [test_glide_speed_and_stop, test_remove_highlight, test_remove_bookmark, test_remove_book]


def main():
    if not os.path.exists(APP):
        print(f'{APP} is missing: apps/build.sh simapp books')
        return 2
    names = sys.argv[1:]
    for t in TESTS:
        if not names or any(t.__name__.startswith(w) for w in names):
            try:
                t()
            except Exception as e:
                check(f'{t.__name__} ended with {type(e).__name__}: {e}', False)
    if FAILS:
        common.keep_work(tb.WORK)
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
