"""The whole service against the made-up firewall, a made-up wpa_supplicant and a made-up clock. The situations are those of ../SITUATIONS.md; the id of each stands in front
of its checks. A day takes no time here: the clock moves only while the service sleeps. Ends with "N checks, M failed"."""
import os
import sys
import tempfile
import time

from world import Checks, World, reached  # noqa: E402  (this puts the folder of login.py on the path)
import login  # noqa: E402
from gate import Certs, Gate, html  # noqa: E402

check = Checks()
tmp = tempfile.mkdtemp(prefix="lt", dir="/tmp")
certs = Certs(tmp)
os.environ["SSL_CERT_FILE"] = certs.ca
H, DAY = 3600, 86400
only = sys.argv[1:]


def scene(**gate_options):
    return World(certs, **gate_options)


def posts(w):
    return [r for r in w.gate.requests if r["step"] == "post"]


def sane(w, what, faults=False):
    """What must hold in every scene, and then the end of it."""
    everything = w.log() + w.state()
    check(what + ": nothing went wrong inside", faults or "error" not in w.log(), w.log()[-300:])
    check(what + ": no secret in the state or the log", not [s for s in w.secrets() if s in everything], "")
    check(what + ": the password only went to the right server, in a POST, over TLS", all(r["step"] == "post" and r["tls"] for r in w.gate.posted()))
    check(what + ": no other address was ever opened", set(reached) <= {("localhost", w.gate.secure.getsockname()[1]), ("127.0.0.1", w.gate.plain.getsockname()[1])}, str(set(reached)))
    w.end()


def group(name):
    return not only or name in only


# ---- A. how the login page is reached ----
if group("A"):
    for style in ("r301", "r302", "r303", "r307", "r308", "script", "script_href", "script_replace", "script_escaped", "meta", "meta_quoted", "chain", "caps", "dot"):
        w = scene(probe_style=style)
        w.run(60)
        check("A: %s leads to the login" % style, w.state().startswith("in ") and len(posts(w)) == 1, w.words())
        sane(w, "A " + style)
    spy = Gate(scene().clock, certs)
    for style in ("other", "userinfo", "sub", "http", "relative"):
        w = scene(probe_style=style)
        w.gate.other_port = spy.secure.getsockname()[1]
        w.run(60)
        check("A9/A10: %s: unsafe, nothing sent" % style, w.state() == "unsafe" and not [r for r in w.gate.requests if r["tls"]] and not spy.connections, w.words())
        sane(w, "A " + style)
    for style in ("nohint", "loop", "long_chain", "empty", "broken", "long"):
        w = scene(probe_style=style)
        w.run(60)
        check("A: %s is not understood" % style, w.state() == "unclear" and not posts(w), w.words())
        sane(w, "A " + style)
    for style in ("204", "success"):
        w = scene(online_style=style)
        w.gate.in_until = w.clock.mono() + 3 * H
        w.run(60)
        check("A14: %s is online" % style, w.state() == "online" and not posts(w), w.words())
        sane(w, "A online " + style)
    spy.close()

def form(fields, action="/", method="post", before="", after=""):
    """A login page of the firewall made by hand; MAGIC in `fields` is the code of this visit."""
    return lambda magic: html('%s<form action="%s" method="%s">%s</form>%s' % (before, action, method, fields.replace("MAGIC", magic), after), "Login")


STANDARD = '<input type="hidden" name="magic" value="MAGIC"><input type="text" name="username"><input type="password" name="password">'

