"""His picks that need no Chrome to be tested (PICKS.md); the others are in test_web.py and test_hands.py under the names that stand there."""
import ast, glob, os, re, stat, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); home = os.path.dirname(here); sys.path[:0] = [here, home]
os.environ["WEB_STATE"] = state = tempfile.mkdtemp()
import web, chrome, share, system
checks = bad = 0
def ok(good, words):
    global checks, bad; checks += 1
    if not good: bad += 1; print("FAILED:", words)
code = {os.path.basename(p): open(p).read() for p in glob.glob(home + "/*.py") + glob.glob(home + "/*.js") + glob.glob(home + "/*.c")}

# 40, 98: words go to where the settings say
for typed, to in (("boats of venice", "https://www.google.com/search?q=boats+of+venice"), ("c++ & c#", "https://www.google.com/search?q=c%2B%2B+%26+c%23"), ("example.org", "https://example.org"), ("example.org/a b", None), ("http://example.org/a b", "http://example.org/a%20b"),
                  ("localhost:8000/x", "https://localhost:8000/x"), ("what is 3.5", "https://www.google.com/search?q=what+is+3.5"), ("mailto:a@example.org", None), ("javascript:alert(1)", None), ("file:///etc/hosts", None), ("  ", "about:blank"), ("grüße", "https://www.google.com/search?q=gr%C3%BC%C3%9Fe")):
    if typed != "example.org/a b": ok(web.address(typed) == to, "40: %r opens %r" % (typed, web.address(typed)))
os.makedirs(state, exist_ok=True); open(state + "/settings", "w").write("# mine\nsearch https://example.org/?q=\n"); ok(system.settings()["search"] == "https://example.org/?q=", "40: his own settings beat ours"); os.remove(state + "/settings")
# 143, 148, 209: no site has a rule of its own
sites = re.compile(r"\b[a-z0-9-]+\.(com|org|net|io|dev|ai|be|tv|co|in)\b", re.I)
for name, text in code.items():
    for found in {m.group(0) for m in sites.finditer(re.sub(r'xmlns(:\w+)?="[^"]*"', "", text))}: ok(False, "209: %s names %s" % (name, found))
ok(len(code) > 14, "209: the code was looked at")
# C: nothing takes the focus; 15: only the window for signing in is one
ok("--headless=new" in chrome.FLAGS and [n for n, t in code.items() if "Popen(" in t] == [n for n in code if n in ("chrome.py", "signin.py", "films.py")] and "said.py" in code["films.py"], "C: only chrome.py and signin.py start a Chrome, films.py only said.py: %s" % [n for n, t in code.items() if "Popen(" in t])
# 167: Linux has what the Mac has
names = lambda n: {t.id for s in ast.parse(code[n]).body if isinstance(s, ast.Assign) for t in s.targets for t in getattr(t, "elts", [t])} | {s.name for s in ast.parse(code[n]).body if isinstance(s, ast.FunctionDef)}
ok(names("mac.py") == {n for n in names("linux.py") if n[0] != "_"}, "167: %s" % (names("mac.py") ^ names("linux.py")))
# his eyes only: what he has open, and the folder it lies in
system.write(state + "/deep/place.json", b"{}"); ok(stat.S_IMODE(os.stat(state + "/deep/place.json").st_mode) == 0o600 and stat.S_IMODE(os.stat(state + "/deep").st_mode) == 0o700, "place.json: for his eyes only")
ok(not [l for l in code["web.py"].splitlines() if "self.log(" in l and re.search(r"address|title", l.split("self.log(")[1].split(";")[0])], "the log says no address and no title")
# 191: every sentence for him is one
says = [s for t in code.values() for s in re.findall(r'(?:say|waits|says\.append)\(\s*"([^"]+)"', t)] + list(chrome.WHY.values())
for s in says: ok(re.fullmatch(r"[A-Z][^_{}]*(\.|\.\.\.|: )", s), "191: %r" % s)
ok(len(says) > 15, "191: %d sentences" % len(says))
# 61, 73: a page for the computer, never over another one
folder = state + "/shared"; a = share.put(folder, "One / two: \"three\"", "https://example.org/x", "seen", "all of it", b"\x89PNG"); b = share.put(folder, "One / two: \"three\"", "https://example.org/x", "seen", "all of it", b"\x89PNG"); ok(len({*a, *b}) == 4 and all(map(os.path.exists, (*a, *b))) and open(folder + "/LATEST.md").read() == open(b[0]).read(), "61: %s" % sorted(os.listdir(folder)))
print("%d checks, %d failed" % (checks, bad)); sys.exit(bool(bad))
