"""`alpine sharerun`: what the Kindle sends to the Mac (contract: apps/SPEC-share.md).
The Kindle's apps put items into /mnt/us/to-mac and say `go` on port 18085 (our link brings that to a Unix socket here). We fetch each item whole and
checked (length and SHA-256), put it safely on the Mac, and only then remove it on the Kindle. A cut line at any point loses nothing and doubles nothing:
run/share.json holds the last 500 names that are done, and for the one in work where its file goes. Titles, texts and file names are never logged."""
import collections, hashlib, json, os, posixpath, re, secrets, select, shlex, socket, subprocess, threading, time
import atomic, sync

PORT = 18085
QUEUE = "/mnt/us/to-mac"
ROOT = "/mnt/us/"
FOLDER = "From the Kindle"         # in ~/Kindle
EVERY, RETRY, GIVE = 60, 15, .25              # s between looks while the link is up; s a `go` waits for the answer (the app waits 300 ms)
KEEP, MAX_TEXT = 500, 65536
NAME = re.compile(r"[0-9]{1,12}-[0-9]{1,10}-[0-9]{1,10}\.item")
TMP = ".alpine-share-"             # not ".alpine-sync-": a sync cleans those up while we may still write


class Retry(Exception): pass       # the line was cut or the Kindle is away: try again later, keep everything
class Refuse(Exception): pass      # this item is not ours to take: it goes to to-mac/refused on the Kindle, nothing is deleted


def safe_path(p):
    """A tablet path we take a file from: under /mnt/us, plain, no `..`, no odd characters."""
    return (isinstance(p, str) and p.startswith(ROOT) and len(p) < 1000 and not re.search(r"[\x00-\x1f\x7f]", p)
            and posixpath.normpath(p) == p and ".." not in p.split("/"))


def parse(raw):
    """(kind, title, from, path, text, app) of one item, or Refuse."""
    head, sep, body = raw.partition(b"\n\n")
    if not sep: raise Refuse("no empty line")
    try: lines, text = head.decode("utf-8").split("\n"), body.decode("utf-8")
    except UnicodeError: raise Refuse("not UTF-8")
    f = {}
    for l in lines:
        k, _, v = l.partition(" ")
        if k not in ("kind", "app", "title", "from", "path") or k in f: raise Refuse("header")
        f[k] = v
    kind = f.get("kind")
    if kind == "text":
        if not text.strip() or len(text.encode()) > MAX_TEXT or "path" in f: raise Refuse("text")
    elif kind == "file":
        if text or not safe_path(f.get("path")): raise Refuse("path")
    else: raise Refuse("kind")
    return kind, f.get("title", ""), f.get("from", ""), f.get("path"), text, f.get("app", "")


def clean_name(n, limit=100):
    n = re.sub(r"[/:\x00-\x1f\x7f]", "_", n).strip(" .")
    return n[:limit].rstrip(" .")


class Box:
    """~/Kindle/From the Kindle: what an agent that knows nothing finds. Every item is a Markdown note `YYYY-MM-DD HH.MM Title.md` (header, then the text);
    a file or a picture lies beside its note. Nothing is ever overwritten. LATEST.md holds the newest note. Also used by the browser service (web pages)."""
    def __init__(self, home, wall=time.localtime):
        self.dest, self.wall = os.path.join(home, sync.KINDLE, FOLDER), wall

    def stamp(self): return time.strftime("%Y-%m-%d %H.%M", self.wall())

    def free(self, name):
        os.makedirs(self.dest, exist_ok=True)
        return os.path.join(self.dest, sync._unique_in_dir(self.dest, name))

    def note(self, title, kind, app, source, files=(), body="", item=None, me=None):
        """The Markdown note: header lines, then `---`, then the text. files: (label, path)."""
        h = ["# " + (title.strip() or "Shared from the Kindle"), "", "- kind: " + kind]
        if app: h.append("- app: " + app)
        if source: h.append("- source: " + source)
        h.append("- time: " + time.strftime("%Y-%m-%d %H:%M", self.wall()))
        h += ["- %s: %s" % f for f in files]
        if item: h.append("- id: " + item)
        return "\n".join(h) + "\n\n---\n\n" + body + ("" if body.endswith("\n") or not body else "\n")

    def write(self, final, data, tmp_name=None):
        """The bytes, safely: hidden file, fsync, linked to its final name (FileExistsError if taken), directory synced."""
        os.makedirs(self.dest, exist_ok=True)
        tmp = os.path.join(self.dest, TMP + secrets.token_hex(8) + ".tmp")
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(data if isinstance(data, bytes) else data.encode("utf-8")); f.flush(); os.fsync(f.fileno())
            os.chmod(tmp, 0o644); self.put(tmp, final)
        except BaseException:
            try: os.unlink(tmp)
            except OSError: pass
            raise

    def put(self, tmp, final, keep=False):
        try: sync._place_temp(tmp, final, keep=keep)
        finally:
            if not keep:
                try: os.unlink(tmp)
                except OSError: pass
        fd = os.open(self.dest, os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)

    def latest(self, content):
        atomic.write(os.path.join(self.dest, "LATEST.md"), content, mode=0o644)

    def items(self, n=1):
        """(path, content) of the newest n notes, newest first."""
        try: names = [e for e in os.scandir(self.dest) if e.name.endswith(".md") and e.name != "LATEST.md" and e.is_file()]
        except OSError: return []
        names.sort(key=lambda e: (e.stat().st_mtime, e.name), reverse=True)
        out = []
        for e in names[:n]:
            try:
                with open(e.path, encoding="utf-8", errors="replace") as f: out.append((e.path, f.read()))
            except OSError: pass
        return out