# ---- B. the form ----
if group("B"):
    for names, fields, expect in ((("user", "pass"), '<input type="hidden" name="magic" value="MAGIC"><input name="user"><input type="password" name="pass">', {}),
                                  (("login", "passwd"), '<input type="hidden" name="magic" value="MAGIC"><input type="text" name="domain" value="corp"><input type="text" name="login">'
                                   '<input type="password" name="passwd"><input type="text" name="captcha">', {"domain": "corp", "captcha": ""})):
        w = scene(names=names, expect=expect)
        w.gate.form_html = form(fields)
        w.run(60)
        check("B2: other field names %s" % (names,), w.state().startswith("in "), w.words())
        sane(w, "B2")
    w = scene(expect={"second": 'a&b=c+d "q" \u00fc', "empty": "", "third": "100%25 <x>"})
    w.run(60)
    check("B3: more hidden fields come back byte for byte", w.state().startswith("in "), w.words())
    sane(w, "B3")
    for action, path in (("login", "/login"), ("/", "/"), ("?x=1", "/fgtauth?x=1"), ("", None)):
        w = scene()
        w.gate.form_html = form(STANDARD, action=action)
        w.run(60)
        got = posts(w)[0]["path"] if posts(w) else None
        check("B4: the action %r" % action, w.state().startswith("in ") and (got == path or (path is None and got.startswith("/fgtauth?"))), (w.words(), got))
        sane(w, "B4")
    spy = Gate(scene().clock, certs)
    for what, action in (("http", lambda w: w.gate.base.replace("https:", "http:") + "/"), ("another host", lambda w: "https://127.0.0.1:%d/" % spy.secure.getsockname()[1]),
                         ("another name", lambda w: w.gate.base.replace("localhost", "other.example.net"))):
        w = scene()
        w.gate.form_html = lambda magic, w=w, action=action: form(STANDARD, action=action(w))(magic)
        w.run(60)
        check("B5: an action on %s: unsafe, no password sent" % what, w.state() == "unsafe" and not posts(w) and not spy.connections, w.words())
        sane(w, "B5")
    spy.close()
    for method in ("get", "GET", None):
        w = scene()
        w.gate.form_html = form(STANDARD, method=method) if method else (lambda magic: html('<form action="/">%s</form>' % STANDARD.replace("MAGIC", magic)))
        w.run(60)
        check("B6: method %s would put the password in the address: unsafe" % method, w.state() == "unsafe" and not posts(w) and not w.gate.posted(), w.words())
        sane(w, "B6")
    for what, page_ in (("no form", lambda magic: html("Please log in with the app.")), ("a form without a password field", lambda magic: html('<form method="post"><input name="code"></form>')),
                        ("a form in a script", lambda magic: html('<script>document.write("<form method=post><input type=password name=p></form>")</script>'))):
        w = scene()
        w.gate.form_html = page_
        w.run(60)
        check("B7: %s: unclear, nothing sent" % what, w.state() == "unclear" and not posts(w), w.words())
        sane(w, "B7")
    w = scene(probe_style="form")
    w.gate.form_html = form(STANDARD, action=w.gate.base + "/")
    w.run(60)
    check("B13: a form that came by plain http is not used, though it points to the right place", w.state() == "unsafe" and not posts(w) and not w.gate.posted(), w.words())
    sane(w, "B13")
    w = scene()
    w.gate.form_html = form(STANDARD, before='<form action="/guest" method="post"><input type="submit" value="Guest"></form>')
    w.run(60)
    check("B8: the form with the password is used, not the guest form", w.state().startswith("in ") and posts(w)[0]["path"] == "/", w.words())
    sane(w, "B8")
    w = scene(names=("u", "p"))
    w.gate.form_html = lambda magic: ('<!-- a comment <form> --><HTML><BODY><FORM ACTION=/ METHOD=POST><INPUT TYPE=HIDDEN NAME=magic VALUE=%s><INPUT NAME=u><INPUT TYPE=PASSWORD NAME=p>' % magic)
    w.run(60)
    check("B9: capitals, no quotes, a comment, a form never closed", w.state().startswith("in "), w.words())
    sane(w, "B9")
    w = scene(user='J\u00f6rg "Jo" <o\'neil> & co', password='p&ss=w%rd+x"\'<\u00e9\\ \u4e2d')
    w.run(60)
    check("B10: a name and a password full of marks arrive as they are", w.state().startswith("in "), w.words())
    sane(w, "B10")
    w = scene(cookie=True)
    w.run(60)
    check("B11: the cookie of the form page comes back with the password", w.state().startswith("in "), w.words())
    sane(w, "B11")
    w = scene()
    w.gate.form_html = form(STANDARD + '<input type="checkbox" name="terms" checked><input type="checkbox" name="news">')
    w.run(60)
    check("B12: the ticked box is sent, the other not", ("terms", "on") in w.gate.posts[-1] and not [k for k, _ in w.gate.posts[-1] if k == "news"], w.gate.posts[-1:])
    sane(w, "B12")


