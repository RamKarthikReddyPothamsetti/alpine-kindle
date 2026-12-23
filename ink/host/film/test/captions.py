"""The captions of a film: asked for up to three times, and the last 40 films' captions kept. A made-up curl answers as planned. Ends with "N checks, M failed"."""
import json, os, random, shutil, stat, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
CURL = tempfile.mkdtemp(prefix="small-curl-"); STATE = tempfile.mkdtemp(prefix="small-state-")
os.environ.update(FILM_STATE=STATE, PATH=CURL + os.pathsep + os.environ["PATH"])
import source, system
from loop import Loop
checks = failed = 0
def check(what, good):
    global checks, failed
    checks += 1; failed += not good
    if not good: print("FAILED: " + what)

# The made-up curl: its n-th call does what the n-th word of the plan says: "ok" gives the captions (the file `words`), "fail" ends with an error, "page" gives an error page with code 0.
PLAN, COUNT, WORDS = CURL + "/plan", CURL + "/count", CURL + "/words"
with open(CURL + "/curl", "w") as f:
    f.write('#!/bin/sh\nn=$(cat "%s" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "%s"\nw=$(sed -n "${n}p" "%s")\ncase "$w" in ok) cat "%s";; page) echo "<html>Too many requests</html>";; *) exit 22;; esac\n' % (COUNT, COUNT, PLAN, WORDS))
os.chmod(CURL + "/curl", 0o755)
open(PLAN, "w").write("ok\n"); open(WORDS, "w").close(); subprocess.run([CURL + "/curl"], capture_output=True)   # its first start takes seconds on a Mac: a new program is looked at
source.CAPTION_TRIES = (0, .3, .7)          # the same steps as 0, 12 and 40 seconds, only quicker

def film(id, site="Site"): return {"extractor_key": site, "id": id, "subtitles": {"en": [{"ext": "vtt", "url": "https://example.test/%s.vtt" % id}]}}
def calls(): return int(open(COUNT).read()) if os.path.exists(COUNT) else 0
def run(d, plan, text="WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello\n", stop_at=None, wait=3.0):
    """Gives what came, how many times it was asked and when."""
    open(PLAN, "w").write("\n".join(plan) + "\n"); open(COUNT, "w").write("0"); open(WORDS, "w", encoding="utf-8").write(text)
    loop, got, begin = Loop(), [], time.monotonic()
    job = source.site_texts(loop, d, lambda t: got.append((t, time.monotonic() - begin)))
    end = begin + (stop_at if stop_at is not None else wait)
    while time.monotonic() < end and not got: loop.turn(.05)
    if stop_at is not None: job and job.stop(); [loop.turn(.05) for _ in range(12)]
    return got, calls()
def kept(): return [k for k, t in source._kept()]

text = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nZwei & drei: \u00e4\u00f6 \u6c49\n"
got, n = run(film("a1"), ["ok"], text); check("it is asked once and the words come whole", n == 1 and got and got[0][0] == text)
got, n = run(film("a1"), ["fail"], text); check("kept ones come at once, nobody is asked", n == 0 and got and got[0][0] == text and got[0][1] < .05)
got, n = run(film("b1"), ["fail", "ok"]); check("the second try gets them", n == 2 and got and got[0][0].startswith("WEBVTT") and .25 < got[0][1] < 1)
got, n = run(film("b2"), ["fail", "page", "ok"]); check("an error page counts as nothing; the third gets them", n == 3 and got and got[0][0].startswith("WEBVTT") and got[0][1] > .6)
got, n = run(film("b3"), ["fail", "fail", "fail", "ok"]); check("after three tries it gives up: the words are empty, once", n == 3 and got == [("", got[0][1])] and "b3" not in "".join(kept()))
got, n = run(film("b4"), ["page", "page", "page"]); check("pages that are not captions are not kept", n == 3 and got[0][0] == "" and not any(k.endswith(":b4") for k in kept()))
d = film("c1"); d["subtitles"] = {}; got, n = run(d, ["ok"]); check("a film without captions is not asked at all", n == 0 and got and got[0][0] == "")
d = film("c2"); del d["id"]; got, n = run(d, ["ok"]); check("no number from the site: it works, and nothing is kept", n == 1 and got and got[0][0] and not any("c2" in k for k in kept()))
got, n = run(film("d1"), ["fail", "ok"], stop_at=.1); check("stopped, it asks no more", not got and n == 1 and calls() == 1)
# the last 40
shutil.rmtree(STATE); os.makedirs(STATE); r = random.Random()
ids = ["f%d_%d" % (i, r.randrange(10**6)) for i in range(55)]
for i in ids: run(film(i), ["ok"], "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n%s\n" % i)
check("the last 40 are kept, the oldest go", kept() == ["Site:" + i for i in ids[-40:]])
got, n = run(film(ids[5]), ["fail"]); check("one that is no longer kept is asked for again", n == 3 and got[0][0] == "")
got, n = run(film(ids[-40]), ["fail"]); check("the oldest that is kept comes from the disk", n == 0 and ids[-40] in got[0][0]); check("and is now the newest", kept()[-1] == "Site:" + ids[-40] and len(kept()) == 40)
source.CAPTIONS_ROOM = 1000                 # letters in all
for i in range(9): run(film("big%d" % i), ["ok"], "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n" + "x" * r.randrange(100, 400))
got = source._kept(); check("they never take more room than they may, the newest stay", 1 < len(got) < 9 and sum(len(t) for _, t in got) <= 1000 and got[-1][0] == "Site:big8")
got, n = run(film("huge"), ["ok"], "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n" + "x" * 5000); check("one that is too large is shown and not kept", len(got[0][0]) > 5000 and not source._kept())
source.CAPTIONS_ROOM = 8_000_000
# a file that makes no sense
for junk in (b"", b"not json", b'{"a": 1}', b'[1, "x", ["a"], ["a", 1], ["Site:j1", "WEBVTT\\n\\n00:00:01.000 --> 00:00:02.000\\nok\\n"]]', b"\xff\xfe"):
    open(STATE + "/captions.json", "wb").write(junk); got, n = run(film("j2"), ["ok"]); check("a damaged file of kept captions is nothing: %r" % junk[:12], n == 1 and got and got[0][0])
# chance: some failures, then the words, or never
for _ in range(12):
    f = r.randrange(0, 5); plan = ["fail" if r.random() < .5 else "page"] * f + ["ok"]; id = "r%d" % r.randrange(10**9)
    got, n = run(film(id), plan); want = min(f + 1, 3)
    check("%d failures: %d tries, and the words %s" % (f, want, "come" if f < 3 else "do not"), n == want and len(got) == 1 and bool(got[0][0]) == (f < 3))
shutil.rmtree(CURL, ignore_errors=True); shutil.rmtree(STATE, ignore_errors=True)
print("%d checks, %d failed" % (checks, failed)); sys.exit(failed > 0)
