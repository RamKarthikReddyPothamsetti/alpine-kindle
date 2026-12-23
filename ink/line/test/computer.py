"""The computer's end of the line for the tests of others: line.py in a thread, with a clipboard of its own, so that his is never touched."""
import json, os, shutil, socket, struct, sys, tempfile, threading, time, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); ASK = HERE + '/../../host/ask'; sys.path[:0] = [HERE + '/..', ASK]
import keep, line, talks

def free_port():
    with socket.socket() as q: q.bind(('127.0.0.1', 0)); return q.getsockname()[1]

def picture(png):
    """A grey PNG as png.c writes it: width, height, one byte a dot."""
    w, h, bits = struct.unpack('>IIB', png[16:25]); at, data = 8, b''
    while at < len(png): n, kind = struct.unpack('>I4s', png[at:at + 8]); data += png[at + 8:at + 8 + n] if kind == b'IDAT' else b''; at += n + 12
    raw, per, most, wide = zlib.decompress(data), 8 // bits, (1 << bits) - 1, 1 + (w * bits + 7) // 8
    one = [bytes((v >> (8 - bits * (i + 1)) & most) * 255 // most for i in range(per)) for v in range(256)]
    return w, h, b''.join(b''.join(one[v] for v in raw[y * wide + 1:(y + 1) * wide])[:w] for y in range(h))

class Computer:
    """board: its clipboard; pictures: those that went on it (the file, the words); files: the folder where things from the Kindle land; told: what happened; heard: the live messages (channel, type, bytes)."""
    def __init__(self, port, claude=False): # claude: Ask works, with a stand-in for `claude` (claude.py) that writes what it was given to `dir`/claude.log; talks: the talks
        self.board, self.pictures, self.told, self.heard, self.dir = b'', [], [], [], tempfile.mkdtemp(prefix='inkcomputer')
        self.state, self.files = self.dir + '/state', self.dir + '/files'
        me = self; self.talks = talks.Talks(self.dir + '/talks') if claude else None
        ask = ['/usr/bin/env', 'HOME=' + self.dir, 'ASK_CLAUDE=' + ASK + '/test/claude.py', sys.executable, ASK + '/answer.py'] if claude else None
        class system:
            copy = staticmethod(lambda d: setattr(me, 'board', d)); paste = staticmethod(lambda: me.board); notify = staticmethod(lambda *a: None); picture = staticmethod(lambda path, type, words: me.pictures.append((os.path.basename(path), words)))
        self.line = line.Line(self.state, self.files, system, ways='tcp:127.0.0.1:%d' % port, port=port, talks=self.talks, ask=ask, got=lambda *m: self.heard.append(m), event=lambda what, c, **m: self.told.append((what, c)))
        self.thread = threading.Thread(target=self.line.run, daemon=True); self.thread.start()
    def copy(self, text): keep.put(self.state, keep.CLIP, '', text.encode()); self.line.wake() # he copies there, and gives it to the Kindle
    def types(self, words=None, key=None, paste=None): # his keyboard there, as PROTOCOL.md, "The keys", has it
        return self.line.say(line.KEYS, 1 if words is not None else 2 if key is not None else 3, (words if words is not None else key if key is not None else paste).encode())
    def notes(self): return {n: open(self.files + '/' + n, encoding='utf-8').read() for n in os.listdir(self.files) if n[0] != '.' and n.endswith('.md')}
    def sent(self, sim, seconds=20):
        """Two fingers up on this pretend Kindle: (the note that comes, its picture). For the tests of the apps."""
        was = set(self.notes()); time.sleep(.3)
        for i in range(7):
            for f, (x, y) in enumerate(((400, 640), (620, 660))): sim.say('%s %d %d %d' % ('move' if i else 'down', x, y - 50 * i, f))
            time.sleep(.02)
        sim.say('up 0'); sim.say('up 1'); end = time.time() + seconds
        while set(self.notes()) == was and time.time() < end: time.sleep(.03)
        name = next(iter(set(self.notes()) - was), None)
        if not name: return '', None
        return self.notes()[name], picture(open(self.files + '/' + name[:-3] + '.png', 'rb').read())
    def asked(self): # what Claude was given, one for each question
        try: return [json.loads(l) for l in open(self.dir + '/claude.log')]
        except OSError: return []
    def end(self): self.line.stop(); self.thread.join(5); shutil.rmtree(self.dir, ignore_errors=True)
