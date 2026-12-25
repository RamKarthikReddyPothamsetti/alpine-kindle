"""The computer's side of "Ask": answer.py as line.py starts it, with a stand-in for `claude` (claude.py), and the talks. test_ask.py FOLDER; prints "N checks, M failed" last."""
import json, os, shutil, signal, struct, subprocess, sys, time, zlib
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); ASK = os.path.dirname(HERE); sys.path[:0] = [ASK, ASK + "/../../line"]
import keep, light, talks as kept
top = sys.argv[1]; shutil.rmtree(top, ignore_errors=True); os.makedirs(top)
checks = failed = 0
def check(what, ok):
    global checks, failed
    checks += 1; failed += not ok; print(("ok      " if ok else "FAILED: ") + what)
def png(w, h): c = lambda n, d: struct.pack(">I", len(d)) + n + d + struct.pack(">I", zlib.crc32(n + d)); return b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + c(b"IDAT", zlib.compress(os.urandom((w + 1) * h))) + c(b"IEND", b"")
folder, asks = top + "/talks", top + "/asks"; talks = kept.Talks(folder)
def begin(number, **more):
    d = asks + "/%016x.d" % number; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    for k, v in more.items(): open(d + "/" + k, "wb").write(v if isinstance(v, bytes) else v.encode())
    return subprocess.Popen([sys.executable, ASK + "/answer.py"], cwd=d, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=open(top + "/err", "a"), env=dict(os.environ, HOME=top, ASK_TALKS=folder, ASK_CLAUDE=HERE + "/claude.py", ASK_WAIT="1.5", SECRET="x"))
def ask(number, **more): p = begin(number, **more); return p.communicate(timeout=20)[0].decode(), p.returncode
def log(): return [json.loads(l) for l in open(top + "/claude.log")]
def alive(pid):
    try: os.kill(pid, 0); return True
    except OSError: return False
GOOD = "# A short answer\n\nIt means this, and:\n\n- bread\n- butter"

picture = png(400, 700)        # larger than a pipe takes at once
out, code = ask(1, talk="aa11", question="Explain", passage="the passage", around="words before the passage and words after", source="A book, page 3", picture=picture)
check("the answer, without the marks of Markdown: %r" % out, out == GOOD and code == 0)
l = log()[0]; import base64
check("Claude got the picture whole", len(l["pictures"]) == 1 and base64.b64decode(l["pictures"][0]) == picture)
check("and the passage, what is around it and the source", all(w in l["text"] for w in ("<passage>\nthe passage\n</passage>", "<page>\nwords before", "I am reading: A book, page 3")) and "Me: Explain the passage in plain words" in l["text"])
one = lambda w: l["args"].count(w) == 1 and l["args"][l["args"].index(w) + 1]
check("it may search the web and nothing else; no settings, no memory", one("--tools") == "WebSearch" and one("--allowedTools") == "WebSearch" and one("--permission-mode") == "dontAsk" and not any("bypass" in a or "dangerously" in a for a in l["args"]) and "--strict-mcp-config" in l["args"] and l["args"][l["args"].index("--setting-sources") + 1] == "" and "--no-session-persistence" in l["args"])
check("nothing of our own world, and an empty folder: %s" % l["env"], "SECRET" not in l["env"] and "ASK_TALKS" not in l["env"] and l["cwd"] == [])
t = json.load(open(folder + "/aa11.json"))
check("the talk is kept as v1.0 reads it", t["title"] == "Explain: the passage" and [(n["who"], n["text"]) for n in t["turns"]] == [("me", "Explain"), ("ai", GOOD)] and oct(os.stat(folder + "/aa11.json").st_mode)[-3:] == "600")
found = ask(77, talk="se77", question="Please search"); at77 = json.load(open(folder + "/se77.json"))["turns"][-1]["text"]
check("a search: a sign in what goes out, a paragraph of its own behind it: %r" % found[0], found == ("Let me look.\n\x16\nIt is 7.4, says LWN.", 0)); check("and no sign of it in the talk: %r" % at77, at77 == "Let me look.\n\nIt is 7.4, says LWN.")
n = len(log()); check("the same question again is not asked again", ask(1, talk="aa11", question="Explain", passage="the passage") == (GOOD, 0) and len(log()) == n and len(talks.load("aa11")["turns"]) == 2)
ask(2, talk="aa11", question="And then?"); l = log()[-1]
check("the next question carries the talk, the page and the picture", "AI: # A short answer" in l["text"] and "words before" in l["text"] and l["text"].endswith("Me: And then?") and len(l["pictures"]) == 1)
json.dump({"id": "old1", "title": "From v1.0", "when": 1700000000, "turns": [{"who": "me", "text": "Hello"}, {"who": "ai", "text": "Hi."}]}, open(folder + "/old1.json", "w"))
ask(3, talk="old1", question="More"); t = talks.load("old1"); check("a talk of v1.0 goes on", [x["text"] for x in t["turns"]] == ["Hello", "Hi.", "More", GOOD] and t["title"] == "From v1.0")
for act, why, had in (("limit", "Claude's limit is used up for now.", ""), ("crash", "The Claude program ended before it had answered.", "The beginning."), ("silent", "Claude didn't answer in time.", "")):
    out, code = ask(10 + len(act), talk="tt" + act, question="Be " + act); t = talks.load("tt" + act)["turns"]
    check("%s: %r" % (act, out), out == had + "\x15" + why and code == 0 and t[0]["why"] == why and [x["text"] for x in t[1:]] == ([had] if had else []))
