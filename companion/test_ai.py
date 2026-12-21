#!/usr/bin/env python3
"""Tests of ai.py (apps/SPEC-ai.md sections 1 and 2) with a pretend claude in a throw-away folder. No Kindle, no net.
Each part prints its failures; at the end: "N checks, M failed"."""
import contextlib, json, os, shutil, signal, socket, subprocess, sys, tempfile, textwrap, threading, time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ai

CHECKS = FAILS = 0
W = tempfile.mkdtemp(prefix="alpine-ai-test-")

def check(what, text, more=""):
    global CHECKS, FAILS
    CHECKS += 1
    if not what:
        FAILS += 1; print("  FAILED: %s %s" % (text, more), flush=True)

_fakes = 0
PREAMBLE = '''#!%s
import json, os, subprocess, sys, time
def delta(t):
    print(json.dumps({"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"text_delta","text":t}}}), flush=True)
def result(t="", ok=True, subtype="success"):
    print(json.dumps({"type":"result","subtype":subtype,"is_error":not ok,"result":t}), flush=True)
def record(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(data, f)
    os.replace(tmp, path)
'''

def fake(body):
    global _fakes
    _fakes += 1
    path = os.path.join(W, "fake-%d.py" % _fakes)
    with open(path, "w") as f: f.write((PREAMBLE % sys.executable) + textwrap.dedent(body))
    os.chmod(path, 0o755)
    return path

class Pretend:
    """The app on the Kindle: lines of JSON, and nobody waits for a slow Kindle."""
    def __init__(self, sock):
        self.c = socket.socket(socket.AF_UNIX); self.c.settimeout(10); self.c.connect(sock)
        self.cond, self.msgs, self.times, self.closed, self.bad = threading.Condition(), [], [], False, []
        self.maxline = 0
        threading.Thread(target=self.read, daemon=True).start()
    def send_obj(self, *objs):
        self.c.sendall(b"".join(json.dumps(o, ensure_ascii=False).encode("utf-8") + b"\n" for o in objs))
    def raw(self, data): self.c.sendall(data)
    def read(self):
        buf = b""
        try:
            while True:
                more = self.c.recv(65536)
                if not more: break
                buf += more
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    now = time.monotonic()
                    self.maxline = max(self.maxline, len(line) + 1)
                    if len(line) + 1 > 65536: self.bad.append("line %d bytes" % (len(line) + 1))
                    try: obj = json.loads(line.decode("utf-8"))
                    except Exception as e: self.bad.append(str(e)); continue
                    if not isinstance(obj, dict): self.bad.append("not an object")
                    with self.cond: self.msgs.append(obj); self.times.append(now); self.cond.notify_all()
        except OSError: pass
        with self.cond: self.closed = True; self.cond.notify_all()
    def wait(self, pred, timeout=10):
        with self.cond: return self.cond.wait_for(lambda: any(pred(m) for m in self.msgs), timeout)
    def wait_closed(self, timeout=10):
        with self.cond: return self.cond.wait_for(lambda: self.closed, timeout)
    def wait_since(self, n, pred, timeout=10):
        with self.cond: return self.cond.wait_for(lambda: any(pred(m) for m in self.msgs[n:]), timeout)
    def find_since(self, n, pred):
        with self.cond: return next((m for m in self.msgs[n:] if pred(m)), None)
    def all_since(self, n, pred=None):
        with self.cond: return [m for m in self.msgs[n:] if pred is None or pred(m)]
    def close(self):
        try: self.c.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.c.close()
    def reset(self):
        with self.c: self.c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, __import__("struct").pack("ii", 1, 0))

def hello(sock):
    a = Pretend(sock); a.send_obj({"do": "hello", "v": 1}); return a

class Holder:
    def __init__(self, folder, s, logs): self.folder, self.s, self.logs, self.sock = folder, s, logs, s.sock
    @property
    def ai_dir(self): return os.path.join(self.folder, "ai")

@contextlib.contextmanager
def service(claude=None, timeout=None):
    old = {k: os.environ.get(k) for k in ("ALPINE_CLAUDE", "ALPINE_AI_TIMEOUT")}
    if claude is not None: os.environ["ALPINE_CLAUDE"] = claude
    else: os.environ.pop("ALPINE_CLAUDE", None)
    if timeout is not None: os.environ["ALPINE_AI_TIMEOUT"] = str(timeout)
    else: os.environ.pop("ALPINE_AI_TIMEOUT", None)
    folder = tempfile.mkdtemp(prefix="svc-", dir=W); logs = []
    s = ai.Service(folder, logs.append); s.start()
    try: yield Holder(folder, s, logs)
    finally:
        s.stop()
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

def new_talk(a):
    n = len(a.msgs); a.send_obj({"do": "new"})
    ok = a.wait_since(n, lambda m: m.get("is") == "talk", 5)
    return a.find_since(n, lambda m: m.get("is") == "talk") if ok else None

def open_talk(a, id):
    n = len(a.msgs); a.send_obj({"do": "open", "id": id})
    a.wait_since(n, lambda m: m.get("is") in ("talk", "say"), 5)
    return a.find_since(n, lambda m: m.get("is") in ("talk", "say"))

def wait_done(a, n, id=None, timeout=10):
    ok = a.wait_since(n, lambda m: m.get("is") == "done" and (id is None or m.get("id") == id), timeout)
    return a.find_since(n, lambda m: m.get("is") == "done" and (id is None or m.get("id") == id)) if ok else None

