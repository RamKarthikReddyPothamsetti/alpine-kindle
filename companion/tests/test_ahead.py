#!/usr/bin/env python3
"""Checks for companion/ahead.py findings. Run: python3 companion/tests/test_ahead.py [NAME ...]"""
import hashlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import ahead

TESTS = []
def test(fn): TESTS.append(fn); return fn


def make(w=80, h=100):
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    return ahead.Ahead(w, h, nxt), v


def bits_for(h, row=10, value=1):
    return bytes([value]) * (h * row)


@test
def b09_cut_adds_only_captured_rows():
    a, _ = make()
    a.see("doc", 100, 1000, 0, 0, bits_for(100), [], True)
    # ask for rows 200..299, but the page could only scroll so the picture starts at 150: only 200..249 captured
    got = a.cut(1, 150, 0, 0, 200, 300, bits_for(100))
    assert got and got[:2] == (200, 250), got
    assert a.gap_after(250, 300) is not None, ("rows the picture never had are marked covered", a.cov)
    # a picture that cannot reach the requested rows at all marks nothing
    a2, _ = make()
    a2.see("doc", 100, 1000, 0, 0, bits_for(100), [], True)
    assert a2.cut(1, 400, 0, 0, 200, 300, bits_for(100)) is None
    assert a2.gap_after(200, 300) is not None, ("nothing captured, yet range covered", a2.cov)


@test
def b10_bars_decay_when_they_shrink():
    a, _ = make()
    b = bits_for(100)
    place = a.see("doc", 100, 1000, 70, 0, b, [], True)
    assert place[2] == 0, place   # T over three fifths of the view: no read ahead
    place = a.see("doc", 100, 1000, 0, 0, b, [], True)
    assert place[2] == 1000 and a.T <= 50, ("stuck with the old tall bar", place, a.T)


def words(first, n, row=10):   # rows of a page: every third is empty, all others differ
    return b"".join(b"\0" * row if r % 3 == 0 else hashlib.md5(b"%d" % r).digest()[:row] for r in range(first, first + n))


@test
def b11_a_page_that_moves_as_a_whole_keeps_its_rows():
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    a = ahead.Ahead(80, 300, nxt, any=True); N = ahead.FIRST
    assert a.see("doc", 900, 5000, 0, 0, words(900, 300), [], True) == (1, N + 900, N + 5000, 0, 0, N)
    side, place, first, stop = a.plan(); assert (side, place, first) == (1, 1200 - ahead.LAP, 1200), (place, first)
    got = a.cut(side, place, 0, 0, first, stop, words(place, 300)); assert got[0] == 1200 and got[2] == words(1200, got[1] - 1200)
    # 70 rows have come at the top: the same words lie 70 rows further down
    assert a.see("doc", 1020, 5070, 0, 0, words(950, 300), [], True) == (1, N + 950, N + 5000, 0, 0, N - 70)
    side, place, first, stop = a.plan(); got = a.cut(side, place, 0, 0, first, stop, words(place - 70, 300)); assert got and got[2] == words(got[0], got[1] - got[0]), got and got[:2]
    # on the way to a strip it moves once more, by 25: the strip still gets the numbers of what it shows
    side, place, first, stop = a.plan(); got = a.cut(side, place, 0, 0, first, stop, words(place - 95, 300)); assert got and got[2] == words(got[0], got[1] - got[0]), got and got[:2]


@test
def b13_what_lies_beyond_a_change_is_forgotten():
    """A post grows by 300 rows in the middle of the picture: what was sent for the rows below it belongs to the page as it was. What lies above stays."""
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    for moving in (True, False):
        a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(6000)]
        a.see("doc", 2000, 6000, 0, 0, b"".join(page[2000:3000]), [], True)
        for first in (1000, 3000): assert a.cut(1 if first > 2000 else -1, first, 0, 0, first, first + 1000, b"".join(page[first:first + 1000]))
        new = page[:2600] + [words(i, 1) for i in range(20000, 20300)] + page[2600:]   # 300 rows more from row 2600 on
        if moving: a.drift(2000, 0, 0, b"".join(new[2000:3000]), [])
        else: a.see("doc", 2000, 6300, 0, 0, b"".join(new[2000:3000]), [], True)
        assert [f for f, _ in a.gone] == [3000], (moving, a.gone)
        assert 3500 not in a.rows and 1500 in a.rows, moving


