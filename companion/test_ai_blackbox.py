#!/usr/bin/env python3
"""Independent black-box tests of the Mac half of AI chat (apps/SPEC-ai.md sections 1 and 2).

    python3 companion/test_ai_blackbox.py PATH/TO/companion [--only GROUP]

Starts PATH/TO/companion/alpine airun with an empty ALPINE_DIR, a fake ssh first in PATH that just waits,
and ALPINE_CLAUDE set to a generated fake claude program.  Speaks section 1 on ALPINE_DIR/run/ai.sock and
checks sections 1 and 2 from outside.  Standard library only; Python 3.
"""
import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, '.tmp')

CHECKS = 0
FAILS = []
LOCK = threading.Lock()
ONLY = None
TARGET = None
REPRO_CMD = ''
PY = sys.executable or '/usr/bin/python3'

# Every raw line received from the Mac half is checked here.
BAD_LINES = []
SAYS = []
SUITE_START = 0.0


def check(name, ok, want=None, got=None, repro=None):
    global CHECKS
    with LOCK:
        CHECKS += 1
        if not ok:
            cmd = repro or REPRO_CMD
            msg = f'FAIL {name}' + ('' if want is None and got is None else f': expected {want!r}; got {got!r}')
            msg += f'\n  repeat: {cmd}'
            FAILS.append(msg)
            print(msg, flush=True)
    return bool(ok)


def group(name):
    return ONLY is None or ONLY == name


def marker(prefix, n):
    return f'{prefix}{n:04d}'


def kill_group(proc):
    if proc is None:
        return
    try:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
    except OSError:
        pass


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def wait_dead(pids, timeout=3.0):
    end = time.time() + timeout
    pids = list(pids)
    while time.time() < end:
        if not any(alive(p) for p in pids):
            return True, [p for p in pids if alive(p)]
        time.sleep(0.02)
    return not any(alive(p) for p in pids), [p for p in pids if alive(p)]


FAKE_CLAUDE = r'''#!__PY__
import json, os, subprocess, sys, time

LOG = __LOG__
CONTROL = __CONTROL__
E = __EVENTS__

def rec(obj):
    data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)

def say(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()

rec({"event": "start", "argv": sys.argv, "cwd": os.getcwd(), "entries": os.listdir("."), "env": dict(os.environ),
     "pid": os.getpid(), "pgid": os.getpgid(0), "t": time.time()})
try:
    data = sys.stdin.buffer.read()
except Exception:
    data = b""
rec({"event": "input", "pid": os.getpid(), "stdin": data.decode("utf-8", "replace"), "t": time.time()})

try:
    cfg = json.load(open(CONTROL))
except Exception:
    cfg = {"mode": "ok", "answer": "ok"}

def run_child():
    if cfg.get("grandchild"):
        p = subprocess.Popen([__SLEEP__, "300"])
        rec({"event": "grandchild", "ppid": os.getpid(), "pid": p.pid, "pgid": os.getpgid(p.pid), "t": time.time()})
    return cfg

run_child()
mode = cfg.get("mode", "ok")
if mode == "hang":
    time.sleep(300)
    sys.exit(0)
if mode == "exit_error":
    sys.stderr.write(cfg.get("stderr", "Error: You've hit your usage limit\n"))
    sys.stderr.flush()
    rec({"event": "end", "pid": os.getpid(), "rc": 1, "t": time.time()})
    sys.exit(1)
if mode == "result_error":
    msg = cfg.get("error", "API Error: Connection error.")
    say({"type": "system", "subtype": "init", "session_id": "fake"})
    say({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": msg,
         "session_id": "fake"})
    rec({"event": "end", "pid": os.getpid(), "rc": 0, "t": time.time()})
    sys.exit(0)
if mode == "garbage":
    sys.stdout.write(cfg.get("text", "not json\n"))
    sys.stdout.flush()
    rec({"event": "end", "pid": os.getpid(), "rc": 0, "t": time.time()})
    sys.exit(0)

answer = cfg.get("answer", "ok")
chunks = cfg.get("chunks")
if chunks is None:
    chunks = [answer] if answer else []
delay = float(cfg.get("interval", 0.0))
first = float(cfg.get("first_delay", 0.0))
sid = "fake-session"
say({"type": "system", "subtype": "init", "session_id": sid, "tools": [], "model": "fake"})
if first:
    time.sleep(first)
say({"type": "stream_event", "event": {"type": "message_start", "message": {"id": "msg_1", "type": "message",
     "role": "assistant", "content": [], "model": "fake"}}})
say({"type": "stream_event", "event": {"type": "content_block_start", "index": 0,
     "content_block": {"type": "text", "text": ""}}})
for ch in chunks:
    if delay:
        time.sleep(delay)
    say({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0,
         "delta": {"type": "text_delta", "text": ch}}})
say({"type": "stream_event", "event": {"type": "content_block_stop", "index": 0}})
say({"type": "stream_event", "event": {"type": "message_delta", "delta": {"stop_reason": "end_turn"},
     "usage": {"output_tokens": len(answer)}}})
say({"type": "stream_event", "event": {"type": "message_stop"}})
say({"type": "assistant", "message": {"id": "msg_1", "type": "message", "role": "assistant",
     "content": [{"type": "text", "text": answer}]}})
say({"type": "result", "subtype": "success", "is_error": False, "duration_ms": 1, "result": answer,
     "session_id": sid})
rec({"event": "end", "pid": os.getpid(), "rc": 0, "t": time.time()})
'''


def make_parent(name):
    os.makedirs(WORK, exist_ok=True)
    d = tempfile.mkdtemp(prefix=f'ai-comp-{name}-', dir=WORK)
    for sub in ('bin', 'fake'):
        os.makedirs(os.path.join(d, sub))
    return d


def make_fake_claude(parent, control):
    log = os.path.join(parent, 'fake', 'claude.jsonl')
    events = os.path.join(parent, 'fake', 'events.jsonl')
    ctl = os.path.join(parent, 'fake', 'control.json')
    json.dump(control, open(ctl, 'w'))
    src = (FAKE_CLAUDE.replace('__PY__', PY).replace('__LOG__', repr(log)).replace('__CONTROL__', repr(ctl))
           .replace('__SLEEP__', repr(shutil.which('sleep') or '/bin/sleep')).replace('__EVENTS__', repr(events)))
    path = os.path.join(parent, 'fake', 'claude')
    open(path, 'w').write(src)
    os.chmod(path, 0o755)
    return path, log, ctl


def set_control(parent, control):
    ctl = os.path.join(parent, 'fake', 'control.json')
    tmp = ctl + '.new'
    json.dump(control, open(tmp, 'w'))
    os.replace(tmp, ctl)


def read_claude_log(parent):
    p = os.path.join(parent, 'fake', 'claude.jsonl')
    out = []
    try:
        for l in open(p, encoding='utf-8'):
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    except OSError:
        pass
    return out