# ---- C. after the POST ----
if group("C"):
    w = scene(lifetime=14398)
    w.run(60)
    check("C1: the number on the keepalive page sets the end", w.words() == ["trying", "in %d" % (w.clock.wall() - 60 + 14398)] and w.state() == w.words()[-1], w.words())
    sane(w, "C1")
    for style in ("r302", "r303_relative"):
        w = scene(result_style=style)
        w.run(60)
        check("C2: success by %s" % style, w.state().startswith("in "), w.words())
        sane(w, "C2")
    for wrong in ("form", "sentence"):
        w = scene(wrong_style=wrong)
        w.gate.password = "something else"
        w.run(20 * 60)
        times = [r["at"] for r in posts(w)]
        check("C3/C4: wrong password (%s): three tries, five minutes apart, then stopped" % wrong,
              w.words() == ["trying", "refused 1", "trying", "refused 2", "trying", "stopped"] and len(times) == 3 and times[1] - times[0] >= 300 and times[2] - times[1] >= 300, (w.words(), times))
        w.run(2 * DAY)
        check("C3: no fourth try in two days", len(posts(w)) == 3 and w.state() == "stopped", len(posts(w)))
        stopped_wakes = len([t for t in w.clock.wakes if t > w.clock.m - 2 * DAY])
        print("NOTE: stopped for two days: %.1f wake-ups an hour" % (stopped_wakes / 48))
        check("E9: stopped: at most 5 wake-ups an hour", stopped_wakes / 48 <= 5, stopped_wakes / 48)
        sane(w, "C3")
    w = scene()
    w.gate.password = "something else"
    w.run(7 * 60)
    w.gate.password = w.conf["password"]
    w.run(10 * 60)
    check("C5: a success after two refusals", w.words()[-1].startswith("in ") and "refused 2" in w.words() and w.svc.tries == 0, w.words())
    sane(w, "C5")
    w = scene()
    w.gate.password = "something else"
    w.run(20 * 60)
    check("C6: stopped", w.state() == "stopped")
    w.gate.password = "new password"
    w.save(password="new password")
    w.poke()
    w.run(10)
    check("C6: the password is changed: one fresh try at once", w.state().startswith("in "), w.words())
    sane(w, "C6 settings")
    w = scene()
    w.gate.password = "something else"
    w.run(20 * 60)
    open(w.svc.now_path, "w").close()
    w.poke()
    w.run(10)
    check("C6: 'now' gives one try more, and counts from one", len(posts(w)) == 4 and w.state() == "refused 1" and not os.path.exists(w.svc.now_path), (len(posts(w)), w.state()))
    sane(w, "C6 now")
    w = scene()
    w.gate.password = "something else"
    w.run(7 * 60)
    check("C7: after two refusals", w.state() == "refused 2")
    w.restart()
    w.run(120)
    check("C7: the service is started again (he switched it off and on): that is something he did, and the count starts again", len(posts(w)) == 3 and w.state() == "refused 1", (len(posts(w)), w.state()))
    w.run(11 * 60)
    check("C7: and it stops after three more", len(posts(w)) == 5 and w.state() == "stopped", (len(posts(w)), w.state()))
    sane(w, "C7")
    w = scene(wrong_style="500")
    w.gate.password = "something else"
    w.run(20 * 60)
    check("C8: an answer that is none counts as a try", w.words() == ["trying", "unclear", "trying", "unclear", "trying", "stopped"] and len(posts(w)) == 3, (w.words(), len(posts(w))))
    sane(w, "C8")
    w = scene()
    w.gate.fault("post", "cut_body", 1)
    w.run(5 * 60)
    check("C9: no answer to the password is not a refusal; it is tried again, and works", w.state().startswith("in ") and "refused 1" not in w.words() and len(posts(w)) == 2, (w.words(), len(posts(w))))
    sane(w, "C9")
    w = scene(closed_until=1000 + 3)
    w.run(60)
    check("C10: the firewall opens 3 s after the login: still logged in", w.state().startswith("in ") and "unclear" not in w.words(), w.words())
    sane(w, "C10")
    w = scene(closed_until=1e18)
    w.run(60)
    check("D5: it never opens: unclear after three looks, the login is kept", w.state() == "unclear" and w.svc.session is not None, w.words())
    sane(w, "D5")
    w = scene(result_style="nothing")
    w.run(60)
    check("C11: a page after the login that says nothing: unclear, one try counted", w.state() == "unclear" and w.svc.tries == 1, (w.words(), w.svc.tries))
    w.run(6 * 60)
    check("C11: the next look finds us online", w.state() == "online" and w.svc.tries == 0, w.words())
    sane(w, "C11")
    spy = Gate(scene().clock, certs)
    w = scene(result_style="other_host")
    w.gate.other_port = spy.secure.getsockname()[1]
    w.run(60)
    check("C: an answer to the password that sends us to another host: not followed, counted", w.state() == "unsafe" and not spy.connections and w.svc.tries == 1, w.words())
    sane(w, "C other host")
    spy.close()


