"""Give sim-wifi a connected Unix datagram socket. Forward SET_NETWORK to the fake on stdin."""
from contextlib import contextmanager
import os
import re
import socket
import subprocess
import threading


VALUE = {b'psk': rb'"[ -~]{8,63}"', b'identity': rb'"[ -~]{1,63}"', b'password': rb'hash:[0-9a-f]{32}'}


@contextmanager
def control(env):
    server, client = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)

    def serve():
        while True:
            data = server.recv(4096)
            if not data:
                return
            # What the app may send: a Wi-Fi password, a login name, an NT hash. The fake takes the value on its standard input.
            cmd = re.fullmatch(rb'SET_NETWORK ([0-9]+) (psk|identity|password) (.+)', data, re.S)
            reply = b'FAIL\n'
            if cmd and re.fullmatch(VALUE[cmd[2]], cmd[3]):
                helper = os.path.join(env['SIM_ROOT'], 'bin', 'wpa_cli')
                p = subprocess.run([helper, 'set_network', cmd[1], cmd[2].decode()], env=env,
                                   input=cmd[3], capture_output=True, timeout=3)
                if not p.returncode:
                    reply = p.stdout
            server.send(reply)

    with server, client:
        thread = threading.Thread(target=serve)
        thread.start()
        env['SIM_WPA_FD'] = str(client.fileno())
        try:
            yield (client.fileno(),)
        finally:
            client.send(b'')
            thread.join()
