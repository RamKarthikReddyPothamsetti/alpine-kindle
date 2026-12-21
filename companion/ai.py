"""The Mac half of the AI chat (apps/SPEC-ai.md sections 1 and 2): one JSON object a line over run/ai.sock.
Talks are JSON files in run/ai/, the answer comes from the owner's `claude` program as a child in its own folder."""
import atomic, collections, html, json, math, os, re, secrets, select, shutil, signal, socket, subprocess, sys, tempfile, threading, time

PORT = 18082
LINE = 65536                      # bytes in a line, with its end
WAIT = 60                         # seconds for an answer
PIECE = 0.25                      # seconds that pieces are collected for
MODEL = os.environ.get("ALPINE_AI_MODEL") or "sonnet"   # good enough for short answers, and easy on his plan's limit
SYSTEM_PROMPT = "Give short answers for a small e-ink screen, in plain words, with no tables."
ALLOWED_ENV = ("HOME", "PATH", "USER", "LANG")
WATCHDOG = r'''
import os, signal, sys
fd = int(sys.argv[-1]); pg = set(); buf = b""
def line():
    global buf
    while b"\n" not in buf:
        try: d = os.read(fd, 4096)
        except OSError: d = b""
        if not d: return None
        buf += d
    l, buf = buf.split(b"\n", 1)
    return l
try:
    while True:
        l = line()
        if l is None:
            for p in list(pg):
                try: os.killpg(p, signal.SIGKILL)
                except OSError: pass
            break
        a = l.split()
        if not a: continue
        if a[0] == b"+":
            try: pg.add(int(a[1]))
            except (ValueError, IndexError): pass
        elif a[0] == b"-":
            try: pg.discard(int(a[1]))
            except (ValueError, IndexError): pass
        elif a[0] == b"q": break
finally:
    try: os.close(fd)
    except OSError: pass
'''
DETACH = "import os,sys\nd=os.fork()\nif d: os._exit(0)\nos.setsid()\nexec(compile(sys.argv[1], 'watchdog', 'exec'))\n"

class Trouble(Exception): """Its text is for him, in plain English."""

def safe(text): return text.encode("utf-8", "replace").decode("utf-8") if isinstance(text, str) else str(text)

