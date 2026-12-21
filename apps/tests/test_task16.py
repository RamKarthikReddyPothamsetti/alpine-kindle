#!/usr/bin/env python3
"""Checks for job d16: one shared remove box in Books and Video, Books' move to Trash,
the word menu, the book sign and the two tabs left in the reading menu.
    python3 apps/tests/test_task16.py
"""
import ctypes, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from common import W, H, BAR
import test_books_blackbox as bb
import test_video_list as tvl

CHECKS, FAILS = 0, []


def ndiff(a, b):
    s = common.pic_diff(a, b)
    return int(s.split()[0]) if s and s[0].isdigit() else (-1 if s else 0)


def check(name, ok, expected=None, got=None):
    global CHECKS
    CHECKS += 1
    if not ok:
        msg = name if expected is None and got is None else f'{name}: expected {expected}; got {got}'
        FAILS.append(msg)
        print('FAIL ' + msg, flush=True)
    return bool(ok)


def pgm(dump, path):
    with open(path, 'wb') as f:
        f.write(b'P5\n%d %d\n255\n' % (dump.w, dump.h) + bytes(dump.px))
    return path


def find_in(r, dump, text, name='find', mode='b'):
    if dump is None:
        return []
    try:
        sc = tvl.Screen(pgm(dump, r.at('tmp/%s.pgm' % name)))
    except Exception:
        return []
    got = sc.find(text, mode)
    return got if got or mode != 'b' else sc.find(text, 'g')


def state_name(doc):
    h = 2166136261
    mask = (1 << (ctypes.sizeof(ctypes.c_ulong) * 8)) - 1
    for b in doc.encode('utf-8'):
        h = ((h ^ b) * 16777619) & mask
    return f'{h:08x}.txt'


def menu_lines(d, x0=10, x1=W - 10, y0=100, least=400):
    ys = []
    for y in range(y0, H):
        n = sum(1 for x in range(x0, x1) if d.px[y * W + x] < 64)
        if n >= least:
            ys.append(y)
    return ys


