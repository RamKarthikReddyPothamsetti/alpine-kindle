#!/usr/bin/env python3
"""Regression checks for the faults in FINDINGS-books.md.

    python3 apps/tests/test_books_faults.py [test-name ...]
"""
import os
import sys
import time

os.environ.setdefault('INK_BAR_STAYS', '1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import test_books_blackbox as tb

_HELPER = tb.HELPER
_old = "        if f[0] == 'open':\n            bk = cfg.get(os.path.basename(f[1]))\n"
_new = _old + "            if bk and bk.get('die_on_open'):\n                note('dies'); os._exit(3)\n"
assert _old in _HELPER
_HELPER = _HELPER.replace(_old, _new, 1)
_old = "            page, scale = int(f[1]), float(f[2])\n            r = render_page(page, scale, f[3])\n"
_new = "            page, scale = int(f[1]), float(f[2])\n            if bk and bk.get('render_delay'):\n                time.sleep(bk['render_delay'])\n            r = render_page(page, scale, f[3])\n"
assert _old in _HELPER
_HELPER = _HELPER.replace(_old, _new, 1)
_old = "        elif f[0] == 'text':\n            out('ok',"
_new = "        elif f[0] == 'text':\n            if bk and bk.get('text_delay'):\n                time.sleep(bk['text_delay'])\n            out('ok',"
assert _old in _HELPER
_HELPER = _HELPER.replace(_old, _new, 1)
tb.HELPER = _HELPER

Run, check = tb.Run, tb.check
BOOK = tb.BOOK
OPEN_MENU, QUIT = tb.OPEN_MENU, ['wait 400', 'swipe 20 700 500 700 200', 'wait 1000']


def notes_file(r, path=BOOK):
    return r.note_file(path)


def test_stale_scroll():
    st = tb.state_of(10, 40, scroll=0.5) + 'ppos 0.2625\n'
    r = Run('sc-stale', ['wait 600'] + OPEN_MENU + [f'tap {tb.SCROLL_BTN[0]} {tb.SCROLL_BTN[1]}', 'wait 900', 'look a', 'wait 200'] + QUIT,
            {'b.epub': {'pages': 40}}, st, scroll=1)
    s = r.state()
    check('1 stale scroll: Scroll off clears scroll and sets ppos to the page top',
          r.clean and abs(s.get('scroll', 9)) < 1e-6 and abs(s.get('ppos', 0) - 0.25) < 1e-4,
          'scroll 0, ppos 0.25', s, r)
    q = Run('', ['wait 900', 'look a', 'wait 200'], {'b.epub': {'pages': 80}}, old=r)
    st2 = q.state()
    page, _ = tb.decode_page(q.shots.get('a'))
    check('1 stale scroll: a changed page count reopens at page 20, not 21',
          q.clean and st2.get('page') == 20 and page == 20 and abs(st2.get('scroll', 9)) < 1e-6,
          (20, 20, 0), (st2.get('page'), page, st2.get('scroll')), q)


def test_pdf_part():
    books = {'b.pdf': {'pages': 3, 'reflow': 0, 'sizes': [[612, 2000]]}}
    r = Run('pdf-part', ['wait 600', 'tap 900 700', 'wait 900', 'look p2', 'wait 100'] + QUIT,
            books, {tb.PDF: tb.state_of(0, 3, mode=1, path=tb.PDF)}, scroll=0, args=(tb.PDF,))
    lines = r.state_text(tb.PDF).splitlines()
    check('1 PDF Columns: turning to part 2 saves part 1', r.clean and 'part 1' in lines, 'part 1', lines, r)
    q = Run('', ['wait 900', 'look reopen', 'wait 200'], old=r, args=(tb.PDF,))
    d = common.pic_diff(r.shots.get('p2'), q.shots.get('reopen'))
    check('1 PDF Columns: reopening shows the same part', q.clean and d == '', 0, d, q)


def test_notes_crlf():
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': tb.GRID_WORDS, '*': []}}}
    path = 'mnt/us/linux/reader/' + tb.NOTES[BOOK]
    w = tb.GRID_WORDS
    for name, line in (('tab', 'h\t0.01\t1797588700\talpha\t'), ('plain', 'h\t0.01\t1797588700\talpha')):
        data = ('# header\r\ntitle Coded\r\nauthor Me\r\n' + line + '\r\n').encode()
        r = Run('crlf-' + name, ['wait 700', 'look a', 'wait 200'] + QUIT, books, files={path: data})
        d = r.shots.get('a')
        shade = tb.shade_at(d, w, 0)
        dot = d.row(304 + common.BAR)[206] if d else None
        check(f'3 CRLF notes ({name}): the old word is shaded and has no invented note dot',
              r.clean and shade == 191 and dot == 255, (191, 255), (shade, dot), r)


def test_helper_death():
    books = {'bad.epub': {'pages': 10, 'title': 'Bad', 'die_on_open': True},
             'good.epub': {'pages': 10, 'title': 'Good'}}
    r = Run('helper-death', ['wait 600', 'tap 400 270', 'wait 2600', 'tap 400 480', 'wait 1800', 'look good', 'wait 200'] + QUIT,
            books, args=())
    good = r.state_text('/mnt/us/documents/good.epub')
    check('4 helper death: after the Bad book kills the renderer, Good still opens',
          r.clean and 'path /mnt/us/documents/good.epub' in good and any('good.epub' in l for l in r.log('<- open')),
          'Good opened', (r.clean, bool(good), r.log('<- open')[-4:]), r)


def test_notes_bad_values():
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': tb.GRID_WORDS, '*': []}}}
    path = 'mnt/us/linux/reader/' + tb.NOTES[BOOK]
    bad = ('title One\nauthor Me\n'
           'h\tnan\t1797588700\talpha\t\nh\tinf\t1797588700\tbeta\t\n'
           'h\t-0.5\t1797588700\tgamma\t\nh\t1.5\t1797588700\tdelta\t\n'
           'h\t0.25\tnan\talpha\t\nh\t0.25\t-5\talpha\t\nh\t0.25\t999999999999999999999\talpha\t\n')
    s = ['wait 600'] + OPEN_MENU + [f'tap {tb.HL_BTN[0]} {tb.HL_BTN[1]}', 'wait 900', 'look l', 'wait 200'] + QUIT
    r = Run('notes-bad', s, books, files={path: bad})
    check('5 bad notes values: nan/inf/out-of-range lines are skipped without UB or crash',
          r.clean and r.shots.get('l') is not None, 'clean run', (r.clean, r.err[-160:]), r)
    huge = 'title One\nauthor Me\nh\t0.25\t999999999999999999999\talpha beta\tnote\n'
    r2 = Run('notes-huge-date', ['wait 600'] + OPEN_MENU + [f'tap {tb.HL_BTN[0]} {tb.HL_BTN[1]}', 'wait 900',
                                                             'tap 400 270', 'wait 2600'] + QUIT,
             books, files={path: huge})
    clip = r2.at('mnt/us/documents/Inkwell Clippings.txt')
    data = open(clip, 'rb').read() if os.path.exists(clip) else b''
    check('5 bad notes timestamp: the export has no garbage date or crash',
          r2.clean and b'?' not in data and b'1901' not in data,
          'no garbage date', data[:120], r2)


def test_huge_word():
    books = {'b.epub': {'pages': 40, 'wordpages': {
        '0': [[0, 100, 300, 200, 350, 'x' * 70000]], '1': [[0, 100, 300, 200, 350, 'beta']], '*': []}}}
    path = 'mnt/us/linux/reader/' + tb.NOTES[BOOK]
    notes = 'title Coded\nauthor Me\nh\t0.001\t1797588700\thuge\t\n'
    r = Run('huge-word', ['wait 700', 'look p1', 'wait 100', 'tap 900 700', 'wait 900', 'look p2', 'wait 200'] + QUIT,
            books, files={path: notes})
    d1, d2 = r.shots.get('p1'), r.shots.get('p2')
    page, _ = tb.decode_page(d2)
    check('6 huge word: a 70,000-byte word line does not desync the helper; page 2 shows',
          r.clean and r.state().get('page') == 1 and page == 1 and common.pic_diff(d1, d2) != '',
          (1, 1, 'different page'), (r.state().get('page'), page, common.pic_diff(d1, d2)), r)


def test_long_word():
    word = '\u00e9' * 24
    words = [[0, 100, 300, 200, 350, word], [0, 240, 300, 380, 350, 'alpha']]
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': words, '*': []}}}
    p = [tb.word_box(words, 0), tb.word_box(words, 1)]
    r = Run('long-word', tb.hl_select(p[0], p[1]) + [tb.passage_btn(0), 'wait 750', 'look hl', 'wait 150'] + QUIT, books)
    raw = open(notes_file(r), 'rb').read() if notes_file(r) and os.path.exists(notes_file(r)) else b''
    try:
        text = raw.decode('utf-8')
        ok = word in text
    except UnicodeDecodeError:
        ok, text = False, raw[-20:]
    check('7 long word: a 48-byte UTF-8 word is highlighted whole and the notes file is valid UTF-8',
          r.clean and ok, word, text, r)


def test_settings_drag():
    s = tb.open_aa() + ['down 966 267', 'wait 40', 'move 996 267', 'wait 40', 'up', 'wait 700',
                        f'tap {tb.BACK_BTN[0]} {tb.BACK_BTN[1]}', 'wait 1500'] + QUIT
    r = Run('settings-drag', s, {'b.epub': {'pages': 40}})
    check('8 settings drag: a 30 px drag on > does not change the font size',
          r.clean and r.state().get('em') == 30, 30, r.state().get('em'), r)


def test_back_swipe():
    books = {'b.epub': {'pages': 40, 'wordpages': {'0': tb.GRID_WORDS, '*': []}}}
    # menu, from the library so leaving shows the library
    r = Run('back-menu', ['wait 600', 'tap 400 270', 'wait 1000', 'look read', 'tap 536 100', 'wait 900', 'look menu',
                          'swipe 60 700 240 700 200', 'wait 900', 'look after', 'wait 200'] + QUIT, books, args=())
    check('9 Back swipe closes the reading menu', r.clean and common.pic_diff(r.shots.get('menu'), r.shots.get('after')) != '',
          'not the menu', common.pic_diff(r.shots.get('menu'), r.shots.get('after')), r)
    # Text settings
    r = Run('back-aa', ['wait 600', 'look before'] + OPEN_MENU + [f'tap {tb.AA[0]} {tb.AA[1]}', 'wait 1000', 'look aa',
             'swipe 60 700 240 700 200', 'wait 1500', 'look after', 'wait 200'] + QUIT, books)
    check('9 Back swipe closes Text settings', r.clean and common.pic_diff(r.shots.get('aa'), r.shots.get('after')) != '',
          'not Text settings', common.pic_diff(r.shots.get('aa'), r.shots.get('after')), r)
    # word menu: a tap elsewhere closes it and clears the selection
    p = [tb.word_box(tb.GRID_WORDS, i) for i in range(4)]
    r = Run('back-wordmenu', ['wait 600', 'look before'] + tb.hl_select(p[0], p[3]) + ['look menu', 'wait 100',
             'tap 500 1200', 'wait 700', 'look after', 'wait 200'] + QUIT, books)
    check('9 a tap elsewhere closes the word menu and clears its selection',
          r.clean and common.pic_diff(r.shots.get('before'), r.shots.get('menu')) != '' and
          common.pic_diff(r.shots.get('before'), r.shots.get('after')) == '',
          'menu then the same page', (common.pic_diff(r.shots.get('before'), r.shots.get('menu')),
                                      common.pic_diff(r.shots.get('before'), r.shots.get('after'))), r)
    # dictionary card: a held word opens the word menu, Dictionary opens the card, Back swipe closes it
    files = tb.make_dict('D', [('alpha', tb.long_def('alpha'))])
    r = Run('back-card', ['wait 600', 'down 150 365', 'wait 650', 'up', 'wait 700', 'look menu', 'tap 150 262', 'wait 800',
             'look card', 'wait 100', 'swipe 60 700 240 700 200', 'wait 700', 'look after', 'wait 200'] + QUIT, books, files=files)
    check('9 Back swipe closes the dictionary card',
          r.clean and tb.has_card(r.shots.get('card')) and not tb.has_card(r.shots.get('after')),
          'card then page', (r.clean, tb.has_card(r.shots.get('card')), tb.has_card(r.shots.get('after'))), r)


def test_power_hold():
    for name, scroll in (('paged', 0), ('scroll', 1)):
        r = Run('power-' + name, ['wait 600', 'wake 500', 'down 500 700', 'wait 100', 'power', 'wait 800',
                'move 500 600', 'wait 100', 'up', 'wait 700'] + QUIT,
                {'b.epub': {'pages': 40}}, tb.state_of(10, 40, scroll=0.0), scroll=scroll)
        s = r.state()
        ok = r.clean and 'sleep' in r.out and s.get('page') == 10 and abs(s.get('scroll', 9)) < 1e-6
        check(f'10 power during hold ({name}): sleeps and leaves the place alone', ok,
              'sleep, page 10, scroll 0', (r.clean, 'sleep' in r.out, s.get('page'), s.get('scroll')), r)


def test_marks_wait():
    marks = tuple(range(10, 60))
    books = {'b.epub': {'pages': 100, 'text_delay': 0.05}}
    s = ['wait 600'] + OPEN_MENU + ['tap 903 1366', 'wait 900', 'look marks', 'wait 200'] + QUIT
    r = Run('marks-wait', s, books, tb.state_of(0, 100, marks=marks), scroll=0)
    texts = len(r.log('<- text'))
    check('11 Bookmarks draws at once and asks no page text before the list is shown',
          r.clean and r.shots.get('marks') is not None and texts == 0,
          (0, 'Bookmarks list'), (texts, bool(r.shots.get('marks'))), r)


def test_turn_wait():
    books = {'b.epub': {'pages': 40, 'render_delay': 0.3}}
    s = ['wait 600', 'look before', 'wait 100', 'tap 900 700', 'wait 900', 'look p2', 'wait 200'] + QUIT
    r = Run('turn-wait', s, books, tb.state_of(10, 40), scroll=0)
    rs = r.refreshes()
    footer = [x for x in rs if x[1] - x[0] + 1 == 58]
    page, _ = tb.decode_page(r.shots.get('p2'))
    check('12 page turn: a footer refresh shows at once while the slow render runs',
          r.clean and page == 11 and len(footer) >= 1 and rs and rs[-1][1] - rs[-1][0] + 1 > 58,
          'footer refresh then full page 11', (page, rs), r)


def test_wheel_after_list_closes():
    name = 'wheel-close'
    envdir = os.path.join(tb.WORK, name, 'run', 'alpine')
    def prep(r):
        os.makedirs(r.at('run/alpine'), exist_ok=True)
    s = ['wait 100', 'tap 400 270', 'wait 300', 'rk on', 'rk w -1', 'wait 200'] + QUIT
    r = Run(name, s, {'b.epub': {'pages': 40}}, env={'INK_SESSION_DIR': envdir, 'SIM_PIPE': '1'}, prep=prep)
    check('wheel after the library list closed is dropped without a crash', r.clean and r.exit == 0,
          'clean exit 0', (r.clean, r.exit, r.err[-160:]), r)


TESTS = [f for n, f in sorted(globals().items()) if n.startswith('test_')]


def main():
    tb.learn_names()
    names = sys.argv[1:]
    for t in TESTS:
        if names and not any(t.__name__.startswith(w) for w in names):
            continue
        try:
            t()
        except Exception as e:
            import traceback
            traceback.print_exc()
            check(f'{t.__name__} ended with {type(e).__name__}: {e}', False)
    print(f'{tb.CHECKS} checks, {len(tb.FAILS)} failed')
    return 1 if tb.FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
