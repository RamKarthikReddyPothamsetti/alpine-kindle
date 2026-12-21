#!/usr/bin/env python3
"""Quick row on the two stand-ins. Run with notes or web to test just one."""
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

import test_suggest as sim

TEXT = list(".,?!'\"-:()")
ADDRESS = '.com .in .org / - @ youtube claude'.split()
WORDS = 'the\t100000\nhello\t90000\nhelp\t40000\nhero\t30000\nwater\t80000\n'
W = sim.W
OPEN = 'wait 300\ntap 400 300\nwait 1200\n'
BACK = 'wait 300\ntap 68 115\nwait 500\n'
SHEET = 'down 800 0\nwait 20\nmove 800 120\nwait 20\nup\nwait 500\ntap 500 1000\nwait 500\n'


def tap(x, y):
    return f'tap {x} {y}\nwait 60\n'


def dump(name):
    return f'wait 400\ndump @/{name}.pgm\nwait 100\n'


def run(kind, script, config=None, words=False, blocked=False):
    with tempfile.TemporaryDirectory(dir=sim.WORK) as tmp:
        root = Path(tmp)
        for d in ('bin', 'tmp', 'run', 'mnt/us/notes', 'mnt/us/documents', 'mnt/us/linux', 'root/apps'):
            (root / d).mkdir(parents=True)
        cfg = root / 'root/apps/quick.txt'
        if config is not None:
            cfg.write_bytes(config)
        if blocked:
            cfg.with_suffix('.txt.tmp').mkdir()
        if words:
            (cfg.parent / 'words.txt').write_text(WORDS)
        script = script.replace('@/', tmp + '/')
        if kind == 'notes':
            note = root / 'mnt/us/notes/a.txt'
            note.touch()
            out = sim.run_notes(tmp, OPEN + script + BACK)
            text = note.read_text() if note.exists() else ''
            sent = []
        else:
            if kind == 'address':
                script = 'tap 442 72\nwait 800\n' + script
            out, said, _ = sim.run_web_raw(tmp, script, '' if kind == 'address' else kind)
            sent = [s for s in said if s.startswith(('type ', 'key ', 'go ', 'blur'))]
            text = sim.apply_field(sent)
        pics = {p.stem: sim.load_pgm(p) for p in root.glob('*.pgm')}
        return text, sent, cfg.read_bytes() if cfg.exists() else None, out, pics