def remove_box_tests():
    books = {'a.epub': {'pages': 5, 'title': 'Alpha'}, 'b.epub': {'pages': 5, 'title': 'Beta'}}
    base = ['wait 700', 'look before', 'down 400 280', 'wait 700', 'look box', 'up', 'wait 300', 'look lift']
    r = bb.Run('lib-box', base + ['tap 871 571', 'wait 700', 'look cancel', 'wait 100'], books, args=())
    box, lift = r.shots.get('box'), r.shots.get('lift')
    check('books library: 600 ms hold opens the hand-drawn box beside the row',
          r.clean and box is not None and common.pic_diff(r.shots['before'], box) != '', 'a changed picture')
    check('books library: the box asks Move to the Trash?', bool(find_in(r, box, 'Move to the Trash?', 'b1')) and not find_in(r, box, 'Are you sure?', 'b2'))
    check('books library: lifting the holding finger leaves the box', box is not None and lift is not None and common.pic_diff(box, lift) == '')
    check('books library: Cancel closes the box and keeps both books', r.clean and os.path.exists(r.at('mnt/us/documents/a.epub')) and os.path.exists(r.at('mnt/us/documents/b.epub')) and ndiff(r.shots['before'], r.shots['cancel']) == 0)

    r = bb.Run('lib-rm', ['wait 700', 'down 400 280', 'wait 700', 'up', 'wait 300', 'tap 649 571', 'wait 900', 'look after', 'wait 100'],
               books, args=())
    tr = r.at('mnt/us/.trash')
    ids = [n for n in os.listdir(tr) if not n.startswith('.')] if os.path.isdir(tr) else []
    idx = open(os.path.join(tr, '.index')).read() if os.path.exists(os.path.join(tr, '.index')) else ''
    check('books library: Remove moves the book to the Trash of Files, never erasing it',
          r.clean and not os.path.exists(r.at('mnt/us/documents/a.epub')) and os.path.exists(r.at('mnt/us/documents/b.epub'))
          and len(ids) == 1 and os.path.exists(os.path.join(tr, ids[0])) and 'a.epub' in idx and '/mnt/us/documents' in idx, (ids, idx), r)
    check('books library: the moved book leaves the shelf', bool(r.shots.get('after')) and not find_in(r, r.shots['after'], 'Alpha', 'after'))

    # A failed move leaves the book in the list and says so in one line.
    def failprep(x):
        os.makedirs(x.at('mnt/us/.trash/.index.tmp'), exist_ok=True)
    r = bb.Run('lib-fail', ['wait 700', 'down 400 280', 'wait 700', 'up', 'wait 300', 'tap 649 571', 'wait 400', 'look toast',
                            'wait 2200', 'look back', 'wait 100'], books, args=(), prep=failprep)
    toast = r.shots.get('toast')
    check('books library: a failed move keeps the book in the list',
          r.clean and os.path.exists(r.at('mnt/us/documents/a.epub')) and os.path.exists(r.at('mnt/us/documents/b.epub')))
    check('books library: a failed move says so in one line', bool(find_in(r, toast, 'Could not save Trash index', 'toast')), toast is not None)
    check('books library: after the line the list is back as before', r.shots.get('back') is not None and ndiff(r.shots['back'], r.shots['toast']) > 1000)

    # The book's reading place and highlights stay when it goes to the Trash.
    BOOK = '/mnt/us/documents/a.epub'
    sn = state_name(BOOK)
    st = f'path {BOOK}\ntitle Alpha\npage 3\npages 5\nem 30\nmode 0\nmark 1\nscroll 0\n'
    nt = '# Inkwell highlights: h\nh\t0.5\t1797588700\thello\tnote\n'
    files = {'mnt/us/linux/reader/' + sn: st, 'mnt/us/linux/reader/' + sn[:-4] + '.notes': nt}
    r = bb.Run('lib-keep', ['wait 700', 'down 400 280', 'wait 700', 'up', 'wait 300', 'tap 649 571', 'wait 900', 'look after', 'wait 100'],
               books, args=(), files=files)
    check('books library: reading place and highlights are kept by the move',
          r.clean and open(r.at('mnt/us/linux/reader/' + sn)).read() == st and
          open(r.at('mnt/us/linux/reader/' + sn[:-4] + '.notes')).read() == nt)