def count(w, step):
    return len([r for r in w.gate.requests if r["step"] == step])


def wakes_an_hour(w, hours):
    return len([t for t in w.clock.wakes if t > w.clock.m - hours * H]) / hours


NO_NUMBER = lambda token, left: html('<h1>Authentication refresh in 0 seconds</h1><a href="/logout?%s">Logout</a>' % token)

# ---- D. logged in already, or logged out in the middle ----
if group("D"):
    w = scene()
    w.gate.in_until = w.clock.mono() + H
    w.run(2 * H)
    check("D1: online at the start, and the login is found out within a check after it ended", w.state().startswith("in ") and len(posts(w)) == 1 and "online" in w.words()
          and 0 <= posts(w)[0]["at"] - (1000 + H) <= login.TICK, (w.words(), [r["at"] - 1000 for r in posts(w)]))
    sane(w, "D1")
    w = scene(hard=H)
    w.run(10 * H)
    ended = w.log().count("the server ended the login early")
    check("D2/D3: the server ends every login after one hour; the first is found late, then the service is ahead of it", ended == 1 and count(w, "logout") >= 10 and w.state().startswith("in "),
          (ended, count(w, "logout"), len(posts(w))))
    sane(w, "D2")
    w = scene()
    w.gate.hooks["post"] = lambda: w.gate.fault("probe", "silent")
    w.run(60)
    check("D4: the login worked, the internet behind it does not answer: still in", w.state().startswith("in "), w.words())
    sane(w, "D4")

# ---- E. time ----
if group("E"):
    w = scene(lifetime=14398)
    w.run(13790)
    check("E1: nothing is asked before ten minutes of the end", count(w, "keepalive") == 1 and count(w, "logout") == 0, (count(w, "keepalive"), count(w, "logout")))
    w.run(20)
    kept = [r for r in w.gate.requests if r["step"] == "keepalive"]
    check("E1/E3: then the keepalive page is asked once; its number only fell, so: logout and login again (the keepalive page of the new login is the third)",
          len(kept) == 3 and count(w, "logout") == 1 and len(posts(w)) == 2 and abs(kept[1]["at"] - 1000 - (14398 - 600)) < 2, (len(kept), count(w, "logout"), len(posts(w)), [r["at"] - 1000 for r in kept]))
    sane(w, "E1")
    w = scene(lifetime=1200)
    w.run(1100)
    check("E4: a short login (1200 s) is renewed 120 s before its end", count(w, "logout") == 1 and len(posts(w)) == 2, (count(w, "logout"), len(posts(w))))
    sane(w, "E4 short")
    w = scene(number=False)
    w.run(13900)
    check("E4: no number on the page: four hours are assumed, and renewed by logging in again", count(w, "logout") == 1 and len(posts(w)) == 2, (count(w, "logout"), len(posts(w))))
    sane(w, "E4 no number")
    w = scene(keepalive_html=NO_NUMBER)
    w.run(H)
    check("E4: a page that says 0 seconds does not make a login every second", 2 <= len(posts(w)) <= 8, len(posts(w)))
    sane(w, "E4 zero")
    w = scene(lifetime=10 * DAY, keepalive_html=lambda token, left: html('<h1>Authentication refresh in 99999999999 seconds</h1><a href="/logout?%s">Logout</a>' % token))
    w.run(2 * DAY)
    check("E4: a huge number is taken as seven days", count(w, "keepalive") == 1 and w.state() == "in %d" % (w.clock.wall() - 2 * DAY + 7 * DAY), w.words())
    sane(w, "E4 huge")
    w = scene(lifetime=14398)
    w.run(H)
    w.clock.sleep(6 * H)
    w.wpa.event()
    w.run(60)
    check("E5: the Kindle sleeps 6 hours, the login is over: it logs in again at once", len(posts(w)) == 2 and w.state().startswith("in ") and w.words()[-2] == "trying", (len(posts(w)), w.words()))
    sane(w, "E5 dead")
    w = scene(lifetime=24 * H)
    w.run(H)
    before = w.state()
    w.clock.sleep(2 * H)
    w.wpa.event()
    w.run(60)
    check("E5: it sleeps 2 hours, the login lives: no new login, the end is the same moment", len(posts(w)) == 1 and w.state() == before, (before, w.state()))
    sane(w, "E5 alive")
    w = scene(lifetime=14400)
    w.clock.offset = 100 - w.clock.m
    w.run(60)
    first = w.state()
    w.clock.jump(1_800_000_000 - 100)
    w.run(2 * login.TICK)
    ends = int(w.state().split()[1])
    check("E6: the clock is wrong at the start and set later: no new login, the end is written again with the right clock",
          first.startswith("in ") and int(first.split()[1]) < 100000 and len(posts(w)) == 1 and count(w, "logout") == 0 and abs(ends - (w.clock.wall() - 2 * login.TICK + 14400 - 60)) < 100, (first, w.state()))
    sane(w, "E6")
    w = scene(lifetime=14400)
    w.run(60)
    before = int(w.state().split()[1])
    w.clock.jump(-H)
    w.wpa.event()
    w.run(60)
    check("E7: the clock is set back: nothing is done again, the end is written again", len(posts(w)) == 1 and int(w.state().split()[1]) == before - H, (before, w.state()))
    sane(w, "E7")
    w = scene()
    w.run(60)
    w.clock.sleep(H)
    w.wpa.state = "DISCONNECTED"
    w.wpa.event("CTRL-EVENT-DISCONNECTED bssid=02:00:00:00:00:01 reason=3")
    w.clock.at(2, lambda: (setattr(w.wpa, "state", "COMPLETED"), setattr(w.wpa, "address", False), w.wpa.event()))
    w.clock.at(14, lambda: setattr(w.wpa, "address", True))
    w.gate.fault("probe", "close", 3)
    w.run(120)
    check("E10: after waking the Wi-Fi needs seconds: no 'no answer' on the screen, and it is logged in again", "noanswer" not in w.words() and w.state().startswith("in ") and "away" in w.words(), w.words())
    sane(w, "E10")