check("an answer that comes in one piece", ask(20, talk="one", question="Say nothing")[0] == "Only at the end.")
p = begin(21, talk="slow", question="Be slow"); first = p.stdout.read(6); time.sleep(.6); child = log()[-1]["pid"]; p.send_signal(signal.SIGTERM); rest = p.stdout.read().decode()
check("Stop: what came so far is kept, %r" % rest[-20:], first == b"word0 " and rest.endswith("\x15Stopped.") and p.wait(3) == 0 and "word2" in talks.load("slow")["turns"][1]["text"] and not alive(child))
p = begin(31, talk="off", question="Be slow"); p.stdout.read(6); p.send_signal(signal.SIGTERM); p.communicate(); before = talks.load("off")["turns"]; p = begin(31, talk="off", question="Be slow"); p.stdout.read(6); turns = talks.load("off")["turns"]; p.send_signal(signal.SIGTERM); p.communicate()
check("the computer was shut down in the middle: asked again, and the half answer is gone", len(before) == 2 and before[0]["why"] == "Stopped." and [t["who"] for t in turns] == ["me", "ai"][:len(turns)] and (len(turns) == 1 or turns[1] != before[1]))
p = begin(22, talk="kill", question="Be slow"); p.stdout.read(6); child = log()[-1]["pid"]; p.kill(); p.wait(); p.stdout.close(); time.sleep(.8); check("killed: Claude doesn't stay behind", not alive(child))
out, code = ask(23, talk="../x", question="Hello"); check("a name that is a path makes no file there", code == 0 and not os.path.exists(top + "/x.json"))
open(folder + "/bad.json", "w").write("{no"); check("a broken talk is not written over", ask(24, talk="bad", question="Hello")[1] != 0 and open(folder + "/bad.json").read() == "{no")

def parts(b):
    out, at = [], 0
    while at < len(b): e = b.index(b"\n", at); name, n = b[at:e].split(); out.append((name.decode(), b[e + 1:e + 1 + int(n)].decode())); at = e + 1 + int(n)
    return out