def list_remove_tests():
    st = bb.NAMES.get(bb.BOOK) or state_name(bb.BOOK)
    stt = f'path {bb.BOOK}\ntitle Coded\npage 0\npages 20\nem 30\nmode 0\nopened 1797500000\nmark 3\nmark 10\nmark 15\nscroll 0\n'
    books = {'b.epub': {'pages': 20}}
    stf = {'mnt/us/linux/reader/' + st: stt}
    base = ['wait 600', 'tap 536 100', 'wait 900', 'tap 412 346', 'wait 900']
    r = bb.Run('marks-box', base + ['look a', 'down 400 280', 'wait 700', 'look box', 'wait 100'], books, files=stf, scroll=0)
    lr = lambda r, n: r.state().get('marks')
    check('books bookmarks: long press on a row opens the same box, not a Delete pill',
          r.clean and r.shots.get('box') is not None and ndiff(r.shots['a'], r.shots['box']) > 0 and bool(find_in(r, r.shots['box'], 'Are you sure?', 'm1')))
    r2 = bb.Run('marks-rm', base + ['down 400 280', 'wait 700', 'up', 'wait 300', 'tap 649 571', 'wait 900', 'look c', 'wait 100'], books, files=stf, scroll=0)
    check('books bookmarks: Remove in the box removes that bookmark', r2.clean and r2.state().get('marks') == [10, 15], [10, 15], r2.state())
    r3 = bb.Run('marks-cancel', base + ['look a', 'down 400 280', 'wait 700', 'up', 'wait 300', 'tap 300 1200', 'wait 700', 'look b', 'wait 100'], books, files=stf, scroll=0)
    check('books bookmarks: a tap elsewhere closes the box and changes nothing',
          r3.clean and r3.state().get('marks') == [3, 10, 15] and ndiff(r3.shots['a'], r3.shots['b']) == 0)

    notes = ('# Inkwell highlights: h, place, time added, text and note\ntitle Coded\nauthor Auth\n'
             'h\t0.100000000\t1797588700\talpha beta\tmy note\n'
             'h\t0.500000000\t1797588700\tgamma delta\t\n')
    np = 'mnt/us/linux/reader/' + st[:-4] + '.notes'
    hbase = ['wait 600', 'tap 536 100', 'wait 900', 'tap 667 346', 'wait 900']
    r = bb.Run('hl-list-box', hbase + ['look a', 'down 400 380', 'wait 700', 'look box', 'tap 649 669', 'wait 900', 'look c', 'wait 100'],
               {'b.epub': {'pages': 20}}, files={np: notes})
    left = [l for l in open(r.at(np)).read().splitlines() if l.startswith('h\t')]
    check('books highlights list: long press opens the box; Remove removes that highlight',
          r.clean and r.shots.get('box') is not None and bool(find_in(r, r.shots['box'], 'Are you sure?', 'h1')) and len(left) == 1 and 'gamma delta' in left[0], left, r)

    # Detail view: Delete opens the same box beside the button.
    r = bb.Run('hl-detail-box', hbase + ['tap 400 380', 'wait 900', 'look detail', 'tap 861 252', 'wait 500', 'look box',
                                         'tap 871 465', 'wait 500', 'look cancel', 'wait 100'], {'b.epub': {'pages': 20}}, files={np: notes})
    box = r.shots.get('box')
    check('books highlight detail: Delete opens the shared box beside the button',
          r.clean and box is not None and bool(find_in(r, box, 'Are you sure?', 'h2')) and ndiff(r.shots['detail'], box) > 0)
    check('books highlight detail: Cancel closes it and keeps the highlight',
          r.clean and len([l for l in open(r.at(np)).read().splitlines() if l.startswith('h\t')]) == 2 and
          ndiff(r.shots['detail'], r.shots['cancel']) == 0)
    r = bb.Run('hl-detail-rm', hbase + ['tap 400 380', 'wait 900', 'tap 861 252', 'wait 500', 'tap 649 465', 'wait 900', 'look after', 'wait 100'],
               {'b.epub': {'pages': 20}}, files={np: notes})
    left = [l for l in open(r.at(np)).read().splitlines() if l.startswith('h\t')]
    check('books highlight detail: Remove in the box removes it', r.clean and len(left) == 1 and 'gamma delta' in left[0], left, r)