# ---- E, long runs and wake-ups ----
if group("W"):
    w = scene(lifetime=14398, extends=True)
    w.run(3 * DAY)
    ins = [int(x.split()[1]) for x in w.words() if x.startswith("in ")]
    check("E2: the page lengthens the login: three days, one login, no logout", len(posts(w)) == 1 and count(w, "logout") == 0 and 17 <= count(w, "keepalive") - 1 <= 20 and w.state().startswith("in "),
          (len(posts(w)), count(w, "logout"), count(w, "keepalive")))
    check("E2: the end it shows goes on moving", ins == sorted(ins) and ins[-1] - ins[0] > 2 * DAY, ins[:3])
    per_hour = wakes_an_hour(w, 72)
    print("NOTE: logged in and idle for three days: %.1f wake-ups an hour" % per_hour)
    check("E9: logged in and idle: at most 6 wake-ups an hour", per_hour <= 6, per_hour)
    sane(w, "E2")
    w = scene(lifetime=3 * DAY)
    w.run(DAY)
    check("E4: a long login (3 days) is left alone", count(w, "keepalive") == 1 and count(w, "logout") == 0, count(w, "keepalive"))
    sane(w, "E4 long")
    w = scene(lifetime=14398)
    w.run(H)
    asked = len(w.gate.requests)
    w.wpa.ssid = "Elsewhere"
    w.wpa.event()
    w.run(5 * H)
    check("E8: away for five hours: nothing is asked while away", w.state() == "away" and len(w.gate.requests) == asked, w.state())
    per_hour = wakes_an_hour(w, 5)
    print("NOTE: away for five hours: %.1f wake-ups an hour" % per_hour)
    check("E9: away: at most 5 wake-ups an hour", per_hour <= 5, per_hour)
    w.wpa.ssid = "Campus"
    w.wpa.event()
    w.run(60)
    check("E8: back on the Wi-Fi after the end passed: it looks, and logs in", len(posts(w)) == 2 and w.state().startswith("in "), (w.words(), len(posts(w))))
    sane(w, "E8")
    w = scene()
    w.run(60)
    w.wpa.stop()
    w.run(H)
    per_hour = wakes_an_hour(w, 1)
    print("NOTE: no wpa_supplicant for an hour: %.0f wake-ups an hour" % per_hour)
    check("E9: without wpa_supplicant: it looks every 30 s, and that is all", per_hour <= 125 and w.state() == "away", (per_hour, w.state()))
    sane(w, "E9")

