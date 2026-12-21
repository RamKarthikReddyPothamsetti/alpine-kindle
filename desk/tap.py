#!/usr/bin/env python3
"""Taps the Kindle's screen without a finger, for tests: ./tap.py [--host kindle-usb] X,Y [SECONDS] [X,Y] ...
X,Y are screen dots (1072 x 1448); a plain number waits that many seconds. Nothing is saved on the Kindle."""
import os, shlex, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]; host = "kindle-usb"
if args[:1] == ["--host"]: host = args[1]; args = args[2:]
code = open(here + "/tap_kindle.py").read(); compile(code, "tap_kindle.py", "exec")
sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *os.environ.get("KINDLE_SSH_OPTS", "").split(), host, "python3 -c " + shlex.quote(code) + " " + " ".join(shlex.quote(a) for a in args)]).returncode)
