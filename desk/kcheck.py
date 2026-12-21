#!/usr/bin/env python3
"""Compares what is on the Kindle's screen now with a design render: ./kcheck.py NAME 'QUERY' [--host kindle-usb]
QUERY is as for ref.sh, for example 's=home&ctl=9,1,0'. The word BAR in it is replaced by the Kindle's own status now
(date, time, battery, charging, Wi-Fi link, cable link), so the render shows what Desk's live top bar should show.
Read-only on the Kindle. Prints how many screen dots differ; saves pictures of both in the folder given by KCHECK_DIR."""
import datetime, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]; host = "kindle-usb"
if "--host" in args: i = args.index("--host"); host = args[i + 1]; del args[i:i + 2]
name, query = args
out = os.environ.get("KCHECK_DIR", "/tmp"); os.makedirs(out, exist_ok=True)
W, H, STRIDE = 1072, 1448, 1088
K = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *os.environ.get("KINDLE_SSH_OPTS", "").split(), host]
st = subprocess.run(K + ['date -u +%s; cat /sys/class/power_supply/max77696-battery/capacity /sys/class/power_supply/max77696-battery/status; cat /sys/class/net/wlan0/carrier 2>/dev/null || echo 0; cat /sys/class/net/usb0/carrier 2>/dev/null || echo 0'], capture_output=True, text=True, check=True).stdout.split("\n")
raw = subprocess.run(K + ["head -c %d /dev/fb0" % (STRIDE * H)], capture_output=True, check=True).stdout
t = datetime.datetime.fromtimestamp(int(st[0]) + 330 * 60, datetime.timezone.utc)   # India time
bar = "%s %d %s|%d:%02d %s|%s|%d|%s|%s" % (t.strftime("%a"), t.day, t.strftime("%b"), (t.hour + 11) % 12 + 1, t.minute, "AM" if t.hour < 12 else "PM", st[1], st[2] == "Charging", st[3], st[4])
query = query.replace("BAR", "bar=" + bar)
subprocess.run([here + "/ref.sh", name, query], check=True, env={**os.environ, "REF_DIR": out}, stdout=subprocess.DEVNULL)
ref = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "monow", "-s", "%dx%d" % (W, H), "-i", "%s/%s.bit" % (out, name), "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
scr = b"".join(raw[y * STRIDE:y * STRIDE + W] for y in range(H))
vals = sorted(set(scr))
diff = [i for i in range(W * H) if (scr[i] >= 128) != (ref[i] >= 128)]
rows = sorted({i // W for i in diff})
for tag, data in (("kindle", scr), ("design", ref)):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (W, H), "-i", "-", "%s/%s-%s.png" % (out, name, tag)], input=data, check=True)
print("%s: bar '%s' | %d of %d dots differ%s | grey values on screen: %s" % (name, bar, len(diff), W * H, " (rows %d..%d)" % (rows[0], rows[-1]) if rows else "", vals[:6]))
sys.exit(1 if diff else 0)
