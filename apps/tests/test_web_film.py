#!/usr/bin/env python3
"""The Web app's fingers on a film, against sim-web and FakeMac."""
import socket
import struct
import sys
import threading

sys.dont_write_bytecode = True
import test_web_new as web
from test_web_new import W, H, FakeMac, Run, check

BOX = ["136 224 800 600", "248 324 600 800"]


def point(side, u, v):
    return f"{847 - v} {324 + u}" if side else f"{136 + u} {224 + v}"


def film(side):
    return [f"side {side}", "eye " + BOX[side]]


def run(name, script, lines=(), reply=None, env=None):
    def answer(c, line):
        if line == "look" and lines: c.line(*lines)
        if reply and reply(c, line): return True
        return line.startswith(("tap ", "touch ", "film ", "back", "forward"))
    mac = FakeMac(answer)
    r = Run(name, "wait 1500\n" + script + "\nwait 400", mac, env)
    r.lines = mac.lines(quiet=("look", "shown"))
    return r


def plain():
    for side in (0, 1):
        r = run("plain", "tap 520 600", [f"side {side}"])
        check("no eye", r.lines == ["touch 520 600", "tap 520 600"], r.lines)


def taps():
    for side in (0, 1):
        left, mid, right, bottom = [point(side, x, 240) for x in (150, 400, 650)] + [point(side, 400, 550)]
        script = (f"tap {mid}\nwait 60\ntap {left}\nwait 450\ntap {left}\nwait 300\ntap {left}\nwait 400\n"
                  + f"tap {right}\nwait 80\n" * 3 + f"wait 400\ntap {bottom}\nwait 300\ntap {bottom}\nwait 300\ntap 180 1000")
        def show(c, line):
            if line == "film controls": c.line("controls 1")
        r = run("taps", script, film(side) + ["controls 0", "live " + BOX[side]], show)
        check(f"taps {side}", r.lines == ["film toggle", "film toggle", "film jump -10", "film jump 10", "film jump 10",
                                         "film controls", "touch " + bottom, "tap " + bottom, "touch 180 1000", "tap 180 1000"], r.lines)


def speeds():
    for side in (0, 1):
        p = lambda u: point(side, u, 240)
        script = (f"down {p(400)}\nwait 680\nmove {p(480)}\nwait 40\nmove {p(560)}\nwait 40\nmove {p(640)}\nwait 260\n"
                  f"move {p(320)}\nwait 30\nmove {p(240)}\nwait 30\nup")
        r = run("speed", script, film(side) + ["speed 125"])
        check(f"speed {side}", r.lines == [f"film speed {v}" for v in (125, 150, 200, 100, 75)], r.lines)


def scroll():
    for side in (0, 1):
        r = run("scroll", "down 500 720\nwait 80\nmove 500 640\nwait 350\nmove 500 520\nwait 450\nup", film(side))
        if side: check("no sideways scroll", not r.lines, r.lines)
        else:
            check("scroll from landing", r.lines and r.lines[-1] == "swipe 500 720 500 420" and
                  all(l.startswith("drag 500 720 ") for l in r.lines[:-1]) and "drag 500 720 -300" in r.lines, r.lines)


def sign(px, side, u=290, v=102):
    """Read a sign in the viewer's direction."""
    def at(x, y):
        return px[(324 + x) * W + 847 - y] if side else px[(224 + y) * W + 136 + x]
    return bytes(at(u + i, v + j) for j in range(90) for i in range(220))


def framed(pic):
    return (set(pic) == {0, 255} and 2400 < pic.count(0) < 6000 and
            all(pic[j * 220 + i] == (0 if edge < 3 else 255)
                for j in range(90) for i in range(220) if (edge := min(i, j, 219 - i, 89 - j)) < 6))