def positions(kind, labels):
    _, _, _, out, pics = run(kind, 'keys\n' + dump('row'))
    keys = sim.parse_keys(out)
    border = min(int(l.split()[3]) for l in out if l.startswith('key ')) - 22
    top = border - 74
    # Each key casts a dithered shadow. Read its ends independently of the label widths.
    y = next(y for y in range(border - 6, border - 2) if y % 4 == 2)
    row = pics['row'][y * W:(y + 1) * W]
    edges = [m.span() for m in re.finditer(b'\0(?:\xff{0,3}\0)+', row)]
    assert len(edges) == len(labels), (kind, edges)
    assert edges[0][0] >= 22 and edges[-1][1] <= W - 22
    for i, (left, right) in enumerate(edges):
        assert right - left > 20 and (not i or left - edges[i-1][1] >= 8)
        assert any(0 in pics['row'][j*W+left:j*W+right] for j in range(top+20, top+62))
        keys[labels[i]] = ((left + right) // 2, top + 37)
    return keys, top, edges


def thumbs(keys):
    rng = random.Random(20261220)
    word = ''.join(rng.choices(list('abcdefghijklmnopqrstuvwxyz0123456789') + TEXT, k=500))
    script = ''
    for i in range(0, len(word), 2):
        a, b = keys[word[i]], keys[word[i+1]]
        script += f'slot 0\ndown {a[0]} {a[1]}\nwait 6\nslot 1\ndown {b[0]} {b[1]}\nwait 4\n'
        script += 'up\nslot 0\nup\n' if rng.randrange(2) else 'slot 0\nup\nslot 1\nup\n'
        script += 'wait 12\n'
    return script, word


def text_cases(kind):
    keys, top, edges = positions(kind, TEXT)
    def type_keys(*names):
        return ''.join(tap(*keys[k]) for k in names)
    def expect(script, want, **options):
        got, sent, cfg, out, pics = run(kind, script, **options)
        assert got == want, (kind, want[:80], got[:80], len(got), sent[:15])
        return cfg, out, pics

    expect(type_keys(*TEXT), ''.join(TEXT))
    gap = (edges[0][1] + edges[1][0]) // 2
    expect(tap(gap-2, top) + tap(gap+2, top+73) + tap(0, top) + tap(W-1, top), '.,.)')
    x, y = keys['.']
    expect(f'down {x} {y}\nwait 50\nmove {x+24} {y}\nup\n' + type_keys('a'), 'a')
    expect(*thumbs(keys))
    sx, sy = keys['space']
    expect(type_keys('a', 'b') + f'down {sx} {sy}\nwait 80\nmove {sx-24} {sy}\nwait 80\nup\n' + type_keys('?'), 'a?b')
    path = sim.slide_script(keys, 'hello')
    expect(path + type_keys('!'), 'hello!', words=True)
    expect(f'down {x} {y}\nwait 20\n' + path.replace('down ', 'move ', 1) + type_keys('b'), 'b', words=True)
    expect(type_keys(*'teh.'), 'the.', words=True)
    expect(type_keys(*'teh.', 'del'), 'teh.', words=True)
    choice = type_keys(*'teh') + 'wait 350\n' + tap(W//2, top-32)
    for c in '.,?!:)':
        expect(choice + type_keys(c), 'the' + c, words=True)
    expect(choice + type_keys('-'), 'the -', words=True)
    expect(type_keys('a', 'space', '.'), 'a .', words=True)

    hold = f'down {x} {y}\nwait 600\nup\nwait 200\n'
    enter = 'return' if kind == 'notes' else 'enter'
    expect(hold.replace('600', '599') + type_keys('a'), '.a')
    save = hold + type_keys('a', 'b', 'del', 'x', enter)
    cfg, out, _ = expect(save + type_keys('.'), 'ax')
    assert b'text 0 ax\n' in cfg and len(cfg.splitlines()) == 18
    assert any(f'top={top} bottom={top+73} ' in l and 'wf=DU' in l for l in out)
    expect(type_keys('.'), 'ax', config=cfg)
    expect(hold + type_keys(enter, '.'), '.', config=cfg)
    for cancel in (tap(68, 115), tap(450, 400), 'swipe 100 400 400 400 100\n'):
        assert expect(hold + type_keys('z') + cancel + type_keys('.'), '.')[0] is None
    assert expect(save + type_keys('.'), '.', blocked=True)[0] is None
    bad = b'text 0 ' + b'w'*25 + b'\ntext 0 \xc0\x80\ntext 0 a\0b\ntext 0 a\tb\naddress 99 x\ntext 0 ' + b'a'*400
    expect(type_keys('.'), '.', config=bad)
    long = 'W'*23 + 'é'
    expect(tap(30, y) + type_keys('del'), long[:-1], config=('text 0 ' + long + '\n').encode())
    script = dump('a') + type_keys('shift') + dump('b') + type_keys('?123') + dump('c') + SHEET + dump('d')
    _, out, pics = expect(script + type_keys('.'), '.')
    assert any('top=64 bottom=503' in l for l in out), 'sheet did not open'
    assert len({pics[k][top*W:(top+74)*W] for k in 'abcd'}) == 1
    print(kind, 'gestures, 500 strokes, suggestions, editing, files and redraw passed')


def geometry():
    """Exercise the video cutoff and caret counts without a live connection."""
    src = r'''
#include "fake.h"
#define main web_main
#include "web/web.c"
#undef main
#include "fake.c"
#include <assert.h>
int main(void) {
    W = link_w = 1072, H = 1448, link_h = H - TOOL_H;
    keys = KEYS_FIELD, have = quick_is_open = 1, boxed = 0;
    kb_dictionary list = {0};
    sug.w = &list, sug.on = sug.allowed = sug.kb_open = 1;
    spot = (caret){.ok=1, .y=1200, .h=44};
    int end = KB_BORDER - 74 - 64;  /* quick row 74 + suggestion strip 64 above the keys' border: keys_top() */
    lift = lift_for();
    assert(keys_top() == end && spot.y + spot.h - lift == end - VIEW_Y - 48);
    vid = (rect){0, lift + end - VIEW_Y - 32, 320, 32};
    assert(video_fits());
    vid.h++;
    assert(!video_fits());
    sug_kb_close(&sug);
    keys = KEYS_ADDRESS, quick_is_open = boxed = 1;
    assert(keys_top() == KB_BORDER - 74 - LINE_H - INFO_H);
    assert(line_y() == KB_BORDER - 74 - LINE_H + 14);
    char echo_buf[32];
    send_change(&(sug_change){.ins=".com"});
    assert(keys_sent == 1 && echo_text(echo_buf, sizeof echo_buf) == 4 && !strcmp(echo_buf, ".com"));
    spot.n = 1;
    assert(!echo_text(echo_buf, sizeof echo_buf));
    send_change(&(sug_change){.ins="aé"});
    send_change(&(sug_change){.old_len=1});
    assert(keys_sent == 3 && echo_text(echo_buf, sizeof echo_buf) == 1 && !strcmp(echo_buf, "a"));
}
'''
    with tempfile.TemporaryDirectory(dir=sim.WORK) as tmp:
        exe = str(Path(tmp) / 'geometry')
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wno-unused-function', '-Isim', '-Isim/shim',
                        '-I.', '-I../desk', '-Ibuild/simapp-web/src/ui', '-Ibuild/simapp-web/third_party/stb',
                        '-x', 'c', '-', '-o', exe, '-lm'], input=src, text=True, cwd=sim.APPS, check=True, timeout=30)
        subprocess.run([exe], check=True, timeout=5)
    print('video bounds, lift, address box and caret counts passed')