def word_menu_tests():
    one = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 200, 300, 320, 350, 'hello']]}}}
    dicts = bb.make_dict('D', [('hello', 'a greeting')])
    hold = ['wait 600', 'down 260 365', 'wait 650', 'up', 'wait 650']
    r = bb.Run('wm-dict', ['wait 600', 'look before'] + hold + ['look menu', 'tap 152 262', 'wait 900', 'look card',
                                                                'tap 500 300', 'wait 700', 'look after', 'wait 100'], one, files=dicts)
    check('word menu: a single word offers Dictionary, and it opens the card',
          r.clean and r.shots.get('menu') is not None and r.shots.get('card') is not None and
          ndiff(r.shots['menu'], r.shots['card']) > 2000 and r.log('<- words'), r.clean)
    check('word menu: closing the card leaves the page as before', ndiff(r.shots['before'], r.shots['after']) == 0)

    r = bb.Run('wm-out', ['wait 600', 'look before'] + hold + ['look menu', 'tap 500 700', 'wait 700', 'look after', 'wait 100'], one)
    check('word menu: a tap elsewhere closes menu and selection',
          r.clean and r.shots.get('menu') is not None and ndiff(r.shots['before'], r.shots['menu']) > 0 and
          ndiff(r.shots['before'], r.shots['after']) == 0)

    r = bb.Run('wm-hl', hold + ['tap 395 262', 'wait 800', 'look after', 'wait 100'], one)
    npath = r.at('mnt/us/linux/reader/' + state_name(bb.BOOK)[:-4] + '.notes')
    got = open(npath).read() if os.path.exists(npath) else ''
    check('word menu: Highlight marks the held word', r.clean and 'h\t' in got and 'hello' in got, got[:120], r)
    check('word menu: Highlight shades the word', r.shots.get('after') is not None and r.shots['after'].px[(300 + 12 + BAR) * W + (200 + 12)] < 230)

    import socket, threading
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1); port = srv.getsockname()[1]
    def ack():
        try:
            c, _ = srv.accept(); c.recv(64); c.sendall(b'ok\n'); c.close()
        except OSError:
            pass
        srv.close()
    th = threading.Thread(target=ack, daemon=True); th.start()
    r = bb.Run('wm-send', hold + ['tap 664 262', 'wait 500', 'look toast', 'wait 1400', 'look after', 'wait 100'], one,
               env={'SHARE_DIR': '/mnt/us/to-mac', 'SHARE_PORT': str(port)})
    th.join(2)
    share = r.at('mnt/us/to-mac')
    items = [open(os.path.join(share, n)).read() for n in os.listdir(share)] if os.path.isdir(share) else []
    check('word menu: Send to Mac uses the share queue with the passage', r.clean and any('hello' in x and 'app Books' in x for x in items), items[:1], r)
    check('word menu: Send to Mac shows its Copied line', bool(find_in(r, r.shots.get('toast'), 'Copied', 'copy')), r.shots.get('toast') is not None)

    # Placement: a word at the top has the menu below it; one near the bottom has it above, never at the bottom.
    topw = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 100, 20, 200, 70, 'alpha']]}}}
    rt = bb.Run('wm-top', ['wait 600', 'look before', 'down 150 85', 'wait 650', 'up', 'wait 650', 'look menu', 'wait 100'], topw)
    ys = menu_lines(rt.shots['menu']) if rt.shots.get('menu') else []
    check('word menu: near the page top it opens below the word', rt.clean and ys and min(ys) > 110 and max(ys) > 140, ys[:1], rt)
    botw = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 100, 1250, 200, 1300, 'omega']]}}}
    rb = bb.Run('wm-bot', ['wait 600', 'look before', 'down 150 1315', 'wait 650', 'up', 'wait 650', 'look menu', 'wait 100'], botw)
    ys = menu_lines(rb.shots['menu']) if rb.shots.get('menu') else []
    check('word menu: near the bottom it opens above the word, never at the bottom',
          rb.clean and ys and min(ys) > 1000 and max(ys) < 1285 and max(ys) < H - 150, (ys[:1], ys[-1:] if ys else []), rb)

    # A passage (more than one word) leaves Dictionary out.
    two = {'b.epub': {'pages': 40, 'wordpages': {'*': [[0, 100, 300, 200, 350, 'alpha'], [0, 240, 300, 340, 350, 'beta']]}}}
    r = bb.Run('wm-multi', ['wait 600', 'down 150 365', 'wait 650', 'move 290 365', 'wait 130', 'up', 'wait 650', 'look menu',
                            'tap 138 262', 'wait 800', 'look after', 'wait 100'], two)
    d = r.shots.get('menu')
    # count the long horizontal menu outline extent: three tools are wider than two
    span = None
    if d:
        xs = [x for y in menu_lines(d, least=300) for x in range(W) if d.px[y * W + x] < 64]
        if xs: span = max(xs) - min(xs)
    npath = r.at('mnt/us/linux/reader/' + state_name(bb.BOOK)[:-4] + '.notes')
    got = open(npath).read() if os.path.exists(npath) else ''
    check('word menu: a passage omits Dictionary and offers Highlight first', r.clean and span is not None and span < 650 and
          'alpha beta' in got, (span, got[:80]), r)

    # The sign for the dictionary is a small thick book, not the magnifier.
    d = r.shots.get('menu')  # not the reading menu; take it from a menu run
    rm = bb.Run('wm-sign', ['wait 600', 'tap 536 100', 'wait 900', 'look m', 'wait 100'], {'b.epub': {'pages': 40}})
    d = rm.shots.get('m')
    spine = 0
    if d:
        for x in range(780, 794):
            n = sum(1 for y in range(75, 145) if d.px[y * W + x] < 64)
            if n > spine: spine = n
    check('books menu: the dictionary sign is the small thick book', rm.clean and d is not None and spine >= 40, spine, rm)


