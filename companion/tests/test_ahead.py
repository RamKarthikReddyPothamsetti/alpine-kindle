#!/usr/bin/env python3
"""Checks for companion/ahead.py findings. Run: python3 companion/tests/test_ahead.py [NAME ...]"""
import os, sys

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
    place = a.see("doc", 100, 1000, 60, 0, b, [], True)
    assert place[2] == 0, place   # T over half the view: no read ahead
    place = a.see("doc", 100, 1000, 0, 0, b, [], True)
    assert place[2] == 1000 and a.T <= 50, ("stuck with the old tall bar", place, a.T)


def main():
    names = sys.argv[1:]; failed = 0
    for fn in TESTS:
        if names and fn.__name__ not in names: continue
        try: fn(); print("ok   %s" % fn.__name__, flush=True)
        except Exception as e:
            failed += 1; print("FAIL %s: %s: %s" % (fn.__name__, type(e).__name__, e), flush=True)
    print("failed: %d" % failed); return 1 if failed else 0

if __name__ == "__main__": sys.exit(main())
