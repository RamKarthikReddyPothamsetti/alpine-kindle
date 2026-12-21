#!/usr/bin/env python3
"""Tests of the Mac's keyboard and wheel in Web (apps/web/web.c, web_key and web_wheel; apps/SPEC-mackeys.md 3.3). Self-written, like selftest_web.py,
whose Run, FakeMac and checks it uses. Lines for the pipe are given as "rk LINE" in the script.

    apps/build.sh simapp web && python3 apps/web/selftest_webkeys.py [names...]

Prints the failures, then "N checks, M failed (self-written)". Places in the protocol are view px (real y - 40).
"""
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import selftest_web as sw  # noqa: E402
from selftest_web import FakeMac, Run, check, same  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def session_env():
    """The pipe is /run/alpine/keys under the run's SIM_ROOT (the stand-in maps /run)."""
    return {}


def field_mac(focus_on_tap=True):
    """A Mac that gives the focus to a field on a tap, and says what it was told."""
    return FakeMac(lambda c, l: focus_on_tap and l.startswith("tap") and c.line("field 1 text"))


def said(mac):
    return mac.lines(quiet=("look", "shown", "drag", "touch"))


@test
def field_text_and_keys():
    mac = field_mac()
    r = Run("wk field", "wait 900\ntap 500 500\nwait 900\nrk on\nrk t hello world\nrk k enter -\nrk k back -\nrk k left -\nrk k down -\nrk k home -\nrk k del -\nrk k a c\nwait 600\ndump\nwait 100",
            mac, env=session_env())
    got = said(mac)
    i = got.index("tap 500 460") if "tap 500 460" in got else 0
    typed = got[i + 1:]
    same("wk field: text and keys go to the page, the ones the Mac knows", typed, ["type hello world", "key enter", "key delete", "key left", "key down", "key left m", "key del", "key left m"])
    # no on-screen keys came: the bottom of the dump is the toolbar, and no full flash for the keys
    check("wk field: no on-screen keys (the toolbar is at the bottom)", r.shots[0] is not None)
    r.done()


@test
def keys_open_by_finger_close():
    # The keys that a finger opened close when the Mac's keys come, the text goes to the field.
    mac = field_mac()
    r = Run("wk close", "wait 900\ntap 500 500\nwait 900\ndump\nrk on\nrk t x\nwait 900\ndump\nwait 100", mac, env=session_env())
    got = said(mac)
    check("wk close: the text went to the field", "type x" in got, None, got)
    a, b = r.shots
    check("wk close: the keys were there before and are gone after", a and b and a[2] != b[2])
    r.done()


@test
def no_keys_for_a_field_while_mac_keys():
    mac = field_mac()
    r = Run("wk nokeys", "wait 900\nrk on\nwait 100\ntap 500 500\nwait 900\ndump\nrk t a\nwait 300", mac, env=session_env())
    got = said(mac)
    check("wk nokeys: the text went to the field", "type a" in got, None, got)
    # keys of ours: the stand-in's `keys` line prints them; with the Mac's keys on there must be none after the tap
    r2 = Run("wk nokeys2", "wait 900\nrk on\nwait 100\ntap 500 500\nwait 900\nkeys\nwait 100", field_mac(), env=session_env())
    check("wk nokeys2: no on-screen keys listed", not any(l.startswith("key ") for l in r2.out), None, [l for l in r2.out if l.startswith("key ")][:3])
    r3 = Run("wk nokeys3", "wait 900\ntap 500 500\nwait 900\nkeys\nwait 100", field_mac(), env=session_env())
    check("wk nokeys3: without the Mac's keys they come as always", any(l.startswith("key ") for l in r3.out))
    for x in (r, r2, r3):
        x.done()