# ---- F. no answer, half an answer, too much ----
if group("F"):
    for step in ("probe", "form", "post", "keepalive"):
        for how in ("close", "cut_head", "cut_body", "cut_chunk", "garbage", "nostatus") + (("silent", "no_end_of_head") if step in ("probe", "post") else ()):
            w = scene()
            w.gate.fault(step, how, 1)
            w.run(10 * 60)
            check("F: one answer lost at '%s' (%s): it tries again and is logged in, no refusal" % (step, how),
                  w.state().startswith("in ") and "refused 1" not in w.words() and "unclear" not in w.words() and w.svc.tries == 0, w.words())
            sane(w, "F %s %s" % (step, how))
    w = scene()
    w.gate.fault("probe", "close")
    w.run(H)
    gaps = [b["at"] - a["at"] for a, b in zip(w.gate.requests, w.gate.requests[1:])]
    first_said = next(t for t, line in w.files.history if line == "noanswer") - 1000
    check("F1: no answer: it is not said at the start before 45 s, then the tries get further apart up to 5 minutes", 45 <= first_said <= 50 and gaps == sorted(gaps) and max(gaps) == 300 and len(gaps) < 40,
          (first_said, gaps))
    w.gate.faults.clear()
    w.run(301)
    check("F6: the server comes back: the next try works and 'no answer' goes", w.state().startswith("in "), w.words())
    sane(w, "F1")
    w = scene()
    w.gate.fault("post", "cut_body")
    w.run(H)
    check("F: a password that never gets an answer is never taken for a refusal, and does not count", w.state() == "noanswer" and "refused 1" not in w.words() and w.svc.tries == 0 and 3 < len(posts(w)) < 40,
          (w.words(), len(posts(w))))
    sane(w, "F post")
    for how in ("huge", "endless"):
        w = scene()
        w.gate.fault("probe", how)
        started = time.time()
        w.run(60)
        check("F4: an answer that is far too long (%s) is not read to its end" % how, w.state() == "unclear" and time.time() - started < 5, (w.words(), time.time() - started))
        sane(w, "F4 " + how)
    w = scene()
    w.gate.fault("form", "huge")
    w.run(60)
    check("F4: a form page far too long", w.state() == "unclear" and not posts(w), w.words())
    sane(w, "F4 form")

# ---- G. certificates ----
if group("G"):
    for cert in ("selfsigned", "changed", "expired", "wrongname", "future"):
        w = scene()
        w.gate.cert = cert
        w.run(60)
        check("G: certificate '%s': badcert with its hash, nothing sent" % cert, w.state() == "badcert " + certs.sha(cert) and not [r for r in w.gate.requests if r["tls"]], w.words())
        sane(w, "G " + cert)
        w = scene()
        w.gate.cert = cert
        w.run(60)
        w.save(pin=certs.sha(cert).upper())
        w.poke()
        w.run(60)
        check("G3/G5/G8: certificate '%s': he accepts it (the pin), and it works" % cert, w.state().startswith("in "), w.words())
        sane(w, "G pin " + cert)
    w = scene()
    w.gate.cert = "changed"
    w.save(pin=certs.sha("selfsigned"))
    w.run(60)
    check("G4: the pin is of another certificate: badcert with the new one", w.state() == "badcert " + certs.sha("changed"), w.words())
    sane(w, "G4")
    w = scene()
    w.save(pin=certs.sha("selfsigned"))
    w.run(60)
    check("G7: a valid certificate and an old pin: works", w.state().startswith("in "), w.words())
    sane(w, "G7")
    w = scene()
    w.gate.cert = "selfsigned"
    w.save(pin=certs.sha("selfsigned"))
    w.run(60)
    w.gate.cert = "changed"
    w.run(14000)
    check("G6: the certificate changes in the middle: badcert at the next request", w.state() == "badcert " + certs.sha("changed"), w.words())
    w.gate.cert = "selfsigned"
    w.run(login.TICK)
    check("G6: and when it is the pinned one again, it goes on", w.state().startswith("in "), w.words())
    sane(w, "G6")

