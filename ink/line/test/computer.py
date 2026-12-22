"""The computer's end of the line for the tests of others: line.py in a thread, with a clipboard of its own, so that his is never touched."""
import os, shutil, socket, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import keep, line

def free_port():
    with socket.socket() as q: q.bind(('127.0.0.1', 0)); return q.getsockname()[1]

class Computer:
    """board: its clipboard; files: the folder where things from the Kindle land; told: what happened; heard: the live messages (channel, type, bytes)."""
    def __init__(self, port):
        self.board, self.told, self.heard, self.dir = b'', [], [], tempfile.mkdtemp(prefix='inkcomputer')
        self.state, self.files = self.dir + '/state', self.dir + '/files'
        me = self
        class system:
            copy = staticmethod(lambda d: setattr(me, 'board', d)); paste = staticmethod(lambda: me.board); notify = staticmethod(lambda *a: None)
        self.line = line.Line(self.state, self.files, system, ways='tcp:127.0.0.1:%d' % port, port=port, got=lambda *m: self.heard.append(m), event=lambda what, c, **m: self.told.append((what, c)))
        self.thread = threading.Thread(target=self.line.run, daemon=True); self.thread.start()
    def copy(self, text): keep.put(self.state, keep.CLIP, '', text.encode()); self.line.wake() # he copies there, and gives it to the Kindle
    def types(self, words=None, key=None, paste=None): # his keyboard there, as PROTOCOL.md, "The keys", has it
        return self.line.say(line.KEYS, 1 if words is not None else 2 if key is not None else 3, (words if words is not None else key if key is not None else paste).encode())
    def notes(self): return {n: open(self.files + '/' + n, encoding='utf-8').read() for n in os.listdir(self.files) if n[0] != '.' and n.endswith('.md')}
    def end(self): self.line.stop(); self.thread.join(5); shutil.rmtree(self.dir, ignore_errors=True)
