"""Sync the Kindle's own files both ways (see TASK.md).

Tablet to Mac: /mnt/us/notes -> Kindle/Notes, /mnt/us/sketches -> Kindle/Sketches,
/mnt/us/screenshots -> Kindle/Screenshots, /mnt/us/linux/reader (*.notes, *.txt)
and /mnt/us/documents/Inkwell Clippings.txt -> Kindle/Reading.
Mac to tablet: Kindle/Send to Kindle -> /mnt/us/documents.

ssh is the command prefix that reaches the Kindle: a list of arguments such as
["ssh", "-T", "kindle"] or a string.  It is called as `ssh HOST COMMAND`, with
file bytes on stdin or stdout, as in companion/link.py.
"""
import ctypes, errno, fcntl, hashlib, json, os, re, secrets, select, shlex, signal, stat, subprocess, sys, threading, time, unicodedata

_ORIG_RENAME = os.rename
_RENAME_EXCL = 4
_RENAMEX_NP = None
if sys.platform == "darwin":
    try:
        _libc = ctypes.CDLL(None, use_errno=True)
        _libc.renamex_np.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        _libc.renamex_np.restype = ctypes.c_int
        _RENAMEX_NP = _libc.renamex_np
    except (AttributeError, OSError):
        _RENAMEX_NP = None


def _move_excl(src, dst):
    """Move src to dst without overwriting dst; atomic on macOS via renamex_np."""
    if os.rename is _ORIG_RENAME and _RENAMEX_NP is not None:
        if _RENAMEX_NP(os.fsencode(src), os.fsencode(dst), _RENAME_EXCL) == 0:
            return
        err = ctypes.get_errno()
        if err not in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL):
            raise OSError(err, os.strerror(err), src, None, dst)
    if os.path.lexists(dst):
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), src, None, dst)
    os.rename(src, dst)

_RUNNING = set()
_RUNNING_LOCK = threading.Lock()

def _spawn(argv, **kw):
    p = subprocess.Popen(argv, **kw)
    with _RUNNING_LOCK: _RUNNING.add(p)
    return p

def _forget(p):
    with _RUNNING_LOCK: _RUNNING.discard(p)

def kill_running():
    """Ends any sync child running in this process (for Supervisor.stop)."""
    with _RUNNING_LOCK: ps = list(_RUNNING)
    for p in ps: _kill(p)

KINDLE = "Kindle"
SUPPORTED = (".epub", ".pdf", ".txt", ".md", ".mobi", ".cbz", ".png", ".jpg")
FAT_BAD = set(':?*"<>|\\') | {chr(i) for i in range(32)} | {"\x7f"}
FREE_MIN = 300 * 1024 * 1024  # bytes that must stay free on the tablet
DAY = 86400
CALL_TIMEOUT = 30       # seconds of silence for a metadata command
IDLE_TIMEOUT = 30       # seconds of silence during a transfer or hash
HEARTBEAT = 5           # seconds between remote keepalive ticks during slow hash/sync
LOCK_WAIT_STEPS = 200   # 200 * 0.05 s = 10 s waiting for a live tablet upload lock
LOCK_STALE = 60         # seconds before an abandoned tablet upload lock is reaped
SOURCES = {
    "Notes": "/mnt/us/notes",
    "Sketches": "/mnt/us/sketches",
    "Screenshots": "/mnt/us/screenshots",
    "Reading": "/mnt/us/linux/reader",
}
DEST = {"Notes": "Notes", "Sketches": "Sketches", "Screenshots": "Screenshots",
        "Reading": "Reading", "Clippings": "Reading"}


def _nfc(s):
    return unicodedata.normalize("NFC", s)


def _nfd(s):
    return unicodedata.normalize("NFD", s)


def _fit_name(stem, suffix, ext, limit=255):
    full = stem + suffix + ext
    if len(full.encode("utf-8", "surrogateescape")) <= limit:
        return full
    tail = suffix + ext
    if len(tail.encode("utf-8", "surrogateescape")) > limit - 8:
        stem = stem + ext
        ext = ""
        tail = suffix
    budget = limit - len(tail.encode("utf-8", "surrogateescape"))
    b = stem.encode("utf-8", "surrogateescape")
    tag = "-" + hashlib.sha256(b).hexdigest()[:6]
    keep = max(0, budget - len(tag))
    stem = b[:keep].decode("utf-8", "ignore").rstrip(" .") + tag
    return stem + tail


def _safe_utf8(name):
    if not any(0xDC80 <= ord(c) <= 0xDCFF for c in name):
        return name
    raw = name.encode("utf-8", "surrogateescape")
    clean = "".join("_" if 0xDC80 <= ord(c) <= 0xDCFF else c for c in name)
    ext = os.path.splitext(clean)[1]
    stem = clean[:-len(ext)] if ext else clean
    tag = "-" + hashlib.sha256(raw).hexdigest()[:6]
    return _fit_name(stem, tag, ext)


def _local_pull_name(name):
    name = _safe_utf8(name)
    n = _nfd(name)
    if len(n.encode("utf-8")) <= 255:
        return n
    ext = os.path.splitext(n)[1]
    stem = n[:-len(ext)] if ext else n
    return _fit_name(stem, "", ext)


def _argv(ssh):
    if isinstance(ssh, (list, tuple)):
        argv = [os.fsdecode(a) for a in ssh]
    elif isinstance(ssh, str):
        if os.path.exists(ssh):
            argv = [ssh]
        else:
            argv = shlex.split(ssh)
    else:
        argv = list(ssh)
    if argv and os.path.basename(argv[0]) == "ssh":
        argv = [argv[0], "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15",
                "-o", "ServerAliveCountMax=3"] + argv[1:]
    return argv


def _kill(p):
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except OSError:
        try:
            p.kill()
        except OSError:
            pass
    try:
        p.wait(timeout=0.25)
    except Exception:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            try:
                p.kill()
            except OSError:
                pass
        try:
            p.wait(timeout=1)
        except Exception:
            pass