def signs():
    upright = []
    for side in (0, 1):
        mid, faster = point(side, 400, 240), point(side, 480, 240)
        left, right = point(side, 150, 240), point(side, 650, 240)
        script = (f"dump\ndown {mid}\nwait 400\ndump\nwait 100\ndump\nmove {faster}\nwait 250\ndump\nup\n"
                  "wait 900\ndump\nwait 200\ndump\n" + f"tap {right}\nwait 60\n" * 2 +
                  f"dump\ntap {right}\nwait 550\ndump\nwait 200\ndump\n" + f"tap {left}\nwait 60\n" * 2 +
                  "dump\nwait 750\ndump")
        r = run("signs", script, film(side))
        page, early, a, b, lifted, gone, one, two, after, back, last = r.px
        pics = [sign(a, side), sign(b, side), sign(one, side, 483, 255), sign(two, side, 483, 255), sign(back, side, 96, 255)]
        check("speed sign while held and 1 s after lift", page == early == gone and a != b == lifted)
        check("jump signs add and disappear after 700 ms", one != two and after == last == page)
        check("black frames and different numbers", all(map(framed, pics)) and len(set(pics)) == 5, [p.count(0) for p in pics])
        if side: check("numbers turn with the picture", pics == upright)
        else: upright = pics
        rects = [(int(q["left"]), int(q["top"]), int(q["right"]), int(q["bottom"])) for q in r.refreshes() if q["wf"] == "A2"]
        box = (656, 614, 745, 833) if side else (426, 326, 645, 415)
        check("two speed values and the page again, only that box", rects.count(box) == 3, rects)
        check("speed is final even when already sent", r.lines[:3] == ["film speed 100", "film speed 125", "film speed 125"], r.lines)


def cancel():
    for change in ("eye 0 0 0 0", "eye 80 224 800 600", "url https://example.com/other"):
        def stop(c, line):
            if line == "film speed 100": c.line(change)
        r = run("cancel", "dump\ndown 500 500\nwait 650\ndump\nmove 660 500\nwait 200\nup", film(0), stop)
        check(change + " cancels", r.px[0] == r.px[1] and r.lines == ["film speed 100"], r.lines)
    for side in (0, 1):
        script = ("slot 0\ndown 300 500\nwait 120\nslot 1\ndown 700 500\nwait 100\nslot 0\nmove 250 500\n"
                  "slot 1\nmove 750 500\nwait 500\nslot 0\nup\nslot 1\nup")
        r = run("pinch", script, film(side))
        check("second finger wins", r.lines == ([] if side else ["pinch 500 500 1250 0 0"]), r.lines)
        script = ("swipe 500 30 500 500 150\nwait 500\nswipe 500 1400 500 800 150" if side else
                  "swipe 30 500 500 500 150\nwait 500\nswipe 1040 500 440 500 150")
        r = run("edge", script, [f"side {side}", f"eye 0 0 {W} {H}"])
        check("edge wins", r.lines == ["back", "forward"], r.lines)


def covers():
    r = run("bar", "tap 500 20\nwait 500\ntap 500 500\nwait 400\ntap 500 20\nwait 500\ntap 500 500", film(0))
    check("film waits for bar to close", r.lines == ["touch 500 500", "tap 500 500", "film toggle"], r.lines)
    r = run("sheet", "swipe 900 10 900 250 200\nwait 1000\ntap 536 1100\nwait 800\ntap 536 700", [f"eye 0 0 {W} {H}"])
    check("sheet wins", r.lines == ["film toggle"], r.lines)
    def reconnect(c, line):
        if line == "look" and c.number == 1: c.line(*film(0), "speed 150", "controls 1")
        if line == "film speed 150": c.close()
    r = run("reconnect", "wait 5000\ndown 500 500\nwait 900\nup\nwait 1500\ntap 500 500", reply=reconnect)
    check("new link has no eye", r.lines == ["film speed 150", "touch 500 500", "tap 500 500"], r.lines)
    r = run("sleep", "tap 300 500\nwait 80\nwake 500\npower\nwait 3500\ntap 500 500", reply=reconnect)
    check("sleep forgets a waiting tap", "wake" in r.out and r.lines == ["touch 500 500", "tap 500 500"], r.lines)