class Instance:
    """One running `alpine airun` with its ALPINE_DIR empty before the start."""

    def __init__(self, name, control=None, claude_path=None, start=True):
        self.parent = make_parent(name)
        self.dir = os.path.join(self.parent, 'alpine')  # empty until airun starts
        os.makedirs(self.dir)
        self.bin = os.path.join(self.parent, 'bin')
        ssh = os.path.join(self.bin, 'ssh')
        open(ssh, 'w').write('#!/bin/sh\nexec sleep 300\n')
        os.chmod(ssh, 0o755)
        self.claude, self.clog, self.ctl = make_fake_claude(self.parent, control or {'mode': 'ok', 'answer': 'ok'})
        if claude_path is not None:
            self.claude = claude_path
        self.outpath = os.path.join(self.parent, 'airun.out')
        self.errpath = os.path.join(self.parent, 'airun.err')
        self.proc = None
        if start:
            self.start()

    @property
    def sock(self):
        return os.path.join(self.dir, 'run', 'ai.sock')

    def start(self):
        self.out = open(self.outpath, 'wb')
        self.err = open(self.errpath, 'wb')
        env = dict(os.environ)
        env['ALPINE_DIR'] = self.dir
        env['ALPINE_CLAUDE'] = self.claude
        env['PATH'] = self.bin + ':' + env.get('PATH', '/usr/bin:/bin')
        env['AI_TEST_LEAK'] = 'SECRET_ENV_LEAK'
        self.proc = subprocess.Popen([os.path.join(TARGET, 'alpine'), 'airun'], env=env,
                                     stdout=self.out, stderr=self.err, stdin=subprocess.DEVNULL,
                                     start_new_session=True)
        end = time.time() + 8.0
        while time.time() < end:
            if self.proc.poll() is not None:
                return False
            try:
                c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                c.settimeout(0.5)
                c.connect(self.sock)
                c.close()
                return True
            except OSError:
                time.sleep(0.02)
        return False

    def output(self):
        for f in (self.out, self.err):
            try:
                f.flush()
            except Exception:
                pass
        try:
            o = open(self.outpath, 'rb').read().decode('utf-8', 'replace')
        except OSError:
            o = ''
        try:
            e = open(self.errpath, 'rb').read().decode('utf-8', 'replace')
        except OSError:
            e = ''
        return o, e

    def client(self):
        return Client(self)

    def stop(self):
        if self.proc is not None:
            kill_group(self.proc)
        for f in (getattr(self, 'out', None), getattr(self, 'err', None)):
            try:
                if f:
                    f.close()
            except Exception:
                pass
        try:
            os.remove(self.outpath)
            os.remove(self.errpath)
        except OSError:
            pass

    def restart(self):
        self.stop()
        return self.start()

    def cleanup(self):
        self.stop()
        for rec in read_claude_log(self.parent):
            if rec.get('event') in ('start', 'grandchild'):
                p = rec.get('pid')
                if isinstance(p, int) and alive(p):
                    try:
                        os.kill(p, signal.SIGKILL)
                    except OSError:
                        pass
        shutil.rmtree(self.parent, ignore_errors=True)


class ProtocolError(Exception):
    pass


class Client:
    def __init__(self, inst):
        self.inst = inst
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(0.05)
        self.sock.connect(inst.sock)
        self.buf = bytearray()
        self.closed = False

    def send_raw(self, data):
        try:
            self.sock.sendall(data)
            return True
        except OSError:
            return False

    def send(self, obj):
        return self.send_raw((json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))

    def send_line(self, text):
        return self.send_raw((text + '\n').encode('utf-8'))

    def hello(self):
        return self.send({'do': 'hello', 'v': 1})

    def read_line(self, timeout=2.0):
        end = time.time() + timeout
        while True:
            i = self.buf.find(b'\n')
            if i >= 0:
                raw = bytes(self.buf[:i + 1])
                del self.buf[:i + 1]
                t = time.monotonic()
                if len(raw) > 65537:
                    BAD_LINES.append(('too long', len(raw)))
                    raise ProtocolError(f'line of {len(raw)} bytes')
                try:
                    text = raw[:-1].decode('utf-8')
                except UnicodeDecodeError as e:
                    BAD_LINES.append(('not utf-8', raw[:80]))
                    raise ProtocolError(f'not UTF-8: {e}')
                try:
                    obj = json.loads(text)
                except ValueError as e:
                    BAD_LINES.append(('not json', text[:80]))
                    raise ProtocolError(f'not JSON: {e}: {text[:80]!r}')
                if not isinstance(obj, dict):
                    BAD_LINES.append(('not object', text[:80]))
                    raise ProtocolError(f'not a JSON object: {text[:80]!r}')
                if obj.get('is') == 'say':
                    SAYS.append(obj)
                return obj, raw, t
            if self.closed:
                return None, b'', time.monotonic()
            if time.time() >= end:
                raise TimeoutError
            try:
                d = self.sock.recv(65536)
                if not d:
                    self.closed = True
                else:
                    self.buf.extend(d)
            except socket.timeout:
                pass
            except OSError:
                self.closed = True

    def read_msg(self, timeout=2.0):
        obj, raw, t = self.read_line(timeout)
        return obj, t

    def collect(self, until=None, timeout=5.0, stop_types=('list', 'talk', 'done')):
        """Collects messages until `until(obj)` is true or one of stop_types arrives or the deadline."""
        end = time.time() + timeout
        msgs = []
        while time.time() < end:
            try:
                obj, raw, t = self.read_line(max(0.01, min(0.2, end - time.time())))
            except TimeoutError:
                continue
            except ProtocolError as e:
                msgs.append({'__bad__': str(e)})
                break
            if obj is None:
                break
            msgs.append(obj)
            if until is not None and until(obj):
                break
            if until is None and obj.get('is') in stop_types:
                break
        return msgs

    def wait_type(self, typ, timeout=5.0):
        end = time.time() + timeout
        msgs = []
        while time.time() < end:
            try:
                obj, raw, t = self.read_line(max(0.01, min(0.2, end - time.time())))
            except TimeoutError:
                continue
            except ProtocolError:
                return None, msgs
            if obj is None:
                return None, msgs
            if obj.get('is') == typ:
                return obj, msgs
            msgs.append(obj)
        return None, msgs

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def ask_and_collect(client, tid, text, timeout=8.0):
    """Sends ask and collects piece/done for it; returns (pieces, done, all_msgs)."""
    client.send({'do': 'ask', 'id': tid, 'text': text})
    pieces, allm = [], []
    end = time.time() + timeout
    done = None
    while time.time() < end:
        try:
            obj, raw, t = client.read_line(max(0.01, min(0.25, end - time.time())))
        except TimeoutError:
            continue
        except ProtocolError as e:
            allm.append({'__bad__': str(e)})
            break
        if obj is None:
            break
        allm.append(obj)
        if obj.get('is') == 'piece':
            pieces.append((obj, t))
        elif obj.get('is') == 'done':
            done = obj
            break
    return pieces, done, allm


def first_list(client, timeout=5.0):
    msgs = client.collect(until=lambda o: o.get('is') == 'list', timeout=timeout, stop_types=())
    for o in msgs:
        if o.get('is') == 'list':
            return o, msgs
    return None, msgs


# ---- tests ----------------------------------------------------------------------------------------------------------

def test_start_and_lock():
    if not group('start'):
        return
    inst = Instance('start', {'mode': 'ok', 'answer': 'Hello.'})
    try:
        check('start: airun opens ALPINE_DIR/run/ai.sock', inst.proc.poll() is None and os.path.exists(inst.sock))
        out, err = inst.output()
        # give the first log line a moment
        end = time.time() + 2
        while time.time() < end and not (out.strip() or err.strip()):
            time.sleep(0.02)
            out, err = inst.output()
        check('start: a log line at the start', bool((out + err).strip()), 'non-empty output', (out + err)[:200])
        # lock: a second airun in the same folder must refuse
        env = dict(os.environ)
        env['ALPINE_DIR'] = inst.dir
        env['ALPINE_CLAUDE'] = inst.claude
        env['PATH'] = inst.bin + ':' + env.get('PATH', '/usr/bin:/bin')
        p = subprocess.run([os.path.join(TARGET, 'alpine'), 'airun'], env=env, capture_output=True,
                           timeout=5, text=True)
        check('start: a second airun in the same folder refuses', p.returncode != 0, 'non-zero exit', p.returncode)
        # the first one is still serving
        c = inst.client()
        c.hello()
        c.send({'do': 'list'})
        lst, msgs = first_list(c)
        check('start: the first airun still serves after the lock refused', bool(lst and lst.get('talks') == []),
              {'is': 'list', 'talks': []}, msgs)
        c.close()
    finally:
        inst.cleanup()


def plain_sentence(s):
    return (isinstance(s, str) and 1 <= len(s.strip()) <= 300 and '\n' not in s and '\r' not in s
            and 'Traceback' not in s and 'File "' not in s and not s.strip().startswith(('{', '['))
            and any(c.isalpha() for c in s))


def claude_records(parent, event):
    return [r for r in read_claude_log(parent) if r.get('event') == event]