# ---- H. the network ----
if group("H"):
    w = scene()
    w.wpa.ssid = "Elsewhere"
    w.run(H)
    check("H1: another Wi-Fi: away, and not one request", w.state() == "away" and not w.gate.requests and not reached, w.words())
    w.wpa.state = "DISCONNECTED"
    w.wpa.event("CTRL-EVENT-DISCONNECTED")
    w.run(60)
    check("H1: not connected: away", w.state() == "away" and not w.gate.requests)
    sane(w, "H1")
    w = scene()
    w.wpa.stop()
    w.run(100)
    check("H2: no wpa_supplicant: away", w.state() == "away")
    w.wpa = login_wpa = type(w.wpa)(w.wpa.path)
    w.run(40)
    check("H2: it appears: attached and logged in within 30 s", w.state().startswith("in "), w.words())
    sane(w, "H2")
    for conf_ssid, shown in (('Caf\\xc3\\xa9 \\"Net\\"', 'Caf\\xc3\\xa9 \\"Net\\"'), ("Abc", "\\x41bc"), ("Tab\\tName", "Tab\\tName"), ("Back\\\\slash", "Back\\\\slash")):
        w = scene()
        w.save(ssid=conf_ssid)
        w.wpa.ssid = shown
        w.run(60)
        check("H3: the name %s is the same as %s" % (conf_ssid, shown), w.state().startswith("in "), w.words())
        sane(w, "H3")
    w = scene()
    w.wpa.ssid = "Abd"
    w.save(ssid="Abc")
    w.run(60)
    check("H3: a different name is away", w.state() == "away" and not w.gate.requests)
    sane(w, "H3 away")
    w = scene()
    w.wpa.address = False
    w.clock.at(20, lambda: setattr(w.wpa, "address", True))
    w.run(60)
    check("H4: joined, no address yet: it waits, says nothing wrong, and goes on when the address comes", w.state().startswith("in ") and "noanswer" not in w.words(), w.words())
    sane(w, "H4")
    w = scene()
    w.wpa.address = False
    w.run(5 * 60)
    check("H4: and when no address ever comes, it says so after the first minute", w.state() == "noanswer" and not w.gate.requests, w.words())
    sane(w, "H4 never")
    w = scene()
    w.gate.hooks["form"] = lambda: setattr(w.wpa, "ssid", "Elsewhere")
    w.run(60)
    check("H6: the network changes after the form was read: the password is not sent", not posts(w) and w.state() == "away", w.words())
    sane(w, "H6")
    w = scene()
    w.gate.hooks["form"] = lambda: setattr(w.wpa, "address", False)
    w.run(60)
    check("H6: the address is lost after the form was read: the password is not sent", not posts(w), w.words())
    sane(w, "H6 address")
    w = scene()
    w.run(60)
    w.wpa.restart()
    w.run(login.TICK + 60)
    w.wpa.ssid = "Elsewhere"
    w.wpa.event("CTRL-EVENT-DISCONNECTED")
    w.run(10)
    check("H8: wpa_supplicant is started again: attached again at the next look, and events arrive", w.state() == "away", w.words())
    sane(w, "H8")
    w = scene()
    w.run(60)
    seen = len(w.gate.requests)
    for _ in range(100):
        w.wpa.event("CTRL-EVENT-SCAN-RESULTS")
        w.wpa.event("CTRL-EVENT-SIGNAL-CHANGE above=1 signal=-60 noise=-90 txrate=72200")
        w.run(1)
    check("H9: noise from wpa_supplicant changes nothing and asks nothing", len(w.gate.requests) == seen and w.state().startswith("in "))
    sane(w, "H9")
    link_wait = login.link.WAIT
    login.link.WAIT = 0.2
    for mode in ("garbage", "silent"):
        w = scene()
        w.wpa.mode = mode
        w.run(60)
        check("H10: wpa_supplicant answers with %s: not connected" % mode, w.state() == "away" and not w.gate.requests, w.words())
        sane(w, "H10 " + mode)
    login.link.WAIT = link_wait