def fields():
    if socket.socket.__module__ != "socket":
        print("Skipping moving fields. test_web_lock.py has no film connection.")
        return
    moving_film()


def moving_film():
    for side in (0, 1):
        # Prime with black. Start the clock at the first speed line, then change all four fields three times.
        x, y, w, h = map(int, BOX[side].split())
        dot = 2 if side else 1
        cols, rows = w // dot // 16 * 16, h // dot
        stream = []

        def packet(kind, data):
            return kind + struct.pack("<I", len(data)) + data

        def picture(ms, value):
            data = bytes([value]) * (cols * rows // 32)
            return b"".join(packet(b"F", struct.pack("<BBHI", 1, k, 0, ms + k * 50) + data) for k in range(4))

        def serve():
            try:
                with ear.accept()[0] as conn:
                    for line in conn.makefile("rb"):
                        if line.startswith(("view " + BOX[side] + " ").encode()):
                            conn.sendall(packet(b"M", struct.pack("<BBBBHHHHHHI", 1, 4, dot, 0, x, y, cols, rows, 2100, 0, 60000)) + picture(0, 255))
                            stream.append(conn)
            except OSError: pass

        def start(c, line):
            if line == "film speed 100" and stream:
                stream.pop().sendall(packet(b"C", struct.pack("<BBHI", 1, 0, 0, 0)) + picture(100, 0) + picture(750, 255) + picture(1900, 0))

        with socket.create_server(("127.0.0.1", 0)) as ear:
            ear.settimeout(5)
            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            r = run("fields", "wait 1500\ndump\ndown 500 600\nwait 950\ndump\nup\nwait 650\ndump\nwait 1100\ndump",
                    film(side) + ["live " + BOX[side]], start, {"INK_LIVE_PORT": str(ear.getsockname()[1])})
            thread.join(5)
        before, light, dark, gone = r.px
        a = sign(light, side)
        check("fields leave every dot of the sign", framed(a) and sign(dark, side) == a)
        def black(px):
            return sum(px[j * W + x:j * W + x + cols * dot].count(0) for j in range(y, y + h))
        area = cols * dot * h
        check("all other dots change and the next fields fill the hole", list(map(black, r.px)) ==
              [area, a.count(0), area - a.count(255), 0])


def main():
    for test in TESTS:
        if not sys.argv[1:] or test.__name__ in sys.argv[1:]: test()
    print(f"{web.checks} checks, {len(web.fails)} failed")
    return bool(web.fails)


def joined():
    """The panel joins two quick taps into one touch: 226 to 295 ms long, single ones 68 to 172 (his typing, 20 Dec 2026)."""
    for side in (0, 1):
        left, right, mid = ("500 400", "500 1050", "500 720") if side else ("150 400", "900 400", "536 400")
        def press(at, ms): return f"down {at}\nwait {ms}\nup\nwait 700\n"
        x, y = map(int, right.split())
        script = (press(right, 90) + press(right, 160) + press(right, 235) + press(left, 270) + press(right, 295) + press(mid, 260)
                  + f"down {right}\nwait 90\nmove {x + 20} {y + 25}\nwait 60\nup\nwait 700\n" + press(right, 240).replace("wait 700", "wait 120") + press(right, 80))
        r = run("joined", script, film(side))
        check(f"joined taps {side}", r.lines == ["film toggle", "film toggle", "film jump 10", "film jump -10", "film jump 10", "film toggle", "film jump 10", "film jump 10", "film jump 10"], r.lines)


TESTS = [plain, taps, joined, speeds, scroll, signs, cancel, covers, fields]
if __name__ == "__main__":
    sys.exit(main())
