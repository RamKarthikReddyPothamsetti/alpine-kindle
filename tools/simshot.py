#!/usr/bin/env python3
"""simshot.py OUTDIR APP[:NAME] 'line; line; ...' ...   opens the stand-in of an app with made-up files and takes pictures.
In the script 'pic NAME' takes a picture (OUTDIR/APP-NAME.png). Example: simshot.py /tmp/x files 'wait 300; pic list; tap 300 600; wait 400; pic folder'"""
import os, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1766052120


def root(td):
    for d in ('bin tmp etc run proc root/apps mnt/us/linux/reader mnt/us/notes mnt/us/sketches mnt/us/screenshots mnt/us/to-mac mnt/us/documents/Papers '
              'mnt/us/web-saved sys/devices/system/cpu/cpu0/cpufreq sys/class/power_supply/max77696-battery sys/class/net/wlan0').split():
        os.makedirs(os.path.join(td, d), exist_ok=True)
    put = lambda p, s: open(os.path.join(td, p), 'w').write(s)
    put('etc/alpine-release', '3.21.0\n'); put('sys/devices/system/cpu/cpu0/cpufreq/scaling_governor', 'ondemand\n')
    put('sys/class/power_supply/max77696-battery/cycle_count', '42\n'); put('sys/class/power_supply/max77696-battery/capacity', '91\n')
    put('mnt/us/linux/battery.log', ''.join(f"{T0 - (24 - k) * 1800} {90 - k * 2 if k < 12 else 66 + (k - 12) * 2} {'Discharging' if k < 12 else 'Charging'}\n" for k in range(25)))
    for n, s in {'Kindle ideas': 'Pages should open in one tap, not in three.\nAsk the Mac for the big pictures, draw the small ones here.\n\nFor the house: somebody who waters the plants?', 'Groceries': 'Milk, bread, coffee, apples', 'Back to campus': 'Pack the charger and the spare cable.', 'Reading list': 'Three Easy Pieces, chapter 5 to 9', 'Untitled': 'fork() returns twice.'}.items(): put(f'mnt/us/notes/{n}.txt', s)
    for n in ('Alice in Wonderland.epub', 'The Design of Everyday Things.epub', 'Operating Systems - Three Easy Pieces.pdf', 'Attention Is All You Need.pdf', 'Calvin and Hobbes.cbz', 'todo.txt', 'a very long name of a file that does not fit on one line at all.txt'): put('mnt/us/documents/' + n, 'x' * 3000)
    for n in ('bin/wpa_cli', 'bin/ip', 'bin/iw', 'bin/udhcpc'):
        put(n, '''#!/bin/sh
case "$*" in *scan_results*) printf 'bssid / frequency / signal level / flags / ssid\\n02:00:00:00:00:01\\t2412\\t-40\\t[WPA2-PSK-CCMP][ESS]\\tHomeWiFi\\n02:00:00:00:00:02\\t2412\\t-58\\t[ESS]\\tCafeGuest\\n02:00:00:00:00:03\\t2412\\t-70\\t[WPA2-PSK-CCMP][ESS]\\tLibrary5G\\n02:00:00:00:00:04\\t2412\\t-82\\t[WPA2-PSK-CCMP][ESS]\\tNeighborNet\\n';; *status*) printf 'ssid=HomeWiFi\\nwpa_state=COMPLETED\\nip_address=192.168.0.9\\n';; *) echo OK;; esac
'''); os.chmod(os.path.join(td, n), 0o755)
    put('mnt/us/linux/wifi.conf', 'network={\n ssid="HomeWiFi"\n}\n')


out, jobs = sys.argv[1], sys.argv[2:]
os.makedirs(out, exist_ok=True)
run = []
for app, script in zip(jobs[::2], jobs[1::2]):
    td = tempfile.mkdtemp(prefix='simshot-'); root(td); lines, pics = [], []
    for l in [x.strip() for x in script.split(';') if x.strip()]:
        if l.startswith('pic '): p = os.path.join(td, l[4:] + '.pgm'); pics.append((p, os.path.join(out, f'{app}-{l[4:]}.png'))); lines.append('dump ' + p)
        else: lines.append(l)
    e = dict(os.environ, INK_SHELL_DIR=os.path.join(HERE, 'desk/out'), SIM_ROOT=td, INK_SHOT_DIR=td + '/tmp', TZ='Asia/Kolkata'); e.pop('INK_NO_SHELL', None)
    run.append((app, pics, '\n'.join(lines) + '\n', subprocess.Popen([os.path.join(HERE, f'apps/out/sim-{app}')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=e)))
for app, pics, s, p in run:
    try: o, err = p.communicate(s, timeout=50)
    except subprocess.TimeoutExpired: p.kill(); o, err = p.communicate(); print(app, 'HANGS')
    bad = [l for l in err.splitlines() if 'runtime error' in l or 'ERROR: ' in l]
    print(app, 'exit', p.returncode, bad[:2] or '')
    for a, b in pics:
        if os.path.exists(a): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a, b])
        else: print('  no picture', b)
