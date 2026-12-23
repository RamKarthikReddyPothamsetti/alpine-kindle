"""What page.py makes of an answer: redirects, scripts, forms, keepalive pages, refusals, and rubbish. No network. Ends with "N checks, M failed"."""
import os
import sys

sys.path.insert(0, os.environ.get("LOGIN_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import net  # noqa: E402
import page  # noqa: E402
from world import Checks  # noqa: E402

check = Checks()
URL = "https://gate.example.net:8090/fgtauth?abc"


def read(body="", status=200, location="", url=URL):
    return page.Page(net.Reply(url, status, location, body.encode() if isinstance(body, str) else body))


def go(**k):
    return read(**k).go


for status in (301, 302, 303, 307, 308):
    check("A: redirect %d with an absolute Location" % status, go(status=status, location="https://gate.example.net:8090/fgtauth?x1") == "https://gate.example.net:8090/fgtauth?x1")
check("A5: a relative Location is made absolute from the page that sent it", go(status=302, location="/fgtauth?x1") == "https://gate.example.net:8090/fgtauth?x1")
check("A5: relative without a slash", go(status=302, location="next?x", url="http://probe.example.net/a/b") == "http://probe.example.net/a/next?x")
check("A13: an empty Location is no hint", read(status=302, location="  ").kind == "other")
check("A13: a very long Location is no hint", read(status=302, location="https://gate.example.net/" + "a" * 3000).kind == "other")
check("A13: a broken address is no hint", read(status=302, location="https://[::1/x").go is None)
for what, body in (("window.location", '<script>window.location="https://g.example.net/x?1";</script>'), ("location.href with single quotes", "<script>location.href='https://g.example.net/x?1'</script>"),
                   ("location.replace", '<script>location.replace( "https://g.example.net/x?1" );</script>'), ("document.location", '<script>document.location = "https://g.example.net/x?1"</script>'),
                   ("escaped slashes", '<script>window.location = "https:\\/\\/g.example.net\\/x?1";</script>'), ("top.location.href", '<script>top.location.href="https://g.example.net/x?1"</script>'),
                   ("meta refresh", '<meta http-equiv="refresh" content="0; url=https://g.example.net/x?1">'), ("META in capitals", '<META HTTP-EQUIV="REFRESH" CONTENT="0;URL=https://g.example.net/x?1">'),
                   ("meta with quotes in the address", "<meta http-equiv=refresh content=\"0;url='https://g.example.net/x?1'\">")):
    check("A: " + what, go(body="<html>" + body + "</html>") == "https://g.example.net/x?1", go(body=body))
check("A: a meta refresh without an address goes nowhere", read('<meta http-equiv="refresh" content="5">').go is None)
check("A: a script that only compares is no hint", read('<script>if (location.href == "https://g.example.net/x") {}</script>').go is None)
check("A: a script that builds the address is no hint", read('<script>location.href = base + "/x";</script>').go is None)
check("A: a page that sends us to itself is not a way on", read('<script>window.location="%s"</script>' % URL).kind != "go")
check("A8: plain words are no hint", read("Welcome to the hotel").kind == "other")
check("A14: 204 is online", read(status=204).online and read("<html>Success</html>").online and not read("Welcome").online)
check("A14: a redirect is not online", not read(status=302, location="/x").online)

FORM = '<form action="%s" method="%s"><input type="hidden" name="4Tredir" value="/"><input type="hidden" name="magic" value="m1"><input type="text" name="%s"><input type="password" name="%s"></form>'
f = read(FORM % ("/", "post", "username", "password"))
check("B1: the form of the real page", f.kind == "form" and f.form.action == "https://gate.example.net:8090/" and f.form.method == "post")
check("B1: what is sent", f.form.fill("me", "pw") == [("4Tredir", "/"), ("magic", "m1"), ("username", "me"), ("password", "pw")])
for action, want in (("login", "https://gate.example.net:8090/login"), ("/", "https://gate.example.net:8090/"), ("?x=1", "https://gate.example.net:8090/fgtauth?x=1"), ("", URL),
                     ("https://other.example.net/x", "https://other.example.net/x"), ("//other.example.net/x", "https://other.example.net/x"), ("http://gate.example.net/x", "http://gate.example.net/x")):
    check("B4: action %r" % action, read(FORM % (action, "post", "u", "p")).form.action == want, read(FORM % (action, "post", "u", "p")).form.action)
check("B6: method is read in any case, and a missing one is GET", read(FORM % ("/", "POST", "u", "p")).form.method == "post" and read(FORM.replace(' method="%s"', "") % ("/", "u", "p")).form.method == "get")
other = read('<form action="/" method="post"><input type="text" name="domain" value="corp"><input type="text" name="login"><input type="password" name="passwd"><input type="text" name="captcha"></form>')
check("B2: the text field next to the password field is the name, the others stay as they are", other.form.fill("me", "pw") == [("domain", "corp"), ("login", "me"), ("passwd", "pw"), ("captcha", "")])
check("B2: a text field after the password field when there is none before", read('<form method=post><input type=password name=p><input name=u></form>').form.fill("me", "pw") == [("p", "pw"), ("u", "me")])
check("B2: a password and no name field", read('<form method=post><input type=password name=pin></form>').form.fill("me", "pw") == [("pin", "pw")])
check("B2: email and tel fields count as text", read('<form method=post><input type=email name=mail><input type=password name=p></form>').form.fill("me", "pw") == [("mail", "me"), ("p", "pw")])
check("B3: a hidden field without a value, with quotes and entities", read('<form method=post><input type=hidden name=a><input type=hidden name=b value="x&amp;y=&quot;z&quot;"><input name=u><input type=password name=p></form>')
      .form.fill("me", "pw") == [("a", ""), ("b", 'x&y="z"'), ("u", "me"), ("p", "pw")])
check("B8: the form with the password, not the first form", read('<form action="/guest" method=post><input type=submit></form>' + FORM % ("/real", "post", "u", "p")).form.action.endswith("/real"))
check("B7: no form", read("<html>Login by phone</html>").form is None and read("<html>Login by phone</html>").kind == "other")
check("B7: a form without a password field", read('<form method=post><input name=u></form>').form is None)
check("B9: capitals, single quotes, no quotes, comments, and a form never closed", read("<!-- x --><FORM ACTION='/in' METHOD=POST><INPUT TYPE=HIDDEN NAME=m VALUE=7><INPUT NAME=u><INPUT TYPE=PASSWORD NAME=p>")
      .form.fill("me", "pw") == [("m", "7"), ("u", "me"), ("p", "pw")])
check("B12: a ticked box is sent, an unticked one is not", read('<form method=post><input type=checkbox name=a checked><input type=checkbox name=b><input type=radio name=c value=2 checked><input name=u><input type=password name=p></form>')
      .form.fill("me", "pw") == [("a", "on"), ("c", "2"), ("u", "me"), ("p", "pw")])
check("B: an input without a name is not sent", read('<form method=post><input type=text><input type=password name=p></form>').form.fill("me", "pw") == [("p", "pw")])
check("B: a form in a script or a comment is no form", read('<script>var x = "<form><input type=password name=p></form>";</script><!-- <form><input type=password name=q></form> -->').form is None)

K = '<html><head><title>Authentication Keepalive</title></head><body><h1>Authentication refresh in 14398 seconds</h1><a href="/logout?abc123">Logout</a></body></html>'
k = read(K, url="https://gate.example.net:8090/keepalive?abc123")
check("C1: the keepalive page: its logout link and its number", k.kind == "keepalive" and k.logout == "https://gate.example.net:8090/logout?abc123" and k.seconds == 14398)
check("C11: a logout link by its words, and without a number", read('<a href="javascript:out()">Log out</a>').kind == "keepalive" and read('<a href="/x">Sign out now</a>').seconds is None)
check("C: the number in a script", read('<a href="/logout?1">x</a><script>var t = "Authentication refresh in 120 seconds";</script>').seconds == 120)
check("C: a logout that is a button with a script", read('<h1>Refresh in 90 seconds</h1><input type=button value=Out onclick="location=\'/logout?q1\'">', url="https://g.example.net/keepalive?q1").logout == "https://g.example.net/logout?q1")
check("C: a login form that mentions logout is still a form", read(FORM % ("/", "post", "u", "p") + '<script>var out = "/logout";</script>').kind == "form")
check("C: a page that reloads itself is still a keepalive page", read(K + '<script>setTimeout(function(){window.location="%s"}, 1000)</script>' % URL).kind == "keepalive")
check("C: the first number in seconds counts, other numbers do not", read('<p>Code 77. Refresh in 300 seconds, not 5 minutes.</p><a href=/logout>out</a>').seconds == 300)
check("C: an absurd number does not break", read("<p>99999999999999999999999 seconds</p>").seconds is None or read("<p>99999999999999999999999 seconds</p>").seconds > 0)
for words in ("Authentication failed. Please try again.", "Invalid user name or password", "Login incorrect", "Access denied", "The password is wrong"):
    check("C4: refusal words: " + words, read("<p>%s</p>" % words).kind == "refused")
check("C4: 401 and 403 are refusals", read("", status=401).kind == "refused" and read("", status=403).kind == "refused")
check("C: other errors are nothing", read("<p>Server error</p>", status=500).kind == "other" and read(FORM % ("/", "post", "u", "p"), status=500).form is None)
for what, body in (("nothing", ""), ("binary", bytes(range(256)) * 50), ("an unclosed tag", "<a href='x"), ("only a start", "<"), ("deep", "<div>" * 3000), ("a marked section", "<![if x]><![endif]>"),
                   ("bad entities", "&#99999999999; &#xZZ; &bogus;"), ("UTF-16 text", "<html>x</html>".encode("utf-16")), ("a script that never ends", "<script>if (")):
    try:
        k = read(body)
        check("rubbish does not break the reader: " + what, k.kind in ("other", "refused", "keepalive", "form", "go"))
    except Exception as e:
        check("rubbish does not break the reader: " + what, False, repr(e))
check("a big page is read in a fair time", len(read("<p>" + "x" * 190000 + "</p>" + FORM % ("/", "post", "u", "p")).form.inputs) == 4)
sys.exit(0 if check.finish() else 1)