def source_line(title, source, app):
    return "(%s)" % ", ".join(x for x in (title.strip(), source.strip(), app.strip()) if x)


def deposit_web(home, page, wall=time.localtime, notify=None, clip=None, picture=None):
    """A page from the browser service into the folder: a PNG of what he saw and a note with the whole text. page: title, url, text, png. Gives the note's path."""
    box = Box(home, wall)
    title = (page.get("title") or "").strip() or "Web page"
    base = "%s %s" % (box.stamp(), clean_name(title) or "Web page")
    os.makedirs(box.dest, exist_ok=True)
    n = 1
    while True:
        stem = base if n == 1 else "%s %d" % (base, n)
        md, png = os.path.join(box.dest, stem + ".md"), os.path.join(box.dest, stem + ".png")
        if not os.path.lexists(md) and not os.path.lexists(png): break
        n += 1
    note = box.note(title, "web page", "Web", page.get("url", ""), [("screenshot", png), ("file", md)], page.get("text") or "(no text was found on this page)")
    while True:
        wrote_png = False
        try:
            box.write(png, page["png"]); wrote_png = True
            box.write(md, note)
            break
        except FileExistsError:
            if wrote_png:
                try: os.unlink(png)
                except OSError: pass
            n += 1
            stem = "%s %d" % (base, n)
            md, png = os.path.join(box.dest, stem + ".md"), os.path.join(box.dest, stem + ".png")
            note = box.note(title, "web page", "Web", page.get("url", ""), [("screenshot", png), ("file", md)], page.get("text") or "(no text was found on this page)")
    box.latest(note)
    words = "%s\n%s" % (title, page.get("url", ""))
    try: (picture or (clipboard_picture if not clip else lambda path, text: clip(text)))(png, words)
    except (OSError, subprocess.SubprocessError):
        try: (clip or clipboard)(words)
        except (OSError, subprocess.SubprocessError): pass
    try: (notify or notification)(title)
    except (OSError, subprocess.SubprocessError): pass
    return md