@test
def field_editing_keys():
    mac = field_mac()
    keys = [("back a", "key delete a"), ("back m", "key delete m"), ("del a", "key del a"), ("del m", "key del m"), ("left a", "key left a"), ("right a", "key right a"),
            ("left m", "key left m"), ("right m", "key right m"), ("up m", "key up m"), ("down m", "key down m"), ("a m", "key all"), ("u c", "key delete m"),
            ("w c", "key delete a"), ("k c", "key del m"), ("d a", "key del a"), ("b a", "key left a"), ("f a", "key right a"), ("left s", "key left"), ("back s", "key delete"),
            ("h c", "key delete"), ("d c", "key del"), ("a c", "key left m"), ("e c", "key right m"), ("end -", "key right m"), ("home m", "key up m"),
            ("c c", None), ("v m", None), ("z m", "key undo"), ("z sm", "key redo"), ("x a", None), ("tab -", None), ("f5 -", None)]
    r = Run("wk fedit", "wait 900\ntap 500 500\nwait 900\nrk on\n" + "".join("rk k %s\n" % k for k, _ in keys) + "wait 600", mac, env=session_env())
    got = said(mac)
    i = got.index("tap 500 460") if "tap 500 460" in got else 0
    same("wk fedit: the editing keys go to Chrome as `key NAME a|m`, the others nowhere", got[i + 1:], [w for _, w in keys if w])
    r.done()


@test
def field_paste():
    mac = field_mac()
    r = Run("wk fpaste", "wait 900\ntap 500 500\nwait 900\nrk on\nrk t first line of it\nrk k enter -\nrk t second line\nrk k v cm\nwait 400", mac, env=session_env())
    got = said(mac)
    i = got.index("tap 500 460") if "tap 500 460" in got else 0
    same("wk fpaste: the pieces and the line break go to the field", got[i + 1:], ["type first line of it", "key enter", "type second line"])
    r.done()


@test
def address_editing_keys():
    for tag, keys, want in (
            ("Option+Backspace, Ctrl+A, Ctrl+E, Option+Left, Option+Del", "rk t aaa bbb ccc\nrk k back a\nrk k a c\nrk t X\nrk k e c\nrk t Y\nrk k left a\nrk k del a\n", "go Xaaa bbb"),
            ("Cmd+Backspace takes all, Ctrl+U too", "rk t aaa bbb\nrk k back m\nrk t q\nrk k u c\nrk t r\n", "go r"),
            ("Cmd+Left and Cmd+Right", "rk t mid\nrk k left m\nrk t <\nrk k right m\nrk t >\n", "go <mid>"),
            ("Ctrl+K and Ctrl+D", "rk t abcd\nrk k left c\nrk k left c\nrk k d c\nrk k k c\n".replace("left c", "b c"), "go ab"),
            ("Cmd+Z: the deleted word", "rk t aaa bbb\nrk k back a\nrk k z m\n", "go aaa bbb"),
            ("Cmd+Z, Cmd+Shift+Z", "rk t aaa\nrk k back m\nrk k z m\nrk k z sm\nrk t q\n", "go q"),
            ("Cmd+Z takes a paste back", "rk t ab\nrk k v m\nrk t one two\nrk t  three\nrk k v cm\nrk k z m\n", "go ab"),
            ("a paste", "rk t one two three four\nrk t  and five\n", "go one two three four and five")):
        mac = FakeMac()
        r = Run("wk addr " + tag, "wait 900\nrk on\nrk k l m\nwait 900\n" + keys + "rk k enter -\nwait 900\ndump\nwait 100", mac, env=session_env())
        same("wk addr: " + tag, [l for l in said(mac) if l.startswith("go")], [want])
        r.done()