@test
def b14_the_page_says_where_it_moved():
    """The picture shows nothing but a photo, and what lies below has moved by 300: only the rows below are forgotten. When all of it has moved alike, nothing is."""
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    for above, below, gone in ((0, 300, [3000]), (0, 0, []), (-300, 0, [2000 - ahead.FAR])):
        a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(6000)]
        a.see("doc", 2000, 6000, 0, 0, b"".join(page[2000:3000]), [], True)
        for first in (1000, 3000): assert a.cut(1 if first > 2000 else -1, first, 0, 0, first, first + 1000, b"".join(page[first:first + 1000]))
        a.drift(2000, 0, 0, b"".join(page[2000:3000]), [(0, 1000)]); a.parted(above, below, a.slid)
        assert [f for f, _ in a.gone] == gone, (above, below, a.gone)


@test
def b12_another_page_begins_anew():
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    a = ahead.Ahead(80, 300, nxt, any=True); a.see("doc", 900, 5000, 0, 0, words(900, 300), [], True)
    assert a.see("doc", 900, 5000, 0, 0, words(9000, 300), [], True)[0] == 2


@test
def b15_an_address_that_changes_while_he_scrolls_keeps_the_rows():
    """A long list names the place he has come to in its address: the same V, or all that was sent is thrown away after each swipe. Another page in the same document is a new one."""
    for page, v_after in ((900, 1), (9000, 2)):
        v = [0]
        def nxt(): v[0] += 1; return v[0]
        a = ahead.Ahead(80, 300, nxt, any=True); a.see(((1, "/list"), 2), 900, 5000, 0, 0, words(900, 300), [], True)
        side, place, first, stop = a.plan(); assert a.cut(side, place, 0, 0, first, stop, words(place, 300))
        assert a.see(((1, "/list/2"), 2), 1040, 5000, 0, 0, words(page + 140, 300), [], True)[0] == v_after, page
        assert (901 in a.rows) == (v_after == 1), page   # a row above the picture
    # he has not scrolled: another page, though it looks the same here
    assert a.see(((1, "/list/3"), 2), 1040, 5000, 0, 0, words(9140, 300), [], True)[0] == 3


@test
def b16_what_the_kindle_lacks_comes_first():
    """The page has grown somewhere (a list does all the time while he scrolls): all around may look different and is fetched once more, but first the rows that he would see as white."""
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(20000)]; at = lambda p: b"".join(page[p:p + 1000])
    see = lambda p, L: a.see("doc", p, L, 0, 0, at(p), [], True)
    see(0, 9000); side, place, first, stop = a.plan(); assert first == 1000 and a.cut(side, place, 0, 0, first, stop, at(place))
    a.at = 0; see(300, 9000 + 700)   # it has grown
    side, place, first, stop = a.plan(); assert (side, first) == (1, 1840), first   # not 1300: the Kindle has that
    assert a.cut(side, place, 0, 0, first, stop, at(place))
    for _ in range(9):
        plan = a.plan()
        if not plan: break
        side, place, first, stop = plan; a.cut(side, place, 0, 0, first, stop, at(place))
    assert a.gap_after(1300, 1840) is None   # and then that is brought again as well
    a.anew(1500, 1600); assert a.gap_after(1300, 3000, a.had) == 1500 and a.gap_after(1600, 3000, a.had) is None   # rows known to be wrong count as missing