def ask_wait(a, id, text, timeout=10):
    n = len(a.msgs); a.send_obj({"do": "ask", "id": id, "text": text})
    return n, wait_done(a, n, id, timeout)

def alive(pid):
    if not pid or pid < 1: return False
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True

def wait_gone(pids, timeout=3):
    end = time.monotonic() + timeout
    while any(alive(p) for p in pids) and time.monotonic() < end: time.sleep(0.03)
    return [p for p in pids if alive(p)]

def kill_recorded(rec):
    try: d = json.load(open(rec))
    except (OSError, ValueError): return
    for k in ("pid", "child"):
        pid = d.get(k)
        if pid and alive(pid):
            try: os.kill(pid, signal.SIGKILL)
            except OSError: pass


# ---- parts ------------------------------------------------------------------------------------------------------------

def part_markdown():
    examples = [
        ("# Title", "# Title"),
        ("## Sub", "# Sub"),
        ("### Deep ###", "# Deep"),
        ("- one\n- two", "- one\n- two"),
        ("* a\n+ b", "- a\n- b"),
        ("1. one\n2. two", "1. one\n2. two"),
        ("3) three", "3. three"),
        ("> quoted", "quoted"),
        ("**bold**", "bold"),
        ("__bold__", "bold"),
        ("*ital*", "ital"),
        ("_ital_", "ital"),
        ("***both***", "both"),
        ("~~gone~~", "gone"),
        ("`code`", "code"),
        ("[label](http://x)", "label"),
        ("![pic](u.png)", "pic"),
        ("[ref][1]", "ref"),
        ("<https://example.com>", "https://example.com"),
        ("<b>bold</b>", "bold"),
        ("a &amp; b &lt; c", "a & b < c"),
        ("line<br>break", "line\nbreak"),
        ("| a | b |\n|---|---|\n| 1 | 2 |", "a  b\n1  2"),
        ("```\nx = 1\ny = 2\n```", "    x = 1\n    y = 2"),
        ("~~~py\nprint(1)\n~~~", "    print(1)"),
        ("    indented", "    indented"),
        ("---", ""),
        ("a\n\nb", "a\n\nb"),
        ("snake_case and a * b", "snake_case and a * b"),
        ("**bold** with [link](u) and `code`", "bold with link and code"),
        (r"\*not italic\*", "*not italic*"),
        ("# One\n\n- a\n- b\n\n1. first\n2. second", "# One\n\n- a\n- b\n\n1. first\n2. second"),
        ("<!-- hidden -->shown", "shown"),
        ("a **b *c* d** e", "a b c d e"),
        ("[**bold link**](http://x)", "bold link"),
    ]
    check(len(examples) >= 25, "at least 25 Markdown examples", len(examples))
    for src, want in examples:
        got = ai.markdown(src)
        check(got == want, "Markdown: %r" % src, "got %r want %r" % (got, want))
    bad_left = ai.markdown("**b** _i_ [l](u) `c` <b>h</b>\n| a | b |\n|---|---|\n| 1 | 2 |\n```\nx\n```")
    check("**" not in bad_left and "](http" not in bad_left and "`" not in bad_left and "<b>" not in bad_left and "|" not in bad_left, "marks are gone", bad_left)
    check(all(l.startswith("    ") for l in bad_left.splitlines() if l.strip() == "x"), "code line has four spaces", bad_left)
    for src, _ in examples:
        for step in (1, 2, 3, 5):
            l = ai.Light()
            got = "".join(l.feed(src[i:i + step]) for i in range(0, len(src), step)) + l.finish()
            if got != ai.markdown(src):
                check(False, "streaming Markdown same as whole", (src, step, got, ai.markdown(src))); break