def notification(title):
    """One macOS notification: only the title (a file's title is its own, nothing else of the item)."""
    subprocess.run(["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "From the Kindle"', "-e", "end run", title or "New item"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)

def clipboard(text):
    subprocess.run(["pbcopy"], input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=True)


PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic")
# One item with two forms: the picture (always as PNG, every app takes that) and the words, for a place that takes no picture. No window, no focus.
PICTURE_JS = """ObjC.import('AppKit');
function run(a) {
    let png = $.NSData.dataWithContentsOfFile(a[0]);
    if (!/\\.png$/i.test(a[0])) png = $.NSBitmapImageRep.imageRepWithData($.NSImage.alloc.initWithContentsOfFile(a[0]).TIFFRepresentation).representationUsingTypeProperties(4, $());
    if (png.isNil() || !png.length) throw Error('no picture');
    const words = $.NSString.alloc.initWithDataEncoding($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile, 4);
    const board = a[1] ? $.NSPasteboard.pasteboardWithName(a[1]) : $.NSPasteboard.generalPasteboard, item = $.NSPasteboardItem.alloc.init;
    item.setDataForType(png, 'public.png');
    if (words.length) item.setStringForType(words, 'public.utf8-plain-text');
    board.clearContents;
    if (!board.writeObjects($([item]))) throw Error('not taken');
}"""


def clipboard_picture(path, text="", board=""):
    """A picture file on the clipboard, with its words beside it. board: another clipboard than his, for tests."""
    subprocess.run(["osascript", "-l", "JavaScript", "-e", PICTURE_JS, path, board], input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=True)


# ---- Mac to Kindle: `alpine send https://...`, `alpine send -`, `alpine send --clipboard` ----
NOTES = "/mnt/us/notes"
# On the Kindle: the note is written under a hidden name, checked by length, then renamed; a name that exists gets " 2", " 3" ...; never over another note.
# No hard links: the Kindle's drive is FAT and refuses them (seen on the device, 20 Dec 2026).
NOTE_SCRIPT = """folder=%(dir)s; mkdir -p "$folder" && cd "$folder" || exit 1
part=.alpine-$$.part
cleanup() { [ -n "$part" ] && rm -f "$part"; }
trap cleanup EXIT
trap 'cleanup; exit 129' HUP
trap 'cleanup; exit 130' INT
trap 'cleanup; exit 143' TERM
now=$(date +%%s)
for old in ./.alpine-*.part; do
  [ -f "$old" ] || continue
  [ "$old" = "./$part" ] && continue
  b=${old#./}; b=${b#.alpine-}; b=${b%%.part}
  case "$b" in ""|*[!0-9]*) continue;; esac
  st=$(stat -c %%Y "$old" 2>/dev/null) || st=$(stat -f %%m "$old" 2>/dev/null) || st=
  [ -n "$st" ] && [ $((now - st)) -ge 300 ] && rm -f "$old"
done
cat > "$part" && [ "$(wc -c < "$part")" -eq %(size)d ] || { cleanup; exit 2; }
sync "$part" 2>/dev/null || sync
name=%(name)s; file="$name.txt"; i=2
until [ ! -e "./$file" ] && mv -n "$part" "./$file" 2>/dev/null && [ ! -e "$part" ]; do [ $i -gt 999 ] && { cleanup; exit 3; }; file="$name $i.txt"; i=$((i + 1)); done
part=
sync "$folder" 2>/dev/null || sync
printf '%%s\\n' "$file" """

def send_text(ssh, text, wall=time.localtime):
    """Puts text as a note `From the Mac YYYY-MM-DD HH.MM.txt` into the Kindle's notes. Gives the name it got. Raises OSError."""
    data = text.encode("utf-8")
    if not text.strip(): raise OSError("nothing to send")
    if len(data) > 1 << 20: raise OSError("too long to send as a note")
    if not data.endswith(b"\n"): data += b"\n"
    name = time.strftime("From the Mac %Y-%m-%d %H.%M", wall())
    script = NOTE_SCRIPT % {"dir": shlex.quote(NOTES), "size": len(data), "name": shlex.quote(name)}
    r = subprocess.run([*ssh, script], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
    if r.returncode or not r.stdout.strip(): raise OSError("the Kindle did not take the note (%d)" % r.returncode)
    return r.stdout.decode().strip()


def want_open(run, address):
    """Leaves an address for the browser service (it opens it when the Kindle has Web open). One address; a newer one replaces it. Gives the file."""
    if not re.fullmatch(r"https?://[^\s/][^\s]*", address): raise ValueError("not a web address")
    os.makedirs(run, mode=0o700, exist_ok=True)
    final = os.path.join(run, "open-url")
    atomic.write(final, address + "\n")
    return final


def take_open(run):
    """The address that `want_open` left, once (the file is gone after it), or None."""
    p, taken = os.path.join(run, "open-url"), os.path.join(run, ".open-url.taken")
    try: os.replace(p, taken)
    except OSError: return None
    try:
        with open(taken, encoding="utf-8") as f: a = f.read().strip()
    except (OSError, UnicodeError): a = ""
    try: os.unlink(taken)
    except OSError: pass
    return a if re.fullmatch(r"https?://[^\s/][^\s]*", a) else None


class Sharer:
    """One pass over the queue on the Kindle. `ssh` is a command prefix as sync.py takes it."""
    def __init__(self, home, run, log=print, notify=notification, clip=clipboard, wall=time.localtime, picture=None):
        self.picture = picture or (clipboard_picture if clip is clipboard else lambda path, text: clip(text))   # a test with its own clip never reaches his clipboard
        self.home, self.run, self.log, self.notify, self.clip, self.wall = home, run, log, notify, clip, wall
        self.box = Box(home, wall); self.dest = self.box.dest
        self.state_path = os.path.join(run, "share.json")
        self.lock = threading.Lock()
        self.done, self.pending = collections.deque(), {}
        try:
            with open(self.state_path) as f: s = json.load(f)
            self.done = collections.deque([n for n in s.get("done", []) if isinstance(n, str)], KEEP)
            self.pending = {k: v for k, v in s.get("pending", {}).items() if isinstance(k, str) and isinstance(v, list) and all(isinstance(p, str) for p in v)}
        except (OSError, ValueError, AttributeError): pass

    def save(self):
        os.makedirs(self.run, 0o700, exist_ok=True)
        atomic.write(self.state_path, json.dumps({"done": list(self.done), "pending": self.pending}))

    def finish(self, name):
        self.pending.pop(name, None)
        if name not in self.done: self.done.append(name)
        self.save()

    # ---- the Kindle's side ----
    def names(self, ssh):
        rc, out, _ = sync._call(ssh, "ls -1 %s 2>/dev/null; exit 0" % QUEUE)
        if rc: raise Retry("list")
        return sorted(n for n in out.decode("utf-8", "replace").split("\n") if NAME.fullmatch(n))

    def fetch_item(self, ssh, name):
        """One item's bytes, whole: the Kindle says SHA-256 and length first, and both must fit."""
        script = ('f=' + QUEUE + '/' + name + '; [ -f "$f" ] || exit 3; h=$(sha256sum < "$f" 2>/dev/null) || h=$(shasum -a 256 < "$f" 2>/dev/null) || exit 4; '
                  'echo "${h%% *}"; wc -c < "$f"; cat "$f"')
        rc, out, _ = sync._call(ssh, script)
        if rc == 3: return None   # gone: somebody took it
        head = out.split(b"\n", 2)
        if rc or len(head) < 3: raise Retry("fetch")
        sha, size, raw = head[0].decode("ascii", "replace"), head[1].strip(), head[2]
        if not size.isdigit() or int(size) != len(raw) or hashlib.sha256(raw).hexdigest() != sha: raise Retry("cut")
        return raw

    def remove(self, ssh, name):
        rc, _, _ = sync._call(ssh, "rm -f -- %s/%s" % (QUEUE, name))
        if rc: raise Retry("remove")

    def refuse(self, ssh, name, why):
        self.log("share: one item refused (%s)" % why)
        script = ('mkdir -p {q}/refused || exit 1; dst={q}/refused/{n}; i=2; '
                  'while [ -e "$dst" ] || [ -L "$dst" ]; do dst={q}/refused/{n}.$i; i=$((i+1)); [ $i -gt 999 ] && exit 1; done; '
                  'mv -n -- {q}/{n} "$dst" || exit 1; [ ! -e {q}/{n} ] && [ ! -L {q}/{n} ] || exit 1').format(q=QUEUE, n=name)
        rc, _, _ = sync._call(ssh, script)
        if rc: raise Retry("refuse")
        self.finish(name)

    # ---- the Mac's side ----
    def resume(self, name):
        """The item was cut in the middle of its move. Its note there (with `id: NAME`) and its file: done. Else our note is taken away, and the item is fetched again."""
        paths = self.pending.get(name) or []
        if paths and os.path.isfile(paths[-1]) and os.path.isfile(paths[0]):
            try:
                with open(paths[0], encoding="utf-8") as f: content = f.read()
                if ("- id: " + name) in content:
                    self.box.latest(content)   # the cut may have come before LATEST.md was written
                    self.finish(name); return True
            except (OSError, UnicodeError): pass
        for p in paths:
            if not p.endswith(".md"): continue
            try:
                with open(p, encoding="utf-8") as f: mine = ("- id: " + name) in f.read()
                if mine: os.unlink(p)
            except (OSError, UnicodeError): pass
        self.pending.pop(name, None)
        return False

    def plan(self, name, paths): self.pending[name] = paths; self.save()

    def take_file(self, ssh, name, path, title, frm, app):
        # every call looks at the path again: it must lead to a plain file under /mnt/us (links are followed, then checked), else nothing is read
        pre = ('p=$(readlink -f -- %s) || exit 4; case "$p" in %s*) ;; *) exit 5;; esac; [ -f "$p" ] || exit 6; ' % (sync.shlex.quote(path), ROOT))
        rc, out, _ = sync._call(ssh, pre + 'h=$(sha256sum < "$p" 2>/dev/null) || h=$(shasum -a 256 < "$p" 2>/dev/null) || exit 7; echo "${h%% *}"; wc -c < "$p"', timeout=120)
        if rc in (4, 5, 6): raise Refuse("path")
        lines = out.decode("ascii", "replace").split("\n")
        if rc or len(lines) < 3 or not lines[1].strip().isdigit() or not re.fullmatch(r"[0-9a-f]{64}", lines[0]): raise Retry("stat")
        want, size = lines[0], int(lines[1])
        fname = self.clean(os.path.basename(path))
        md_base = "%s %s.md" % (self.box.stamp(), clean_name(title) or clean_name(fname))
        md = self.box.free(md_base)
        final = self.box.free(fname)
        self.plan(name, [md, final])
        tmp = os.path.join(self.dest, TMP + secrets.token_hex(8) + ".tmp")
        placed = False
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "wb") as f:
                p = subprocess.Popen(sync._argv(ssh) + [pre + 'cat "$p"'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, bufsize=0)
                try: rc = sync._receive_download(p, f)
                finally:
                    if p.poll() is None: sync._kill(p)
                    sync._close_pipes(p)
                f.flush(); os.fsync(f.fileno())
            if rc or os.path.getsize(tmp) != size or sync._sha256_file(tmp) != want: raise Retry("cut")
            os.chmod(tmp, 0o644)
            while True:
                try: self.box.put(tmp, final, keep=True); break
                except FileExistsError:
                    final = self.box.free(fname); self.plan(name, [md, final])
            tmp = None
            placed = True
            note = self.box.note(title or fname, "file", app, frm, [("file", final)], item=name)
            while True:
                try: self.box.write(md, note); break
                except FileExistsError:
                    md = self.box.free(md_base); self.plan(name, [md, final])
        except BaseException:
            ours = placed or (tmp is not None and not os.path.exists(tmp))
            if ours:   # roll back our own placed file and note: the item is fetched again whole
                for p in (final, md):
                    try: os.unlink(p)
                    except OSError: pass
            elif tmp:
                try: os.unlink(tmp)
                except OSError: pass
            raise
        self.box.latest(note)
        return final

    @staticmethod
    def clean(n):
        n = re.sub(r"[/:\x00-\x1f\x7f]", "_", n).strip() or "file"
        return n[:200] if not n.startswith(".") else "file" + n

    def one(self, ssh, name):
        """True when this item is on the Mac and gone from the Kindle."""
        if name in self.done: self.remove(ssh, name); return True   # taken before, only the removing was cut
        if name in self.pending and self.resume(name): self.remove(ssh, name); return True
        raw = self.fetch_item(ssh, name)
        if raw is None: return False
        try:
            kind, title, frm, path, text, app = parse(raw)
            if kind == "file":
                final = self.take_file(ssh, name, path, title, frm, app)
                if final.lower().endswith(PICTURES):
                    try: self.picture(final, source_line(title, frm, app))
                    except (OSError, subprocess.SubprocessError): self.log("share: the picture could not be put on the clipboard")
            else:
                md = self.box.free("%s %s.md" % (self.box.stamp(), clean_name(title) or "Text"))
                self.plan(name, [md])
                note = self.box.note(title or "Text", "text", app, frm, [("file", md)], text, item=name)
                self.box.write(md, note); self.box.latest(note)
                try: self.clip(text.rstrip("\n") + "\n\n" + source_line(title, frm, app))
                except (OSError, subprocess.SubprocessError): self.log("share: the clipboard could not be set")
        except Refuse as e: self.refuse(ssh, name, str(e)); return True
        self.finish(name)
        try: self.notify(title or ("a file" if kind == "file" else "a text"))
        except (OSError, subprocess.SubprocessError): pass
        self.remove(ssh, name)
        return True

    def cycle(self, ssh):
        """All items, in order of their names. Gives the number taken; Retry if the Kindle was not whole."""
        with self.lock:
            n = 0
            for name in self.names(ssh):
                if self.one(ssh, name): n += 1
            if n: self.log("share: %d item%s from the Kindle" % (n, "s" * (n != 1)))
            return n


class Service:
    """The socket the link leads to: `go` starts a pass and gets `here` at once while the link is up; without a link `wait` after GIVE s."""
    def __init__(self, sock, sharer, ssh, log=print):
        self.sock, self.sharer, self.ssh, self.log = sock, sharer, ssh, log
        self.cond, self.req, self.seen, self.ok_upto, self.ending, self.busy, self.next, self.fine = threading.Condition(), 0, 0, 0, False, False, 0, True   # fine: the last pass got through

    def start(self):
        try: os.unlink(self.sock)
        except OSError: pass
        self.ear = socket.socket(socket.AF_UNIX); self.ear.bind(self.sock); os.chmod(self.sock, 0o600); self.ear.listen(8)
        threading.Thread(target=self.listen, daemon=True).start(); threading.Thread(target=self.work, daemon=True).start()

    def stop(self):
        with self.cond: self.ending = True; self.cond.notify_all()
        try: self.ear.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        self.ear.close()
        try: os.unlink(self.sock)
        except OSError: pass

    def kick(self):
        with self.cond: self.req += 1; self.cond.notify_all(); return self.req

    def listen(self):
        while True:
            try: conn, _ = self.ear.accept()
            except OSError: return
            threading.Thread(target=self.hear, args=(conn,), daemon=True).start()

    def hear(self, conn):
        try:
            conn.settimeout(5)
            line = b""
            while b"\n" not in line and len(line) < 64:
                more = conn.recv(64)
                if not more: return
                line += more
            if line.split(b"\n")[0] != b"go": return
            t = self.kick(); end = time.time() + GIVE
            if self.fine and self.ssh(): conn.sendall(b"here\n"); return   # linked, and the last pass got through: the Kindle says "Copied" at once; else only when it is true
            with self.cond:
                while self.ok_upto < t and not self.ending and time.time() < end: self.cond.wait(max(.001, end - time.time()))
                answer = b"ok\n" if self.ok_upto >= t else b"wait\n"
            conn.sendall(answer)
        except OSError: pass
        finally: conn.close()

    def work(self):
        while True:
            with self.cond:
                while not self.ending and self.req == self.seen and time.time() < self.next: self.cond.wait(max(.01, self.next - time.time()))
                if self.ending: return
                t, self.seen = self.req, self.req
            ssh, good = self.ssh(), False
            if ssh:
                self.busy = True
                try: self.sharer.cycle(ssh); good = True
                except (Retry, OSError, sync.subprocess.SubprocessError) as e: self.log("share: not whole (%s); again later" % (e if isinstance(e, Retry) else type(e).__name__))
                except Exception as e: self.log("share: failed (%s)" % type(e).__name__)
                finally: self.busy = False
            with self.cond:
                self.fine = good or not ssh
                self.next = time.time() + (EVERY if good else RETRY)
                if good: self.ok_upto = max(self.ok_upto, t); self.cond.notify_all()


def way(lk):
    """The ssh words for the way the link has now. Always link.to(): the Kindle's Wi-Fi address changes, and the one in the ssh config may be another device's
    by now (22 Dec 2026: the link was up, and every item was refused there for hours)."""
    import link
    host = lk.host if lk else None
    return ["ssh", *link.to(host)] if host else None


def serve(folder, log, with_link=True, home=None):
    """The service and its link; `alpine sharerun` calls this. Ends on SIGTERM."""
    import signal, link
    ending = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(s, lambda *a: ending.set())
    sharer = Sharer(home or os.path.expanduser("~"), folder, log)
    lk = None
    svc = Service(os.path.join(folder, "share.sock"), sharer, lambda: way(lk), log)
    svc.start()
    if with_link: lk = link.Link(svc.sock, lambda: svc.busy, log, changed=svc.kick, port=PORT); lk.start()
    log("share: started")
    while not ending.wait(1): pass
    if lk: lk.stop()
    svc.stop()
    log("share: ended")
