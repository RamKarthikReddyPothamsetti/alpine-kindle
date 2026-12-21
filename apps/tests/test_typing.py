"""Two thumbs, on the real app loops. Build with ./build.sh sim and simapp notes, wifi, files, web."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import errno
import json
import os
from pathlib import Path
import random
import re
import string
import subprocess
import sys
import tempfile

import common

sys.path.insert(0, os.path.join(common.APPS, 'web'))
from fake_mac import FakeMac
sys.path.insert(0, os.path.join(common.APPS, 'sim'))
from wpa_ctrl import control

WORK = common.work_dir('typing')
SHELL = common.shell_copy(WORK, 'shell', bytes(common.ROWB * 300))
OPEN = dict(term='', notes='tap 888 120\n', wifi='wait 2500\ntap 400 720\n',
            files='tap 400 272\nwait 100\ndown 400 280\nwait 720\nup\nwait 400\ntap 760 522\nwait 400\n',
            web='wait 900\ntap 500 500\nwait 900\n')
KEYS, HIGH = {}, {}


def answer(c, line):
    if line in ('tap 500 436', 'tap 500 460', 'tap 500 500'):  # 500 on the screen minus the web top bar (64 rows); 460/500 for an old bar
        return c.line('field 1 text')
    if line == 'look':
        c.frame(0, 0, 8, 1, b'\0')
        return True
    return False


WORDS = bool(os.environ.get('TYPING_WORDS'))


def run(app, script, code=0, env=None, args=()):
    root = Path(tempfile.mkdtemp(dir=WORK))
    for d in ('bin', 'run', 'tmp', 'mnt/us/linux', 'mnt/us/notes', 'mnt/us/documents'):
        (root / d).mkdir(parents=True)
    if app == 'wifi':
        (root / 'bin/wpa_cli').symlink_to(Path(common.APPS) / 'sim/fake-wpa_cli')
        u = root / 'bin/udhcpc'
        u.write_text('#!/bin/sh\necho ip_address=192.168.1.42\n')
        u.chmod(0o755)
    if app == 'files':
        (root / 'mnt/us/documents/t').write_bytes(b'file')
    if WORDS: # as on his Kindle: with the word list, so that slide typing is on (inkshell.h: ink_slides)
        (root / 'root/apps').mkdir(parents=True)
        (root / 'root/apps/words.txt').symlink_to(Path(common.APPS) / 'words/words.txt')
    opts = dict(os.environ, SIM_ROOT=str(root), SIM_PTY='1', INK_SHELL_DIR=SHELL, INK_SHOT_DIR=str(root))
    if app == 'wifi':
        opts.setdefault('SIM_SOCK_MS', '1000')  # the Python wpa_cli helper needs real time before the clock moves on
    opts.update(env or {})
    mac = None
    if app == 'web':
        mac = FakeMac(answer)
        opts.update(INK_WEB_PORT=str(mac.port), SIM_SOCK_MS='8')
    try:
        script = 'wait 100\n' + OPEN.get(app, '') + 'wait 150\n' + script + 'wait 500\n'
        with control(opts) if app == 'wifi' else nullcontext(()) as fds:
            p = subprocess.run([os.path.join(common.SIM_DIR, 'sim-' + app), *args], input=script, text=True,
                               cwd=root, env=opts, capture_output=True, timeout=35, pass_fds=fds)
        assert p.returncode == code and not re.search('Sanitizer|runtime error|outside the screen', p.stderr), (
            p.returncode, p.stderr[-400:], p.stdout[-200:])
        return p.stdout, root, mac.lines() if mac else []
    finally:
        if mac:
            mac.stop()


def learn(app):
    out, _, _ = run(app, 'keys\n')
    boxes = re.findall(r'^key (\S+) (\d+) (\d+) (\d+) (\d+)$', out, re.M)
    keys = {k: ((int(l) + int(r)) // 2, (int(t) + int(b)) // 2) for k, l, t, r, b in boxes}
    assert set(string.ascii_lowercase) <= keys.keys(), (app, out[-200:])
    keys[' '] = keys['space']
    KEYS[app] = keys
    HIGH[app] = min(int(b) - int(t) for k, l, t, r, b in boxes if k == 'a')


def finger(op, xy):
    return '%s %d %d\n' % (op, *xy)


def thumbs(keys, word, rate, rng):
    # Pairs take exactly two beats. At 12/s the second can come early to fit a 120 ms overlap.
    events = []
    for i in range(0, len(word), 2):
        a, b, end = [round(1000 * j / rate) for j in (i, i + 1, i + 2)]
        overlap = 0 if i == 0 else 120 if i == 2 else rng.randint(0, 120)
        b = min(b, end - overlap - 12)
        overlap = min(overlap, max(0, 200 - (b - a)))   # nobody holds a key longer within fast typing: 172 ms was his longest
        lifts = [min(b + overlap, a + 200), b + overlap + rng.randint(1, min(200 - overlap, end - b - overlap - 1))]
        if i % 4 and overlap:
            lifts.reverse()
        for j, start in enumerate((a, b)):
            x, y = keys[word[i + j]]
            dx, dy = (rng.randint(-15, 15) for _ in range(2))
            events.extend([(start, 'down', i + j, (x, y)), ((start + lifts[j]) // 2, 'move', i + j, (x + dx, y + dy)),
                           (lifts[j], 'up', i + j, ())])
    slots, lines, last = {}, [], 0
    for t, op, i, xy in sorted(events, key=lambda e: e[0]):  # equal times keep up before down
        if t > last:
            lines.append(f'wait {t - last}\n')
        last = t
        if op == 'down':
            slots[i] = min({0, 1} - set(slots.values()))
        lines.append(f'slot {slots[i]}\n' + (finger(op, xy) if xy else 'up\n'))
        if op == 'up':
            del slots[i]
    return ''.join(lines) + 'slot 0\nwait 100\n'


def panel(keys, word, rng, high):
    """The same text as the real panel reports quick taps (measured 20 Dec 2026): never two fingers; the next key is often the same finger
    that jumps there, a double letter often one long press. Thumbs land low, sometimes between two keys."""
    lines, i, down = [], 0, False
    while i < len(word):
        c = word[i]
        twice = i and word[i:i+2] == c * 2 and c not in 'ahijkquvwxy ' and rng.random() < .7
        x, y = keys[c]
        x += rng.randint(-35, 35)
        y += rng.randint(-20, 20) if c == ' ' else rng.randint(0, high // 2)
        near = down and max(abs(x - last[0]), abs(y - last[1])) < 52
        if down and (near or word[i-1] == c or rng.random() < .4):
            lines.append('up\nwait 24\n')
            down = False
        lines.append('%s %d %d\n' % ('jump' if down else 'down', x, y))
        held = rng.randint(246, 295) if twice else rng.randint(68, 172)
        lines.append(f'wait {held // 2}\njump {x + rng.randint(-4, 4)} {y - rng.randint(0, 12)}\nwait {held - held // 2}\n')
        last = x, y
        down, i = True, i + 1 + bool(twice)
    return ''.join(lines) + 'up\nwait 200\n'


def like_panel(app, seed):
    rng = random.Random(seed)
    words = 'hello letter book class miss cool added sorry quick brown fox jumps over lazy dog happy coffee bottle'.split()
    sep = ' ' if app in ('term', 'notes', 'web') else ''
    word = sep.join(rng.choice(words) for _ in range(8))
    same(typed(app, panel(KEYS[app], word, rng, HIGH[app])), word)


def slow(app):
    # Pressed one by one, as long as he likes (under the 400 ms of a held key): each press is one letter.
    word = 'helo botle'.replace(' ', 'x')
    same(typed(app, ''.join(finger('down', KEYS[app][c]) + 'wait 300\nup\nwait 350\n' for c in word)), word)


def recorded(one):
    """His own typing, recorded on the Kindle: so many words must come out right."""
    # Recorded on keys of 88 px (rows 96 px apart, the digits' middle at y 985): moved to the rows of today's keys.
    first, pitch = KEYS[one['app']]['1'][1], KEYS[one['app']]['q'][1] - KEYS[one['app']]['1'][1]
    touches = [re.sub(r'^(down|jump|move|up2?|tap) (\d+) (\d+)', lambda m: f'{m[1]} {m[2]} {round(first + (int(m[3]) - 985) * pitch / 96)}', l) for l in one['touches']]
    got, want = typed(one['app'], '\n'.join(touches) + '\nwait 200\n').split(), one['text'].split()
    right = sum(a == b for a, b in zip(got, want)) if len(got) == len(want) else 0
    assert right >= one['right'], f'{right} of {len(want)} words right: {got}'


def pty(out):
    return bytes.fromhex(''.join(re.findall(r'^pty (.+)$', out, re.M)))


def same(got, want):
    if got != want:
        i = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        raise AssertionError(f'got {len(got)}/{len(want)}, at {i} got {got[i:i+15]!r}, wanted {want[i:i+15]!r}')


def typed(app, script, env=None):
    if app == 'notes':
        script += 'tap 70 125\n'
    if app in ('wifi', 'files'):
        script += finger('tap', KEYS[app]['Done' if app == 'wifi' else 'Rename']) + 'wait 2500\n'
    out, root, said = run(app, script, env=env)
    assert 'SYN_DROPPED' not in out, re.findall(r'SYN_DROPPED \d+', out)
    late = out.split('touchfile', 1)[-1] if app == 'web' else out  # Web's first picture waits for the page's own first refresh, before any touch
    assert 'wait=1' not in late.split('keys end')[-1], 'waited for a refresh during typing'
    if app == 'term':
        return pty(out).decode()
    if app == 'notes':
        note, = (root / 'mnt/us/notes').glob('*.txt')
        return note.read_bytes().decode()
    if app == 'wifi':
        return json.loads((root / 'run/fake-wpa_cli.json').read_text())['networks']['1']['psk']
    if app == 'files':
        f, = (root / 'mnt/us/documents').iterdir()
        assert f.read_bytes() == b'file' and f.name.startswith('t')
        return f.name[1:]
    assert said and said[0] in ('tap 500 436', 'tap 500 460', 'tap 500 500') and all(re.fullmatch('type .', s) for s in said[1:]), said[:5]
    return ''.join(s[5:] for s in said[1:])


def text(app, rate):
    rng = random.Random(20261220 + rate)
    word = ''.join(rng.choices(string.ascii_lowercase, k=200))
    if app in ('term', 'notes', 'web'):  # the space bar lies where a flick goes Home
        word = re.sub('[a-e]', ' ', word[:-1]) + 'z'
    # Four legal passphrases: the Wi-Fi prompt has a 128-byte buffer.
    n = 50 if app == 'wifi' else 200
    got = ''.join(typed(app, thumbs(KEYS[app], word[i:i+n], rate, rng)) for i in range(0, 200, n))
    same(got, word)


def roll(app):
    a, s = KEYS[app]['a'], KEYS[app]['s']
    script = ''.join(finger('down', a) + 'wait 10\n' + finger('move', (x, a[1])) + 'wait 10\nup\nwait 30\n'
                     for x in (a[0] + 24, s[0], a[0] + 180))
    same(typed(app, script + finger('tap', s) * 8), 'aaa' + 's' * 8)


def term(script, want, shots=0, code=0, expect=''):
    out, _, _ = run('term', script, code)
    same(pty(out), want)
    assert expect in out, expect
    assert out.count('shot ') == shots and 'shot failed' not in out, out[-300:]
    return out


def cases():
    k = KEYS['term']
    a, s = k['a'], k['s']
    left = finger('down', a)
    right = 'slot 1\n' + finger('down', s)
    end = 'wait 50\nup\nslot 0\nwait 450\nup\n'
    # The old slot moves after retirement. The panel then sends neither coordinate on its next landing.
    chain = left + right + 'slot 0\n' + finger('move', k['f']) + 'up\n' + finger('down', k['f'])
    chain += 'slot 1\nup\n' + right + end
    yield 'reuse and chain', (chain, b'asfs')
    yield 'extra row', (finger('down', k['esc']) + right + end, b'\x1bs')
    yield 'shift', (finger('down', k['shift']) + right + end, b'S')
    x = k['space'][0]
    yield 'slide', (f'down {x} 1347\nwait 30\nmove {x+48} 1347\nwait 40\n' + right + end, b'\x1b[C\x1b[Cs')
    yield 'repeat', (finger('down', k['del']) + 'wait 510\n' + right + end, b'\x7f\x7fs')
    for y in (1349, 1352, 1390, 1412):
        yield f'space at {y}, then s', (f'down {x} {y}\nwait 30\n' + right + end, b' s')
        yield f's, then space at {y}', (finger('down', s) + f'wait 30\nslot 1\ndown {x} {y}\n' + end, b's ')
    yield 'two spaces', (f'down {x-60} 1400\nwait 30\nslot 1\ndown {x+60} 1400\n' + end, b'  ')
    yield 'a flick on its way up', (f'down {x} 1390\nwait 40\nmove {x} 1350\nwait 20\n' + right + f'slot 0\nmove {x} 1250\n', b'', 0, 13)
    yield 'top rows', ('tap 50 20\n', b'', 0, 0)
    for name, x, rows in [('Glance', 300, '40 bottom=339'), ('Control Panel', 900, '64 bottom=503')]:
        script = f'swipe {x} 20 {x} 200 180\nwait 300\n' + finger('tap', a) * 2
        yield name, (script, b'a', 0, 0, 'refresh top=' + rows)
    for name, y, z in [('keys', a[1], s[1]), ('above', 500, 600), ('mixed', a[1], 600),
                       ('mixed reverse', 500, s[1]), ('closed', a[1], s[1])]:
        script = 'tap 900 95\nwait 200\n' if name == 'closed' else ''
        script += f'down {a[0]} {y}\nwait 20\nslot 1\ndown {s[0]} {z}\nwait 20\n'
        script += f'move {s[0]} {z+65}\nslot 0\nmove {a[0]} {y+65}\nup\nslot 1\nup\n'
        yield 'swipe ' + name, (script, b'as' if name == 'keys' else b'', int(name != 'keys'))
    yield 'lost lift', (left + 'wait 30\nlost\nwait 20\n' + finger('tap', s), b's')
    yield 'lost both lifts', (left + right + 'wait 30\nlost\nwait 20\nslot 0\n' + finger('tap', a)
                              + 'slot 1\n' + finger('tap', s), b'aas')
    yield 'queued taps', ((left + 'up\n') * 200, b'a' * 200)


def order():
    # A second landing just on the grey border. Old moves and lift must not finish the new finger.
    out, _, _ = run('probe', 'kb 1\ndown 130 1200\nmove 155 1207\nslot 1\ndown 300 1010\n'
                    'slot 0\nmove 200 1300\nup\nslot 1\nmove 330 1040\nup\n', args=['moves'])
    same(re.findall('^app (.*)$', out, re.M), ['down 130 1160', 'move 155 1167', 'tap 130 1160 155 1167',
                                              'down 300 970', 'move 330 1000', 'tap 300 970 330 1000'])


def drawing(app):
    # While the first six taps are drawn, another finger rolls a few pixels every 5 ms.
    x, y = KEYS[app]['s']
    burst = (finger('down', KEYS[app]['a']) + 'up\n') * 6
    moves = ''.join(f'wait 5\nmove {x + i % 10} {y + i % 10}\n' for i in range(1, 31))
    script = burst + f'wait 1\ndown {x} {y}\n' + moves + 'up\nwait 100\n' + finger('tap', (x, y))
    same(typed(app, script, {'SIM_DRAW_MS': '20'}), 'aaaaaass')


def refreshes():
    a = KEYS['term']['a']
    out = term('battery 33\nwait 720\n' + finger('down', a) + 'wait 120\nup\nwait 1100\n', b'a')
    # No bar in an app: only the start-up blank clear of rows 0..39; a battery change draws no bar refresh.
    assert out.count('refresh top=0 bottom=39 ') == 1 and 'wait=1' not in out, out[-600:]
    assert 'exit 13' not in out, out[-600:]


def main():
    apps = list(OPEN)
    try:
        FakeMac().stop()
    except OSError as e:
        if e.errno not in (errno.EPERM, errno.EACCES, errno.EADDRNOTAVAIL):
            raise
        print(f'SKIP Web: bind(127.0.0.1) refused: {e}')
        apps.remove('web')
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(learn, apps))
        jobs = {}
        for rate in () if WORDS else (4, 8, 12): # random letters: with the word list some are corrected
            print(f'200 letters at {rate}/s, seed {20261220 + rate}', flush=True)
            for app in apps:
                jobs[f'{app} {rate}/s'] = pool.submit(text, app, rate)
        for app in apps:
            jobs[f'{app} landing key'] = pool.submit(roll, app)
        for app in apps:
            jobs[f'{app} slow'] = pool.submit(slow, app)
            for seed in range(4):
                jobs[f'{app} like the panel, seed {seed}'] = pool.submit(like_panel, app, seed)
        for i, one in enumerate(json.loads((Path(__file__).parent / 'real-typing.json').read_text())):
            if one['app'] in apps:
                jobs[f'recorded {i}: {one["text"][:20]}'] = pool.submit(recorded, one)
        for app in ('term', 'notes'):
            jobs[f'{app} drawing'] = pool.submit(drawing, app)
        jobs['order and newest place'] = pool.submit(order)
        jobs['nonblocking refresh'] = pool.submit(refreshes)
        for name, args in cases():
            jobs[name] = pool.submit(term, *args)
        failed = 0
        for name, job in jobs.items():
            try:
                job.result()
            except Exception as e:
                failed += 1
                print(f'FAIL {name}: {type(e).__name__} {e}')
    print(f'{len(jobs)} checks, {failed} failed')
    return bool(failed)


if __name__ == '__main__':
    sys.exit(main())