@test
def b17_a_head_that_gets_smaller_moves_nothing():
    """Reddit, 25 Dec 2026: at the first touch its head gets 9 rows smaller. The words in it lie 9 rows higher, but the page says that nothing around has moved: all that was sent stays right."""
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    for told, slid, there in (((0, 0), 0, True), (None, None, False)):
        a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(9000)]; at = lambda p: b"".join(page[p:p + 1000])
        a.see("doc", 0, 9000, 0, 0, at(0), [(260, 1000)], True); side, place, first, stop = a.plan(); assert a.cut(side, place, 0, 0, first, stop, at(place))
        less = b"".join(page[9:69] + [words(20000 + i, 1) for i in range(9)] + page[69:1000]); n = a.v
        a.see("doc", 0, 9000, 0, 0, less, [(260, 1000)], True, (), told)
        if told: assert (a.v, a.slid, a.gone) == (n, 0, []) and a.gap_after(1000, 1800) is None, (a.v, a.slid, a.gone)
    # nothing but photos in view, and the page says that all of it has moved by 300
    a = ahead.Ahead(80, 1000, nxt, True, True); a.see("doc", 2000, 9000, 0, 0, at(2000), [(0, 1000)], True); a.cut(1, 3000, 0, 0, 3000, 4000, at(3000)); n = a.v
    a.see("doc", 2300, 9300, 0, 0, at(2000), [(0, 1000)], True, (), (300, 300)); a.parted(300, 300, 0)
    assert (a.v, a.slid, a.P, a.gone) == (n, 300, 2000, []), (a.v, a.slid, a.P, a.gone)


@test
def b18_a_change_out_of_sight_leaves_no_wrong_rows():
    """While he reads, the page grows by 200 rows a little below the picture, or by 60 far above it (then the picture lies 60 rows further down). What is fetched after that is the page as it is."""
    for at, more, told in ((3150, 200, (0, 0)), (1200, 60, (60, 60))):
        v = [0]
        def nxt(): v[0] += 1; return v[0]
        a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(9000)]; P = 2000
        cut = lambda p: b"".join(page[p:p + 1000])
        def fetch():
            for n in range(30):
                plan = a.plan()
                if not plan: return n
                side, place, first, stop = plan; a.cut(side, place, 0, 0, first, stop, cut(place))
        a.see("doc", P, len(page), 0, 0, cut(P), [], True); fetch()
        page[at:at] = [words(20000 + i, 1) for i in range(more)]; P += told[0]
        a.see("doc", P, len(page), 0, 0, cut(P), [], True, (), told); a.parted(*told, 0); steps = fetch()
        wrong = [p for p in range(P - 800, P + 4000) if a.rows.get(p - a.slid) != page[p]]
        assert not wrong and steps < 10, (at, steps, len(wrong), wrong[:1])


@test
def b19_on_the_way_whole_strips():
    """His finger takes the page along and never lets it rest: what lies on the way comes in whole strips, in both directions, and also after the fourteenth."""
    v = [0]
    def nxt(): v[0] += 1; return v[0]
    a = ahead.Ahead(80, 1000, nxt, True, True); page = [words(i, 1) for i in range(60000)]; P = 100
    cut = lambda p: b"".join(page[p:p + 1000])
    a.see("doc", P, len(page), 0, 0, cut(P), [], True); steps = 0
    for by in [900] * 40 + [-900] * 10:
        P += by; a.drift(P, 0, 0, cut(P), [], (0, 0)); n = 0
        while (plan := a.plan(True)):
            side, place, first, stop = plan; assert side * by > 0 and stop - first > 700, plan
            assert a.cut(side, place, 0, 0, first, stop, cut(place)); n += 1; assert n < 4
        steps += n
        want = range(P + 1000, P + 2200) if by > 0 else range(P - 1200, P)
        assert a.gap_after(want[0], want[-1] + 1) is None and all(a.rows.get(p, page[p]) == page[p] for p in want), (P, by)   # (far from here only the Kindle still has them)
    assert steps < 60, steps


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
