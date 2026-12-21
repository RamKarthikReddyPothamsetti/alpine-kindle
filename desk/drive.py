#!/usr/bin/env python3
"""Drives Desk on the Kindle without a finger and checks each step against Desk's log. Desk must be open.
  ./drive.py [--host kindle-usb] STEP ...
STEP: news table note home dead books terminal settings lab more | wait:SECONDS | gap:SECONDS | N*step+step
Example: ./drive.py 25*news+home table home      It stops at the first step that does not do what it should."""
import os, shlex, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]; host = "kindle-usb"
if args[:1] == ["--host"]: host = args[1]; args = args[2:]
code = open(here + "/drive_kindle.py").read(); compile(code, "drive_kindle.py", "exec")
sys.exit(subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *os.environ.get("KINDLE_SSH_OPTS", "").split(), host, "python3 -c " + shlex.quote(code) + " " + " ".join(shlex.quote(a) for a in args)]).returncode)
