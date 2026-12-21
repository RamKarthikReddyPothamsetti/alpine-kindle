#!/usr/bin/env python3
"""Reads Desk's log from the Kindle (/tmp/desk.log) and checks it against the plan's "done" list (NOTES.md section 21).
   ./measure.py [--host kindle-usb] [--last N]     N = only the last N log lines (default: all)"""
import os, re, statistics, subprocess, sys
a = sys.argv[1:]; host = "kindle-usb"; last = 0
if "--host" in a: host = a[a.index("--host") + 1]
if "--last" in a: last = int(a[a.index("--last") + 1])
log = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *os.environ.get("KINDLE_SSH_OPTS", "").split(), host, "cat /tmp/desk.log"], capture_output=True, text=True, check=True).stdout.splitlines()
if last: log = log[-last:]
shows = [(m[1], int(m[2]), *(float(v) for v in m.groups()[2:])) for m in (re.match(r"show (\S+) flash=(\d) react=(-?\d+) draw=(\d+) screen=(\d+) total=(-?\d+)", l) for l in log) if m]
taps = [l for l in log if l.startswith("tap ")]; apps = [l for l in log if l.startswith("app ")]
fast = [s for s in shows if not s[1]]; flash = [s for s in shows if s[1]]
def line(name, rows, limit):
    if not rows: print("%-22s none" % name); return True
    tot = [r[5] for r in rows]; worst = max(tot)
    print("%-22s %3d   total: median %.0f ms, worst %.0f ms (limit %d)   react median %.0f, draw median %.0f, screen median %.0f"
          % (name, len(rows), statistics.median(tot), worst, limit, statistics.median(r[2] for r in rows), statistics.median(r[3] for r in rows), statistics.median(r[4] for r in rows)))
    return worst <= limit
ok = line("fast page changes", fast, 300) & line("flash page changes", flash, 750)
# the flash rule: never more than 11 fast changes in a row
run = worst_run = 0
for s in shows:
    run = 0 if s[1] else run + 1; worst_run = max(worst_run, run)
print("longest run of fast changes without a flash: %d (limit 11)" % worst_run); ok &= worst_run <= 11
print("taps logged: %d (dropped as double taps: %d, on dead areas: %d)" % (len(taps), sum("dropped" in t for t in taps), sum(t.endswith(": none") for t in taps)))
for l in apps: print(l)
print("PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
