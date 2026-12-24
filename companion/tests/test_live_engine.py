"""The engine of live.py without Chrome, film.c or a Kindle: what a page or the net may do to it. Run: python3 companion/tests/test_live_engine.py"""
import collections, os, sys, threading, time, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import live

FILM = {"id": 1, "s": "play", "r": [0, 0, 300, 150], "part": [0, 0, 1, 1], "view": [0, 0, 300, 150, 1], "over": [0, 0, 0], "cover": False, "film": [640, 360], "ms": 60000, "pace": 1, "sound": "own", "his": False, "host": "a.test", "tube": "", "top": False, "controls": 0, "strip": 0}


def engine():
    l = live.Live("/nowhere", log=lambda s: None); l.ask = lambda *a: None
    l.page = types.SimpleNamespace(zoom=2, w=1072, h=1448, chrome=None); return l


def a_short_wait_for_the_net_does_not_end_the_film():
    """beat() forgets the clock when the player goes on after a wait, and just then the last picture may still owe fields."""
    f, worked = live.Film.__new__(live.Film), []
    f.cond, f.clock, f.next, f.shut, f.off, f.zero = threading.Condition(), live.Clock(), None, False, False, None
    f.fields, f.rate, f.pace, f.grey, f.work = 4, 10, 1, 3, lambda turn, grey: worked.append(turn)
    t = threading.Thread(target=f.feed, daemon=True); threading.excepthook = lambda a: None; t.start()
    f.put("P 1 0 40000 %.1f AAAA" % (time.time() * 1000))
    while not worked: time.sleep(.001)
    f.clock.seen.clear(); time.sleep(.7); alive = t.is_alive()
    with f.cond: f.off = True; f.cond.notify()
    t.join(2); assert alive and len(worked) == 4 and worked == sorted(set(worked)), (alive, worked)


def a_film_in_a_frame_without_width_is_not_seen():
    l = engine(); inner, outer = ("s", 2), ("s", 1); l.eye, l.up = inner, {inner: outer}
    l.eyes[inner] = {**FILM, "view": [0, 0, 0, 0, 1]}; l.holds[outer] = {"frames": {"s 2": [0, 0, 0, 0]}, "view": [0, 0, 536, 724, 1]}
    assert l.place(l.eyes[inner]) is None


def the_way_out_of_two_frames_is_asked_for_again():
    """The page in the middle answers, the one around it is busy: the film must not stay where the middle one alone would put it."""
    l = engine(); keys = [("s", n) for n in (1, 2, 3)]; l.worlds = dict(zip(keys, "abc")); l.eye, busy = keys[2], [True]
    def call(method, params, session, limit):
        if method == "Page.getFrameTree": return {"frameTree": {"frame": {"id": "a"}, "childFrames": [{"frame": {"id": "b", "parentId": "a"}, "childFrames": [{"frame": {"id": "c", "parentId": "b"}}]}]}}
        if method == "DOM.getFrameOwner" and params["frameId"] == "b" and busy[0]: raise TimeoutError()
        return {"backendNodeId": 1, "object": {"objectId": "o"}}
    l.page.chrome = types.SimpleNamespace(call=call)
    try: l.hang(l.eye)
    except TimeoutError: pass
    assert l.eye not in l.up, l.up   # think() asks again as long as it is not
    busy[0] = False; assert l.hang(l.eye) and l.up == {keys[2]: keys[1], keys[1]: keys[0]}, l.up


def one_bad_message_takes_no_other_with_it():
    l = engine(); page = types.SimpleNamespace(zoom=2, w=1072, h=1448, chrome=None)
    l.put(("s", 1), "said", ({"id": 1},)); l.put(None, "page", (page,)); l.put(None, "web", (True,))
    t = threading.Thread(target=l.run, daemon=True); t.start(); end = time.time() + 2
    while not l.web and time.time() < end: time.sleep(.01)
    with l.cond: l.ending = True; l.cond.notify()
    t.join(2); assert l.page is page and l.web


if __name__ == "__main__":
    failed = 0
    for f in [f for f in list(globals().values()) if isinstance(f, types.FunctionType) and f.__module__ == "__main__" and f is not engine]:
        try: f(); print("ok   " + f.__name__)
        except Exception as e: failed += 1; print("FAIL %s: %s %s" % (f.__name__, type(e).__name__, e))
    print("failed: %d" % failed); sys.exit(failed > 0)