def web_cases():
    keys, top, _ = positions('address', ADDRESS)
    for label, url in [('youtube', 'youtube.com'), ('claude', 'claude.ai')]:
        assert run('address', tap(*keys[label]))[1] == ['go ' + url]
    script = ''.join(tap(*keys[k]) for k in ADDRESS + ['go'])
    assert run('address', script)[1] == ['go ' + ''.join(ADDRESS)]
    x, y = keys['.com']
    edit = f'down {x} {y}\nwait 650\nup\n' + tap(*keys['a']) + tap(*keys['go'])
    _, sent, cfg, *_ = run('address', edit + tap(x, y) + tap(*keys['go']))
    assert sent == ['go a'] and b'address 0 a\n' in cfg
    for kind in ('email', 'url'):
        k, _, _ = positions(kind, ADDRESS[:6])
        assert run(kind, tap(*k['.com']), config=cfg)[1] == ['type a']
        text, sent, *_ = run(kind, ''.join(tap(*k[c]) for c in ADDRESS[:6] + ['del']))
        assert text == ''.join(ADDRESS[:5]) and sent[0] == 'type .com' and sent[-1] == 'key delete'
    assert run('password', tap(*keys['.com']) + tap(*keys['a']))[1] == ['type a']
    k, _, _ = positions('text', TEXT)
    # A low caret must land just above the strip. Deleting the last character restores the first echo.
    script = tap(*k['a']) + dump('a') + tap(*k['.']) + dump('b') + tap(*k['del']) + dump('c')
    _, sent, _, _, pics = run('text\ncaret 0 100 1200 44 90 900 40', script, words=True)
    assert sent == ['type a', 'type .', 'key delete']
    end = top - 64
    band = slice((end-100)*W, (end-40)*W)
    assert pics['a'][band] == pics['c'][band] != pics['b'][band]
    print('address, field sets, lifted caret, echo and delete passed')


def main():
    if not sys.argv[1:] or 'geometry' in sys.argv or 'web' in sys.argv:
        geometry()
    if not sys.argv[1:] or 'notes' in sys.argv:
        text_cases('notes')
    if not sys.argv[1:] or 'web' in sys.argv:
        text_cases('text')
        web_cases()
    if not sys.argv[1:] or 'files' in sys.argv:
        files_cases()
    if not sys.argv[1:] or 'wifi' in sys.argv:
        wifi_cases()
    if not sys.argv[1:] or 'term' in sys.argv:
        term_cases()




# ---- Files, Wi-Fi and the Terminal ----------------------------------------------------------------

import json
import os
from pathlib import Path as _Path


def app_run(exe, root, script, extra=None, fds=()):
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=sim.SHELL if hasattr(sim, 'SHELL') else os.path.join(sim.ROOT, 'desk', 'out'))
    env.pop('INK_NO_SHELL', None)
    env.update(extra or {})
    p = subprocess.run([exe], input=script, text=True, capture_output=True, env=env, cwd=root,
                       pass_fds=fds, timeout=40)
    assert p.returncode == 0 and not re.search('Sanitizer|runtime error', p.stderr), (p.returncode, p.stderr[-500:])
    return p.stdout.splitlines()


def root_new():
    tmp = tempfile.mkdtemp(dir=sim.WORK)
    root = _Path(tmp)
    for d in ('bin', 'tmp', 'run', 'mnt/us/notes', 'mnt/us/documents', 'mnt/us/linux', 'root/apps'):
        (root / d).mkdir(parents=True)
    return root


