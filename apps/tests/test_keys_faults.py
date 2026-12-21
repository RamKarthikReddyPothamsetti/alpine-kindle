#!/usr/bin/env python3
"""Checks for the keyboard/key-row/suggestion faults of d10-keys (F2, F5, F10, F11, F17).
Needs apps/build.sh simapp notes, simapp files and simapp web built first."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APPS = ROOT / 'apps'
OUT = Path(os.environ.get('SIM_DIR') or APPS / 'out')
FONTS = ROOT / 'third_party/inkwell-1.2.0/fonts'
CHECKS = []


def check(name, ok, detail=''):
    CHECKS.append((name, bool(ok)))
    if not ok:
        print(f'FAIL {name}' + (f': {detail}' if detail else ''), flush=True)


def cc_run(code, name, stdin=b'', env=None):
    with tempfile.TemporaryDirectory(prefix='kf-', dir=str(ROOT / '.tmp')) as tmp:
        src, exe = Path(tmp) / (name + '.c'), Path(tmp) / name
        src.write_text(code)
        cc = subprocess.run(['cc', '-std=gnu11', '-g', '-O1', '-fsanitize=address,undefined',
                             '-fno-omit-frame-pointer', '-Wall', '-Wextra', '-Wno-unused-function',
                             f'-DINK_SIM_FONT_DIR="{FONTS}"', '-Isim/shim', '-Isim', '-I.', '-I../desk',
                             '-Ibooks', '-Ibuild/simapp-notes/src/ui', '-Ibuild/simapp-notes/third_party/stb',
                             '-o', str(exe), str(src), '-lm'], cwd=str(APPS), capture_output=True, text=True, timeout=60)
        assert cc.returncode == 0, cc.stderr[-1000:]
        e = dict(os.environ, INK_SHELL_DIR=str(ROOT / 'desk/out'))
        e.update(env or {})
        p = subprocess.run([str(exe)], input=stdin, capture_output=True, env=e, cwd=tmp, timeout=30)
        return p


def f2_text_n():
    code = r'''
#include "fake.h"
#include "ui.h"
#include "fake.c"
int main(void) {
    sim_start();
    if (fb_open() || fonts_load()) return 2;
    char *p = malloc(2);
    p[0] = (char)0xE2; p[1] = (char)0x82;
    int x = text_n(&f_ui, 32, 0, 0, p, 2, BLACK);
    free(p);
    printf("pen %d\n", x);
    return 0;
}
'''
    p = cc_run(code, 'text_n', stdin=b'')
    err = p.stderr.decode(errors='replace')
    check('F2 text_n stops at the given end', p.returncode == 0 and 'pen 0' in p.stdout.decode() and 'Sanitizer' not in err, (p.returncode, err[-300:]))


def f5_sug_init():
    code = r'''
#include "fake.h"
static int fail_alloc;
static void *sug_fail_malloc(size_t n) { return fail_alloc ? NULL : malloc(n); }
static void *sug_fail_calloc(size_t a, size_t b) { return fail_alloc ? NULL : calloc(a, b); }
#define malloc sug_fail_malloc
#define calloc sug_fail_calloc
#include "ui.h"
#undef malloc
#undef calloc
#include "fake.c"
int main(void) {
    suggest s;
    fail_alloc = 1;
    sug_init(&s, 64);
    fail_alloc = 0;
    sug_touch_set(&s, 0, 10, 20);
    sug_clear_buffer(&s);
    printf("on=%d allowed=%d cap=%d\n", s.on, s.allowed, s.cap);
    return 0;
}
'''
    p = cc_run(code, 'sug_init', stdin=b'')
    err = p.stderr.decode(errors='replace')
    out = p.stdout.decode()
    check('F5 sug_init survives allocation failure',
          p.returncode == 0 and 'on=0 allowed=0 cap=0' in out and 'Sanitizer' not in err and 'runtime error' not in err,
          (p.returncode, out, err[-300:]))


def f17_quick_load():
    code = r'''
#include "fake.h"
static int fgetc_n;
static int counted_fgetc(FILE *f) { fgetc_n++; return fgetc(f); }
#define fgetc counted_fgetc
#include "ui.h"
#undef fgetc
#include "fake.c"
int main(void) {
    sim_start();
    if (fb_open() || fonts_load()) return 2;
    quick_open(QUICK_TEXT);
    int a = fgetc_n;
    quick_open(QUICK_ADDRESS);
    int b = fgetc_n;
    int saved = quick_save();
    quick_open(QUICK_ADDRESS);
    int c = fgetc_n;
    printf("first=%d second=%d after_save=%d saved=%d\n", a, b, c, saved);
    return !(a > 0 && b == a && saved && c > b);
}
'''
    with tempfile.TemporaryDirectory(prefix='kf-', dir=str(ROOT / '.tmp')) as tmp:
        root = Path(tmp) / 'root'
        (root / 'root/apps').mkdir(parents=True)
        (root / 'root/apps/quick.txt').write_text('text 0 .\naddress 0 .com\n')
        p = cc_run(code, 'quick_load', env={'SIM_ROOT': str(root)})
    out = p.stdout.decode()
    err = p.stderr.decode(errors='replace')
    m = re.search(r'first=(\d+) second=(\d+) after_save=(\d+)', out)
    check('F17 quick_load reads once until save', p.returncode == 0 and m is not None and 'Sanitizer' not in err, (p.returncode, out, err[-300:]))


def f10_text_entry_paste():
    exe = OUT / 'sim-files'
    with tempfile.TemporaryDirectory(prefix='kf-', dir=str(ROOT / '.tmp')) as tmp:
        root = Path(tmp) / 'root'
        for d in ('bin', 'tmp', 'etc', 'run', 'proc', 'sys', 'root', 'usr', 'mnt/us/sketches', 'mnt/us/screenshots',
                  'mnt/us/saved', 'mnt/us/system', 'mnt/us/notes', 'mnt/us/documents/shelf'):
            (root / d).mkdir(parents=True, exist_ok=True)
        (root / 'mnt/us/documents/alpha.txt').write_text('the alpha text\n')
        (root / 'mnt/us/documents/beta.txt').write_text('the beta text\n')
        (root / 'mnt/us/documents/novel.epub').write_text('a novel')
        (root / 'mnt/us/notes/shopping.txt').write_text('Milk\n')
        paste = 'a' * 2040
        script = 'wait 100\ntap 266 272\nwait 700\ndown 246 397\nwait 720\nup\nwait 400\ntap 760 631\nwait 700\nrk on\n'
        script += ''.join(f'rk t {paste[i:i + 60]}\n' for i in range(0, len(paste), 60))
        script += 'rk k enter -\nwait 1000\n'
        env = dict(os.environ, SIM_ROOT=str(root), SIM_PIPE='1', INK_SHELL_DIR=str(ROOT / 'desk/out'))
        env.pop('INK_NO_SHELL', None)
        p = subprocess.run([str(exe)], input=script, text=True, capture_output=True, env=env, cwd=str(root), timeout=40)
        err = p.stderr
        docs = root / 'mnt/us/documents'
        names = [n.name for n in docs.iterdir() if n.name not in ('alpha.txt', 'beta.txt', 'novel.epub', 'shelf')]
        ok = (p.returncode == 0 and 'Sanitizer' not in err and 'runtime error' not in err and
              len(names) == 1 and len(names[0]) == 255 and names[0].startswith('alpha.txt') and
              (docs / names[0]).read_text() == 'the alpha text\n' and not (docs / 'alpha.txt').exists())
        check('F10 text entry paste tail and enter reach the dialog', ok, (p.returncode, names, err[-300:]))


def f11_quick_gap():
    sys.path.insert(0, str(HERE))
    import test_quick as tq
    keys, top, edges = tq.positions('notes', tq.TEXT)
    gap = (edges[0][1] + edges[1][0]) // 2
    y = top + 37
    # F11 was not taken (21 Dec 2026): a tap between keys or beside the last one counts for the nearest key, on purpose (his thumbs land low and wide).
    for name, pre in [('gap', tq.tap(gap, y)), ('right margin', tq.tap(tq.W - 1, y))]:
        text = tq.run('notes', pre + tq.tap(*keys['.']))[0]
        check(f'quick row: a tap in the {name} still counts for the nearest key', len(text) > 1 and text.endswith('.'), repr(text))


def f19_power_text_entry():
    code = r'''
#include "fake.h"
#define SLEEP_H
#define SLEEP_LIGHT "/sys/class/backlight/max77696-bl/brightness"
static void sleep_now(void);
#include "ui.h"
static void sleep_now(void) {
    printf("at_sleep top=%d moves=%d quick=%d\\n", ink_kb_top, want_moves, quick_is_open);
    fflush(stdout);
    _Exit(0);
}
#include "fake.c"
int main(void) {
    sim_start();
    if (fb_open() || fonts_load()) return 2;
    input_open();
    char buf[64] = "old";
    want_moves = 0;
    text_entry("Rename", "Enter a new name", buf, sizeof buf, 0);
    return 3;
}
'''
    script = b'wait 1500\npower\nwait 500\n'
    p = cc_run(code, 'power_entry', stdin=script)
    out = p.stdout.decode()
    err = p.stderr.decode(errors='replace')
    check('F19 power in a text entry clears the keyboard flags',
          p.returncode == 0 and 'at_sleep top=0 moves=0 quick=0' in out and 'Sanitizer' not in err and 'runtime error' not in err,
          (p.returncode, out, err[-500:]))


def shared_fields():
    """Exercise text_entry's actual editor with the shell, fonts and dictionary of the stand-in."""
    code = r'''
#include "fake.h"
#include "ui.h"
#include "fake.c"

int main(void) {
    sim_start();
    if (fb_open() || fonts_load()) return 2;
    char buf[64] = "teh";
    int n = 3, cur = 3;
    suggest *s = &entry_words;
    sug_change ch;
    entry_open(quick_set_for("Rename", "", 0), SUG_LITERAL, buf, sizeof buf, cur);
    entry_draw();
    printf("name=%d\n", quick_cur_set == QUICK_NAME && ink_slides && s->ncell > 1 && !s->sure &&
           ink_kb_top == entry_top() + ink_off && entry_top() == KB_BORDER - QUICK_H - SUG_H);
    event tap = {.type=EV_TAP, .x=W/2, .y=entry_top()+20, .ux=W/2, .uy=entry_top()+20};
    int picked = entry_event(&tap, buf, &n, &cur, sizeof buf);
    printf("picked=%d\n", picked && !strcmp(buf, "the") && n == 3 && cur == 3);
    int full = sug_replace(s, buf, &n, &cur, 5, cur, "more", 0, &ch);
    printf("full=%d\n", !full && !strcmp(buf, "the") && n == 3 && cur == 3);
    entry_close();

    entry_open(quick_set_for("Password", "", 1), SUG_SECRET, buf, sizeof buf, cur);
    entry_draw();
    sug_type(s, buf, &n, &cur, sizeof buf, 'x', 150, 300, &ch);
    printf("secret=%d\n", ink_slides && !sug_active(s) && quick_cur_set == QUICK_NET &&
           entry_top() == KB_BORDER - QUICK_H && !s->ncell && !s->typed[0] && !s->shown_n && !s->have[3]);
    sug_path_down(s, 100, 200, 100, 200, 1, 0);
    entry_close();
    printf("closed=%d\n", !ink_slides && !ink_kb_top && !quick_is_open && !s->path_on && !s->path[0][0]);

    strcpy(buf, "teh");
    n = cur = 3;
    entry_open(quick_set_for("Note", "", 0), SUG_PROSE, buf, sizeof buf, cur);
    entry_draw();
    sug_type(s, buf, &n, &cur, sizeof buf, ' ', INT_MIN, INT_MIN, &ch);
    printf("prose=%d\n", quick_cur_set == QUICK_TEXT && !strcmp(buf, "the ") &&
           sug_back(s, buf, &n, &cur, sizeof buf, &ch) && !strcmp(buf, "teh "));
    entry_close();
    return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix='fields-', dir=ROOT / '.tmp') as tmp:
        words = Path(tmp) / 'root/apps/words.txt'
        words.parent.mkdir(parents=True)
        words.write_text('the\t100000\nhello\t90000\nhelp\t40000\n')
        p = cc_run(code, 'fields', env={'SIM_ROOT': tmp})
    for key in ('name', 'picked', 'full', 'secret', 'closed', 'prose'):
        check('shared field ' + key, p.returncode == 0 and f'{key}=1' in p.stdout.decode().splitlines()
              and b'Sanitizer' not in p.stderr and b'runtime error' not in p.stderr, (p.stdout[-160:], p.stderr[-250:]))


def main():
    for fn in (f2_text_n, f5_sug_init, f17_quick_load, f10_text_entry_paste, f11_quick_gap, f19_power_text_entry, shared_fields):
        fn()
    bad = sum(not ok for _, ok in CHECKS)
    print(f'{len(CHECKS)} checks, {bad} failed')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
