"""Which Wi-Fi we are on, and a wake-up when that changes: wpa_supplicant's control socket (the way ink/apps/wifi/wpa.c talks to it).
No program is started. The socket is attached once and then only listened to; scan reports and other noise are read and thrown away."""
import os
import re
import socket

WAIT = 2.0                                     # seconds wpa_supplicant has to answer a command
CHANGES = re.compile(rb"CTRL-EVENT-(CONNECTED|DISCONNECTED|TERMINATING)")
ESCAPE = re.compile(rb"\\(x[0-9a-fA-F]{2}|.)", re.S)
PLAIN = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"e": b"\x1b"}


def unescape(text):
    """The bytes of a network's name, from the form wpa_supplicant prints (\\xc3, \\", \\\\ ...)."""
    return ESCAPE.sub(lambda m: bytes([int(m.group(1)[1:], 16)]) if len(m.group(1)) == 3 else PLAIN.get(m.group(1), m.group(1)), text)


class Link:
    def __init__(self, path, folder):
        self.path, self.mine, self.sock, self.changed = path, "%s/login-wpa.%d" % (folder, os.getpid()), None, False

    def close(self):
        if self.sock:
            self.sock.close()
        self.sock = None
        try:
            os.unlink(self.mine)
        except OSError:
            pass

    def attach(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            s.bind(self.mine)
            s.connect(self.path)
            s.settimeout(WAIT)
            s.send(b"ATTACH")
            if not s.recv(64).startswith(b"OK"):
                raise OSError()
        except OSError:
            s.close()
            self.close()
            return None
        self.sock = s
        return s

    def ask(self, command):
        """The reply to one command, or None. Events that arrive while waiting are noted."""
        for _ in range(2):                             # a second time after a new attach: wpa_supplicant may have been restarted
            if not self.sock and not self.attach():
                return None
            try:
                self.sock.settimeout(WAIT)
                self.sock.send(command)
                while True:
                    reply = self.sock.recv(8192)
                    if not reply.startswith(b"<"):
                        return reply
                    self.note(reply)
            except OSError:
                self.close()
        return None

    def note(self, event):
        if CHANGES.search(event):
            self.changed = True

    def events(self):
        """True when the connection changed since the last call. Never waits."""
        if self.sock:
            self.sock.setblocking(False)
            try:
                while True:
                    self.note(self.sock.recv(8192))
            except BlockingIOError:
                pass
            except OSError:
                self.close()
        changed, self.changed = self.changed, False
        return changed

    def status(self):
        """(the name of the network as bytes, whether it has an address), or (None, False) when we are not connected."""
        reply = self.ask(b"STATUS")
        found = dict(line.split(b"=", 1) for line in (reply or b"").split(b"\n") if b"=" in line)
        if found.get(b"wpa_state") != b"COMPLETED" or b"ssid" not in found:
            return None, False
        return unescape(found[b"ssid"]), b"ip_address" in found
