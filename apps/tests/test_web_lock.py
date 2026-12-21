#!/usr/bin/env python3
"""Runs a suite of the Web app where no program may listen on a port (a locked Mac).

    python3 apps/tests/test_web_lock.py [--pipe] [--sim FILE] [--part K/N] SUITE.py [its arguments]

The suite runs as it is. Its listeners on 127.0.0.1 become a pair of sockets that the stand-in inherits (SIM_WEB_FD): each connection of the app is one
end of a new pair, sent over it (apps/web/link.h, link_pair). So nothing listens anywhere, and whoever has no listener is refused, as before.
--pipe: the stand-in makes the Mac's pipe of keys (SIM_PIPE=1), for selftest_webkeys.py.
--sim FILE: another build of sim-web, to compare. --part K/N: the K-th of N shares of the suite's tests (TESTS or GROUPS), to run them side by side.
"""
import os
import runpy
import select
import socket
import subprocess
import sys
import threading

real_socket, real_popen = socket.socket, subprocess.Popen
ears, lock = {}, threading.Lock()   # port: Ear
other = None                        # --sim


class Ear(real_socket):
    """A socket of the suite. bind() makes it an ear without a port; until then it is an ordinary one."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.port = self.mine = self.theirs = None

    def bind(self, where):
        if self.family != socket.AF_INET: return super().bind(where)
        with lock:
            port = where[1] or next(p for p in range(40000, 60000) if p not in ears)
            if port in ears: raise OSError(48, "Address already in use")
            self.port, ears[port] = port, self
        self.mine, self.theirs = socket.socketpair()

    def listen(self, *a): return None if self.port else super().listen(*a)
    def setsockopt(self, *a): return None if self.port else super().setsockopt(*a)
    def getsockname(self): return ("127.0.0.1", self.port) if self.port else super().getsockname()
    def fileno(self): return self.mine.fileno() if self.port and self.mine else super().fileno()

    def accept(self):
        if not self.port: raise OSError(22, "closed")
        try:
            if not select.select([self.mine], [], [], self.gettimeout())[0]: raise socket.timeout("timed out")
            _, fds, _, _ = socket.recv_fds(self.mine, 1, 1)
        except (ValueError, AttributeError): raise OSError(22, "closed")
        if not fds: raise OSError(22, "closed")
        return real_socket(socket.AF_UNIX, socket.SOCK_STREAM, 0, fds[0]), ("127.0.0.1", 0)

    def shutdown(self, how):
        if not self.port: return super().shutdown(how)
        self.mine.shutdown(how)

    def close(self):
        with lock:
            if self.port and ears.get(self.port) is self: del ears[self.port]
        for s in (self.mine, self.theirs):
            if s: s.close()
        self.port = None
        super().close()


class Popen(real_popen):
    """A program that is told INK_WEB_PORT gets the ear of that port."""
    def __init__(self, cmd, *a, env=None, pass_fds=(), **k):
        if other and isinstance(cmd, list) and os.path.basename(cmd[0]) == "sim-web": cmd = [other, *cmd[1:]]
        port = (os.environ if env is None else env).get("INK_WEB_PORT", "")
        ear = ears.get(int(port)) if port.isdigit() else None
        if ear: env, pass_fds = dict(os.environ if env is None else env, SIM_WEB_FD=str(ear.theirs.fileno())), (*pass_fds, ear.theirs.fileno())
        super().__init__(cmd, *a, env=env, pass_fds=pass_fds, **k)


def create_server(address, *, backlog=None, **k):
    s = Ear(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(address)
    return s


def main():
    global other
    args, part = sys.argv[1:], None
    while args and args[0].startswith("--"):
        what = args.pop(0)
        if what == "--pipe": os.environ["SIM_PIPE"] = "1"
        elif what == "--sim": other = os.path.abspath(args.pop(0))
        elif what == "--part": part = [int(n) for n in args.pop(0).split("/")]
        else: sys.exit(__doc__)
    if not args: sys.exit(__doc__)
    socket.socket, socket.create_server, subprocess.Popen = Ear, create_server, Popen
    sys.argv = args
    sys.path[0:1] = [os.path.dirname(os.path.abspath(args[0])), os.path.dirname(os.path.abspath(__file__))]
    if not part: runpy.run_path(args[0], run_name="__main__"); return
    suite = runpy.run_path(args[0], run_name="suite")
    tests = suite.get("GROUPS") or suite["TESTS"]
    tests[:] = tests[part[0] - 1::part[1]]
    sys.exit(suite["main"](*([args[1:]] if "GROUPS" in suite else [])))


if __name__ == "__main__":
    main()