# ---- I. the settings ----
if group("I"):
    for what, content in (("missing", None), ("not JSON", b"{oops"), ("a list", b"[]"), ("null", b"null"), ("off", b'{"on": false, "ssid": "Campus"}'), ("on as a word", b'{"on": "yes"}'),
                          ("a name that is a number", b'{"on": true, "ssid": "Campus", "user": 5, "password": "x", "host": "localhost"}'), ("not UTF-8", b'{"on": true, "ssid": "\xff"}'),
                          ("far too long", b'{"on": true, "user": "' + b"x" * 5000 + b'"}'), ("nested", b"[" * 3000 + b"]" * 3000)):
        w = scene()
        if content is None:
            os.unlink(w.config)
        else:
            open(w.config, "wb").write(content)
        alive = w.run(60)
        check("I1: settings %s: off, and the service ends" % what, not alive and w.state() == "off" and not w.gate.requests, (alive, w.state()))
        sane(w, "I1")
    w = scene()
    w.run(60)
    asked = len(w.gate.requests)
    w.save(on=False)
    w.poke()
    alive = w.run(10)
    check("I2: switched off in the middle (the app pokes the service): off at once, nothing more asked", not alive and w.state() == "off" and len(w.gate.requests) == asked)
    sane(w, "I2")
    w = scene()
    w.run(60)
    w.save(on=False)
    alive = w.run(login.TICK + 10)
    check("I2: and when nobody pokes it, at its next look", not alive and w.state() == "off")
    sane(w, "I2 no poke")
    w = scene()
    w.run(60)
    w.save(host="127.0.0.1")
    w.poke()
    w.run(10)
    check("I4: the server changes: the old login is forgotten", w.svc.session is None and w.state() == "online", w.words())
    sane(w, "I4")
    w = scene()
    w.gate.password = "changed"
    w.gate.hooks["form"] = lambda: w.save(password="changed")
    w.run(60)
    check("I5: the settings change between the form and the password: the old password is never sent", [r["body"] for r in posts(w) if "pa55" in r["body"]] == [] and w.state().startswith("in ") and len(posts(w)) == 1,
          (w.words(), len(posts(w))))
    sane(w, "I5")

# ---- J. the process's files ----
if group("J"):
    w = scene()
    os.mkdir(w.state_path)
    w.run(60)
    check("J2: the state file cannot be written: it works on, and logs why", len(posts(w)) == 1 and "can't be written" in w.log() and w.svc.session is not None, w.log())
    w.end()
    w = scene()
    open(w.state_path, "wb").write(b"\xff\xfe\x00 junk")
    open(w.state_path + ".tmp", "wb").write(b"half of a state that was be")
    w.run(60)
    check("J3: garbage in the state file and a .tmp left by a power loss: ignored", w.state().startswith("in ") and len(posts(w)) == 1, w.words())
    sane(w, "J3")
    w = scene()
    w.svc.probe = lambda: (_ for _ in ()).throw(RuntimeError(w.gate.password))
    w.run(60)
    check("J5: an unexpected fault is in the log by its name only, and the service lives on", "error RuntimeError" in w.log() and w.gate.password not in w.log() and w.alive, w.log())
    del w.svc.probe
    w.run(100)
    check("J5: and it works again afterwards", w.state().startswith("in "), w.words())
    sane(w, "J5", faults=True)
    w = scene()
    w.svc.work = lambda: setattr(w.svc, "due", w.clock.mono())      # a fault that asks for the next pass at once, for ever
    w.run(30)
    check("J10: whatever goes wrong inside, it never runs faster than once a second", len(w.clock.wakes) <= 31, len(w.clock.wakes))
    w.end()
    w = scene()
    f = login.Files(w.config, w.state_path, w.dir + "/long.log", w.clock)
    for i in range(3000):
        f.log("line number %d with some more words to fill the line" % i)
        f.log("line number %d with some more words to fill the line" % i)
    log = open(f.log_path).read()
    f.put(w.dir + "/whole", "old")
    real_replace = os.replace
    os.replace = lambda *a: (_ for _ in ()).throw(OSError("the power is gone"))
    done = f.put(w.dir + "/whole", "new")
    os.replace = real_replace
    check("J3: a write that does not finish leaves the old file as it was", not done and open(w.dir + "/whole").read() == "old", open(w.dir + "/whole").read())
    check("J4: the log stays under 66 KB, keeps the newer lines, starts at a line, and a line twice is written once", len(log) <= 66000 and "line number 2999" in log and "line number 0 " not in log
          and log.startswith("20") and log.count("line number 2999 ") == 1, (len(log), log[:30]))
    w.end()

sys.exit(0 if check.finish() else 1)