def _close_pipes(p):
    for stream in (p.stdin, p.stdout, p.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def _call(ssh, script, data=None, stdin_file=None, timeout=None):
    limit = CALL_TIMEOUT if timeout is None else timeout
    argv = _argv(ssh) + [script]
    p = _spawn(argv, stdin=stdin_file if stdin_file is not None else subprocess.PIPE,
               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    if stdin_file is None:
        try:
            if data:
                p.stdin.write(data)
            p.stdin.close()
        except OSError:
            pass
    os.set_blocking(p.stdout.fileno(), False)
    os.set_blocking(p.stderr.fileno(), False)
    fds = [p.stdout, p.stderr]
    out, err = bytearray(), bytearray()
    last = time.monotonic()
    try:
        while fds or p.poll() is None:
            left = limit - (time.monotonic() - last)
            if left <= 0:
                _kill(p); _forget(p)
                _close_pipes(p)
                return 124, bytes(out), b"timed out"
            ready, _, _ = select.select(fds, [], [], min(left, 0.25))
            for stream in ready:
                try:
                    chunk = os.read(stream.fileno(), 65536)
                except BlockingIOError:
                    continue
                except OSError:
                    chunk = b""
                if not chunk:
                    if stream in fds:
                        fds.remove(stream)
                    continue
                last = time.monotonic()
                if stream is p.stdout:
                    out.extend(chunk)
                else:
                    err.extend(chunk)
        rc = p.wait(); _forget(p)
        return rc, bytes(out), bytes(err)
    except BaseException:
        _kill(p); _forget(p)
        _close_pipes(p)
        raise


def _sha256_stream(f):
    h = hashlib.sha256()
    while True:
        b = f.read(1 << 20)
        if not b:
            break
        h.update(b)
    return h.hexdigest()


def _sha256_file(path):
    with open(path, "rb") as f:
        return _sha256_stream(f)


def _stat_key(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def _still_same(path, st0, digest):
    try:
        st1 = os.stat(path)
        return _stat_key(st1) == _stat_key(st0) and _sha256_file(path) == digest
    except OSError:
        return False


def _kindle_dir(home):
    return os.path.join(home, KINDLE)


def _scan_dir(path):
    """Map normalised name -> actual name of the regular files directly in path."""
    out = {}
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_file():
                        out[_nfc(e.name)] = e.name
                except OSError:
                    pass
    except OSError:
        pass
    return out


# ---------- remote shell scripts (BusyBox sh; also work under a Mac /bin/sh for tests) ----------

LIST_SCRIPT = r'''
if stat -c '%s %Y' / >/dev/null 2>&1; then
  SF=-c; SM='%s %Y'
elif stat -f '%z %m' / >/dev/null 2>&1; then
  SF=-f; SM='%z %m'
else
  exit 2
fi
[ -d '/mnt/us/documents' ] || [ -d '/mnt/us/notes' ] || [ -d '/mnt/us/linux/reader' ] || exit 3
now=$(date +%s)
emit() {
  local tag pre f st
  tag=$1; pre=$2
  shift 2
  [ $# -eq 0 ] && return 0
  vals=$(stat "$SF" "$SM" "$@" 2>/dev/null)
  if [ $? -eq 0 ]; then
    printf '%s\n' "$vals" | while read -r s t; do
      f=$1
      shift
      printf '%s\000%s\000%s\000%s\000' "$tag" "$pre${f##*/}" "$s" "$t" || exit 3
    done || return 3
  else
    for f in "$@"; do
      [ -f "$f" ] || continue
      st=$(stat "$SF" "$SM" "$f" 2>/dev/null) || continue
      printf '%s\000%s\000%s\000%s\000' "$tag" "$pre${f##*/}" "${st%% *}" "${st#* }" || return 3
    done
  fi
}
walk() {
  local tag pre d f
  tag=$1; pre=$2; d=$3
  [ -d "$d" ] || return 0
  [ -r "$d" ] || return 3
  set --
  for f in "$d"/* "$d"/.[!.]* "$d"/..?*; do
    if [ -d "$f" ] && [ ! -L "$f" ]; then
      walk "$tag" "$pre${f##*/}/" "$f" || return 3
    elif [ -f "$f" ]; then
      set -- "$@" "$f"
      if [ $# -ge 50 ]; then emit "$tag" "$pre" "$@" || return 3; set --; fi
    fi
  done
  emit "$tag" "$pre" "$@" || return 3
}
scan() { walk "$1" "" "$2"; }
scan Notes '/mnt/us/notes' || exit 3
scan Sketches '/mnt/us/sketches' || exit 3
scan Screenshots '/mnt/us/screenshots' || exit 3
scan Reading '/mnt/us/linux/reader' || exit 3
f='/mnt/us/documents/Inkwell Clippings.txt'
if [ -f "$f" ]; then
  st=$(stat "$SF" "$SM" "$f" 2>/dev/null)
  if [ -n "$st" ]; then
    printf 'Clippings\000Inkwell Clippings.txt\000%s\000%s\000' "${st%% *}" "${st#* }"
  fi
fi
printf 'NOW\000\0000\000%s\000' "$now"
exit 0
'''

def _parse_list(out):
    if out and not out.endswith(b"\0"):
        raise ValueError("cut list")
    parts = out.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    if len(parts) % 4:
        raise ValueError("cut list")
    recs = []
    for i in range(0, len(parts), 4):
        tag = parts[i].decode("utf-8", "surrogateescape")
        name = parts[i + 1].decode("utf-8", "surrogateescape")
        size = int(parts[i + 2])
        mtime = float(parts[i + 3])
        recs.append((tag, name, size, mtime))
    return recs


def _list_tablet(ssh):
    rc, out, err = _call(ssh, LIST_SCRIPT)
    if rc != 0:
        raise OSError("the tablet did not list its folders (%d)" % rc)
    recs = _parse_list(out)
    tablet_now = None
    for tag, name, size, mtime in recs:
        if tag == "NOW":
            tablet_now = mtime
    if tablet_now is None:
        raise ValueError("cut list")
    entries = {}
    seen_keys = set()
    for tag, name, size, mtime in recs:
        if tag == "NOW":
            continue
        parts = name.split("/")
        base = parts[-1]
        if tag == "Reading" and not base.lower().endswith((".notes", ".txt")):
            continue
        if tag not in SOURCES and tag != "Clippings":
            raise ValueError("unexpected tag in list")
        rel_dir = "/".join([DEST[tag]] + [_nfc(p) for p in parts[:-1]])
        key = rel_dir + "/" + _nfc(base)
        entry_name = base
        ext = os.path.splitext(base)[1]
        stem = base[:-len(ext)] if ext else base
        n = 2
        while key in entries or key.casefold() in seen_keys:
            entry_name = _nfc(_fit_name(stem, " (%d)" % n, ext))
            key = rel_dir + "/" + entry_name
            n += 1
        seen_keys.add(key.casefold())
        root = "/mnt/us/documents" if tag == "Clippings" else SOURCES[tag]
        entries[key] = {"key": key, "tag": tag, "name": entry_name, "rel_dir": rel_dir,
                        "size": size, "mtime": mtime, "remote": root + "/" + name,
                        "tablet_time": tablet_now}
    return entries


def _list_remote_dir(ssh, folder, tag):
    script = r'''
if stat -c '%s %Y' / >/dev/null 2>&1; then
  SF=-c; SM='%s %Y'
elif stat -f '%z %m' / >/dev/null 2>&1; then
  SF=-f; SM='%z %m'
else
  exit 2
fi
emit() {
  shift 0
  [ $# -eq 0 ] && return 0
  vals=$(stat "$SF" "$SM" "$@" 2>/dev/null)
  if [ $? -eq 0 ]; then
    printf '%s\n' "$vals" | while read -r s t; do
      f=$1; shift
      printf '%s\000%s\000%s\000%s\000' 'TAG' "${f##*/}" "$s" "$t" || exit 3
    done || return 3
  else
    for f in "$@"; do
      [ -f "$f" ] || continue
      st=$(stat "$SF" "$SM" "$f" 2>/dev/null) || continue
      printf '%s\000%s\000%s\000%s\000' 'TAG' "${f##*/}" "${st%% *}" "${st#* }" || return 3
    done
  fi
}
d=FOLDER
[ -d "$d" ] && [ -r "$d" ] || exit 3
set --
for f in "$d"/* "$d"/.[!.]* "$d"/..?*; do
  [ -f "$f" ] || continue
  set -- "$@" "$f"
  if [ $# -ge 50 ]; then emit "$@" || exit 3; set --; fi
done
emit "$@" || exit 3
printf 'END\000\0000\0000\000'
exit 0
'''.replace("FOLDER", shlex.quote(folder)).replace("TAG", tag.replace("'", "'\\''"))
    rc, out, err = _call(ssh, script)
    if rc != 0:
        raise OSError("the tablet did not list %s (%d)" % (folder, rc))
    recs = _parse_list(out)
    if not recs or recs[-1][0] != "END":
        raise ValueError("cut list")
    return recs[:-1]


def _hb_code():
    return (
        "bs=" + shlex.quote(str(HEARTBEAT)) + "\n"
        "case \"$bs\" in *.*) sleep 0.01 2>/dev/null || bs=1 ;; esac\n"
        "( trap 'kill $sp 2>/dev/null; exit 0' TERM\n"
        "  while :; do sleep \"$bs\" </dev/null >/dev/null 2>&1 & sp=$!; wait \"$sp\" || exit 0; printf '.' >&2; done ) </dev/null >/dev/null &\n"
        "hb=$!\n"
    )


HASH_SCRIPT = r'''
hb=
stop_hb() { [ -n "$hb" ] && { kill "$hb" 2>/dev/null; wait "$hb" 2>/dev/null; hb=; }; }
trap stop_hb EXIT
trap 'stop_hb; exit 129' HUP
trap 'stop_hb; exit 130' INT
trap 'stop_hb; exit 143' TERM
@HB@for f in @FILES@; do
  if [ -f "$f" ]; then
    h=$(sha256sum < "$f" 2>/dev/null) || h=$(shasum -a 256 < "$f" 2>/dev/null) || h=
    h=${h%% *}
  else
    h=
  fi
  printf '%s\000' "$h"
done
stop_hb
exit 0
'''


def _remote_hashes(ssh, paths):
    """SHA-256 of each tablet path, in order.  None where it could not be read."""
    got = [None] * len(paths)
    def run_chunk(idxs):
        quoted = [shlex.quote(paths[idx]) for idx in idxs]
        script = HASH_SCRIPT.replace("@HB@", _hb_code()).replace("@FILES@", " ".join(quoted))
        rc, out, err = _call(ssh, script, timeout=IDLE_TIMEOUT)
        # Only parse fields terminated by a NUL byte so a cut mid-hash is never accepted.
        complete = out.split(b"\0")[:-1] if b"\0" in out else []
        for j, v in enumerate(complete[:len(idxs)]):
            h = v.decode("ascii", "ignore")
            if len(h) == 64 and all(c in "0123456789abcdefABCDEF" for c in h):
                got[idxs[j]] = h.lower()
        return rc, len(complete) == len(idxs)
    i = 0
    while i < len(paths):
        idxs, glen = [], 0
        while i < len(paths) and len(idxs) < 80 and (glen < 30000 or not idxs):
            q = shlex.quote(paths[i])
            idxs.append(i); glen += len(q) + 1; i += 1
        rc, full = run_chunk(idxs)
        if (rc != 0 or not full) and rc != 124 and len(idxs) > 1:
            for idx in idxs:
                if got[idx] is None:
                    r1, _ = run_chunk([idx])
                    if r1 == 124:
                        break
    return got


# ---------- state and locking ----------

def _state_path(home):
    return os.path.join(_kindle_dir(home), ".sync.json")


def _clean_stale(home):
    base = _kindle_dir(home)
    try:
        state, _ = _load_state(home)
        refs = {_nfc(k) for k in state["files"]}
    except Exception:
        refs = set()
    state_pat = re.compile(r"^\.sync\.json\.[0-9]+\.[0-9a-f]{8}\.tmp$")
    send_pat = re.compile(r"^\.alpine-send-[0-9a-f]{12}\.tmp$")
    sync_pat = re.compile(r"^\.alpine-sync-[0-9a-f]{16}\.tmp$")
    pull = ("Notes", "Sketches", "Screenshots", "Reading")
    for dp, dn, fn in os.walk(base):
        dn[:] = [d for d in dn if d != ".older"]
        rel = os.path.relpath(dp, base).replace(os.sep, "/")
        for n in fn:
            if rel == ".":
                pat = state_pat
            elif rel == "Send to Kindle/Sent":
                pat = send_pat
            elif rel.split("/", 1)[0] in pull:
                pat = sync_pat
            else:
                continue
            if not pat.match(n):
                continue
            key = _nfc((rel + "/" + n) if rel != "." else n)
            if key in refs:
                continue
            path = os.path.join(dp, n)
            if os.path.islink(path):
                continue
            try:
                os.unlink(path)
            except OSError:
                pass


def _load_state(home):
    path = _state_path(home)
    try:
        with open(path, "r", encoding="utf-8") as f:
            s = json.load(f)
        if not isinstance(s, dict):
            raise ValueError
        files = s.get("files")
        if not isinstance(files, dict):
            raise ValueError
        clean = {}
        for k, v in files.items():
            if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("hash"), str):
                clean[k] = v
        full = s.get("full")
        if not isinstance(full, (int, float)):
            full = 0
        return {"version": 1, "full": full, "files": clean}, False
    except (OSError, ValueError, TypeError, UnicodeError):
        return {"version": 1, "full": 0, "files": {}}, True


def _save_state(home, state):
    folder = _kindle_dir(home)
    os.makedirs(folder, exist_ok=True)
    path = _state_path(home)
    tmp = os.path.join(folder, ".sync.json.%d.%s.tmp" % (os.getpid(), secrets.token_hex(4)))
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=True, sort_keys=True, indent=1)
            f.write("\n")
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
        dfd = os.open(folder, os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class _Lock:
    def __init__(self, home):
        self.home = home
        self.f = None
        self.locked = False

    def __enter__(self):
        folder = _kindle_dir(self.home)
        os.makedirs(folder, exist_ok=True)
        try:
            fd = os.open(os.path.join(folder, ".sync.lock"), os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode): raise OSError(errno.EINVAL, "not a regular file")
                self.f = os.fdopen(fd, "r+")
            except BaseException:
                os.close(fd); raise
            try:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.locked = True
            except OSError:
                self.locked = False
        except OSError:
            self.f = None
            self.locked = False
        return self

    def __exit__(self, *a):
        if self.f is None: return
        try:
            if self.locked:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        finally:
            self.f.close()


# ---------- tablet -> Mac ----------

def _pull_folder(home, rel_dir):
    """Ensure folder under Kindle/ exists without clobbering any existing non-directory."""
    cur = _kindle_dir(home)
    os.makedirs(cur, exist_ok=True)
    for part in rel_dir.split("/"):
        if not part:
            continue
        part = _fit_name(_safe_utf8(part), "", "")
        cand = os.path.join(cur, part)
        if os.path.isdir(cand) and not os.path.islink(cand):
            cur = cand
            continue
        if not os.path.lexists(cand):
            os.makedirs(cand, exist_ok=True)
            cur = cand
            continue
        n = 1
        while True:
            suffix = " (Kindle)" if n == 1 else " (Kindle %d)" % n
            alt = os.path.join(cur, _fit_name(part, suffix, ""))
            if os.path.isdir(alt) and not os.path.islink(alt):
                cur = alt
                break
            if not os.path.lexists(alt):
                os.makedirs(alt, exist_ok=True)
                cur = alt
                break
            n += 1
    return cur


def _older_name(home, rel_dir, name):
    folder = os.path.join(_kindle_dir(home), ".older", rel_dir)
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(name)[1]
    stem = name[:-len(ext)] if ext else name
    now = time.time()
    for n in range(0, 3600):
        stamp = time.strftime("%Y-%m-%d %H.%M.%S", time.localtime(now + n))
        cand = os.path.join(folder, _fit_name(stem, " " + stamp, ext))
        if not os.path.lexists(cand):
            return cand
    raise OSError("no free backup name")


def _sidecar_name(folder, local_map, base_name):
    ext = os.path.splitext(base_name)[1]
    stem = base_name[:-len(ext)] if ext else base_name
    n = 1
    while True:
        suffix = " (Kindle)" if n == 1 else " (Kindle %d)" % n
        cand = _fit_name(stem, suffix, ext)
        if _nfc(cand) not in local_map and not os.path.lexists(os.path.join(folder, cand)):
            return cand
        n += 1


def _find_sidecar(folder, local_map, base_name, digest):
    """A '<name> (Kindle...)<ext>' beside base_name that already holds digest, or None."""
    ext = os.path.splitext(base_name)[1]
    stem = base_name[:-len(ext)] if ext else base_name
    pre = _nfc(stem + " (Kindle")
    ex = _nfc(ext)
    for k, actual in local_map.items():
        if k == _nfc(base_name):
            continue
        if k.startswith(pre) and (not ex or k.endswith(ex)):
            p = os.path.join(folder, actual)
            try:
                if os.path.isfile(p) and _sha256_file(p) == digest:
                    return actual
            except OSError:
                pass
    for n in range(1, len(local_map) + 2):
        suffix = " (Kindle)" if n == 1 else " (Kindle %d)" % n
        actual = local_map.get(_nfc(_fit_name(stem, suffix, ext)))
        if actual and actual != base_name and actual != _nfc(base_name):
            p = os.path.join(folder, actual)
            try:
                if os.path.isfile(p) and _sha256_file(p) == digest:
                    return actual
            except OSError:
                pass
    return None


def _receive_download(p, f):
    """Read p.stdout into f until the command ends, allowing IDLE_TIMEOUT per byte of progress."""
    os.set_blocking(p.stdout.fileno(), False)
    os.set_blocking(p.stderr.fileno(), False)
    fds = [p.stdout, p.stderr]
    last = time.monotonic()
    while p.poll() is None or fds:
        left = IDLE_TIMEOUT - (time.monotonic() - last)
        if left <= 0:
            raise OSError("the tablet stopped sending the file")
        ready, _, _ = select.select(fds, [], [], min(left, 0.25))
        for stream in ready:
            try:
                chunk = os.read(stream.fileno(), 65536)
            except BlockingIOError:
                continue
            except OSError:
                chunk = b""
            if not chunk:
                if stream in fds:
                    fds.remove(stream)
                last = time.monotonic()
                continue
            if stream is p.stdout:
                f.write(chunk)
                last = time.monotonic()
    return p.wait()


def _download_temp(ssh, remote, folder, size, want_hash):
    """Copy one tablet file to a hidden temp in folder, verify, fsync; returns its path."""
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, ".alpine-sync-%s.tmp" % secrets.token_hex(8))
    script = "cat " + shlex.quote(remote)
    try:
        with open(tmp, "wb") as f:
            p = _spawn(_argv(ssh) + [script], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       start_new_session=True, bufsize=0)
            try:
                rc = _receive_download(p, f)
            finally:
                if p.poll() is None:
                    _kill(p)
                _forget(p)
                _close_pipes(p)
            f.flush(); os.fsync(f.fileno())
        if rc != 0:
            raise OSError("the tablet did not send the file (%d)" % rc)
        if os.path.getsize(tmp) != size:
            raise OSError("wrong size")
        if _sha256_file(tmp) != want_hash:
            raise OSError("wrong SHA-256")
        return tmp
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _place_temp(tmp, final, keep=False):
    try:
        os.link(tmp, final)
    except BaseException:
        if not keep:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise
    os.unlink(tmp)
    return final


_ORIG_PLACE_TEMP = _place_temp


def _download(ssh, remote, folder, final_name, size, want_hash):
    """Copy one tablet file to folder/final_name: hidden temp, verify, fsync, rename."""
    tmp = _download_temp(ssh, remote, folder, size, want_hash)
    return _place_temp(tmp, os.path.join(folder, final_name))


def _pull(ssh, home, state, lines):
    now = time.time()
    try:
        entries = _list_tablet(ssh)
    except (OSError, ValueError) as e:
        lines.append("sync: %s" % e)
        return False
    for rel in ("Notes", "Sketches", "Screenshots", "Reading"):
        _pull_folder(home, rel)

    files_state = state["files"]
    dirty = False
    for k, v in files_state.items():
        if k not in entries and isinstance(v, dict) and not v.get("absent"):
            v["absent"] = True
            dirty = True
    full_age = now - state.get("full", 0)
    do_full = full_age >= DAY or full_age < 0 or not state.get("full")
    need = []
    for key, e in entries.items():
        st = files_state.get(key)
        why = do_full or not isinstance(st, dict)
        if not why:
            prev_tt = st.get("tablet_time", 0)
            cur_tt = e.get("tablet_time", 0)
            if (st.get("size") != e["size"] or st.get("mtime") != e["mtime"]
                    or st.get("absent")
                    or (st.get("remote") and st.get("remote") != e["remote"])
                    or cur_tt > now + 300   # a tablet clock in the future makes mtime freshness useless
                    or e["mtime"] >= prev_tt - 2
                    or e["mtime"] >= cur_tt - 2
                    or cur_tt < prev_tt):
                why = True
            elif not isinstance(st.get("hash"), str) or len(st["hash"]) != 64:
                why = True
            elif not isinstance(st.get("time"), (int, float)):
                why = True
            else:
                age = now - st["time"]
                if age >= DAY or age < 0:
                    why = True
        if why:
            need.append(e)

    failed_keys = set()
    hashes = {}
    if need:
        got = _remote_hashes(ssh, [e["remote"] for e in need])
        failed = 0
        for e, h in zip(need, got):
            if h is None:
                failed += 1
                failed_keys.add(e["key"])
                lines.append("error: could not hash %s on the tablet" % e["key"])
            else:
                hashes[e["key"]] = h

    local_maps = {}
    verified_now = set(hashes)

    def map_of(folder):
        try:
            fst = os.stat(folder)
            mkey = (fst.st_dev, fst.st_ino)
        except OSError:
            mkey = folder
        if mkey not in local_maps:
            local_maps[mkey] = _scan_dir(folder)
        return local_maps[mkey]

    download_error = False
    try:
        for key, e in sorted(entries.items()):
            if key in failed_keys:
                continue
            if key in hashes:
                th = hashes[key]
            else:
                st = files_state.get(key)
                if not st:
                    continue
                th = st["hash"]
            try:
                folder = _pull_folder(home, e["rel_dir"])
                lmap = map_of(folder)
                cand_name = _local_pull_name(e["name"])
                local_actual = lmap.get(_nfc(e["name"])) or lmap.get(_nfc(cand_name))
                cand_path = os.path.join(folder, cand_name)
                if local_actual is None and os.path.lexists(cand_path):
                    for a in lmap.values():
                        try:
                            if os.path.samefile(cand_path, os.path.join(folder, a)):
                                local_actual = a
                                break
                        except OSError:
                            pass
                    if local_actual is None:
                        cf = _nfc(e["name"]).casefold()
                        local_actual = next((a for k, a in lmap.items() if k.casefold() == cf), None)
                    if local_actual is None:
                        local_actual = cand_name
                local_path = os.path.join(folder, local_actual) if local_actual else None
                st = files_state.get(key)
                if st is not None and st.get("remote") and st["remote"] != e["remote"]:
                    # Another tablet path previously owned this key: never displace its Mac copy.
                    st = None

                def commit(timestamp, persist=True):
                    nonlocal dirty
                    prev_tt = st.get("tablet_time", 0) if isinstance(st, dict) else 0
                    cur_tt = e.get("tablet_time", 0)
                    files_state[key] = {"path": key, "remote": e["remote"], "size": e["size"],
                                        "hash": th, "time": timestamp,
                                        "mtime": e["mtime"], "tablet_time": max(prev_tt, cur_tt)}
                    dirty = True
                    if persist:
                        _save_state(home, state)
                        dirty = False

                if local_path is not None and not os.path.isfile(local_path):
                    lmap.pop(_nfc(local_actual), None)
                    local_actual = local_path = None
                lh = _sha256_file(local_path) if local_path else None
                same_as_tablet = local_path is not None and lh == th
                if same_as_tablet:
                    if key in verified_now:
                        commit(now, persist=False)
                    elif st is None:
                        commit(now, persist=False)
                    continue

                tablet_unchanged = st is not None and st.get("hash") == th
                if tablet_unchanged and local_path is not None:
                    # edited on the Mac: never overwrite it; put the tablet's copy beside it
                    if _find_sidecar(folder, lmap, local_actual, th) is None:
                        side = _sidecar_name(folder, lmap, local_actual)
                        _download(ssh, e["remote"], folder, side, e["size"], th)
                        lmap[_nfc(side)] = side
                        lines.append("kept Mac copy: %s (tablet's copy in %s)" % (key, side))
                    if key in verified_now:
                        commit(now)
                    continue

                if local_path is None:
                    final_name = cand_name
                    if os.path.lexists(os.path.join(folder, final_name)):
                        # A directory or broken symlink occupies final_name: save tablet copy beside it.
                        side = _find_sidecar(folder, lmap, final_name, th)
                        created = side is None
                        if created:
                            side = _sidecar_name(folder, lmap, final_name)
                            _download(ssh, e["remote"], folder, side, e["size"], th)
                            lmap[_nfc(side)] = side
                            lines.append("kept Mac entry: %s (tablet's copy in %s)" % (key, side))
                        if created or key in verified_now:
                            commit(now, persist=created)
                    else:
                        _download(ssh, e["remote"], folder, final_name, e["size"], th)
                        lmap[_nfc(final_name)] = final_name
                        commit(now)
                        lines.append("copied: %s" % key)
                else:
                    local_edited = st is not None and lh != st.get("hash")
                    if tablet_unchanged:
                        # the Mac copy is gone?  no: it exists and differs, handled above
                        continue
                    if st is not None and not local_edited:
                        # the Mac copy is the old synced one: copy the new one first, then move the old to .older
                        tmp = _download_temp(ssh, e["remote"], folder, e["size"], th)
                        try:
                            if not os.path.lexists(local_path):
                                _place_temp(tmp, os.path.join(folder, local_actual))
                                lmap[_nfc(local_actual)] = local_actual
                                commit(now)
                                lines.append("copied: %s" % key)
                            elif _sha256_file(local_path) != st.get("hash"):
                                side = _sidecar_name(folder, lmap, local_actual)
                                _place_temp(tmp, os.path.join(folder, side))
                                lmap[_nfc(side)] = side
                                commit(now)
                                lines.append("kept Mac copy: %s (tablet's copy in %s)" % (key, side))
                            else:
                                while True:
                                    older = _older_name(home, e["rel_dir"], local_actual)
                                    try:
                                        _move_excl(local_path, older)
                                        break
                                    except FileExistsError:
                                        continue
                                if _sha256_file(older) != st.get("hash"):
                                    # A Mac edit landed right before the move: restore it visibly in folder.
                                    restored = None
                                    while True:
                                        back = local_path if not os.path.lexists(local_path) else os.path.join(folder, _unique_in_dir(folder, local_actual))
                                        try:
                                            _move_excl(older, back)
                                            restored = os.path.basename(back)
                                            lmap[_nfc(restored)] = restored
                                            break
                                        except FileExistsError:
                                            continue
                                    side = _sidecar_name(folder, lmap, local_actual)
                                    _place_temp(tmp, os.path.join(folder, side))
                                    lmap[_nfc(side)] = side
                                    commit(now)
                                    if restored and restored != local_actual:
                                        lines.append("kept Mac copy: %s (earlier Mac edit in %s, tablet's copy in %s)" % (key, restored, side))
                                    else:
                                        lines.append("kept Mac copy: %s (tablet's copy in %s)" % (key, side))
                                else:
                                    lmap.pop(_nfc(local_actual), None)
                                    dest = os.path.join(folder, local_actual)
                                    try:
                                        if _place_temp is _ORIG_PLACE_TEMP:
                                            os.link(tmp, dest)
                                            os.unlink(tmp)
                                        else:
                                            _place_temp(tmp, dest)
                                    except FileExistsError:
                                        side = _sidecar_name(folder, lmap, local_actual)
                                        if os.path.exists(tmp):
                                            _place_temp(tmp, os.path.join(folder, side))
                                        else:
                                            _download(ssh, e["remote"], folder, side, e["size"], th)
                                        lmap[_nfc(side)] = side
                                        commit(now)
                                        lines.append("kept Mac copy: %s (tablet's copy in %s)" % (key, side))
                                    else:
                                        lmap[_nfc(local_actual)] = local_actual
                                        commit(now)
                                        lines.append("updated: %s (old copy in %s)" % (key, os.path.relpath(older, _kindle_dir(home))))
                        except BaseException:
                            if os.path.exists(tmp):
                                try:
                                    os.unlink(tmp)
                                except OSError:
                                    pass
                            raise
                    else:
                        # edited on the Mac (or no state to know): put the tablet's beside it
                        side = _find_sidecar(folder, lmap, local_actual, th)
                        if side is None:
                            side = _sidecar_name(folder, lmap, local_actual)
                            _download(ssh, e["remote"], folder, side, e["size"], th)
                            lmap[_nfc(side)] = side
                            lines.append("kept Mac copy: %s (tablet's copy in %s)" % (key, side))
                        commit(now)
            except OSError as err:
                download_error = True
                lines.append("error: %s: %s" % (key, err))
        if do_full and not failed_keys and not download_error:
            state["full"] = now
            dirty = True
    finally:
        if dirty:
            try:
                _save_state(home, state)
            except OSError as err:
                lines.append("error: could not save state: %s" % err)
    return True


# ---------- Mac -> tablet ----------

def _clean_fat(name):
    out = _nfc(name)
    out = "".join("_" if (c in FAT_BAD) else c for c in out)
    out = out.rstrip(" .")
    if not out or out in (".", ".."):
        out = "file"
    elif out.startswith(".") and out.lower() in SUPPORTED:
        out = "file" + out
    ext = os.path.splitext(out)[1]
    stem = out[:-len(ext)] if ext else out
    return _fit_name(stem, "", ext)


def _unique_in_dir(folder, name):
    if not os.path.lexists(os.path.join(folder, name)):
        return name
    ext = os.path.splitext(name)[1]
    stem = name[:-len(ext)] if ext else name
    if not ext and name.startswith(".") and name.lower() in SUPPORTED:
        stem, ext = "file", name
    i = 2
    while True:
        cand = _fit_name(stem, " %d" % i, ext)
        if not os.path.lexists(os.path.join(folder, cand)):
            return cand
        i += 1


def _free_kb(ssh):
    # stat first: on the real Kindle df fails, because /mnt/us is one of two mounts of the same loop device
    rc, out, err = _call(ssh, "stat -f -c 'free %a %S' /mnt/us 2>/dev/null; df -Pk /mnt/us 2>/dev/null || df -k /mnt/us 2>/dev/null")
    text = out.decode("utf-8", "replace")
    m = re.search(r"^free (\d+) (\d+)$", text, re.M)
    if m:
        return int(m.group(1)) * int(m.group(2)) // 1024
    if rc != 0:
        return None
    for line in reversed(text.splitlines()):
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
            return int(parts[2])
        if len(parts) >= 4 and parts[1].isdigit() and parts[2].isdigit() and parts[3].isdigit():
            return int(parts[3])
    return None


UPLOAD_SCRIPT = r'''
folder='/mnt/us/documents'
name=@NAME@
tmp="$folder/.alpine-sync-@TEMP@.tmp"
final="$folder/$name"
lock="$folder/.alpine-sync.lock"
reap="$folder/.alpine-sync.lock.reap"
held=0
held_reap=0
hb=
stop_hb() { [ -n "$hb" ] && { kill "$hb" 2>/dev/null; wait "$hb" 2>/dev/null; hb=; }; }
release() {
  stop_hb
  rm -f "$tmp"
  if [ "$held_reap" = 1 ]; then rmdir "$reap" 2>/dev/null; held_reap=0; fi
  if [ "$held" = 1 ]; then rmdir "$lock" 2>/dev/null; held=0; fi
}
trap release EXIT   # a failed copy leaves no half file
trap 'release; exit 129' HUP
trap 'release; exit 130' INT
trap 'release; exit 143' TERM
cat > "$tmp" || exit 11
printf '\nH\n' >&2
@HB@n=$(wc -c < "$tmp") || exit 12
[ "$n" -eq @SIZE@ ] || exit 12
h=$(sha256sum "$tmp" 2>/dev/null) || h=$(shasum -a 256 "$tmp" 2>/dev/null) || exit 13
h=${h%% *}
[ "$h" = '@HASH@' ] || exit 13
sync "$tmp" 2>/dev/null || sync
now=$(date +%s)
for old in "$folder"/.alpine-sync-*.tmp; do
  [ -f "$old" ] || continue
  [ "$old" = "$tmp" ] && continue
  b=${old##*/}
  case "$b" in
    .alpine-sync-alpine-*.tmp) ;;
    *) continue ;;
  esac
  b=${b#.alpine-sync-alpine-}; b=${b%.tmp}
  case "$b" in ""|*[!0-9a-f]*) continue ;; esac
  [ "${#b}" -eq 16 ] || continue
  st=$(stat -c %Y "$old" 2>/dev/null) || st=$(stat -f %m "$old" 2>/dev/null) || st=
  if [ -n "$st" ] && [ $((now - st)) -ge 300 ]; then rm -f "$old"; fi
done
printf '\nL\n' >&2
i=0
reaped=0
while :; do
  if mkdir "$lock" 2>/dev/null; then
    held=1
    break
  fi
  if [ "$i" -ge @WAIT@ ]; then
    if mkdir "$reap" 2>/dev/null; then
      held_reap=1
      lt=$(stat -c %Y "$lock" 2>/dev/null) || lt=$(stat -f %m "$lock" 2>/dev/null) || lt=
      now=$(date +%s)
      if [ -z "$lt" ] || [ $((now - lt)) -ge @STALE@ ] || [ $((lt - now)) -ge @STALE@ ]; then
        [ -n "$lt" ] && rmdir "$lock" 2>/dev/null
        if mkdir "$lock" 2>/dev/null; then
          held=1
        fi
        rmdir "$reap" 2>/dev/null
        held_reap=0
        [ "$held" = 1 ] && break
        exit 16
      fi
      rmdir "$reap" 2>/dev/null
      held_reap=0
      exit 16
    fi
    rt=$(stat -c %Y "$reap" 2>/dev/null) || rt=$(stat -f %m "$reap" 2>/dev/null) || rt=
    now=$(date +%s)
    if [ -n "$rt" ] && { [ $((now - rt)) -ge @STALE@ ] || [ $((rt - now)) -ge @STALE@ ]; }; then
      rmdir "$reap" 2>/dev/null
    fi
    if [ "$reaped" = 0 ]; then
      reaped=1
      i=0
      continue
    fi
    exit 16
  fi
  if sleep 0.05 2>/dev/null; then i=$((i + 1)); else sleep 1; i=$((i + 20)); fi
done
printf '\nA\n' >&2
if [ -e "$final" ] || [ -L "$final" ]; then exit 14; fi
if mv -n "$tmp" "$final" 2>/dev/null; then
  [ -e "$tmp" ] && exit 14
else
  if [ -e "$final" ] || [ -L "$final" ]; then exit 14; fi
  mv "$tmp" "$final" || exit 15
fi
rmdir "$lock" 2>/dev/null
held=0
sync "$folder" 2>/dev/null || sync
stop_hb
printf 'ok\n'
'''


def _send_upload(p, src, wfd):
    """Feed src to p.stdin and read its output, allowing IDLE_TIMEOUT without progress."""
    for stream in (p.stdout, p.stderr):
        os.set_blocking(stream.fileno(), False)
    os.set_blocking(wfd, False)
    out_fds = [p.stdout, p.stderr]
    w_open = True
    pending = b""
    last = time.monotonic()
    outbuf = b""
    stderr_tail, allow_dots = b"", False
    def markers(chunk, last):
        nonlocal stderr_tail, allow_dots
        stderr_tail += chunk
        while True:
            hits = [(stderr_tail.find(m), m) for m in (b"\nH\n", b"\nL\n", b"\nA\n")]
            hits = [(i, m) for i, m in hits if i >= 0]
            if not hits: break
            i, m = min(hits)
            if allow_dots and not stderr_tail[:i].strip(b".\r\n"): last = time.monotonic()
            allow_dots = m != b"\nL\n"
            stderr_tail = stderr_tail[i + 3:]
        if len(stderr_tail) > 4: stderr_tail = stderr_tail[-4:]
        if allow_dots and stderr_tail.strip(b".\r\n") == b"" and b"." in stderr_tail: last = time.monotonic()
        return last
    try:
        while w_open or out_fds or p.poll() is None:
            if w_open and p.poll() is not None:
                os.close(wfd)
                w_open = False
            if not w_open and not out_fds and p.poll() is not None:
                break
            left = IDLE_TIMEOUT - (time.monotonic() - last)
            if left <= 0:
                raise OSError("the tablet stopped taking the file")
            rlist = list(out_fds)
            wlist = [wfd] if w_open else []
            ready_r, ready_w, _ = select.select(rlist, wlist, [], min(left, 0.25))
            if w_open and wfd in ready_w:
                try:
                    if not pending:
                        pending = src.read(16384)
                        if not pending:
                            os.close(wfd)
                            w_open = False
                    if pending:
                        n = os.write(wfd, pending)
                        if n:
                            pending = pending[n:]
                            last = time.monotonic()
                except BlockingIOError:
                    pass
                except (BrokenPipeError, OSError):
                    pending = b""
                    if w_open:
                        try:
                            os.close(wfd)
                        except OSError:
                            pass
                        w_open = False
            for stream in ready_r:
                try:
                    chunk = os.read(stream.fileno(), 65536)
                except BlockingIOError:
                    continue
                except OSError:
                    chunk = b""
                if not chunk:
                    if stream in out_fds:
                        out_fds.remove(stream)
                    continue
                if stream is p.stdout:
                    last = time.monotonic()
                    outbuf += chunk
                else:
                    last = markers(chunk, last)
        return p.wait(), outbuf
    finally:
        if w_open:
            try:
                os.close(wfd)
            except OSError:
                pass

def _upload(ssh, src, final_name, size, digest):
    if isinstance(src, (str, bytes, os.PathLike)):
        with open(src, "rb") as f:
            return _upload(ssh, f, final_name, size, digest)
    temp = "alpine-%s" % secrets.token_hex(8)
    vals = {"@TEMP@": temp, "@NAME@": shlex.quote(final_name), "@SIZE@": str(size),
            "@HASH@": digest, "@HB@": _hb_code(),
            "@WAIT@": str(LOCK_WAIT_STEPS), "@STALE@": str(LOCK_STALE)}
    script = re.sub(r"@[A-Z]+@", lambda m: vals[m.group(0)], UPLOAD_SCRIPT)
    src.seek(0)
    rfd, wfd = os.pipe()
    try:
        p = _spawn(_argv(ssh) + [script], stdin=rfd, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE, start_new_session=True, bufsize=0)
    except BaseException:
        os.close(rfd); os.close(wfd)
        raise
    os.close(rfd)
    try:
        rc, out = _send_upload(p, src, wfd)
    except OSError:
        _kill(p)
        _close_pipes(p)
        return 124, b""
    finally:
        if p.poll() is None:
            _kill(p)
        _forget(p)
        _close_pipes(p)
    return rc, out

def _move_to_sent(home, local_path, want_size=None, want_hash=None, want_stat=None):
    send = os.path.join(_kindle_dir(home), "Send to Kindle")
    sent = os.path.join(send, "Sent")
    os.makedirs(sent, exist_ok=True)
    name = os.path.basename(local_path)
    if want_size is None:
        want_size = os.path.getsize(local_path)
    if want_hash is None:
        want_hash = _sha256_file(local_path)
    cross_fs = False
    dst = None
    while True:
        dst = os.path.join(sent, _unique_in_dir(sent, name))
        try:
            _move_excl(local_path, dst)
            break
        except OSError as e:
            if e.errno == errno.EEXIST:
                continue
            if e.errno != errno.EXDEV:
                raise
            cross_fs = True
            break
    if not cross_fs:
        try:
            st1 = os.stat(dst)
            same = (st1.st_size == want_size
                    and (want_stat is None or _stat_key(st1) == _stat_key(want_stat))
                    and _sha256_file(dst) == want_hash)
        except OSError:
            same = False
        if not same:
            # A newer edit replaced local_path just before the move: put it back.
            parent = os.path.dirname(local_path)
            while True:
                back = local_path if not os.path.lexists(local_path) else os.path.join(parent, _unique_in_dir(parent, name))
                try:
                    _move_excl(dst, back)
                    return None
                except FileExistsError:
                    continue
        return dst
    # another filesystem: reuse an identical copy already in Sent, else copy, verify, and leave source
    try:
        with os.scandir(sent) as it:
            for e in it:
                try:
                    if e.is_file() and e.stat().st_size == want_size and _sha256_file(e.path) == want_hash:
                        return e.path
                except OSError:
                    pass
    except OSError:
        pass
    tmp = os.path.join(sent, ".alpine-send-%s.tmp" % secrets.token_hex(6))
    try:
        with open(local_path, "rb") as src, open(tmp, "wb") as out:
            while True:
                b = src.read(1 << 20)
                if not b:
                    break
                out.write(b)
            out.flush(); os.fsync(out.fileno())
        if os.path.getsize(tmp) != want_size or _sha256_file(tmp) != want_hash:
            raise OSError("sent copy check failed")
        os.link(tmp, dst)
        os.unlink(tmp)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return dst

def _send_one(ssh, home, local_path, display, doc_map, lines):
    name = os.path.basename(local_path)
    if not name.lower().endswith(SUPPORTED):
        lines.append("left on the Mac: %s (not a kind the Kindle reads)" % display)
        return
    try:
        src = open(local_path, "rb")
    except OSError as e:
        lines.append("error: %s: %s" % (display, e))
        return
    with src:
        st0 = os.fstat(src.fileno())
        size = st0.st_size
        try:
            digest = _sha256_stream(src)
            st_path = os.stat(local_path)
        except OSError as e:
            lines.append("error: %s: %s" % (display, e))
            return
        if _stat_key(st_path) != _stat_key(st0):
            lines.append("waited: %s (still being written)" % display)
            return
        _send_one_open(ssh, home, local_path, display, doc_map, lines, src, st0, size, digest)


def _send_one_open(ssh, home, local_path, display, doc_map, lines, src, st0, size, digest):
    name = os.path.basename(local_path)
    cleaned = _clean_fat(name)
    ext = os.path.splitext(cleaned)[1]
    stem = cleaned[:-len(ext)] if ext else cleaned
    idx = 1
    checked_space = False
    while True:
        cand = cleaned if idx == 1 else _fit_name(stem, " %d" % idx, ext)
        existing = doc_map.get(_nfc(cand).casefold())
        if existing is not None:
            if existing[1] == size:
                hs = _remote_hashes(ssh, ["/mnt/us/documents/" + existing[0]])
                if not hs or hs[0] is None:
                    lines.append("error: could not check %s on the Kindle" % display)
                    return
                if hs[0] == digest:
                    if not _still_same(local_path, st0, digest):
                        lines.append("left newer file in Send to Kindle: %s" % display)
                        return
                    try:
                        moved = _move_to_sent(home, local_path, size, digest, st0)
                    except OSError as e:
                        lines.append("error: could not move %s to Sent: %s" % (display, e))
                        return
                    if moved is None:
                        lines.append("left newer file in Send to Kindle: %s" % display)
                        return
                    lines.append("already on the Kindle: %s (moved to Sent)" % display)
                    return
            idx += 1
            continue

        if not checked_space:
            avail = _free_kb(ssh)
            if avail is None:
                lines.append("not sent: %s (could not check free space on the Kindle)" % display)
                return
            need_kb = (size + 1023) // 1024
            if avail - need_kb <= FREE_MIN // 1024:
                lines.append("not sent: %s (less than 300 MB free on the Kindle)" % display)
                return
            checked_space = True

        rc, out = _upload(ssh, src, cand, size, digest)
        if rc == 0 and out.strip() == b"ok":
            doc_map[_nfc(cand).casefold()] = (cand, size)
            if not _still_same(local_path, st0, digest):
                lines.append("left newer file in Send to Kindle: %s" % display)
                return
            try:
                moved = _move_to_sent(home, local_path, size, digest, st0)
            except OSError as e:
                lines.append("sent: %s -> %s (but could not move it to Sent: %s)" % (display, cand, e))
                return
            if moved is None:
                lines.append("left newer file in Send to Kindle: %s" % display)
                return
            lines.append("sent: %s -> /mnt/us/documents/%s (moved to %s)" % (display, cand, os.path.basename(moved)))
            return
        if rc == 14:
            # appeared meanwhile: try the next free name
            doc_map[_nfc(cand).casefold()] = (cand, -1)
            idx += 1
            continue
        lines.append("error: could not send %s (code %d)" % (display, rc))
        return


def _send_paths(ssh, home, files, lines):
    if not files:
        return
    kept = []
    for path in files:
        if not os.path.isfile(path):
            lines.append("error: %s: no such file" % path)
            continue
        if not os.path.basename(path).lower().endswith(SUPPORTED):
            lines.append("left on the Mac: %s (not a kind the Kindle reads)" % os.path.basename(path))
            continue
        kept.append(path)
    if not kept:
        return
    # wait 2 s once for the whole group, then send those that stayed the same
    stats = {}
    for path in kept:
        try:
            stats[path] = _stat_key(os.stat(path))
        except OSError:
            stats[path] = None
    if any(s is not None for s in stats.values()):
        time.sleep(2.0)
    stable = []
    stable_keys = {}
    for path in kept:
        s0 = stats.get(path)
        display = os.path.basename(path)
        if s0 is None:
            lines.append("error: %s: no such file" % path)
            continue
        try:
            s1 = _stat_key(os.stat(path))
        except OSError:
            lines.append("waited: %s (still being written)" % display)
            continue
        if s1 != s0:
            lines.append("waited: %s (still being written)" % display)
            continue
        stable.append(path)
        stable_keys[path] = s1
    if not stable:
        return
    try:
        recs = _list_remote_dir(ssh, "/mnt/us/documents", "Documents")
    except (OSError, ValueError) as e:
        lines.append("error: %s" % e)
        return
    doc_map = {}
    for tag, name, size, mtime in recs:
        doc_map[_nfc(name).casefold()] = (name, size)
    for path in stable:
        display = os.path.basename(path)
        try:
            now_key = _stat_key(os.stat(path))
        except OSError:
            lines.append("waited: %s (still being written)" % display)
            continue
        if now_key != stable_keys[path]:
            lines.append("waited: %s (still being written)" % display)
            continue
        _send_one(ssh, home, path, display, doc_map, lines)


def _queue_files(home, lines=None):
    send = os.path.join(_kindle_dir(home), "Send to Kindle")
    out = []
    try:
        with os.scandir(send) as it:
            for e in sorted(it, key=lambda e: e.name):
                try:
                    if e.is_file():
                        out.append(e.path)
                    elif e.name == "Sent" and e.is_dir():
                        continue
                    elif lines is not None:
                        lines.append("left on the Mac: %s (not a kind the Kindle reads)" % e.name)
                except OSError as err:
                    if lines is not None:
                        lines.append("error: %s: %s" % (e.name, err))
    except FileNotFoundError:
        pass
    except OSError as err:
        if lines is not None:
            lines.append("error: Send to Kindle: %s" % err)
    return out


def run(ssh, home):
    """One full sync.  Returns the lines it would print."""
    lines = []
    with _Lock(home) as lk:
        if not lk.locked:
            return ["sync: another sync is already running"]
        _clean_stale(home)
        state, _broken = _load_state(home)
        _pull(ssh, home, state, lines)
        _send_paths(ssh, home, _queue_files(home, lines), lines)
    return lines


def send(ssh, home, files):
    """Send the named files to the Kindle (moving each to Send to Kindle/Sent)."""
    lines = []
    with _Lock(home) as lk:
        if not lk.locked:
            return ["send: another sync is already running"]
        _clean_stale(home)
        paths = []
        for f in files:
            p = f
            if not os.path.isfile(p):
                alt = os.path.join(_kindle_dir(home), "Send to Kindle", f)
                if os.path.isfile(alt):
                    p = alt
            paths.append(p)
        _send_paths(ssh, home, paths, lines)
    return lines
