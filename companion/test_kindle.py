"""Checks of `kindle` without a Kindle: what `send` understands, which app is open, the pictures of `watch`, and never writing over a picture."""
import gzip, importlib.machinery, importlib.util, io, os, stat, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, HERE)
loader = importlib.machinery.SourceFileLoader("kindle_cmd", os.path.join(HERE, "kindle")); spec = importlib.util.spec_from_loader("kindle_cmd", loader)
k = importlib.util.module_from_spec(spec); loader.exec_module(k)
bad = 0
def ok(what, yes, got=""):
    global bad; bad += not yes; print("ok  " if yes else "FAIL", what, "" if yes else repr(got))

with tempfile.TemporaryDirectory() as d:
    f = os.path.join(d, "a b.pdf"); open(f, "w").close()
    ok("send: a file", k.what_is([f]) == ("files", [f]))
    ok("send: addresses", k.what_is(["https://x.com/a"]) == ("address", "https://x.com/a") and k.what_is(["www.x.com"]) == ("address", "https://www.x.com"))
    ok("send: text, quoted or not", k.what_is(["buy milk and eggs."]) == ("text", "buy milk and eggs.") and k.what_is(["buy", "milk"]) == ("text", "buy milk") and k.what_is(["milk"]) == ("text", "milk"))
    ok("send: the clipboard", k.what_is(["--clipboard"]) == ("clipboard", None))
    for w in (["nothere.pdf"], ["./x"], ["~/no/such"], [f, "gone.pdf"]):
        try: got = k.what_is(w)
        except FileNotFoundError: got = None
        ok("send: a lost file is no note: %s" % os.path.basename(w[-1]), got is None, got)
    base = ["p 1 0 0 ", "p 100 1 1 /root/desk/desk", "p 50 1 1 /root/apps/term"]
    ok("open: Home, with a Terminal in the background", k.open_app(base) == "Home", k.open_app(base))
    ok("open: Video inside More", k.open_app(base + ["p 101 100 1 /root/apps/more", "p 102 101 1 /root/apps/video (deleted)"]) == "Video")
    ok("open: Terminal, Sonnet through a shell", k.open_app(base + ["p 101 100 1 /root/apps/term"]) == "Terminal" and k.open_app(base + ["p 101 100 0 /bin/sh", "p 102 101 1 /root/apps/ai"]) == "Sonnet")
    ok("open: not our Home", k.open_app(["p 1 0 0 "]) is None)
    a, b = bytes(k.SIZE), b"\xff" * k.SIZE; pa, pb = gzip.compress(a), gzip.compress(b)
    got = list(k.pictures(io.BytesIO(b"%d 0\n" % len(pa) + pa + b"0 0\n" + b"%d 1\n" % len(pb) + pb + b"%d 1\n" % len(pa) + pa[:50])))
    ok("watch: new, same, turned, and a torn one is dropped", got == [(a, False), (None, False), (b, True)], len(got))
    fake = os.path.join(d, "ssh"); open(fake, "w").write("#!/bin/sh\necho ${TURNED:-0}; head -c %d /dev/zero | gzip -1\n" % k.SIZE); os.chmod(fake, 0o755)
    env = dict(os.environ, HOME=d, ALPINE_SSH=fake); run = lambda *w, **e: subprocess.run([sys.executable, os.path.join(HERE, "kindle"), *w], env=dict(env, **e), capture_output=True, text=True)
    p = [run("shot", "one").stdout.strip(), run("shot", "one", TURNED="1").stdout.strip()]
    size = lambda f: subprocess.run([k.link_tool("ffprobe"), "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip()
    ok("shot: the glass only, a second one beside the first, turned upright", [os.path.basename(x) for x in p] == ["one.png", "one 2.png"] and [size(x) for x in p] == ["1072,1448", "1448,1072"], p)
    real = os.path.join(d, "sh"); open(real, "w").write('#!/bin/sh\nexec sh -c "$1"\n'); os.chmod(real, 0o755)
    r = run(ALPINE_SSH=real); ok("status: the look on the Kindle ends well when it is not turned", r.returncode == 0 and "Open: not our Home" in r.stdout, r.stdout + r.stderr)
    r = run("shot", "../../x"); ok("shot: a name cannot leave its folder", r.stdout.strip().startswith(os.path.join(d, "Pictures/Kindle/")), r.stdout)
    ok("unknown word: the help, exit 2", run("dance").returncode == 2 and "kindle watch" in run("dance").stdout and run("help").returncode == 0)
print("test_kindle:", "all ok" if not bad else "%d FAILED" % bad); sys.exit(bad > 0)