def quick_edges(out, pgm):
    data = _Path(pgm).read_bytes()
    px = data.split(b'\n', 3)[3]
    border = min(int(l.split()[3]) for l in out if l.startswith('key ')) - 22
    top = border - 74
    y = next(y for y in range(border - 6, border - 2) if y % 4 == 2)
    row = px[y * W:(y + 1) * W]
    edges = [m.span() for m in re.finditer(b'\0(?:\xff{0,3}\0)+', row)]
    assert edges and edges[0][0] >= 22 and edges[-1][1] <= W - 22, edges
    return {i: ((l + r) // 2, top + 37) for i, (l, r) in enumerate(edges)}, top, edges


FILES_OPEN = 'wait 100\ntap 400 272\nwait 100\ndown 400 280\nwait 720\nup\nwait 400\ntap 760 522\nwait 600\n'


def files_cases():
    root = root_new()
    (root / 'mnt/us/documents/alpha.txt').write_text('x')
    exe = os.path.join(sim.OUT, 'sim-files')
    dump = str(root / 'row.pgm')
    out = app_run(exe, root, FILES_OPEN + f'dump {dump}\nwait 100\nkeys\nwait 100\n')
    k, top, edges = quick_edges(out, dump)
    assert len(edges) == 6, edges
    kb = sim.parse_keys(out)
    script = FILES_OPEN + ''.join(tap(*k[i]) for i in range(6)) + tap(*kb['Rename']) + 'wait 800\n'
    app_run(exe, root, script)
    assert (root / 'mnt/us/documents/alpha.txt-_.()2026').exists(), os.listdir(root / 'mnt/us/documents')
    # Hold "." (third key) and change it to x; it is saved in quick.txt and used after a restart.
    script = FILES_OPEN + f'down {k[2][0]} {k[2][1]}\nwait 650\nup\nwait 250\n' + tap(*kb['x']) + tap(*kb['Rename']) + 'wait 400\n'
    app_run(exe, root, script)
    cfg = (root / 'root/apps/quick.txt').read_bytes()
    assert b'name 2 x\n' in cfg and b'address 0 .com\n' in cfg and b'text 0 .\n' in cfg, cfg
    out = app_run(exe, root, FILES_OPEN + f'dump {dump}\nwait 100\nkeys\nwait 100\n')
    k2, _, _ = quick_edges(out, dump)
    kb = sim.parse_keys(out)
    app_run(exe, root, FILES_OPEN + tap(*k2[2]) + tap(*kb['Rename']) + 'wait 800\n')
    assert (root / 'mnt/us/documents/alpha.txt-_.()2026x').exists(), os.listdir(root / 'mnt/us/documents')
    print('files name row: signs, edit, file and reload passed')


def wifi_cases():
    sys.path.insert(0, os.path.join(sim.APPS, 'tests'))
    sys.path.insert(0, os.path.join(sim.APPS, 'sim'))
    import test_wifi as tw
    from wpa_ctrl import control
    root = root_new()
    (root / 'etc').mkdir(); (root / 'proc').mkdir(); (root / 'sys').mkdir()
    for cmd in ('wpa_cli', 'ip', 'iw', 'udhcpc'):
        p = root / 'bin' / cmd
        p.write_text(tw.FAKE); p.chmod(0o700)
    (root / 'mnt/us/linux/wifi.conf').write_bytes(tw.OLD)
    (root / 'mnt/us/linux/wifi.conf').chmod(0o600)
    (root / 'original').write_bytes(tw.OLD)
    (root / 'run/udhcpc.wlan0.pid').write_text('4242')
    (root / 'scan').write_text('bssid / frequency / signal level / flags / ssid\n'
                               '02:00:00:00:00:00\t2412\t-35\t[WPA2-PSK-CCMP][ESS]\tCafe\n')
    password = '.comabc12345'
    import hashlib
    # test_wifi.FAKE compares the decoded password, including all quick-key bytes.
    (root / 'bin/wpa_decode.py').write_text(tw.WPA_DECODE)
    digest = hashlib.sha256(password.encode()).hexdigest()
    env = dict(os.environ, SIM_ROOT=str(root), INK_SHELL_DIR=os.path.join(sim.ROOT, 'desk', 'out'),
               SSID='Cafe', HASH=digest, FAULT='', MODE='', IDENT='', NTHASH='')
    env.pop('INK_NO_SHELL', None)
    dump = str(root / 'row.pgm')
    pre = 'wait 3000\ntap 300 490\nwait 1100\n'
    with control(env) as fds:
        p = subprocess.run([os.path.join(sim.OUT, 'sim-wifi')], env=env, cwd=root, pass_fds=fds, timeout=30,
                           input=pre + f'dump {dump}\nwait 100\nkeys\nwait 100\n', text=True, capture_output=True)
    assert p.returncode == 0 and not re.search('Sanitizer|runtime error', p.stderr), p.stderr[-400:]
    out = p.stdout.splitlines()
    k, top, edges = quick_edges(out, dump)
    assert len(edges) == 5, edges
    kb = sim.parse_keys(out)
    script = pre + tap(*k[4]) + ''.join(tap(*kb[c]) for c in 'abc12345') + tap(*kb['Done']) + 'wait 1500\n'
    with control(env) as fds:
        p = subprocess.run([os.path.join(sim.OUT, 'sim-wifi')], env=env, cwd=root, pass_fds=fds, timeout=30,
                           input=script, text=True, capture_output=True)
    assert p.returncode == 0 and not re.search('Sanitizer|runtime error', p.stderr), p.stderr[-400:]
    assert (root / 'match').exists(), 'the quick key did not type into the password'
    assert password.encode() not in p.stdout.encode() + p.stderr.encode()
    qcfg = root / 'root/apps/quick.txt'
    assert not qcfg.exists() or password.encode() not in qcfg.read_bytes()
    print('wifi password row: five signs, .com types into the password, nothing stored passed')


def term_cases():
    root = root_new()
    exe = os.path.join(sim.OUT, 'sim-term')
    env = {'SIM_PTY': '1'}
    out = app_run(exe, root, 'wait 1000\nkeys\nwait 100\n', env)
    keys = sim.parse_keys(out)
    blocks, cur = [], {}
    for l in out:
        m = re.match(r'key (\S+) (\d+) (\d+) (\d+) (\d+)$', l)
        if m:
            a, b, c, d = map(int, m.groups()[1:])
            cur[m[1]] = ((a + c) // 2, (b + d) // 2)
        elif l == 'keys end':
            blocks.append(cur); cur = {}
    first = list(blocks[0])
    for name in ('esc', 'tab', 'ctrl', '|', '/', '~', '-', '\u2191'):
        assert first.count(name) == 1, (name, first)
    assert len(first) == len(set(first)), first
    script = 'wait 1000\nkeys\nwait 100\n' + ''.join(tap(*keys[c]) for c in ('|', '/', '~', '-', '\u2191')) + \
             tap(*keys['ctrl']) + tap(*keys['a']) + tap(*keys['a'])
    out = app_run(exe, root, script, env)
    pty = [l[4:] for l in out if l.startswith('pty ')]
    assert pty == ['7c', '2f', '7e', '2d', '1b5b41', '01', '61'], pty
    # Hold "|" 650 ms, change it to x, and see it in quick.txt and in the next run.
    script = 'wait 1000\nkeys\nwait 100\ndown %d %d\nwait 650\nup\nwait 250\n' % keys['|'] + \
             tap(*keys['x']) + tap(*keys['enter']) + tap(*keys['|'])
    out = app_run(exe, root, script, env)
    pty = [l[4:] for l in out if l.startswith('pty ')]
    assert pty == ['78'], pty
    cfg = (root / 'root/apps/quick.txt').read_bytes()
    assert b'term 0 x\n' in cfg and b'address 0 .com\n' in cfg, cfg
    out = app_run(exe, root, 'wait 1000\nkeys\nwait 100\n', env)
    first = [l.split()[1] for l in out[:next(i for i, l in enumerate(out) if l == 'keys end')] if l.startswith('key ')]
    assert first.count('x') == 2 and '|' not in first and first.count('esc') == 1, first  # extra row x and letter x
    # Holding "del" while the quick key is edited deletes from the prompt, not from the shell.
    root2 = root_new()
    keys = sim.parse_keys(app_run(exe, root2, 'wait 1000\nkeys\nwait 100\n', env))
    dx, dy = keys['del']
    script = 'wait 1000\nkeys\nwait 100\n' + 'down %d %d\nwait 650\nup\nwait 250\n' % keys['|'] + \
             tap(*keys['x']) + f'down {dx} {dy}\nwait 500\nup\nwait 200\n' + tap(*keys['y']) + tap(*keys['enter']) + tap(*keys['|'])
    out = app_run(exe, root2, script, env)
    pty = [l[4:] for l in out if l.startswith('pty ')]
    assert pty == ['79'], pty
    cfg = (root2 / 'root/apps/quick.txt').read_bytes()
    assert b'term 0 y\n' in cfg, cfg
    print('terminal row: keys, bytes, ctrl, hold edit and reload passed')


if __name__ == '__main__':
    main()