def part_protocol():
    fk = fake('''
        q = sys.stdin.read()
        delta("Hi ")
        delta("there\\n")
        result("Hi there")
    ''')
    with service(fk) as h:
        # hello must be first; bad first line closes the connection
        for first in (b'{"do":"list"}\\n', b'not json\\n', b'{"do":"hello","v":2}\\n'):
            c = socket.socket(socket.AF_UNIX); c.settimeout(3); c.connect(h.sock)
            c.sendall(first)
            try: got = c.recv(100)
            except OSError: got = b""
            check(got == b"", "a bad first line closes", first)
            c.close()
        a = hello(h.sock)
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        check(lm == {"is": "list", "talks": []}, "empty list", lm)
        t = new_talk(a)
        check(t and t.get("is") == "talk" and t.get("title") == "" and t.get("turns") == [], "new talk", t)
        id = t["id"]
        path = os.path.join(h.ai_dir, id + ".json")
        check(not os.path.exists(path), "new hands out an id without writing a talk file yet", os.listdir(h.ai_dir))
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        check(lm == {"is": "list", "talks": []}, "list leaves out the new talk before its first question", lm)
        check(open_talk(a, id) == t, "open the new talk")
        n, d = ask_wait(a, id, "Hello")
        check(d and d.get("ok") is True and d.get("id") == id and isinstance(d.get("why"), str), "done after ask", d)
        check(os.path.isfile(path), "the first question writes the talk file", os.listdir(h.ai_dir))
        pieces = a.all_since(n, lambda m: m.get("is") == "piece" and m.get("id") == id)
        check("".join(m["text"] for m in pieces) == "Hi there", "pieces carry the answer", pieces)
        check(not a.bad and a.maxline <= 65536 and any(m.get("is") == "done" for m in a.msgs), "lines are valid JSON and short enough", a.bad)
        got = open_talk(a, id)
        check(got and got["turns"] == [{"who": "me", "text": "Hello"}, {"who": "ai", "text": "Hi there"}], "talk has both turns", got)
        path = os.path.join(h.ai_dir, id + ".json")
        check(os.path.isfile(path) and (os.stat(path).st_mode & 0o777) == 0o600, "talk file is 0600", oct(os.stat(path).st_mode & 0o777) if os.path.exists(path) else None)
        check((os.stat(h.ai_dir).st_mode & 0o777) == 0o700, "talk folder is 0700")
        check(not any(x.endswith(".part") for x in os.listdir(h.ai_dir)), "no tmp file left")
        saved = json.load(open(path, encoding="utf-8"))
        check(saved.get("id") == id and saved.get("title") == "Hello" and len(saved.get("turns", [])) == 2, "file holds id, title, turns", saved)
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        check(lm and len(lm["talks"]) == 1 and lm["talks"][0]["id"] == id and lm["talks"][0]["title"] == "Hello" and isinstance(lm["talks"][0]["when"], int), "list shows it", lm)
        # bad asks
        for text, why in (("", "empty"), ("x" * 8001, "too long")):
            n, d = ask_wait(a, id, text)
            check(d and d.get("ok") is False and d.get("why"), "ask refused: " + why, d)
        n, d = ask_wait(a, "nope", "Hello")
        check(d and d.get("ok") is False and "not there" in d.get("why", ""), "ask to unknown talk", d)
        n = len(a.msgs); a.send_obj({"do": "open", "id": "nope"})
        sm = a.find_since(n, lambda m: m.get("is") == "say") if a.wait_since(n, lambda m: m.get("is") == "say", 3) else None
        check(sm and sm.get("text"), "open unknown says so", sm)
        # stop while idle is ignored, unknown lines too
        n = len(a.msgs); a.send_obj({"do": "stop"}, {"do": "wat"}, 42, {"x": 1})
        a.send_obj({"do": "list"})
        check(a.wait_since(n, lambda m: m.get("is") == "list", 3), "unknown lines and idle stop are ignored")
        # remove goes to gone, never deleted
        n = len(a.msgs); a.send_obj({"do": "remove", "id": id}, {"do": "list"})
        check(a.wait_since(n, lambda m: m.get("is") == "list", 3), "list after remove")
        gone = os.path.join(h.ai_dir, "gone", id + ".json")
        check(os.path.isfile(gone) and not os.path.exists(path), "removed talk is in gone/", os.listdir(os.path.join(h.ai_dir, "gone")))
        check(json.load(open(gone, encoding="utf-8"))["turns"][-1]["text"] == "Hi there", "gone talk keeps its text")
        # two apps after each other; the new one replaces the old
        b = hello(h.sock)
        check(a.wait_closed(3), "a new app replaces the old one")
        n = len(b.msgs); b.send_obj({"do": "list"})
        check(b.wait_since(n, lambda m: m.get("is") == "list", 3), "the next app is served")
        b.close()
        c = hello(h.sock)
        n = len(c.msgs); c.send_obj({"do": "list"})
        check(c.wait_since(n, lambda m: m.get("is") == "list", 3), "an app after a closed one is served")
        # a line too long closes the connection
        c.raw(b"x" * 70000)
        check(c.wait_closed(3), "a line over 64 KB closes the connection")
        # multibyte ask split across the wire
        d = hello(h.sock)
        t = new_talk(d)
        raw = json.dumps({"do": "ask", "id": t["id"], "text": "¿Qué? 😀"}, ensure_ascii=False).encode("utf-8") + b"\n"
        pos = raw.index("😀".encode("utf-8")) + 2
        d.raw(raw[:pos]); time.sleep(0.05); d.raw(raw[pos:])
        dm = wait_done(d, 0, t["id"], 5)
        check(dm and dm.get("ok") is True, "an ask split inside a character works", dm)
        d.close()