def video_tests():
    films = [dict(id='id-watched', title='Watched Film', length=60000, place=60000),
             dict(id='id-half', title='Half Film', length=60000, place=30000),
             dict(id='id-fresh', title='Fresh Film', length=45000, place=0)]
    s1, s2, s3, s4 = (tvl.dump('t16', n) for n in 'abcd')
    script = ['wait 800', 'look' if False else 'dump ' + s1,
              'down 400 %d' % tvl.row_center(1), 'wait 700', 'dump ' + s2, 'up', 'wait 300', 'dump ' + s3,
              'tap 300 700', 'wait 600', 'dump ' + s4, 'wait 100']
    rc, err, mac, bad = tvl.run_case(films, script)
    a, b, c, d = (tvl.screen('t16', n) for n in 'abcd')
    check('video: long press opens the shared remove box beside the row',
          rc == 0 and not bad and bool(b.find('Are you sure?')) and b.px != a.px, (rc, err[-150:]))
    check('video: lifting the holding finger leaves the box', b.px == c.px)
    check('video: a tap elsewhere closes the box', not d.find('Are you sure?') and d.px == a.px)
    s1, s2 = tvl.dump('t16rm', 'a'), tvl.dump('t16rm', 'b')
    rc, err, mac, bad = tvl.run_case(films, ['wait 800', 'down 400 %d' % tvl.row_center(1), 'wait 700', 'up', 'wait 300', 'dump ' + s1,
                                             'tap 649 %d' % (740), 'wait 700', 'dump ' + s2, 'wait 100'])
    a, b = tvl.screen('t16rm', 'a'), tvl.screen('t16rm', 'b')
    check('video: Remove in the box forgets that film once', rc == 0 and not bad and [l for l in mac.lines if l.startswith('forget ')] == ['forget id-half'],
          mac.lines)
    check('video: the forgotten film leaves the list and the others stay',
          not b.has('Half Film') and b.has('Watched Film') and b.has('Fresh Film') and not any(l.startswith('open ') for l in mac.lines), mac.lines)


def contents_tab_test():
    r = bb.Run('tabs', ['wait 600', 'tap 536 100', 'wait 900', 'look a', 'tap 157 346', 'wait 700', 'look b',
                        'tap 412 346', 'wait 900', 'look c', 'wait 100'], {'b.epub': {'pages': 40}})
    # The tap where Contents stood opens nothing (the menu stays as it was).
    check('books menu: Contents is gone; its old button opens no list', r.clean and r.shots.get('a') is not None and
          ndiff(r.shots['a'], r.shots['b']) == 0, r.clean)
    # Bookmarks and Highlights are the two tabs left.
    check('books menu: Bookmarks still opens the bookmarks list', r.clean and r.shots.get('c') is not None and
          ndiff(r.shots['a'], r.shots['c']) > 5000)


TESTS = [remove_box_tests, list_remove_tests, word_menu_tests, video_tests, contents_tab_test]

if __name__ == '__main__':
    os.environ.setdefault('INK_BAR_STAYS', '1')
    for t in TESTS:
        try:
            t()
        except Exception as e:
            import traceback; traceback.print_exc()
            check(t.__name__ + ' raised ' + type(e).__name__, False, 'no error', str(e))
    print(f'{CHECKS} checks, {len(FAILS)} failed')
    sys.exit(1 if FAILS else 0)