rows = talks.hear(kept.TALKS, b"")[1].decode().split("\n"); check("the list: newest first, no broken one", len(rows) > 5 and not any(r.startswith("bad\t") for r in rows) and [int(r.split("\t")[1]) for r in rows if r] == sorted((int(r.split("\t")[1]) for r in rows if r), reverse=True))
type, b = talks.hear(kept.TALK, b"aa11", "%016x" % 2); got = parts(b)
check("a talk in parts: %s" % [n for n, _ in got], type == kept.TALK and [n for n, _ in got] == ["talk", "title", "asking", "ask", "source", "passage", "me", "ai", "ask", "me", "ai"])
check("one that isn't there", parts(talks.hear(kept.TALK, b"zz")[1]) == [("talk", "zz")]); check("a path is no talk", talks.hear(kept.TALK, b"../talks/aa11") is None and talks.hear(kept.REMOVE, b"../aa11")[0] == kept.TALKS)
talks.hear(kept.REMOVE, b"aa11"); check("removed: it lies in gone, picture and all", sorted(os.listdir(folder + "/gone")) == ["aa11.json", "aa11.png"] and not talks.load("aa11"))
talks.answer("aa11", "%016x" % 2, "late", ""); check("an answer that comes later doesn't bring it back", not talks.load("aa11"))
json.dump({"id": "aa11", "title": "Another", "when": 1, "turns": []}, open(folder + "/aa11.json", "w")); talks.hear(kept.REMOVE, b"aa11"); check("another one of that name: both are kept", "aa11.2.json" in os.listdir(folder + "/gone"))
talks.hear(kept.BRING, b"aa11"); check("Undo brings the last one back", talks.load("aa11")["title"] == "Another")
big = {"id": "big", "title": "Big", "when": 5, "turns": [{"who": "ai", "text": "ä" * 30000} for _ in range(60)]}; talks.save(big); check("a very long talk: its end", len(talks.show("big", "")) < 210000)
# Markdown: what Claude writes, whole, letter by letter and in pieces of 7; what has gone out is never taken back
# renamed, long, taken over
kept_when = talks.load("one")["when"]; rows = talks.hear(kept.RENAME, "one\tA new\tname\n".encode())[1].decode(); check("Rename: the list has the new name, in one line", "\tA new name\n" in rows and talks.load("one")["when"] == kept_when)
talks.hear(kept.RENAME, b"one\t  "); talks.hear(kept.RENAME, b"../one\tx"); talks.hear(kept.RENAME, b"nobody\tx"); check("no name, a path, nobody: nothing happens", talks.load("one")["title"] == "A new name" and not talks.load("nobody"))
huge = {"id": "huge", "title": "Huge", "when": 6, "turns": [{"who": "me", "text": "Go"}, {"who": "ai", "text": "x" * 250000}]}; talks.save(huge); got = parts(talks.show("huge", "")); check("one answer that is longer than all is still shown, and what was left out is counted", dict(got)["left"] == "1" and len(dict(got)["ai"]) == 250000)
check("nothing left out: not said", "left" not in dict(parts(talks.show("one", ""))))
old = top + "/old"; os.makedirs(old + "/gone")
for i in range(300): json.dump({"id": "o%03d" % i, "title": "Old %d" % i, "when": 1000 + i, "turns": [{"who": "me", "text": "Hello"}, {"who": "ai", "text": "Hi."}]}, open(old + "/o%03d.json" % i, "w"))
for name, text in (("broken", "{no"), ("empty", ""), ("shape", '{"title": 5}'), ("a b", "{}")): open(old + "/%s.json" % name, "w").write(text)
before = {n: open(old + "/" + n, "rb").read() for n in os.listdir(old) if n != "gone"}; os.environ.pop("LINE_TALKS", 0); import io, contextlib; said = io.StringIO()
with contextlib.redirect_stdout(said): mine = kept.at_home(top + "/state", old)
check("the old talks are copied, the bad ones counted: %r" % said.getvalue(), said.getvalue() == "talks: 300 copied from the old folder, 4 could not be read\n" and mine.list().count(b"\n") == 300 and mine.folder == top + "/state/talks")
check("the newest first, all 300", mine.list().startswith(b"o299\t1299\tOld 299\n") and mine.list().endswith(b"o000\t1000\tOld 0\n"))
mine.hear(kept.REMOVE, b"o299"); mine.ask("o298", "f" * 16, "More", {}); json.dump(huge, open(old + "/huge.json", "w")); again = io.StringIO()
with contextlib.redirect_stdout(again): mine = kept.at_home(top + "/state", old)
os.unlink(old + "/huge.json"); check("only once: what he removed stays removed", again.getvalue() == "" and not mine.load("o299") and not mine.load("huge") and len(mine.load("o298")["turns"]) == 3)
check("the old folder is never written to", before == {n: open(old + "/" + n, "rb").read() for n in os.listdir(old) if n != "gone"})
check("no old folder: nothing is said, and it is not made", kept.Talks(top + "/fresh").take_over(top + "/nowhere") is None and not os.path.exists(top + "/nowhere"))
for a, b in (("**bold** and `code`", "bold and code"), ("***both*** and ~~gone~~ and __so__", "both and gone and so"), ("**bold *and* more**", "bold and more"), ("### Head ##\n> quoted", "# Head\nquoted"),
             ("| a | b |\n|---|:-:|\n| **1** | 2 \\| 3 |", "a  b\n1  2 | 3"), ("```py\nx = a*b*c # **no**\n\n  y\n```\nafter", "    x = a*b*c # **no**\n\n      y\nafter"), ("~~~\n```\n~~~", "    ```"),
             ("[a link](http://x.y/(z)) &amp; more", "a link & more"), ("![a **picture**](x.png) see [1][ref]\n[ref]: http://x.y", "a picture see 1"), ("<https://x.y> or a<br>b <b>c</b>", "https://x.y or a b c"),
             ("2 * 3 * 4 = 24, 2*3*4 too", "2 * 3 * 4 = 24, 2*3*4 too"), ("snake_case_name and _so_", "snake_case_name and so"), ("a < b && b > c, AT&T", "a < b && b > c, AT&T"), ("lone [bracket and ` tick and ** stars", "lone [bracket and ` tick and ** stars"),
             ("- one\n  - two\n* three\n+ four", "- one\n  - two\n- three\n- four"), ("1. one\n2) two", "1. one\n2. two"), ("Title\n=====\ntext\n\n---\nend", "Title\ntext\n\nend"), ("1997 was good", "1997 was good"), ("#tag, not a head", "#tag, not a head"),
             ("\\*not\\* so", "*not* so"), ("Gr\u00fc\u00dfe, \u4f60\u597d **\u597d**", "Gr\u00fc\u00dfe, \u4f60\u597d \u597d"), ("a\x15b\r\nc", "ab\nc"), ("", ""), ("\n\n", "\n"), ("never closed **bold\n```\ncode", "never closed **bold\n    code")):
    got = []
    for size in (len(a) or 1, 1, 7): one = light.Light(); got.append("".join(one.feed(a[i:i + size]) for i in range(0, len(a), size)) + one.finish())
    check("Markdown %r: %r" % (a, got[0] if len(set(got)) == 1 else got), got == [b] * 3)
one = light.Light(); check("words go out while the line is written", one.feed("The ferry came, and **Orla") == "The ferry came, and" and one.feed("** rowed.\n") == " Orla rowed.")
import random; random.seed(7); bad = 0
for _ in range(3000): # anything at all: no error, and the same in any pieces
    a = "".join(random.choice(["a", "b ", " ", "\n", "*", "**", "_", "`", "```", "~~", "[", "](", ")", "<", ">", "&amp;", "|", "#", "- ", "1. ", "\\", "!", "---"]) for _ in range(random.randrange(30)))
    one = light.Light(); whole = one.feed(a) + one.finish(); one = light.Light(); at, out = 0, ""
    while at < len(a): n = random.randrange(1, 6); out += one.feed(a[at:at + n]); at += n
    if out + one.finish() != whole: bad += 1; print(repr(a), repr(whole), repr(out))
check("3000 wild texts are the same in any pieces", not bad)
print("%d checks, %d failed" % (checks, failed)); sys.exit(failed > 0)