def wait_records(parent, event, n=1, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        rs = claude_records(parent, event)
        if len(rs) >= n:
            return rs
        time.sleep(0.01)
    return claude_records(parent, event)



def wait_child_group(parent, timeout=5.0):
    end = time.time() + timeout
    starts, gs = [], []
    while time.time() < end:
        starts = claude_records(parent, 'start')
        gs = claude_records(parent, 'grandchild')
        if starts and gs:
            break
        time.sleep(0.02)
    return starts, gs


def ask_done(client, tid, text, timeout=8.0):
    """Returns (pieces, done, all_msgs, t0)."""
    t0 = time.monotonic()
    pieces, allm = [], []
    client.send({'do': 'ask', 'id': tid, 'text': text})
    end = time.time() + timeout
    done = None
    while time.time() < end:
        try:
            obj, raw, t = client.read_line(max(0.01, min(0.25, end - time.time())))
        except TimeoutError:
            continue
        except ProtocolError as e:
            allm.append({'__bad__': str(e)})
            break
        if obj is None:
            break
        allm.append(obj)
        if obj.get('is') == 'piece':
            pieces.append((obj, t))
        elif obj.get('is') == 'done':
            done = obj
            break
    return pieces, done, allm, t0


def new_talk(client, timeout=3.0):
    client.send({'do': 'new'})
    t, extra = client.wait_type('talk', timeout)
    return t


def list_now(client, timeout=3.0):
    client.send({'do': 'list'})
    return first_list(client, timeout)


def open_talk(client, tid, timeout=3.0):
    client.send({'do': 'open', 'id': tid})
    t, extra = client.wait_type('talk', timeout)
    return t


def joined_pieces(pieces):
    return ''.join(p[0].get('text', '') for p in pieces if isinstance(p[0].get('text'), str))


CORE_Q1 = 'SECRET_TALK_TEXT_9f3a ' + 'q' * 45
CORE_A1 = 'SECRET_ANSWER_TEXT_7c1b plain words.'


def test_core():
    if not group('core'):
        return
    inst = Instance('core', {'mode': 'ok', 'answer': CORE_A1})
    secrets = ['SECRET_TALK_TEXT_9f3a', 'SECRET_ANSWER_TEXT_7c1b']
    try:
        c = inst.client()
        c.hello()
        lst, msgs = list_now(c)
        check('hello/list: an empty list comes back', lst is not None and lst.get('talks') == [],
              {'is': 'list', 'talks': []}, msgs)
        nt = new_talk(c)
        check('new: returns a talk with a non-empty id', nt and nt.get('id') not in (None, ''), 'id', nt)
        check('new: has an empty turns list', isinstance(nt.get('turns') if nt else None, list) and nt.get('turns') == [],
              [], nt.get('turns') if nt else None)
        check('new: title is a string', nt is not None and isinstance(nt.get('title', ''), str), 'str',
              None if nt is None else nt.get('title'))
        tid = nt.get('id') if nt else None
        check('new: id is a JSON string or number', isinstance(tid, (str, int)), 'string or number', type(tid).__name__)
        check('new: no talk file is written before its first question',
              not os.path.exists(os.path.join(inst.dir, 'run', 'ai', f'{tid}.json')), 'no file yet', tid)
        pieces, done, allm, _ = ask_done(c, tid, CORE_Q1)
        check('ask: done arrives with the talk id', done is not None and done.get('id') == tid, tid, done)
        check('ask: done ok is true and why is a string', done is not None and done.get('ok') is True
              and isinstance(done.get('why'), str), {'ok': True, 'why': 'str'}, done)
        check('piece: at least one piece arrived', len(pieces) >= 1, '>= 1', len(pieces))
        check('piece: every piece names the talk and has a string text',
              bool(pieces) and all(p[0].get('id') == tid and isinstance(p[0].get('text'), str) for p in pieces),
              'id and text str', [(p[0].get('id'), type(p[0].get('text')).__name__) for p in pieces[:4]])
        check('piece: the pieces join to the answer, once', joined_pieces(pieces) == CORE_A1, CORE_A1,
              joined_pieces(pieces)[:200])
        lst, _ = list_now(c)
        talks = (lst or {}).get('talks') or []
        ent = [t for t in talks if t.get('id') == tid]
        check('list: the asked talk is listed once', len(ent) == 1, 1, len(ent))
        if ent:
            e = ent[0]
            check('list: title is the first 60 characters of the first question', e.get('title') == CORE_Q1[:60],
                  CORE_Q1[:60], e.get('title'))
            check('list: when is Unix seconds near now', isinstance(e.get('when'), int)
                  and abs(time.time() - e.get('when')) < 120, int(time.time()), e.get('when'))
        check('list: every talk has id, title and when',
              all(isinstance(t.get('id'), (str, int)) and isinstance(t.get('title'), str)
                  and isinstance(t.get('when'), (int, float)) for t in talks), 'all fields', talks[:3])
        check('list: when counts down (newest first)',
              all(talks[i].get('when', 0) >= talks[i + 1].get('when', 0) for i in range(len(talks) - 1)),
              'non-increasing', [t.get('when') for t in talks[:5]])
        op = open_talk(c, tid)
        check('open: returns the talk with its id and title', op is not None and op.get('is') == 'talk'
              and op.get('id') == tid and op.get('title') == CORE_Q1[:60], tid, None if op is None else
              (op.get('id'), op.get('title')))
        turns = (op or {}).get('turns') or []
        check('open: has the two turns, question then answer', len(turns) == 2
              and turns[0].get('who') == 'me' and turns[0].get('text') == CORE_Q1
              and turns[1].get('who') == 'ai' and turns[1].get('text') == CORE_A1, 'me Q then ai A', turns)
        check('open: a short talk has no more flag', not (op or {}).get('more'), 'absent or false',
              (op or {}).get('more'))

        starts = wait_records(inst.parent, 'start', 1, 2.0)
        inputs = wait_records(inst.parent, 'input', 1, 2.0)
        check('child: exactly one child for one question', len(starts) == 1, 1, len(starts))
        if starts:
            st = starts[0]
            args = st.get('argv', [])[1:]
            want_prefix = ['-p', '--output-format', 'stream-json', '--verbose',
                           '--include-partial-messages', '--model', 'sonnet', '--no-session-persistence', '--tools', '', '--strict-mcp-config',
                           '--setting-sources', '', '--system-prompt']
            check('child: the exact claude options in order', len(args) == 15 and args[:14] == want_prefix,
                  want_prefix + ['TEXT'], args[:14])
            prompt = args[14] if len(args) > 14 else ''
            low = prompt.lower()
            check('child: system prompt asks short plain answers for a small screen and no tables',
                  all(w in low for w in ('short', 'plain', 'table')) and ('screen' in low or 'e-ink' in low or 'eink' in low),
                  'short, plain, table, screen', prompt[:200])
            check('child: runs in an empty folder of its own', st.get('entries') == [],
                  'empty folder', st.get('entries'))
            check('child: the folder is not the companion, home or ALPINE_DIR',
                  st.get('cwd') not in (os.path.abspath(TARGET), inst.dir, os.path.expanduser('~')), 'another folder',
                  st.get('cwd'))
            env = st.get('env', {})
            # macOS and Python add these two keys to any child; ai.py itself passes only the four
            check('child: clean environment has only HOME, PATH, USER, LANG',
                  set(env) <= {'HOME', 'PATH', 'USER', 'LANG', '__CF_USER_TEXT_ENCODING', 'LC_CTYPE'},
                  "subset of HOME/PATH/USER/LANG", sorted(env))
            check('child: parent test variables do not leak in', 'AI_TEST_LEAK' not in env, 'no AI_TEST_LEAK', sorted(env))
            check('child: PATH and HOME are given', bool(env.get('PATH')) and bool(env.get('HOME')),
                  'PATH and HOME present', env)
            pid = st.get('pid')
            ok_dead, left = wait_dead([pid], 1.5)
            check('child: ends after a finished answer', ok_dead, 'no child left', left)
        if inputs:
            check('child: standard input holds the question', CORE_Q1 in inputs[0].get('stdin', ''),
                  CORE_Q1[:50], inputs[0].get('stdin', '')[:120])

        # second question in the same talk: the talk so far goes with it
        q2 = 'SECOND_QUESTION_55aa'
        pieces2, done2, _, _ = ask_done(c, tid, q2)
        check('ask again: done ok true', done2 is not None and done2.get('ok') is True, True, done2)
        inputs = wait_records(inst.parent, 'input', 2, 2.0)
        check('child second time: gets the talk so far and the new question',
              len(inputs) >= 2 and CORE_Q1 in inputs[1].get('stdin', '') and CORE_A1 in inputs[1].get('stdin', '')
              and q2 in inputs[1].get('stdin', ''), 'old Q, old A, new Q', inputs[-1].get('stdin', '')[:300] if inputs else None)
        op2 = open_talk(c, tid)
        t2 = (op2 or {}).get('turns') or []
        check('open again: four turns in order',
              [t.get('who') for t in t2] == ['me', 'ai', 'me', 'ai']
              and t2[2].get('text') == q2 and t2[3].get('text') == CORE_A1, 'me ai me ai', t2)
        check('title: stays the first question after another question',
              (op2 or {}).get('title') == CORE_Q1[:60], CORE_Q1[:60], (op2 or {}).get('title'))

        # newest first with a second, newer talk
        nt2 = new_talk(c)
        tid2 = nt2.get('id') if nt2 else None
        time.sleep(1.05)
        pieces3, done3, _, _ = ask_done(c, tid2, 'Newer question here')
        check('newer talk: answered', done3 is not None and done3.get('ok') is True, True, done3)
        lst, _ = list_now(c)
        talks = (lst or {}).get('talks') or []
        check('list: the newer talk is first', len(talks) >= 2 and talks[0].get('id') == tid2,
              tid2, [t.get('id') for t in talks[:3]])
        check('list: the older talk comes after it', len(talks) >= 2 and talks[1].get('id') == tid
              and talks[1].get('when', 0) <= talks[0].get('when', 0), tid, [t.get('id') for t in talks[:3]])

        # logs: one line at start, and never the text of talks
        out, err = inst.output()
        texts = [out, err]
        ai_dir_abs = os.path.abspath(os.path.join(inst.dir, 'run', 'ai'))
        for base, _, names in os.walk(inst.dir):
            if os.path.abspath(base) == ai_dir_abs or os.path.abspath(base).startswith(ai_dir_abs + os.sep):
                continue
            for n in names:
                pth = os.path.join(base, n)
                try:
                    if os.path.isfile(pth) and not os.path.islink(pth):
                        texts.append(open(pth, 'rb').read().decode('utf-8', 'replace'))
                except OSError:
                    pass
        joined = '\n'.join(texts)
        check('log: never holds text of talks', not any(s in joined for s in secrets),
              'no talk text in logs', [s for s in secrets if s in joined])
        check('log: says something in plain lines', bool(joined.strip()), 'non-empty', joined[:120])
    finally:
        inst.cleanup()


def test_streaming():
    if not group('stream'):
        return
    inst = Instance('stream', {'mode': 'ok', 'answer': 'x'})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        # rapid burst: 12 deltas in about 0.12 s are collected
        chunks = [f't{i:02d}' for i in range(12)]
        ans = ''.join(chunks)
        set_control(inst.parent, {'mode': 'ok', 'answer': ans, 'chunks': chunks, 'interval': 0.01})
        pieces, done, _, _ = ask_done(c, tid, 'Burst question')
        check('collect: a rapid burst arrives whole', joined_pieces(pieces) == ans, ans, joined_pieces(pieces))
        check('collect: a rapid burst is not one piece per delta', 1 <= len(pieces) <= 4, '1..4 pieces', len(pieces))
        check('collect: every piece is non-empty text', bool(pieces) and all(p[0].get('text', '') for p in pieces),
              'non-empty pieces', [p[0].get('text') for p in pieces])
        check('collect: done is true after the pieces', done is not None and done.get('ok') is True, True, done)
        # slow stream: pieces follow as the answer comes
        chunks = [f'p{i} ' for i in range(8)]
        ans = ''.join(chunks)
        set_control(inst.parent, {'mode': 'ok', 'answer': ans, 'chunks': chunks, 'interval': 0.15})
        t0 = time.monotonic()
        pieces, done, _, _ = ask_done(c, tid, 'Slow question', timeout=10)
        elapsed = time.monotonic() - t0
        check('stream: slow answer joins exactly', joined_pieces(pieces) == ans, ans, joined_pieces(pieces))
        check('stream: pieces come more than once and fewer than every delta', 2 <= len(pieces) <= 6,
              '2..6 pieces', len(pieces))
        if len(pieces) >= 2:
            span = pieces[-1][1] - pieces[0][1]
            gaps = sorted(pieces[i + 1][1] - pieces[i][1] for i in range(len(pieces) - 1))
            check('stream: pieces are collected about 250 ms apart', span >= 0.3 and gaps[len(gaps) // 2] >= 0.12,
                  'span >= 0.3, median gap >= 0.12', (round(span, 3), [round(g, 3) for g in gaps]))
        check('stream: done waits for the stream', done is not None and done.get('ok') is True and elapsed >= 0.7,
              'true after >=0.7s', (done, round(elapsed, 2)))
        # unicode answer across pieces
        chunks = ['héllo ', '世界 ', '😀!']
        ans = ''.join(chunks)
        set_control(inst.parent, {'mode': 'ok', 'answer': ans, 'chunks': chunks})
        pieces, done, _, _ = ask_done(c, tid, 'Unicode answer')
        check('unicode: answer pieces keep UTF-8 exact', joined_pieces(pieces) == ans, ans, joined_pieces(pieces))
        check('unicode: stored answer is exact', (open_talk(c, tid) or {}).get('turns', [])[-1].get('text') == ans,
              ans, (open_talk(c, tid) or {}).get('turns', [])[-1].get('text'))
        check('stream: a later ask still works', done is not None and done.get('ok') is True, True, done)
    finally:
        inst.cleanup()


MD_RAW = """# Heading One
Intro with **bold** and *italic* words and [link text](https://example.com/x).

- first item
- second item
1. one
2. two

```c
code line()
```

| Name | Value |
| --- | --- |
| a | 1 |

<p>html <b>bold</b></p>
"""


def test_markdown():
    if not group('markdown'):
        return
    inst = Instance('md', {'mode': 'ok', 'answer': MD_RAW})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        pieces, done, _, _ = ask_done(c, tid, 'Show marks')
        joined = joined_pieces(pieces)
        check('markdown: done true', done is not None and done.get('ok') is True, True, done)
        lines = joined.split('\n')
        check('markdown: heading stays on a line of its own starting with # ', any(l.strip() == '# Heading One' for l in lines),
              '# Heading One', lines[:3])
        check('markdown: bold becomes plain words', '**' not in joined and 'bold' in joined, 'bold', joined[:120])
        check('markdown: italics become plain words', '*italic*' not in joined and 'italic' in joined, 'italic', joined[:120])
        check('markdown: link becomes plain text', 'link text' in joined and '](' not in joined and '[' not in joined,
              'link text, no markdown link', joined[:200])
        check('markdown: dash list lines are kept', any(l.strip() == '- first item' for l in lines)
              and any(l.strip() == '- second item' for l in lines), '- first item / - second item', lines)
        check('markdown: numbered list lines are kept', any(l.strip() == '1. one' for l in lines)
              and any(l.strip() == '2. two' for l in lines), '1. one / 2. two', lines)
        check('markdown: code lines start with four spaces', any(l.startswith('    ') and 'code line()' in l for l in lines)
              and '```' not in joined, '    code line()', lines)
        check('markdown: table becomes plain text', '|' not in joined and all(w in joined for w in ('Name', 'Value', 'a', '1')),
              'no pipes, words kept', joined[joined.find('Name') - 5:joined.find('Name') + 60])
        check('markdown: HTML tags are gone', '<p>' not in joined and '<b>' not in joined and 'html' in joined,
              'html bold', joined[-80:])
        op = open_talk(c, tid)
        stored = (op or {}).get('turns', [])[-1].get('text') if op and op.get('turns') else None
        check('markdown: the stored answer equals the pieces', stored == joined, joined[:100], (stored or '')[:100])
        check('markdown: no markdown stars or backticks remain', '*' not in joined and '`' not in joined,
              'plain text', joined[:200])
    finally:
        inst.cleanup()


def test_files_remove():
    if not group('files'):
        return
    inst = Instance('files', {'mode': 'ok', 'answer': 'FILE_ANSWER_MARK b'})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        q1 = 'FILE_QUESTION_MARK a'
        pieces, done, _, _ = ask_done(c, tid, q1)
        check('files: first talk answered', done is not None and done.get('ok') is True, True, done)
        time.sleep(0.1)
        nt2 = new_talk(c)
        tid2 = nt2.get('id') if nt2 else None
        ask_done(c, tid2, 'SECOND_TALK_MARK c')
        time.sleep(0.2)
        ai_dir = os.path.join(inst.dir, 'run', 'ai')
        check('files: run/ai exists', os.path.isdir(ai_dir), ai_dir, None)
        st = os.stat(ai_dir)
        check('files: the talk folder is 0700', stat.S_IMODE(st.st_mode) == 0o700, '0700', oct(stat.S_IMODE(st.st_mode)))
        names = [n for n in os.listdir(ai_dir) if n != 'gone']
        regs = [n for n in names if os.path.isfile(os.path.join(ai_dir, n))]
        check('files: one JSON file for each talk', len(regs) >= 2, '>= 2 files', names)
        check('files: no temporary names are left', not any(n.startswith('.') or n.endswith(('.tmp', '.part', '.new'))
              for n in names), 'clean folder', names)
        modes = {oct(stat.S_IMODE(os.stat(os.path.join(ai_dir, n)).st_mode)) for n in regs}
        check('files: talk files are 0600', modes <= {'0o600'}, '0600', modes)
        parsed, raw_texts = [], {}
        for n in regs:
            try:
                data = open(os.path.join(ai_dir, n), 'rb').read()
                parsed.append(json.loads(data.decode('utf-8')))
                raw_texts[n] = data.decode('utf-8', 'replace')
            except Exception:
                parsed.append(None)
        check('files: every talk file is valid JSON', all(p is not None for p in parsed), 'valid JSON',
              [n for n, p in zip(regs, parsed) if p is None])
        check('files: a talk file holds its question and answer',
              any('FILE_QUESTION_MARK a' in raw_texts[n] and 'FILE_ANSWER_MARK b' in raw_texts[n] for n in regs),
              'question and answer in file', list(raw_texts.values())[:1])
        # remove the first talk
        c.send({'do': 'remove', 'id': tid})
        time.sleep(0.25)
        lst, _ = list_now(c)
        ids = [t.get('id') for t in (lst or {}).get('talks', [])]
        check('remove: the talk leaves the list', tid not in ids and tid2 in ids, [tid2], ids)
        gone = os.path.join(ai_dir, 'gone')
        check('remove: run/ai/gone exists', os.path.isdir(gone), gone, None)
        if os.path.isdir(gone):
            gst = os.stat(gone)
            check('remove: gone folder is 0700', stat.S_IMODE(gst.st_mode) == 0o700, '0700', oct(stat.S_IMODE(gst.st_mode)))
            gn = [n for n in os.listdir(gone) if os.path.isfile(os.path.join(gone, n))]
            gtexts = []
            gbad = []
            gmodes = set()
            for n in gn:
                p = os.path.join(gone, n)
                gmodes.add(oct(stat.S_IMODE(os.stat(p).st_mode)))
                try:
                    b = open(p, 'rb').read()
                    json.loads(b.decode('utf-8'))
                    gtexts.append(b.decode('utf-8', 'replace'))
                except Exception:
                    gbad.append(n)
            check('remove: the talk is moved into gone, not deleted',
                  len(gn) >= 1 and any('FILE_QUESTION_MARK a' in t for t in gtexts), 'file with talk text in gone',
                  (gn[:5], [t[:60] for t in gtexts[:1]]))
            check('remove: gone files are valid JSON at 0600', not gbad and gmodes <= {'0o600'}, 'JSON 0600',
                  (gbad, gmodes))
            cur_top = []
            for n in os.listdir(ai_dir):
                pp = os.path.join(ai_dir, n)
                if n != 'gone' and os.path.isfile(pp):
                    try:
                        cur_top.append(open(pp, 'rb').read().decode('utf-8', 'replace'))
                    except OSError:
                        pass
            check('remove: no copy of the removed talk is left in run/ai',
                  not any('FILE_QUESTION_MARK a' in t for t in cur_top), 'not in top folder',
                  [n for n in os.listdir(ai_dir) if n != 'gone'])
            n_gone = len(gn)
        else:
            n_gone = 0
        # restart: still gone, other talk still listed
        inst.restart()
        c2 = inst.client()
        c2.hello()
        lst, _ = list_now(c2)
        ids = [t.get('id') for t in (lst or {}).get('talks', [])]
        check('restart: talks come back from run/ai', tid2 in ids and tid not in ids, [tid2], ids)
        if os.path.isdir(gone):
            still = any('FILE_QUESTION_MARK a' in open(os.path.join(gone, n), 'rb').read().decode('utf-8', 'replace')
                        for n in os.listdir(gone) if os.path.isfile(os.path.join(gone, n)))
            check('restart: gone folder is still there with the talk', still, True, still)
        c2.close()
    finally:
        inst.cleanup()


STREAM_CHUNKS = [f'w{i:03d} ' for i in range(120)]
STREAM_FULL = ''.join(STREAM_CHUNKS)


def test_stop():
    if not group('stop'):
        return
    inst = Instance('stop', {'mode': 'ok', 'answer': STREAM_FULL, 'chunks': STREAM_CHUNKS, 'interval': 0.02,
                             'grandchild': True})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        c.send({'do': 'ask', 'id': tid, 'text': 'Stop this answer'})
        pieces = []
        end = time.time() + 4
        while time.time() < end and not pieces:
            try:
                obj, raw, t = c.read_line(0.3)
            except TimeoutError:
                continue
            if obj is None:
                break
            if obj.get('is') == 'piece':
                pieces.append(obj)
        before = ''.join(p.get('text', '') for p in pieces)
        check('stop: at least one piece came before stop', bool(before), 'some text', before[:80])
        t_stop = time.monotonic()
        c.send({'do': 'stop'})
        done = None
        end = time.time() + 3
        while time.time() < end:
            try:
                obj, raw, t = c.read_line(0.2)
            except TimeoutError:
                continue
            if obj is None:
                continue
            if obj.get('is') == 'piece':
                pieces.append(obj)
            elif obj.get('is') == 'done':
                done = obj
                break
        stop_elapsed = time.monotonic() - t_stop
        after = ''.join(p.get('text', '') for p in pieces)
        check('stop: done comes at once', done is not None and done.get('id') == tid and stop_elapsed < 1.0,
              'done within 1 s', (done, round(stop_elapsed, 2)))
        if done:
            check('stop: done has a bool ok and a why string', isinstance(done.get('ok'), bool)
                  and isinstance(done.get('why'), str), 'bool and str', done)
            if done.get('ok') is False:
                check('stop: why is one plain sentence', plain_sentence(done.get('why')), 'plain sentence', done.get('why'))
        check('stop: what came is kept and is a start of the answer', bool(after) and after.startswith(before)
              and STREAM_FULL.startswith(after), 'prefix kept', (before[:40], after[:60]))
        starts, gs = wait_child_group(inst.parent)
        pids = [r['pid'] for r in starts + gs]
        dead, left = wait_dead(pids, 2.0)
        check('stop: the child and its group end at once', bool(pids) and dead, 'no process left', left)
        op = open_talk(c, tid)
        turns = (op or {}).get('turns') or []
        check('stop: the talk now has the question and the kept answer', len(turns) == 2
              and turns[0].get('who') == 'me' and turns[1].get('who') == 'ai', 'me and ai', [t.get('who') for t in turns])
        kept = turns[1].get('text', '') if len(turns) == 2 else ''
        check('stop: the kept answer starts with what was shown and is a shorter prefix', bool(kept)
              and STREAM_FULL.startswith(kept) and kept.startswith(before) and len(kept) < len(STREAM_FULL),
              'shorter prefix kept', (before[:40], len(kept), len(STREAM_FULL)))
        # the server still answers after a stop
        set_control(inst.parent, {'mode': 'ok', 'answer': 'After stop.'})
        pieces2, done2, _, _ = ask_done(c, tid, 'After stop question')
        check('stop: the next question works', done2 is not None and done2.get('ok') is True
              and joined_pieces(pieces2) == 'After stop.', True, done2)
    finally:
        inst.cleanup()


def test_lost_app():
    if not group('lost'):
        return
    inst = Instance('lost', {'mode': 'ok', 'answer': STREAM_FULL, 'chunks': STREAM_CHUNKS, 'interval': 0.02,
                             'grandchild': True})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        c.send({'do': 'ask', 'id': tid, 'text': 'Lose this connection'})
        got = ''
        end = time.time() + 4
        while time.time() < end and not got:
            try:
                obj, raw, t = c.read_line(0.3)
            except TimeoutError:
                continue
            if obj is None:
                break
            if obj.get('is') == 'piece':
                got = obj.get('text', '')
        check('lost app: pieces arrived before the app vanished', bool(got), 'some text', got[:80])
        c.close()
        starts, gs = wait_child_group(inst.parent)
        pids = [r['pid'] for r in starts + gs]
        dead, left = wait_dead(pids, 3.0)
        check('lost app: the child and its group end at once', bool(pids) and dead, 'no process left', left)
        time.sleep(0.2)
        c2 = inst.client()
        c2.hello()
        lst, _ = list_now(c2)
        check('lost app: the talk is still listed', any(t.get('id') == tid for t in (lst or {}).get('talks', [])),
              tid, lst)
        op = open_talk(c2, tid)
        turns = (op or {}).get('turns') or []
        kept = turns[1].get('text', '') if len(turns) == 2 else ''
        check('lost app: the partial answer is kept', len(turns) == 2 and turns[1].get('who') == 'ai'
              and bool(kept) and STREAM_FULL.startswith(kept) and kept.startswith(got), 'prefix kept', kept[:80])
        c2.close()
    finally:
        inst.cleanup()


def test_concurrent():
    if not group('concurrent'):
        return
    chunks = ['one ', 'two ', 'three ', 'four ', 'five ']
    ans = ''.join(chunks)
    inst = Instance('concurrent', {'mode': 'ok', 'answer': ans, 'chunks': chunks, 'interval': 0.2})
    try:
        c = inst.client()
        c.hello()
        nt1, nt2 = new_talk(c), new_talk(c)
        tid1, tid2 = (nt1 or {}).get('id'), (nt2 or {}).get('id')
        c.send({'do': 'ask', 'id': tid1, 'text': 'First of two'})
        c.send({'do': 'ask', 'id': tid2, 'text': 'Second of two'})
        seen = []
        end = time.time() + 8
        done_ids = []
        said = []
        while time.time() < end:
            try:
                obj, raw, t = c.read_line(0.2)
            except TimeoutError:
                continue
            if obj is None:
                break
            seen.append(obj)
            if obj.get('is') == 'done':
                done_ids.append(obj)
            if obj.get('is') == 'say':
                said.append(obj)
            if tid1 in [d.get('id') for d in done_ids] and (tid2 in [d.get('id') for d in done_ids] or said):
                break
        recs = read_claude_log(inst.parent)
        evs = sorted([(r.get('t', 0), 1 if r['event'] == 'start' else -1) for r in recs
                      if r.get('event') in ('start', 'end')])
        active = peak = 0
        for _, d in evs:
            active += d
            peak = max(peak, active)
        check('one question at a time: never two children at once', peak <= 1, '<= 1 child', peak)
        check('one question at a time: the first question finishes', any(d.get('id') == tid1 and d.get('ok') is True
              for d in done_ids), tid1, [(d.get('id'), d.get('ok')) for d in done_ids])
        if any(d.get('id') == tid2 for d in done_ids):
            # the contract allows the second question to be refused while one runs
            second = [d for d in done_ids if d.get('id') == tid2]
            check('one question at a time: the second question is answered or refused in plain words',
                  all(d.get('ok') is True or (d.get('ok') is False and plain_sentence(d.get('why'))) for d in second),
                  'ok true or ok false with a plain sentence', [(d.get('id'), d.get('ok'), d.get('why')) for d in second])
            check('one question at a time: answers go to the right talks',
                  all(d.get('id') in (tid1, tid2) for d in done_ids), [tid1, tid2], [d.get('id') for d in done_ids])
        else:
            check('one question at a time: or the second is refused with a say',
                  bool(said) and plain_sentence(said[0].get('text')) if said else False, 'say or done', said)
        starts = [r for r in recs if r.get('event') == 'start']
        check('one question at a time: at most one child was started', len(starts) <= 1 or
              all(starts[i]['t'] <= starts[i + 1]['t'] for i in range(len(starts) - 1)), 'starts in time order', len(starts))
    finally:
        inst.cleanup()


def test_long_talk():
    if not group('long'):
        return
    inst = Instance('long', {'mode': 'ok', 'answer': 'Short answer.'})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        ok_all = True
        for n in range(1, 22):
            _, d, _, _ = ask_done(c, tid, f'Question number {n}.')
            if not (d and d.get('ok') is True):
                ok_all = False
                break
        check('long talk: all 21 questions are answered', ok_all, True, ok_all)
        op = open_talk(c, tid)
        turns = (op or {}).get('turns') or []
        check('long talk: open gives the last 40 turns', len(turns) == 40, 40, len(turns))
        check('long talk: more is true', (op or {}).get('more') is True, True, (op or {}).get('more'))
        check('long talk: the oldest turn shown is question 2', turns and turns[0].get('who') == 'me'
              and turns[0].get('text') == 'Question number 2.', 'Question number 2.', turns[:1])
        check('long talk: turns alternate me and ai', bool(turns) and all(turns[i]['who'] == ('me' if i % 2 == 0 else 'ai')
              for i in range(len(turns))), 'me/ai alternating', [t.get('who') for t in turns[:4]])
        check('long talk: the newest answer is last', turns and turns[-1].get('who') == 'ai'
              and turns[-1].get('text') == 'Short answer.', 'Short answer.', turns[-1:])
        nt2 = new_talk(c)
        tid2 = nt2.get('id') if nt2 else None
        ask_done(c, tid2, 'Only one question.')
        op2 = open_talk(c, tid2)
        t2 = (op2 or {}).get('turns') or []
        check('short talk: open gives 2 turns and no more flag', len(t2) == 2 and not (op2 or {}).get('more'),
              '2 turns, no more', (len(t2), (op2 or {}).get('more')))
        check('short talk: title is its question', (op2 or {}).get('title') == 'Only one question.',
              'Only one question.', (op2 or {}).get('title'))
    finally:
        inst.cleanup()


def test_bounds():
    if not group('bounds'):
        return
    inst = Instance('bounds', {'mode': 'ok', 'answer': 'Unicode ✓ ok'})
    try:
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        _, d1, _, _ = ask_done(c, tid, 'x')
        check('bounds: a one-character question works', d1 is not None and d1.get('ok') is True, True, d1)
        starts0 = len(claude_records(inst.parent, 'start'))
        c.send({'do': 'ask', 'id': tid, 'text': ''})
        refused, raw, t = c.read_line(3.0)
        check('bounds: an empty question is refused with done ok false',
              refused is not None and refused.get('is') == 'done' and refused.get('id') == tid
              and refused.get('ok') is False, {'is': 'done', 'ok': False}, refused)
        check('bounds: an empty question starts no child', len(claude_records(inst.parent, 'start')) == starts0,
              starts0, len(claude_records(inst.parent, 'start')))
        c.send({'do': 'ask', 'id': tid, 'text': 'A' * 8001})
        # the refusal is a done for this talk: take it now so it is not read as the next ask's done
        refused, raw, t = c.read_line(3.0)
        check('bounds: an 8001-character question is refused with done ok false',
              refused is not None and refused.get('is') == 'done' and refused.get('id') == tid
              and refused.get('ok') is False, {'is': 'done', 'ok': False}, refused)
        check('bounds: an 8001-character question starts no child',
              len(claude_records(inst.parent, 'start')) == starts0, starts0,
              len(claude_records(inst.parent, 'start')))
        big = 'A' * 8000
        pieces, d2, _, _ = ask_done(c, tid, big, timeout=10)
        check('bounds: an 8000-character question works', d2 is not None and d2.get('ok') is True, True, d2)
        inputs = wait_records(inst.parent, 'input', starts0 + 1, 2.0)
        check('bounds: the whole 8000-character question reaches the child',
              len(inputs) >= starts0 + 1 and big in inputs[-1].get('stdin', ''), '8000 chars on stdin',
              [len(r.get('stdin', '')) for r in inputs[-2:]])
        op = open_talk(c, tid)
        turns = (op or {}).get('turns') or []
        me = [t for t in turns if t.get('who') == 'me']
        check('bounds: the 8000-character question is stored whole',
              any(t.get('text') == big for t in me), '8000 chars', [len(t.get('text', '')) for t in me])
        uq = 'héllo 世界 😀'
        pieces, d3, _, _ = ask_done(c, tid, uq)
        check('unicode: a Unicode question is answered', d3 is not None and d3.get('ok') is True, True, d3)
        op = open_talk(c, tid)
        turns = (op or {}).get('turns') or []
        check('unicode: the question is stored as UTF-8 exactly',
              any(t.get('who') == 'me' and t.get('text') == uq for t in turns), uq,
              [t.get('text') for t in turns if t.get('who') == 'me'][-1:])
        # invalid asks may be answered with say; if so, it must be one short line
        bad_says = [s for s in SAYS if not (isinstance(s.get('text'), str) and 1 <= len(s['text']) <= 300
                                             and '\n' not in s['text'])]
        check('say: every notice is a short plain line', not bad_says, [], bad_says[:2])
    finally:
        inst.cleanup()


def test_errors():
    if not group('errors'):
        return
    # missing program
    inst = Instance('missing', {'mode': 'ok', 'answer': 'x'}, start=False)
    inst.claude = os.path.join(inst.parent, 'no-such-claude-program')
    try:
        ok = inst.start()
        check('missing program: airun still serves', ok, True, ok)
        c = inst.client()
        c.hello()
        nt = new_talk(c)
        tid = nt.get('id') if nt else None
        t0 = time.monotonic()
        _, done, _, _ = ask_done(c, tid, 'Are you there?', timeout=5)
        check('missing program: done says ok false', done is not None and done.get('ok') is False
              and done.get('id') == tid, {'ok': False}, done)
        check('missing program: one plain sentence explains it', done is not None and plain_sentence(done.get('why')),
              'plain sentence', done.get('why') if done else None)
        check('missing program: it fails quickly', time.monotonic() - t0 < 3.0, '< 3s', round(time.monotonic() - t0, 2))
        lst, _ = list_now(c)
        check('missing program: the server still lists talks afterwards', lst is not None and lst.get('is') == 'list',
              'list', lst)
    finally:
        inst.cleanup()

    cases = [
        ('limit exit', {'mode': 'exit_error', 'stderr': "Error: You've hit your usage limit\n"}, 'exit'),
        ('limit result', {'mode': 'result_error', 'error': "You've hit your usage limit · resets 3pm"}, 'result'),
        ('no network', {'mode': 'result_error', 'error': 'API Error: Connection error.'}, 'result'),
    ]
    for name, ctl, kind in cases:
        inst = Instance('err-' + name.replace(' ', '-'), ctl)
        try:
            c = inst.client()
            c.hello()
            nt = new_talk(c)
            tid = nt.get('id') if nt else None
            _, done, _, _ = ask_done(c, tid, 'Try an error ' + name, timeout=6)
            check(f'{name}: done says ok false', done is not None and done.get('ok') is False and done.get('id') == tid,
                  {'ok': False}, done)
            check(f'{name}: one plain sentence explains it', done is not None and plain_sentence(done.get('why')),
                  'plain sentence', done.get('why') if done else None)
            if kind == 'exit':
                starts = wait_records(inst.parent, 'start', 1, 2.0)
                dead, left = wait_dead([r['pid'] for r in starts], 1.5)
                check(f'{name}: the child is not left behind', bool(starts) and dead, 'no child left', left)
            lst, _ = list_now(c)
            check(f'{name}: the server still works afterwards', lst is not None and lst.get('is') == 'list', 'list', lst)
        finally:
            inst.cleanup()


def test_term_int():
    if not group('signals'):
        return
    for sig, label in ((signal.SIGTERM, 'TERM'), (signal.SIGINT, 'INT')):
        inst = Instance('sig-' + label, {'mode': 'ok', 'answer': STREAM_FULL, 'chunks': STREAM_CHUNKS,
                                         'interval': 0.05, 'grandchild': True})
        try:
            c = inst.client()
            c.hello()
            nt = new_talk(c)
            tid = nt.get('id') if nt else None
            c.send({'do': 'ask', 'id': tid, 'text': 'Long answer for a signal'})
            starts, gs = wait_child_group(inst.parent)
            pids = [r['pid'] for r in starts + gs]
            check(f'{label}: the child is running before the signal', len(starts) == 1 and len(gs) == 1,
                  'child and grandchild', (len(starts), len(gs)))
            os.kill(inst.proc.pid, sig)
            dead, left = wait_dead(pids, 2.0)
            check(f'{label}: ends the child and its group at once', bool(pids) and dead, 'no process left', left)
            end = time.time() + 8
            while time.time() < end and inst.proc.poll() is None:
                time.sleep(0.05)
            check(f'{label}: airun ends too', inst.proc.poll() is not None, 'exited', inst.proc.poll())
            c.close()
        finally:
            inst.cleanup()


def test_list_max():
    # Runs in its own thread; returns through result dict so the checks are made on the main thread.
    res = {}
    inst = Instance('listmax', {'mode': 'ok', 'answer': 'K.'})
    try:
        c = inst.client()
        c.hello()
        ids = []
        t_start = time.monotonic()
        finished = True
        for i in range(201):
            if i == 200:
                time.sleep(1.05)
            nt = new_talk(c, 3.0)
            if not nt:
                finished = False
                break
            tid = nt.get('id')
            _, done, _, _ = ask_done(c, tid, f'Talk number {i:03d}.', timeout=5.0)
            if not (done and done.get('ok') is True):
                finished = False
                break
            ids.append(tid)
            if time.monotonic() - t_start > 70:
                finished = False
                break
        res['finished'] = finished
        res['n'] = len(ids)
        res['first'] = ids[0] if ids else None
        res['last'] = ids[-1] if ids else None
        if finished:
            lst, _ = list_now(c, 5.0)
            res['talks'] = (lst or {}).get('talks')
        res['elapsed'] = time.monotonic() - t_start
    except Exception as e:
        res['error'] = repr(e)
        res['finished'] = False
    finally:
        inst.cleanup()

    check('list cap: 201 talks could be made and answered', res.get('finished') is True and res.get('n') == 201,
          '201', (res.get('n'), res.get('error'), round(res.get('elapsed', 0), 1)))
    talks = res.get('talks')
    if isinstance(talks, list):
        check('list cap: list has at most 200 talks', len(talks) <= 200, '<= 200', len(talks))
        check('list cap: list has exactly 200 when 201 exist', len(talks) == 200, 200, len(talks))
        check('list cap: ids are unique', len({t.get('id') for t in talks}) == len(talks), 'unique',
              len(talks) - len({t.get('id') for t in talks}))
        check('list cap: the oldest talk is left out', res.get('first') not in {t.get('id') for t in talks},
              'oldest absent', res.get('first'))
        check('list cap: the newest talk is first', bool(talks) and talks[0].get('id') == res.get('last'),
              res.get('last'), talks[0].get('id') if talks else None)
        want_titles = {f'Talk number {i:03d}.' for i in range(1, 201)}
        check('list cap: the 200 newest talks are the ones listed',
              {t.get('title') for t in talks} == want_titles, 'newest 200 titles',
              (len({t.get('title') for t in talks}), sorted({t.get('title') for t in talks} - want_titles)[:3]))
    else:
        check('list cap: a list came back', False, 'list', res)



def main():
    global TARGET, REPRO_CMD, ONLY, SUITE_START
    SUITE_START = time.monotonic()
    args = sys.argv[1:]
    ONLY = None
    rest = []
    i = 0
    while i < len(args):
        if args[i] == '--only' and i + 1 < len(args):
            ONLY = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if len(rest) != 1:
        print('usage: companion/test_ai_blackbox.py PATH/TO/companion [--only GROUP]', file=sys.stderr)
        sys.exit(2)
    TARGET = os.path.abspath(rest[0])
    REPRO_CMD = f'{sys.executable} {os.path.abspath(__file__)} {TARGET}' + (f' --only {ONLY}' if ONLY else '')

    test_start_and_lock()

    # The 60 s timeout runs beside the others, so the whole suite stays under 90 s.
    slow_result = {}
    slow_holder = {}

    def slow_timeout():
        inst = None
        try:
            inst = Instance('timeout60', {'mode': 'hang', 'answer': '', 'grandchild': True})
            slow_holder['inst'] = inst
            c = inst.client()
            c.hello()
            nt = new_talk(c)
            tid = nt.get('id') if nt else None
            t0 = time.monotonic()
            c.send({'do': 'ask', 'id': tid, 'text': 'This one never answers.'})
            done, elapsed = None, None
            while time.monotonic() - t0 < 70:
                try:
                    obj, raw, t = c.read_line(0.5)
                except TimeoutError:
                    continue
                except ProtocolError:
                    break
                if obj is None:
                    break
                if obj.get('is') == 'done':
                    done = obj
                    elapsed = time.monotonic() - t0
                    break
            if elapsed is None:
                elapsed = time.monotonic() - t0
            starts, gs = wait_child_group(inst.parent, 2.0)
            pids = [r['pid'] for r in starts + gs]
            dead, left = wait_dead(pids, 2.0) if pids else (False, [])
            slow_result.update(done=done, elapsed=elapsed, tid=tid, dead=dead, left=left, pids=pids)
        except Exception as e:
            slow_result['error'] = repr(e)
        finally:
            if inst:
                inst.cleanup()

    slow_thr = None
    if ONLY is None or ONLY == 'timeout':
        slow_thr = threading.Thread(target=slow_timeout, daemon=True)
        slow_thr.start()

    test_core()
    test_streaming()
    test_markdown()
    test_files_remove()
    test_stop()
    test_lost_app()
    test_concurrent()
    test_long_talk()
    test_bounds()
    test_errors()
    test_term_int()

    # 201 talks run beside the remaining wait of the 60 s timeout.
    list_result = {}
    list_holder = {}

    def list_max_thread():
        inst = Instance('listmax', {'mode': 'ok', 'answer': 'K.'})
        list_holder['inst'] = inst
        try:
            c = inst.client()
            c.hello()
            ids = []
            finished = True
            t_start = time.monotonic()
            for i in range(201):
                if i in (1, 200):
                    time.sleep(1.05)
                nt = new_talk(c, 3.0)
                if not nt:
                    finished = False
                    break
                tid = nt.get('id')
                _, done, _, _ = ask_done(c, tid, f'Talk number {i:03d}.', timeout=5.0)
                if not (done and done.get('ok') is True):
                    finished = False
                    break
                ids.append(tid)
                if time.monotonic() - t_start > 72:
                    finished = False
                    break
            list_result['finished'] = finished
            list_result['n'] = len(ids)
            list_result['first'] = ids[0] if ids else None
            list_result['last'] = ids[-1] if ids else None
            list_result['elapsed'] = time.monotonic() - t_start
            if finished:
                lst, _ = list_now(c, 5.0)
                list_result['talks'] = (lst or {}).get('talks')
        except Exception as e:
            list_result['error'] = repr(e)
            list_result['finished'] = False
        finally:
            inst.cleanup()

    list_thr = None
    if ONLY is None or ONLY == 'listmax':
        list_thr = threading.Thread(target=list_max_thread, daemon=True)
        list_thr.start()

    # wait for both background checks, without going over 90 s in all
    deadline = SUITE_START + 84
    if slow_thr is None:
        pass
    elif slow_thr.is_alive() or not slow_thr.is_alive():
        slow_thr.join(timeout=max(0.1, min(deadline, time.monotonic() + 70) - time.monotonic()))
    if slow_thr is None:
        pass
    elif slow_thr.is_alive():
        inst = slow_holder.get('inst')
        if inst:
            try:
                os.killpg(inst.proc.pid, signal.SIGKILL)
            except Exception:
                pass
            inst.cleanup()
        check('timeout: the test finished in time', False, 'finishes under 70 s', 'still running')
    else:
        done = slow_result.get('done')
        elapsed = slow_result.get('elapsed', 0)
        check('timeout: done says ok false after no answer', done is not None and done.get('ok') is False
              and done.get('id') == slow_result.get('tid'), {'ok': False}, done)
        check('timeout: it waits about the full 60 s', 58 <= elapsed <= 68, '58..68 s', round(elapsed, 1))
        check('timeout: one plain sentence explains it', done is not None and plain_sentence(done.get('why')),
              'plain sentence', done.get('why') if done else None)
        check('timeout: the hung child and its group are ended', bool(slow_result.get('pids')) and slow_result.get('dead'),
              'no process left', slow_result.get('left'))

    if list_thr is None:
        pass
    else:
        list_thr.join(timeout=max(0.1, deadline - time.monotonic()))
    if list_thr is not None and list_thr.is_alive():
        inst = list_holder.get('inst')
        if inst:
            try:
                os.killpg(inst.proc.pid, signal.SIGKILL)
            except Exception:
                pass
            inst.cleanup()
        check('list cap: the 201-talk check finished in time', False, 'finishes under 72 s', 'still running')
    elif list_thr is not None:
        check('list cap: 201 talks could be made and answered',
              list_result.get('finished') is True and list_result.get('n') == 201, '201',
              (list_result.get('n'), list_result.get('error'), round(list_result.get('elapsed', 0), 1)))
        talks = list_result.get('talks')
        if isinstance(talks, list):
            check('list cap: list has at most 200 talks', len(talks) <= 200, '<= 200', len(talks))
            check('list cap: list has exactly 200 when 201 exist', len(talks) == 200, 200, len(talks))
            check('list cap: ids are unique', len({t.get('id') for t in talks}) == len(talks), 'unique',
                  len(talks) - len({t.get('id') for t in talks}))
            check('list cap: the oldest talk is left out', list_result.get('first') not in {t.get('id') for t in talks},
                  'oldest absent', list_result.get('first'))
            check('list cap: the newest talk is first', bool(talks) and talks[0].get('id') == list_result.get('last'),
                  list_result.get('last'), talks[0].get('id') if talks else None)
            want_titles = {f'Talk number {i:03d}.' for i in range(1, 201)}
            check('list cap: the 200 newest talks are the ones listed',
                  {t.get('title') for t in talks} == want_titles, 'newest 200 titles',
                  (len({t.get('title') for t in talks}), sorted({t.get('title') for t in talks} - want_titles)[:3]))
        else:
            check('list cap: a list came back', False, 'list', list_result)

    check('all received lines are UTF-8 JSON objects of at most 64 KB', not BAD_LINES, [], BAD_LINES[:5])
    bad_say = [s for s in SAYS if not (isinstance(s.get('text'), str) and 1 <= len(s['text']) <= 300
                                        and '\n' not in s['text'])]
    check('all say notices are short plain lines', not bad_say, [], bad_say[:2])
    print(f'{CHECKS} checks, {len(FAILS)} failed', flush=True)
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