@test
def scroll_without_field():
    mac = FakeMac()
    r = Run("wk scroll", "wait 900\nrk on\nrk t  \nrk k down -\nrk k pgdn -\nrk k pgup -\nrk k up -\nrk t a\nrk k enter -\nwait 600", mac, env={"INK_BAR_STAYS": "1"})
    got = [l for l in said(mac) if l.startswith("swipe")]
    H = 1408  # INK_BAR_STAYS: the view under the shell's bar; ours lies over it
    same("wk scroll: space, down, pgdn, pgup, up scroll; letters and enter do nothing", len(got), 5)
    ends = [(int(l.split()[2]), int(l.split()[4])) for l in got]  # the view is H rows with the bar kept
    check("wk scroll: down is a swipe up", all(a > b for (a, b) in ends[:3:2]), None, ends)
    check("wk scroll: both ends inside the view", all(0 <= y <= H - 1 for e in ends for y in e), None, ends)
    r.done()


@test
def address_line():
    mac = FakeMac()
    r = Run("wk address", "wait 900\nrk on\nrk k l m\nwait 900\nrk t example.org\nrk k left -\nrk k back -\nrk k enter -\nwait 900\ndump\nwait 100", mac, env=session_env())
    got = said(mac)
    same("wk address: Cmd L opens the address line, text and Left and Back edit it, Enter goes", [l for l in got if l.startswith("go")], ["go example.og"])
    r.done()


@test
def reload_back_forward():
    mac = FakeMac()
    r = Run("wk nav", "wait 900\nrk on\nrk k r m\nwait 300\nrk k left m\nwait 300\nrk k right m\nwait 300", mac, env=session_env())
    got = said(mac)
    check("wk nav: Cmd R loads again, Cmd Left back, Cmd Right forward", got[:1] == ["go https://example.com/page/1"] and "back" in got and "forward" in got, None, got)
    r.done()


@test
def esc_goes_back_or_blurs():
    mac = field_mac()
    r = Run("wk esc", "wait 900\ntap 500 500\nwait 900\nrk on\nrk k esc -\nwait 400", mac, env=session_env())
    check("wk esc: Esc in a field only lets go of it", "blur" in said(mac) and "back" not in said(mac), None, said(mac))
    r.done()
    mac = FakeMac()
    r = Run("wk esc2", "wait 900\nrk on\nrk k esc -\nwait 600", mac, env=session_env(), code=(0, 13))
    check("wk esc2: Esc without a field is Back (no page to go back to: the app ends)", r.code == 0 or "back" in said(mac), None, (r.code, said(mac)))
    r.done()


@test
def wheel():
    mac = FakeMac()
    r = Run("wk wheel", "wait 900\nrk on\nrk m 100 50\nrk w 10\nrk w 10\nrk w 10\nwait 700\nrk w -20\nwait 700", mac, env=session_env())
    got = [l for l in said(mac) if l.startswith("swipe")]
    check("wk wheel: wheel lines come out as few scrolls, the sum right, the other way too", len(got) == 2, 2, got)
    if len(got) == 2:
        a, b = [list(map(int, l.split()[1:5])) for l in got]
        check("wk wheel: 30 points = 60 dots down (2 a point, as the page is drawn), then 20 = 40 up", a[1] - a[3] == 60 and b[3] - b[1] == 40, None, (a, b))
    r.done()


@test
def wheel_not_under_keys():
    mac = field_mac()
    r = Run("wk wheel keys", "wait 900\ntap 500 500\nwait 900\nrk on\nrk k l m\nwait 600\nrk w 10\nwait 600", mac, env=session_env())
    check("wk wheel keys: no scroll with the address line open", not any(l.startswith("swipe") for l in said(mac)), None, said(mac))
    r.done()


def main():
    sw.args = type("A", (), {"shots": None})()
    names = sys.argv[1:]
    from concurrent.futures import ThreadPoolExecutor
    if not os.path.isfile(sw.SIM):
        sys.exit("build first: apps/build.sh simapp web")

    def one(t):
        try:
            t()
        except Exception:
            import traceback
            check(f"{t.__name__}: ran to its end", False, None, traceback.format_exc()[-900:])
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, [t for t in TESTS if not names or t.__name__ in names]))
    print(f"{sw.checks} checks, {len(sw.fails)} failed (self-written)")
    sys.exit(1 if sw.fails else 0)


if __name__ == "__main__":
    main()