def clean_line(text, most=280):
    """One plain line without control characters, not longer than `most` characters."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", safe(text or "")).strip()
    return text[:most]

def json_bytes(obj):
    try: return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except UnicodeEncodeError: return json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("ascii")

def json_line(obj):
    """One line for the app, never longer than LINE bytes with its newline."""
    data = json_bytes(obj)
    if len(data) + 1 <= LINE: return data + b"\n"
    return None


# ---- Markdown to the light marks of the small screen ---------------------------------------------------------------

def _inline(s):
    stores = []
    def keep(x):
        stores.append(x); return "\x00%d\x00" % (len(stores) - 1)
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!>~|])", lambda m: keep(m.group(1)), s)
    s = re.sub(r"`+([^`]*)`+", lambda m: keep(m.group(1)), s)
    s = re.sub(r"<!--.*?-->", "", s)
    def links(text, image):
        pat = r"!\[([^\]]*)\]\(" if image else r"(?<!!)\[([^\]]+)\]\("
        out, done = [], 0
        for m in re.finditer(pat, text):
            if m.start() < done: continue
            j, depth, n = m.end() - 1, 0, len(text)
            while j < n:
                c = text[j]
                if c == "\\": j += 2; continue
                if c == "(": depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0: break
                j += 1
            if j >= n: continue
            out.append(text[done:m.start()]); out.append(keep(_inline(m.group(1))))
            done = j + 1
        out.append(text[done:])
        return "".join(out)
    s = links(s, True)
    s = links(s, False)
    s = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", lambda m: keep(_inline(m.group(1))), s)
    s = re.sub(r"<(?:https?|ftp|mailto):[^>\s]+>", lambda m: keep(m.group(0)[1:-1]), s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</?(?:[A-Za-z][^<>]*|![^<>]*)>", "", s)
    s = html.unescape(s)
    for pat in (r"\*\*\*(.+?)\*\*\*", r"___(.+?)___", r"\*\*(.+?)\*\*", r"(?<!\w)__(.+?)__(?!\w)",
                r"~~(.+?)~~", r"\*(?=\S)(.+?)(?<=\S)\*", r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)"):
        s = re.sub(pat, lambda m: m.group(1), s, flags=re.S)
    for _ in range(4):
        old = s
        s = re.sub(r"\x00(\d+)\x00", lambda m: stores[int(m.group(1))] if int(m.group(1)) < len(stores) else "", s)
        if s == old: break
    return s

def _cells(line):
    body = line.strip()
    if body.startswith("|"): body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"): body = body[:-1]
    return re.split(r"(?<!\\)\|", body)

class Light:
    """Markdown lines into plain light marks; safe to feed a piece at a time."""
    def __init__(self):
        self.fence = None
        self.buf = ""
        self.line_started = False
        self.emitted = ""            # converted prefix of the current line already sent
        self.any_kept = False

    def _block_line(self, line):
        if self.fence:
            ch, n = self.fence
            if re.match(r"^\s{0,3}" + re.escape(ch) + "{" + str(n) + r",}\s*$", line):
                self.fence = None; return None
            return ("    " + line) if line.strip() else ""
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if m:
            self.fence = (m.group(1)[0], len(m.group(1))); return None
        if re.match(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$", line): return None
        if re.match(r"^\s{0,3}\[[^\]]+\]:\s*\S+.*$", line): return None
        m = re.match(r"^\s{0,3}(#{1,6})(?:\s+(.*?))?\s*$", line)
        if m:
            text = re.sub(r"\s+#+\s*$", "", m.group(2) or "").strip()
            return "# " + _inline(text) if _inline(text) else "#"
        m = re.match(r"^(?:\s*>\s?)+", line)
        if m: line = line[m.end():]
        m = re.match(r"^\s*[-*+]\s+(.*)$", line)
        if m: return "- " + _inline(m.group(1).strip())
        m = re.match(r"^\s*(\d+)[.)]\s+(.*)$", line)
        if m: return m.group(1) + ". " + _inline(m.group(2).strip())
        if re.match(r"^\s*\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)+\|?\s*$", line): return None
        if "|" in line:
            cells = _cells(line)
            if len(cells) > 1 or line.strip().startswith("|"):
                return "  ".join(_inline(c.strip()) for c in cells)
        return _inline(line)

    def _start_line(self):
        if self.line_started: return ""
        self.line_started = True
        pre = "\n" if self.any_kept else ""
        self.any_kept = True
        return pre

    def _full_line(self, line):
        out = self._block_line(line)
        piece = ""
        if out is None:
            self.line_started = False; self.emitted = ""
            return ""
        if self.line_started:
            if out.startswith(self.emitted): piece += out[len(self.emitted):]
            else: piece += ""      # never happens with the safe partial prefix
            self.line_started = False; self.emitted = ""
        else:
            piece += self._start_line() + out
            self.line_started = False; self.emitted = ""
        return piece

    def feed(self, text):
        text = self.buf + safe(text)
        out = []
        while True:
            i = text.find("\n")
            if i < 0: break
            line, text = text[:i], text[i + 1:]
            if line.endswith("\r"): line = line[:-1]
            out.append(self._full_line(line))
        self.buf = text
        # Plain text can go out at once; anything that may become a mark waits for its line's end.
        if not self.fence and self.buf:
            plain = self.buf.rstrip(" \t")
            safe_plain = bool(plain) and not re.search(r"[*_`\[\]<>~\\|&!]", plain) and not re.match(r"^[\s#>\-+0-9]", plain)
            if safe_plain and not self.line_started:
                out.append(self._start_line()); out.append(plain)
                self.emitted = plain; self.line_started = True
            elif safe_plain and self.line_started and plain.startswith(self.emitted) and len(plain) > len(self.emitted):
                add = plain[len(self.emitted):]
                out.append(add); self.emitted = plain
        return "".join(out)

    def finish(self):
        out = []
        if self.buf:
            line = self.buf[:-1] if self.buf.endswith("\r") else self.buf
            self.buf = ""
            out.append(self._full_line(line))
        return "".join(out)

def markdown(text):
    l = Light(); return l.feed(text or "") + l.finish()
light = markdown


# ---- files of talks ------------------------------------------------------------------------------------------------

def valid_id(id): return isinstance(id, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", id))

class Service:
    def __init__(self, folder, log=print, timeout=None):
        self.folder = os.path.abspath(folder)
        os.makedirs(self.folder, 0o700, exist_ok=True)
        self.ai_dir, self.gone_dir = os.path.join(self.folder, "ai"), os.path.join(self.folder, "ai", "gone")
        for d in (self.ai_dir, self.gone_dir): os.makedirs(d, 0o700, exist_ok=True); os.chmod(d, 0o700)
        self.sock, self.log = os.path.join(self.folder, "ai.sock"), log
        if timeout is None:
            try: timeout = float(os.environ.get("ALPINE_AI_TIMEOUT", WAIT))
            except ValueError: timeout = WAIT
        self.timeout = max(0.05, timeout)
        self.lock = threading.RLock()
        self.client, self.q = None, None
        self.pending = set()  # talk ids handed out by new, written only with their first question
        self.ear, self.watch_w = None, None
        self.ending = threading.Event()

    # ---- the socket and the guard that ends children when we are killed ----
    def start(self):
        try: os.unlink(self.sock)
        except FileNotFoundError: pass
        self.guard_start()
        self.ear = socket.socket(socket.AF_UNIX)
        self.ear.bind(self.sock); os.chmod(self.sock, 0o600)
        self.ear.listen(8)
        threading.Thread(target=self.listen, daemon=True).start()

    def stop(self):
        with self.lock:
            self.ending.set()
            if self.q: self._finish_locked(self.q, "shutdown")
            c, self.client = self.client, None
            if c: c.close()
        if self.ear:
            try: self.ear.shutdown(socket.SHUT_RDWR)
            except OSError: pass
            try: self.ear.close()
            except OSError: pass
            self.ear = None
        try: os.unlink(self.sock)
        except FileNotFoundError: pass
        self.guard_stop()

    def guard_start(self):
        r = w = None
        try:
            r, w = os.pipe()
            p = subprocess.Popen([sys.executable, "-c", DETACH, WATCHDOG, str(r)], pass_fds=(r,), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.close(r); r = None
            try: p.wait(timeout=2)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        except (OSError, subprocess.SubprocessError):
            for fd in (r, w):
                if fd is not None:
                    try: os.close(fd)
                    except OSError: pass
            return
        os.set_blocking(w, False)
        self.watch_w = w

    def guard_say(self, line):
        if self.watch_w is None: return
        try: os.write(self.watch_w, line)
        except OSError: pass

    def guard_stop(self):
        w, self.watch_w = self.watch_w, None
        if w is None: return
        try: os.write(w, b"q\n")
        except OSError: pass
        try: os.close(w)
        except OSError: pass

    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            threading.Thread(target=self.talk, args=(conn,), daemon=True).start()

    def talk(self, conn):
        app, buf = None, b""
        try:
            conn.settimeout(10)
            while True:
                more = conn.recv(65536)
                if not more: return
                buf += more
                while True:
                    i = buf.find(b"\n")
                    if i < 0: break
                    raw, buf = buf[:i], buf[i + 1:]
                    if len(raw) > LINE: return
                    if not raw: continue
                    try: line = raw.decode("utf-8")
                    except UnicodeDecodeError:
                        if app is None: return
                        continue
                    try: obj = json.loads(line)
                    except ValueError:
                        if app is None: return
                        continue
                    if not isinstance(obj, dict):
                        if app is None: return
                        continue
                    if app is None:
                        if obj.get("do") != "hello" or obj.get("v") != 1: return
                        conn.settimeout(None)
                        app = App(conn)
                        self.connected(app)
                    else: self.command(app, obj)
                if len(buf) > LINE: return
        except OSError: pass
        finally:
            if app:
                app.close(); self.disconnected(app)
            else:
                try: conn.close()
                except OSError: pass

    def connected(self, app):
        with self.lock:
            old = self.client
            if old:
                self.client = None
                if self.q: self._finish_locked(self.q, "lost")
                old.close()
            self.client = app
            self.log("ai app: connected")

    def disconnected(self, app):
        with self.lock:
            if self.client is not app: return
            self.client = None
            if self.q: self._finish_locked(self.q, "lost")
            self.log("ai app: gone")

    # ---- talks on disk ----
    def _path(self, id): return os.path.join(self.ai_dir, id + ".json")

    def _quarantine(self, path):
        dest, i = path + ".broken", 2
        while os.path.exists(dest):
            dest = path + ".broken.%d" % i; i += 1
        try: os.replace(path, dest); self.log("ai: kept a broken talk aside")
        except OSError: pass

    def _load_talk(self, id):
        if not valid_id(id): return None
        path = self._path(id)
        if not os.path.isfile(path): return None
        try:
            with open(path, encoding="utf-8") as f: data = json.load(f)
            if not isinstance(data, dict): raise ValueError
            turns = data.get("turns")
            if not isinstance(turns, list): raise ValueError
            clean = []
            for t in turns:
                if not isinstance(t, dict) or t.get("who") not in ("me", "ai") or not isinstance(t.get("text"), str): raise ValueError
                clean.append({"who": t["who"], "text": safe(t["text"])})
            title = data.get("title", "")
            when = data.get("when", 0)
            if not isinstance(title, str) or isinstance(when, bool) or not isinstance(when, (int, float)) or not math.isfinite(when): raise ValueError
            return {"id": id, "title": clean_line(title, 200), "when": int(when), "turns": clean}
        except (ValueError, TypeError, UnicodeDecodeError):
            self._quarantine(path); return None
        except OSError: return None

    def _write_talk(self, talk):
        atomic.write(self._path(talk["id"]), json.dumps(talk, ensure_ascii=False))

    def _talk_msg(self, talk):
        turns = [{"who": t["who"], "text": t["text"]} for t in talk["turns"]]
        more = False
        title = talk["title"]
        if len(turns) > 40: turns = turns[-40:]; more = True
        def make(ts, ti, mo):
            obj = {"is": "talk", "id": talk["id"], "title": ti, "turns": ts}
            if mo: obj["more"] = True
            return obj
        for _ in range(100):
            obj = make(turns, title, more)
            if json_line(obj) is not None: return obj
            if len(turns) > 1: turns = turns[1:]; more = True; continue
            if not turns:
                if title: title = ""; continue
                return make([], "", more)
            t = turns[0]
            # one turn alone is too long for a line: keep what fits, never cut a character
            lo, hi = 0, len(t["text"])
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if json_line(make([dict(t, text=t["text"][:mid])], title, more)) is not None: lo = mid
                else: hi = mid - 1
            if lo > 0:
                turns = [dict(t, text=t["text"][:lo])]
                if lo < len(t["text"]): more = True
                continue
            if title:
                lo_t, hi_t = 0, len(title)
                while lo_t < hi_t:
                    mid = (lo_t + hi_t + 1) // 2
                    if json_line(make([dict(t, text="")], title[:mid], more)) is not None: lo_t = mid
                    else: hi_t = mid - 1
                title = title[:lo_t]
                continue
            return make([], "", more)
        return make([], "", more)

    def _send(self, app, obj):
        if app: app.send(obj)

    def _say(self, app, text): self._send(app, {"is": "say", "text": clean_line(text)})

    def _send_piece_text(self, app, id, text):
        """As many piece lines as the text needs; each line stays under LINE bytes."""
        while text:
            lo, hi = 1, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if json_line({"is": "piece", "id": id, "text": text[:mid]}) is not None: lo = mid
                else: hi = mid - 1
            app.send({"is": "piece", "id": id, "text": text[:lo]})
            text = text[lo:]

    # ---- commands from the app ----
    def command(self, app, obj):
        with self.lock:
            if self.client is not app: return
            do = obj.get("do")
            if do == "list": return self.cmd_list(app)
            if do == "open": return self.cmd_open(app, obj)
            if do == "new": return self.cmd_new(app)
            if do == "ask": return self.cmd_ask(app, obj)
            if do == "stop": return self.cmd_stop()
            if do == "remove": return self.cmd_remove(app, obj)

    def cmd_list(self, app):
        rows = []
        try: entries = list(os.scandir(self.ai_dir))
        except OSError: entries = []
        for e in entries:
            if not e.name.endswith(".json") or not e.is_file(): continue
            id = e.name[:-5]
            if not valid_id(id): continue
            try: mt = e.stat().st_mtime_ns
            except OSError: mt = 0
            talk = self._load_talk(id)
            if talk and talk["turns"]: rows.append((talk, mt))  # empty talks stay on disk but out of the list
        rows.sort(key=lambda x: (x[0]["when"], x[1], x[0]["id"]), reverse=True)
        talks = [{"id": t["id"], "title": t["title"], "when": t["when"]} for t, _ in rows[:200]]
        obj = {"is": "list", "talks": talks}
        while json_line(obj) is None and talks: talks.pop(); obj = {"is": "list", "talks": talks}
        self._send(app, obj)

    def cmd_open(self, app, obj):
        id = obj.get("id")
        talk = self._load_talk(id) if isinstance(id, str) else None
        if not talk and isinstance(id, str) and id in self.pending:
            talk = {"id": id, "title": "", "when": 0, "turns": []}
        if not talk: return self._say(app, "That talk is not there.")
        self._send(app, self._talk_msg(talk))

    def cmd_new(self, app):
        id = secrets.token_hex(4)
        while os.path.exists(self._path(id)) or id in self.pending: id = secrets.token_hex(4)
        self.pending.add(id)
        self._send(app, {"is": "talk", "id": id, "title": "", "turns": []})

    def cmd_remove(self, app, obj):
        id = obj.get("id")
        if not valid_id(id): return
        if self.q and self.q.id == id: self._finish_locked(self.q, "removed")
        self.pending.discard(id)
        path = self._path(id)
        if not os.path.exists(path): return
        os.makedirs(self.gone_dir, 0o700, exist_ok=True)
        dest = os.path.join(self.gone_dir, id + ".json")
        i = 2
        while os.path.exists(dest):
            dest = os.path.join(self.gone_dir, id + ".%d.json" % i); i += 1
        try: os.replace(path, dest)
        except OSError: pass

    def cmd_ask(self, app, obj):
        id, text = obj.get("id"), obj.get("text")
        id_for_done = id if isinstance(id, str) else ""
        if not isinstance(text, str) or not (1 <= len(text) <= 8000):
            return self._send(app, {"is": "done", "id": id_for_done, "ok": False, "why": "A question must have 1 to 8000 characters."})
        talk = self._load_talk(id) if isinstance(id, str) else None
        if not talk and isinstance(id, str) and id in self.pending:
            talk = {"id": id, "title": "", "when": int(time.time()), "turns": []}
        if not talk:
            return self._send(app, {"is": "done", "id": id_for_done, "ok": False, "why": "That talk is not there."})
        if self.q and self.q.id != id: self._finish_locked(self.q, "stop")  # he has moved on to another talk: that answer stays as far as it is
        if self.q:
            return self._send(app, {"is": "done", "id": id, "ok": False, "why": "One question is already running."})
        text = safe(text)
        talk["turns"].append({"who": "me", "text": text})
        if not talk["title"]: talk["title"] = text[:60]
        talk["when"] = int(time.time())
        try: self._write_talk(talk)
        except OSError:
            return self._send(app, {"is": "done", "id": id_for_done, "ok": False, "why": "The Mac could not save the question."})
        self.pending.discard(id)
        prompt = "This is the talk so far.\n\n" + "\n".join(("Me: " if t["who"] == "me" else "AI: ") + t["text"] for t in talk["turns"]) + "\n"
        q = Question(self, id, prompt, self.timeout)
        err = q.start()
        if err:
            self.log("ai: ask could not start")
            return self._send(app, {"is": "done", "id": id, "ok": False, "why": err})
        self.q = q
        self.log("ai: ask %s" % id)

    def cmd_stop(self):
        if self.q: self._finish_locked(self.q, "stop")

    # ---- while a question runs ----
    def _append(self, q, text):
        if not text: return
        q.answer.append(text)
        if not q.pending: q.window_start = time.monotonic()
        q.pending.append(text)

    def child_line(self, q, obj):
        """A JSON line from the child. True: the result was seen, stop reading."""
        with self.lock:
            if q.finished or self.q is not q: return True
            typ = obj.get("type")
            if typ == "stream_event":
                ev = obj.get("event")
                if isinstance(ev, dict) and ev.get("type") == "content_block_delta":
                    delta = ev.get("delta")
                    if isinstance(delta, dict) and delta.get("type") == "text_delta":
                        text = delta.get("text")
                        if isinstance(text, str) and text:
                            q.saw_delta = True
                            self._append(q, q.light.feed(text))
                return False
            if typ == "result":
                is_err = bool(obj.get("is_error")) or (isinstance(obj.get("subtype"), str) and obj["subtype"].lower().startswith("error"))
                if is_err:
                    self._finish_locked(q, "result", (False, self._result_why(obj)))
                else:
                    if not q.saw_delta:
                        text = obj.get("result")
                        if isinstance(text, str) and text: self._append(q, q.light.feed(text))
                    self._finish_locked(q, "result", (True, ""))
                return True
            return False

    def _result_why(self, obj):
        raw = obj.get("result") if isinstance(obj.get("result"), str) else ""
        low = (raw + " " + str(obj.get("subtype") or "")).lower()
        if re.search(r"limit|quota|credit|usage|too many|rate.?limit|exceed|out of", low):
            return "The limit for Claude is used up for now."
        if re.search(r"network|connect|offline|internet|dns|getaddrinfo|resolve|socket|fetch|econn|enotfound|timed? ?out|unreachable|no route", low):
            return "The Mac has no network for Claude."
        if re.search(r"sign.?in|log.?in|auth|api.?key|unauthor|token", low):
            return "Claude needs a sign-in on the Mac."
        return "Claude could not give an answer."

    def flush_piece(self, q, now=None):
        with self.lock:
            if q.finished or self.q is not q or not q.pending: return
            now = time.monotonic() if now is None else now
            if q.window_start is not None and now - q.window_start < PIECE: return
            text = "".join(q.pending); q.pending.clear()
            # one piece at a time, at most 4 a second: the rest waits for the next turn
            lo, hi = 1, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if json_line({"is": "piece", "id": q.id, "text": text[:mid]}) is not None: lo = mid
                else: hi = mid - 1
            part, rest = text[:lo], text[lo:]
            if rest: q.pending.append(rest); q.window_start = now
            else: q.window_start = None
            if self.client is not None: self._send_piece_text(self.client, q.id, part)

    def _finish_locked(self, q, reason, outcome=None):
        if q.finished: return
        q.finished = True
        q.stop_child()
        tail = q.light.finish()
        if tail: self._append(q, tail)
        if reason == "result" and outcome: ok, why = outcome
        elif reason == "stop": ok, why = True, "Stopped."
        elif reason == "removed": ok, why = True, "Stopped."
        elif reason == "timeout": ok, why = False, "Claude did not answer in time."
        elif reason == "exit": ok, why = False, "The Claude program stopped before it answered."
        elif reason in ("lost", "shutdown"):
            ok, why = False, "Stopped."
        else: ok, why = False, "Claude could not give an answer."
        answer = "".join(q.answer)
        talk = self._load_talk(q.id)
        save_failed = False
        if talk is not None:
            if answer: talk["turns"].append({"who": "ai", "text": answer})
            talk["when"] = int(time.time())
            try: self._write_talk(talk)
            except OSError:
                save_failed = True; self.log("ai: could not save the talk")
        pending = "".join(q.pending); q.pending.clear(); q.window_start = None
        app = self.client if self.q is q else None
        if app is not None:
            if pending: self._send_piece_text(app, q.id, pending)
            if save_failed: self._say(app, "The Mac could not save the talk.")
            app.send({"is": "done", "id": q.id, "ok": bool(ok), "why": why})
        q.done.set()
        if self.q is q: self.q = None
        self.log("ai: %s %s" % (q.id, "done" if ok else "failed"))

    def worker(self, q):
        p = q.p
        try: fd = p.stdout.fileno()
        except (AttributeError, OSError, ValueError): fd = None
        buf, dropping = b"", False
        try:
            while not q.done.is_set() and fd is not None:
                now = time.monotonic()
                if q.deadline is not None and now >= q.deadline:
                    with self.lock: self._finish_locked(q, "timeout")
                    break
                self.flush_piece(q, now)
                if q.done.is_set(): break
                wait = 0.05 if q.deadline is None else min(0.05, max(0.0, q.deadline - now))
                try: ready = select.select([fd], [], [], wait)[0]
                except (OSError, ValueError): break
                if not ready: continue
                try: chunk = os.read(fd, 65536)
                except OSError: chunk = b""
                if not chunk: break
                buf += chunk
                stop = False
                while True:
                    i = buf.find(b"\n")
                    if i < 0: break
                    line, buf = buf[:i], buf[i + 1:]
                    if dropping: dropping = False; continue
                    if len(line) > 4 * 1024 * 1024: continue
                    if not line.strip(): continue
                    try: obj = json.loads(line.decode("utf-8"))
                    except (ValueError, UnicodeDecodeError): continue
                    if not isinstance(obj, dict): continue
                    if self.child_line(q, obj): stop = True; break
                if stop: break
                if len(buf) > 4 * 1024 * 1024:
                    if dropping: buf = b""
                    else: dropping = True; buf = b""
        finally:
            if not q.done.is_set():
                with self.lock: self._finish_locked(q, "exit")
            try: p.stdout.close()
            except Exception: pass


class Question:
    def __init__(self, svc, id, prompt, timeout):
        self.svc, self.id, self.prompt, self.timeout = svc, id, prompt, timeout
        self.done, self.finished = threading.Event(), False
        self.p, self.folder, self.worker, self.deadline = None, None, None, None
        self.light = Light()
        self.answer, self.pending, self.window_start = [], [], None
        self.saw_delta = False

    def start(self):
        """Starts the child and its reader; returns None or one plain sentence of trouble."""
        name = os.environ.get("ALPINE_CLAUDE")
        if name and os.sep in name: program = os.path.abspath(name)
        elif name: program = shutil.which(name)
        else: program = shutil.which("claude")
        if not program and not name:
            for p in (os.path.expanduser("~/.local/bin/claude"), "/opt/homebrew/bin/claude", "/usr/local/bin/claude"):
                if os.path.isfile(p) and os.access(p, os.X_OK): program = p; break
        if not program or not os.path.isfile(program) or not os.access(program, os.X_OK):
            return "The Claude program is missing on the Mac."
        folder = tempfile.mkdtemp(prefix="alpine-ai-")
        self.folder = folder
        env = {k: os.environ[k] for k in ALLOWED_ENV if k in os.environ}
        cmd = [program, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--model", MODEL, "--no-session-persistence", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--system-prompt", SYSTEM_PROMPT]
        try:
            p = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
        except FileNotFoundError:
            shutil.rmtree(folder, ignore_errors=True); self.folder = None
            return "The Claude program is missing on the Mac."
        except OSError:
            shutil.rmtree(folder, ignore_errors=True); self.folder = None
            return "The Claude program could not be started on the Mac."
        self.p = p
        self.svc.guard_say(b"+ %d\n" % p.pid)
        self.deadline = time.monotonic() + self.timeout
        def feed_stdin():
            try:
                p.stdin.write(self.prompt.encode("utf-8", "replace")); p.stdin.flush()
            except (OSError, ValueError): pass
            finally:
                try: p.stdin.close()
                except (OSError, ValueError): pass
        threading.Thread(target=feed_stdin, daemon=True).start()
        self.worker = threading.Thread(target=self.svc.worker, args=(self,), daemon=True)
        self.worker.start()
        return None

    def stop_child(self):
        p = self.p
        if p:
            try: os.killpg(p.pid, signal.SIGKILL)
            except OSError: pass
            self.svc.guard_say(b"- %d\n" % p.pid)
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try: os.killpg(p.pid, signal.SIGKILL)
                except OSError: pass
                try: p.wait(timeout=1)
                except subprocess.TimeoutExpired: pass
            self.p = None
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True); self.folder = None


class App:
    """One app on the Kindle; a thread sends its lines, nobody else waits for a slow Kindle."""
    def __init__(self, conn):
        self.conn, self.cond = conn, threading.Condition()
        self.queue, self.closed = collections.deque(), False
        threading.Thread(target=self.writer, daemon=True).start()

    def send(self, obj):
        data = json_line(obj)
        if data is None: return
        with self.cond:
            if self.closed: return
            self.queue.append(data); self.cond.notify()

    def writer(self):
        try:
            while True:
                with self.cond:
                    while not self.closed and not self.queue: self.cond.wait()
                    if self.closed: return
                    data = self.queue.popleft()
                self.conn.sendall(data)
        except OSError: self.close()

    def close(self):
        with self.cond:
            if self.closed: return
            self.closed = True; self.queue.clear(); self.cond.notify()
        try: self.conn.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        try: self.conn.close()
        except OSError: pass


def serve(folder, log, with_link=True, ending=None):
    """Runs until a signal. Without the link it is for tries on the Mac."""
    ending = ending or threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(s, lambda *a: ending.set())
    serv = Service(folder, log); serv.start(); lk = None
    if with_link: import link; lk = link.Link(serv.sock, lambda: serv.client is not None, log, port=PORT); lk.start()
    log("ai: started")
    while not ending.wait(1): pass
    # stop the service first: it kills the child group at once, before the link may wait on ssh
    serv.stop()
    if lk: lk.stop()
    log("ai: ended")

if __name__ == "__main__":   # ai.py FOLDER: the service without the Kindle, its socket in FOLDER
    serve(sys.argv[1], lambda t: print(t, flush=True), with_link=False)