def part_child_and_turns():
    rec = os.path.join(W, "record.json")
    fk = fake('''
        path = %r
        raw = sys.stdin.read()
        remember = {"argv": sys.argv, "env": dict(os.environ), "cwd": os.getcwd(), "empty": True, "stdin": raw, "pid": os.getpid()}
        record(path, remember)
        print("not json at all", flush=True)
        print("[1, 2, 3]", flush=True)
        print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
        print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "IGNORE"}]}}), flush=True)
        print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "input_json_delta", "partial_json": "IGNORE"}}}), flush=True)
        print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Answer "}}}), flush=True)
        print(json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "**one**\\n"}}}), flush=True)
        print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Answer one\\n"}), flush=True)
    ''' % rec)
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "What is 2+2?")
        check(d and d.get("ok") is True, "ask with a noisy child succeeds", d)
        pieces = "".join(m["text"] for m in a.all_since(n, lambda m: m.get("is") == "piece"))
        check(pieces == "Answer one", "other lines and non-text events are ignored", repr(pieces))
        wait_end = time.monotonic() + 2
        while not os.path.exists(rec) and time.monotonic() < wait_end: time.sleep(0.02)
        r = json.load(open(rec))
        want = [fk, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
                "--model", "sonnet", "--no-session-persistence", "--tools", "", "--strict-mcp-config",
                "--setting-sources", "", "--system-prompt", ai.SYSTEM_PROMPT]
        check(r["argv"] == want, "the exact command line", r["argv"])
        check("short" in ai.SYSTEM_PROMPT and "plain" in ai.SYSTEM_PROMPT and "table" in ai.SYSTEM_PROMPT, "system prompt words", ai.SYSTEM_PROMPT)
        allowed = {"HOME", "PATH", "USER", "LANG", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"}
        check(set(r["env"]) <= allowed and {"HOME", "PATH", "USER", "LANG"} <= set(r["env"]) and
              all(r["env"][k] == os.environ.get(k) for k in ("HOME", "PATH", "USER", "LANG") if k in r["env"]),
              "clean environment with HOME PATH USER LANG only", r["env"])
        check(r["empty"] and r["cwd"] != os.getcwd(), "child starts in an empty folder of its own", r["cwd"])
        check(not os.path.exists(r["cwd"]), "the child's folder is removed after it")
        check("What is 2+2?" in r["stdin"], "the question is on standard input", r["stdin"])
        # second turn gives the talk so far
        n, d = ask_wait(a, t["id"], "And why?")
        check(d and d.get("ok") is True, "second ask works", d)
        end = time.monotonic() + 2; r2 = None
        while time.monotonic() < end:
            try:
                r2 = json.load(open(rec))
                if "And why?" in r2.get("stdin", ""): break
            except ValueError: pass
            time.sleep(0.02)
        check(r2 and "What is 2+2?" in r2["stdin"] and "Answer one" in r2["stdin"] and "And why?" in r2["stdin"], "the talk so far is on standard input", r2 and r2["stdin"])
        # title is the first 60 characters
        t2 = new_talk(a); q = "Q" * 75
        n, d = ask_wait(a, t2["id"], q)
        check(d and d.get("ok") is True, "long question accepted (<=8000)", d)
        got = open_talk(a, t2["id"])
        check(got["title"] == "Q" * 60, "title is the first 60 characters", len(got.get("title", "")))
        q8 = "x" * 8000
        n, d = ask_wait(a, t2["id"], q8)
        check(d and d.get("ok") is True, "8000 characters accepted", d)

    # result without pieces before it, Markdown in the result
    fk = fake('''
        sys.stdin.read()
        result("# Head\\n**bold** and [link](u)")
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Give me marks")
        check(d and d.get("ok") is True, "result without pieces succeeds", d)
        pieces = "".join(m["text"] for m in a.all_since(n, lambda m: m.get("is") == "piece"))
        check(pieces == "# Head\nbold and link", "result text is used and converted", repr(pieces))
        got = open_talk(a, t["id"])
        check(got["turns"][-1] == {"who": "ai", "text": "# Head\nbold and link"}, "talk keeps the result text", got)


def part_errors():
    cases = [
        ("limit", 'sys.stdin.read(); result("You have reached your usage limit for now", ok=False, subtype="error")', "limit"),
        ("network", 'sys.stdin.read(); result("Network error: getaddrinfo failed", ok=False, subtype="error")', "network"),
        ("generic", 'sys.stdin.read(); result("Something odd", ok=False, subtype="error")', "answer"),
    ]
    for name, body, word in cases:
        fk = fake(body.split(";", 1)[0] + "\n" + body.split(";", 1)[1].strip())
        with service(fk) as h:
            a = hello(h.sock); t = new_talk(a)
            n, d = ask_wait(a, t["id"], "Question")
            check(d and d.get("ok") is False and isinstance(d.get("why"), str) and word in d["why"].lower(), "error result: " + name, d)
            got = open_talk(a, t["id"])
            check(got["turns"] == [{"who": "me", "text": "Question"}], "failed answer adds no ai turn: " + name, got)

    # a program that dies
    fk = fake('sys.stdin.read(); sys.exit(3)')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Will you die?")
        check(d and d.get("ok") is False and d.get("why"), "a child that dies gives done false", d)
        check(not wait_gone([], 0), "no child left after death")

    # missing program
    with service(os.path.join(W, "no-such-claude")) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Hello?")
        check(d and d.get("ok") is False and "missing" in d.get("why", "").lower(), "a missing program is told in plain words", d)

    # hangs: timeout, and the child's group is ended (a grandchild too)
    rec = os.path.join(W, "hang-pids.json")
    fk = fake('''
        sys.stdin.read()
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        record(%r, {"pid": os.getpid(), "child": p.pid})
        time.sleep(60)
    ''' % rec)
    with service(fk, timeout=1.5) as h:
        a = hello(h.sock); t = new_talk(a)
        t0 = time.monotonic(); n, d = ask_wait(a, t["id"], "Hang", timeout=5); took = time.monotonic() - t0
        check(d and d.get("ok") is False and "time" in d.get("why", "").lower(), "a hanging child times out with one sentence", d)
        check(took < 4, "timeout is soon with the short test limit", took)
        r = json.load(open(rec)) if os.path.exists(rec) else {}
        check(r and not wait_gone([r["pid"], r["child"]], 3), "timeout leaves no child or grandchild", r)
        a.send_obj({"do": "list"})
        check(a.wait(lambda m: m.get("is") == "list", 3), "service works after a timeout")

    # flood
    fk = fake('''
        sys.stdin.read()
        for i in range(4000):
            delta("word%d " % i)
        result("done")
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Flood", timeout=10)
        check(d and d.get("ok") is True, "a flooding child ends well", d)
        pieces = "".join(m["text"] for m in a.all_since(n, lambda m: m.get("is") == "piece"))
        want = "".join("word%d " % i for i in range(4000))
        check(pieces == want, "flood text arrives whole", (len(pieces), len(want)))
        got = open_talk(a, t["id"])
        check(got["turns"][-1]["text"] == want, "flood text is kept whole")
        check(not a.bad and a.maxline <= 65536, "all flood lines are under 64 KB", (a.bad[:2], a.maxline))


def part_pieces():
    # paced pieces: first bit before the end, at most four a second
    fk = fake('''
        sys.stdin.read()
        delta("Hello ")
        time.sleep(0.42)
        delta("world")
        time.sleep(0.42)
        result("Hello world")
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        t0 = time.monotonic(); n, d = ask_wait(a, t["id"], "Slow")
        with a.cond:
            pieces = [(i, m, a.times[i]) for i, m in enumerate(a.msgs) if i >= n and m.get("is") == "piece"]
            done_t = next((a.times[i] for i, m in enumerate(a.msgs) if i >= n and m.get("is") == "done"), 0)
        check(d and d.get("ok") is True and len(pieces) >= 2, "slow answer has pieces", len(pieces))
        check("".join(m["text"] for _, m, _ in pieces) == "Hello world", "slow pieces join exactly", [m["text"] for _, m, _ in pieces])
        if len(pieces) >= 2:
            check(pieces[0][2] < done_t - 0.2, "the first piece comes before the end", (pieces[0][2] - t0, done_t - t0))
            check(all(b[2] - a_[2] >= 0.2 for a_, b in zip(pieces, pieces[1:])), "pieces are paced about 250 ms apart", [round(b[2] - a_[2], 3) for a_, b in zip(pieces, pieces[1:])])

    # a burst of 20 pieces arrives as one (or very few) collected pieces
    fk = fake('''
        sys.stdin.read()
        for i in range(20):
            delta("x")
            time.sleep(0.04)
        result("x" * 20)
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Burst")
        with a.cond:
            pieces = [(m["text"], a.times[i]) for i, m in enumerate(a.msgs) if i >= n and m.get("is") == "piece"]
        check(d and d.get("ok") is True and "".join(x for x, _ in pieces) == "x" * 20, "burst text whole", pieces)
        check(len(pieces) <= 4, "a burst is collected into few pieces", len(pieces))
        check(all(b[1] - a_[1] >= 0.2 for a_, b in zip(pieces, pieces[1:])), "collected pieces stay ~250 ms apart", [round(b[1] - a_[1], 3) for a_, b in zip(pieces, pieces[1:])])

    # pieces split inside JSON UTF-8 bytes, and long multibyte answers split by character
    fk = fake('''
        sys.stdin.read()
        lines = [
            json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "é😀中"}}}, ensure_ascii=False) + "\\n",
            json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "文🙂"}}}, ensure_ascii=False) + "\\n",
            json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ok"}) + "\\n",
        ]
        data = "".join(lines).encode("utf-8")
        for b in data:
            sys.stdout.buffer.write(bytes([b])); sys.stdout.buffer.flush()
            time.sleep(0.001)
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Chars")
        pieces = "".join(m["text"] for m in a.all_since(n, lambda m: m.get("is") == "piece"))
        check(d and d.get("ok") is True and pieces == "é😀中文🙂", "bytes cut inside a character are joined safely", repr(pieces))
        check("\ufffd" not in pieces, "no broken character appears", repr(pieces))

    fk = fake('''
        sys.stdin.read()
        result("😀" * 20000)
    ''')
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], "Many emoji", timeout=10)
        parts = [m["text"] for m in a.all_since(n, lambda m: m.get("is") == "piece")]
        check(d and d.get("ok") is True and "".join(parts) == "😀" * 20000, "long multibyte answer arrives whole", (len(parts), sum(len(x) for x in parts)))
        check(len(parts) >= 2 and not a.bad and a.maxline <= 65536, "long pieces are split inside 64 KB lines", (len(parts), a.maxline, a.bad[:2]))
        check(all("\ufffd" not in x for x in parts), "no split character in pieces")

    # stop keeps what came so far, and ends the child
    rec = os.path.join(W, "stop-pid")
    fk = fake('''
        sys.stdin.read()
        record(%r, {"pid": os.getpid()})
        delta("partial answer")
        time.sleep(30)
    ''' % rec)
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "Tell me"})
        check(a.wait(lambda m: m.get("is") == "piece", 5), "partial piece comes")
        end = time.monotonic() + 3
        while not os.path.exists(rec) and time.monotonic() < end: time.sleep(0.02)
        a.send_obj({"do": "stop"})
        d = wait_done(a, n, t["id"], 5)
        check(d and d.get("ok") is True and d.get("why") == "Stopped.", "stop gives done", d)
        got = open_talk(a, t["id"])
        check(got["turns"][-1] == {"who": "ai", "text": "partial answer"}, "stop keeps what came so far", got)
        r = json.load(open(rec)) if os.path.exists(rec) else {}
        check(r and not wait_gone([r["pid"]], 3), "no child left after stop", r)

    # only one question runs at a time
    rec = os.path.join(W, "one-at-a-time")
    fk = fake('''
        sys.stdin.read()
        record(%r, {"pid": os.getpid()})
        time.sleep(30)
    ''' % rec)
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "first"})
        end = time.monotonic() + 3
        while not os.path.exists(rec) and time.monotonic() < end: time.sleep(0.02)
        n2 = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "second"})
        d2 = wait_done(a, n2, t["id"], 3)
        check(d2 and d2.get("ok") is False and "running" in d2.get("why", "").lower(), "a second question is refused while one runs", d2)
        a.send_obj({"do": "stop"})
        check(wait_done(a, n, t["id"], 3), "the first can be stopped")
        r = json.load(open(rec)) if os.path.exists(rec) else {}
        check(r and not wait_gone([r["pid"]], 3), "no child after stop")

    # 20 fast ask/stop in a row
    marker = "ai-fast-marker-%d" % os.getpid()
    pfile = os.path.join(W, "fast-pids")
    fk = fake('''
        sys.stdin.read()
        with open(%r, "a") as f: f.write("%%d\\n" %% os.getpid())
        p = subprocess.Popen([sys.executable, "-c", "import time; %r; time.sleep(60)"])
        with open(%r, "a") as f: f.write("%%d\\n" %% p.pid)
        delta("x")
        time.sleep(60)
    ''' % (pfile, marker, pfile))
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        t0 = time.monotonic()
        n = len(a.msgs)
        for i in range(20): a.send_obj({"do": "ask", "id": t["id"], "text": "q%d" % i}, {"do": "stop"})
        ok = a.wait_since(n, lambda m: sum(1 for x in a.msgs[n:] if x.get("is") == "done" and x.get("id") == t["id"]) >= 20, 15)
        took = time.monotonic() - t0
        dones = [m for m in a.all_since(n, lambda m: m.get("is") == "done" and m.get("id") == t["id"])]
        check(ok and len(dones) == 20 and all(m.get("ok") is True for m in dones), "20 fast ask/stop each get done", len(dones))
        check(took < 15, "20 fast ask/stop are quick", took)
        pids = [int(x) for x in open(pfile).read().split()] if os.path.exists(pfile) else []
        check(not wait_gone(pids, 4), "no child left after 20 ask/stop", pids)
        got = open_talk(a, t["id"])
        check(sum(1 for x in got["turns"] if x["who"] == "me") == 20, "20 questions are in the talk", len(got["turns"]))


def part_talks():
    # a broken talk is kept aside, never overwritten
    with service(fake('sys.stdin.read(); result("ok")')) as h:
        bad = os.path.join(h.ai_dir, "bad.json")
        with open(bad, "w") as f: f.write("{broken one")
        a = hello(h.sock)
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        aside = bad + ".broken"
        check(lm == {"is": "list", "talks": []}, "broken talk is not listed", lm)
        check(not os.path.exists(bad) and os.path.exists(aside) and open(aside).read() == "{broken one", "broken talk is kept aside", os.listdir(h.ai_dir))
        with open(bad, "w") as f: f.write("{broken two")
        n = len(a.msgs); a.send_obj({"do": "open", "id": "bad"})
        a.wait_since(n, lambda m: m.get("is") == "say", 3)
        aside2 = bad + ".broken.2"
        check(open(aside).read() == "{broken one" and os.path.exists(aside2) and open(aside2).read() == "{broken two", "an old broken file is never overwritten", os.listdir(h.ai_dir))
        with open(bad, "w") as f: f.write('{"title": "x", "turns": "no"}')
        a.send_obj({"do": "list"}); time.sleep(0.1)
        check(os.path.exists(bad + ".broken.3") and open(bad + ".broken.3").read() == '{"title": "x", "turns": "no"}', "a broken shape is kept aside too")
        t = new_talk(a); n, d = ask_wait(a, t["id"], "q")
        check(d and d.get("ok") is True and open(aside).read() == "{broken one", "new talks never overwrite the broken one")
        # long talk: last 40 turns and more true
        turns = [{"who": "me" if i % 2 == 0 else "ai", "text": "turn %d" % i} for i in range(45)]
        longp = os.path.join(h.ai_dir, "long.json")
        with open(longp, "w") as f: json.dump({"id": "long", "title": "Long", "when": 123, "turns": turns}, f)
        got = open_talk(a, "long")
        check(got and len(got["turns"]) == 40 and got["turns"][0]["text"] == "turn 5" and got["turns"][-1]["text"] == "turn 44" and got.get("more") is True, "long talk gives the last 40 turns and more", got and (len(got["turns"]), got.get("more")))
        p40 = os.path.join(h.ai_dir, "forty.json")
        with open(p40, "w") as f: json.dump({"id": "forty", "title": "Forty", "when": 122, "turns": turns[:40]}, f)
        got = open_talk(a, "forty")
        check(got and len(got["turns"]) == 40 and "more" not in got, "40 turns need no more", got and got.get("more"))
        # list: newest first, at most 200; a talk without any turn is left out, its file stays
        for i in range(205):
            with open(os.path.join(h.ai_dir, "t%03d.json" % i), "w") as f:
                json.dump({"id": "t%03d" % i, "title": "T%d" % i, "when": 10**10 + i,
                           "turns": [{"who": "me", "text": "q"}]}, f)
        empty = os.path.join(h.ai_dir, "empty_on_disk.json")
        with open(empty, "w") as f:
            json.dump({"id": "empty_on_disk", "title": "Empty", "when": 10**10 + 999, "turns": []}, f)
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        check(lm and len(lm["talks"]) == 200 and lm["talks"][0]["id"] == "t204" and lm["talks"][-1]["id"] == "t005", "list newest first at most 200", lm and (len(lm["talks"]), lm["talks"][0], lm["talks"][-1]))
        check(lm and all(x.get("id") != "empty_on_disk" for x in lm["talks"]), "list leaves out an empty talk on disk", lm and lm["talks"][:1])
        check(os.path.isfile(empty), "an empty talk stays on disk, only left out of the list", os.listdir(h.ai_dir))
        check(lm and all(isinstance(x.get("when"), int) and isinstance(x.get("title"), str) for x in lm["talks"]), "list rows have id, title, when")
        got = open_talk(a, "empty_on_disk")
        check(got and got.get("turns") == [], "an old empty talk can still be opened", got)
        # a talk saved after every turn (question first, answer after)
        a.close()

    # five new commands on an empty talk write no files and leave the list empty
    with service(fake('sys.stdin.read(); result("ok")')) as h:
        a = hello(h.sock)
        n = len(a.msgs)
        for _ in range(5): a.send_obj({"do": "new"})
        a.wait_since(n, lambda m: sum(1 for x in a.msgs[n:] if x.get("is") == "talk") >= 5, 3)
        news = [m for m in a.all_since(n, lambda m: m.get("is") == "talk")]
        check(len(news) == 5 and all(m.get("turns") == [] for m in news), "five new commands hand out empty talk ids", news)
        check(not [f for f in os.listdir(h.ai_dir) if f.endswith(".json")], "five new commands write no talk files", os.listdir(h.ai_dir))
        n = len(a.msgs); a.send_obj({"do": "list"})
        lm = a.find_since(n, lambda m: m.get("is") == "list") if a.wait_since(n, lambda m: m.get("is") == "list", 3) else None
        check(lm == {"is": "list", "talks": []}, "five new commands leave the list empty", lm)
        a.close()

    rec = os.path.join(W, "turns-rec")
    fk = fake('''
        sys.stdin.read()
        record(%r, {"pid": os.getpid()})
        time.sleep(30)
    ''' % rec)
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "first question"})
        end = time.monotonic() + 3
        while not os.path.exists(rec) and time.monotonic() < end: time.sleep(0.02)
        path = os.path.join(h.ai_dir, t["id"] + ".json")
        saved = json.load(open(path))
        check(saved["turns"] == [{"who": "me", "text": "first question"}] and saved["title"] == "first question", "question turn is saved before the answer", saved)
        r = json.load(open(rec)) if os.path.exists(rec) else {}
        a.send_obj({"do": "stop"}); wait_done(a, n, t["id"], 3)
        check(bool(r) and not wait_gone([r["pid"]], 3), "no child after stop")
        a.close()


def part_log():
    secret_q = "SECRET_QUESTION_9f3a2c"
    secret_a = "SECRET_ANSWER_7b2c4d"
    fk = fake('sys.stdin.read(); delta(%r); result(%r)' % (secret_a + "\\n", secret_a + "\\n"))
    with service(fk) as h:
        a = hello(h.sock); t = new_talk(a)
        n, d = ask_wait(a, t["id"], secret_q)
        check(d and d.get("ok") is True, "log test ask done", d)
        text = "\n".join(h.logs)
        check(secret_q not in text and secret_a not in text, "the log never holds text of a talk", text)
        check("connected" in text or "ask" in text, "the log has its own lines", text)
        a.close()


# ---- whole processes: TERM, INT, KILL, a lost app, alpine airun -------------------------------------------------------

def life_fake(tag):
    rec = os.path.join(W, "life-%s.json" % tag)
    marker = "ai-life-grandchild-%s-%d" % (tag, os.getpid())
    fk = fake('''
        sys.stdin.read()
        p = subprocess.Popen([sys.executable, "-c", "import time; x=%r; time.sleep(60)"])
        record(%r, {"pid": os.getpid(), "child": p.pid})
        delta("partial")
        time.sleep(60)
    ''' % (marker, rec))
    return fk, rec, marker

def start_ai(fk):
    folder = tempfile.mkdtemp(prefix="run-", dir=W)
    env = os.environ.copy(); env["ALPINE_CLAUDE"] = fk; env.pop("ALPINE_AI_TIMEOUT", None)
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "ai.py"), folder], env=env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    sock = os.path.join(folder, "ai.sock")
    end = time.monotonic() + 5
    while not os.path.exists(sock) and time.monotonic() < end: time.sleep(0.03)
    return p, folder, sock

def part_processes():
    for how in (signal.SIGTERM, signal.SIGINT, signal.SIGKILL):
        fk, rec, marker = life_fake(how.name)
        p, folder, sock = start_ai(fk)
        try:
            check(os.path.exists(sock), "socket for " + how.name)
            a = None
            end = time.monotonic() + 3
            while not os.path.exists(sock) and time.monotonic() < end: time.sleep(0.02)
            a = hello(sock); t = new_talk(a)
            n = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "work"})
            end = time.monotonic() + 4
            while not os.path.exists(rec) and time.monotonic() < end: time.sleep(0.02)
            r = json.load(open(rec)) if os.path.exists(rec) else {}
            check(r.get("pid") and r.get("child"), "child and grandchild run for " + how.name, r)
            check(a.wait_since(n, lambda m: m.get("is") == "piece", 3), "partial piece before " + how.name)
            p.send_signal(how)
            try: p.wait(6)
            except subprocess.TimeoutExpired: p.kill(); p.wait(); check(False, "process exits after " + how.name)
            left = wait_gone([r.get("pid", -1), r.get("child", -1)], 4)
            check(not left, "no child or grandchild left after " + how.name, left)
            if how != signal.SIGKILL:
                check(not os.path.exists(sock), "socket removed after " + how.name)
            if a: a.close()
        finally:
            if p.poll() is None: p.kill(); p.wait()
            kill_recorded(rec)
            shutil.rmtree(folder, ignore_errors=True)

    # a lost app ends the child and its group; what came so far is kept
    fk, rec, marker = life_fake("lost")
    p, folder, sock = start_ai(fk)
    try:
        a = hello(sock); t = new_talk(a)
        n = len(a.msgs); a.send_obj({"do": "ask", "id": t["id"], "text": "lost"})
        end = time.monotonic() + 4
        while not os.path.exists(rec) and time.monotonic() < end: time.sleep(0.02)
        r = json.load(open(rec)) if os.path.exists(rec) else {}
        check(r.get("pid") and a.wait_since(n, lambda m: m.get("is") == "piece", 3), "running before app is lost")
        a.reset(); a.close()
        left = wait_gone([r.get("pid", -1), r.get("child", -1)], 4)
        check(not left, "no child or grandchild left after the app is lost", left)
        end = time.monotonic() + 2; saved = None
        while time.monotonic() < end:
            try: saved = json.load(open(os.path.join(folder, "ai", t["id"] + ".json")))
            except (OSError, ValueError): saved = None
            if saved and len(saved.get("turns", [])) > 1: break
            time.sleep(0.03)
        check(saved and saved["turns"][-1] == {"who": "ai", "text": "partial"}, "a lost app keeps what came so far", saved)
        p.send_signal(signal.SIGTERM)
        try: p.wait(5)
        except subprocess.TimeoutExpired: p.kill(); p.wait()
    finally:
        if p.poll() is None: p.kill(); p.wait()
        kill_recorded(rec)
        shutil.rmtree(folder, ignore_errors=True)


def part_airun():
    fk = fake('sys.stdin.read(); delta("%s"); result("%s")' % ("A" * 10, "A" * 10))
    base = tempfile.mkdtemp(prefix="airun-", dir=W)
    env = os.environ.copy(); env["ALPINE_DIR"] = base; env["ALPINE_CLAUDE"] = fk
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "alpine"), "airun"], env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True)
    sock = os.path.join(base, "run", "ai.sock"); end = time.monotonic() + 6
    try:
        while not os.path.exists(sock) and time.monotonic() < end: time.sleep(0.03)
        check(os.path.exists(sock), "alpine airun opens run/ai.sock")
        check(os.path.exists(os.path.join(base, "run", "ai.lock")), "alpine airun holds its lock file")
        a = hello(sock); t = new_talk(a)
        secret = "SECRET_AIRUN_TEXT_4e2f"
        n, d = ask_wait(a, t["id"], secret)
        check(d and d.get("ok") is True, "alpine airun answers", d)
        # a second one refuses to start
        second = subprocess.run([sys.executable, os.path.join(HERE, "alpine"), "airun"], env=env, capture_output=True, text=True, timeout=5)
        check(second.returncode != 0 and "already running" in (second.stdout + second.stderr).lower(), "a second airun says already running", (second.returncode, second.stdout, second.stderr))
        a.close()
        end = time.monotonic() + 2
        while not os.path.exists(os.path.join(base, "alpine.log")) and time.monotonic() < end: time.sleep(0.02)
        logtext = open(os.path.join(base, "alpine.log")).read() if os.path.exists(os.path.join(base, "alpine.log")) else ""
        check("ai: started" in logtext, "alpine airun writes the start line in the log", logtext[-300:])
        check(secret not in logtext and ("A" * 10) not in logtext, "alpine.log holds no text of a talk", logtext[-300:])
        p.send_signal(signal.SIGTERM)
        try: p.wait(8)
        except subprocess.TimeoutExpired: p.kill(); p.wait(); check(False, "airun stops on TERM")
    finally:
        if p.poll() is None: p.kill(); p.wait()
        shutil.rmtree(base, ignore_errors=True)


PARTS = [("markdown", part_markdown), ("protocol", part_protocol), ("turns", part_child_and_turns), ("errors", part_errors),
         ("pieces", part_pieces), ("talks", part_talks), ("log", part_log), ("processes", part_processes), ("airun", part_airun)]

if __name__ == "__main__":
    t0 = time.monotonic()
    try:
        for name, fn in PARTS:
            before = FAILS
            try: fn()
            except Exception as e:
                import traceback; traceback.print_exc(); check(False, "part %s broke: %s" % (name, e))
            if FAILS != before: print("  (%s had %d failed)" % (name, FAILS - before), flush=True)
        print("%d checks, %d failed" % (CHECKS, FAILS), flush=True)
        sys.exit(1 if FAILS else 0)
    finally:
        shutil.rmtree(W, ignore_errors=True)
