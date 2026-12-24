"""Stands in for `ssh -W`: ties its own input and output to a port on this machine, at 12 MB/s. relay.py PORT HOST. While the file $D/mute-HOST is there it hears and says nothing,
as a way does that has died without a word."""
import os, select, socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
while True:
    if len(sys.argv) > 2 and os.path.exists(os.path.join(os.environ["D"], "mute-" + sys.argv[2])): time.sleep(.02); continue
    for f in select.select([0, s], [], [])[0]:
        d = os.read(f if f == 0 else s.fileno(), 1 << 15)
        if not d: sys.exit(0)
        s.sendall(d) if f == 0 else os.write(1, d)
        time.sleep(len(d) / 12e6)
