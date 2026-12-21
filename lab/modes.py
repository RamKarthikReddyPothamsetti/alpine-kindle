#!/usr/bin/env python3
"""Changes between the retro screens six ways on the Kindle, to compare bleeding and speed. Lab must be open.

  ./modes.py [--host kindle-usb] [--check] [WAY ...]      WAY = 1..6, default all
  ./modes.py [--host kindle-usb] [--check] long [N]       N fast-mode (A2) changes in a row, counter bottom left, default 30

1 A2 alone, 2 white wipe then A2, 3 DU, 4 REAGL, 5 GL16, 6 GC16 with a flash. The number shows bottom left.
Order of pages: Home afternoon, News, Home night, Note, Table, Home evening. --check only prepares."""
import os, shlex, subprocess, sys, zlib
here = os.path.dirname(os.path.abspath(__file__))
PAGES = ["home", "news", "home-night", "note", "table", "home-evening"]
raw = b""
for p in PAGES:
    one = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{here}/../design/retro/out/{p}@2x.png", "-vf", "format=gray,lut=y='if(gt(val,110),255,0)'",
                          "-f", "rawvideo", "-pix_fmt", "monow", "-"], stdout=subprocess.PIPE, check=True).stdout
    assert len(one) == 134 * 1448, (p, len(one)); raw += one
code = open(here + "/modes_kindle.py").read(); compile(code, "modes_kindle.py", "exec")
packed = zlib.compress(raw, 6)
args = [a for a in sys.argv[1:] if a != "--check"]
host = "kindle-usb"
if "--host" in args: i = args.index("--host"); host = args[i + 1]; del args[i:i + 2]
if args[:1] == ["long"]: ways = ["long", str(int(args[1]) if len(args) > 1 else 30)]; assert 1 <= int(ways[1]) <= 99
else: ways = [str(int(a)) for a in args]; assert all(1 <= int(w) <= 6 for w in ways)
print(len(PAGES), "pictures,", len(packed) // 1024, "KB packed, ways:", " ".join(ways) or "all")
if "--check" in sys.argv: sys.exit()
sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", host, "python3 -c " + shlex.quote(code) + " " + " ".join(ways)], input=packed).returncode)
