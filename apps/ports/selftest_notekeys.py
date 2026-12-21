#!/usr/bin/env python3
"""Tests of the Mac's keyboard and wheel in the Notes editor and its list (apps/ports/notes.patch, apps/list.h; apps/SPEC-mackeys.md 3.3).
Self-written. Uses selftest_notes.py's helpers.

    apps/build.sh simapp notes && python3 apps/ports/selftest_notekeys.py
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import selftest_notes as sn  # noqa: E402
from selftest_notes import ALPINE, BACK, ROW0, check, load_pgm, make_root, run_notes  # noqa: E402


def note(text, name="a.txt"):
    td = tempfile.TemporaryDirectory(prefix="st-nk-")
    ndir = make_root(td.name)
    p = os.path.join(ndir, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return td, p


OPEN = f"wait 100\ntap {ROW0[0]} {ROW0[1]}\nwait 100\nrk on\n"
LEAVE = f"wait 300\ntap {BACK[0]} {BACK[1]}\nwait 100\n"


def edits(name, initial, rk, want):
    td, p = note(initial)
    run_notes(OPEN + rk + LEAVE, td.name)
    got = open(p, encoding="utf-8").read()
    check(name, got == want, want, got)
    td.cleanup()


long = "".join(f"line {i}\n" for i in range(60))


def main():
    if not os.path.isfile(sn.SIM_NOTES):
        sys.exit("build first: apps/build.sh simapp notes")
    edits("nk text, enter, back", "hello", "rk t  world\nrk k enter -\nrk t Zé\nrk k back -\nrk t 😀\n", "hello world\nZ😀")
    edits("nk arrows, home, end", "abc\ndef", "rk k up -\nrk k home -\nrk t 1\nrk k end -\nrk t 2\nrk k down -\nrk t 3\n", "1abc2\ndef3")
    edits("nk left, right, del", "abcd", "rk k home -\nrk k right -\nrk k del -\nrk k left -\nrk k del -\nrk t X\n", "Xcd")
    edits("nk Cmd Up and Down, Ctrl A and E", "one\ntwo\nthree", "rk k up m\nrk t ^\nrk k down m\nrk t $\nrk k a c\nrk t <\nrk k e c\nrk t >\n", "^one\ntwo\n<three$>")
    edits("nk del at the end does nothing, Back at the start too", "ab", "rk k del -\nrk k home -\nrk k back -\nrk t c\n", "cab")
    edits("nk letters with Ctrl or Alt and Tab are dropped", "ab", "rk k c c\nrk k x a\nrk k tab -\nrk t z\n", "abz")
    # the editing keys (apps/editkeys.h): words, lines, the emacs keys, Del forward
    edits("nk Option+Backspace: the word before", "one two three", "rk k back a\n", "one two ")
    edits("nk Option+Backspace twice", "one two three", "rk k back a\nrk k back a\n", "one ")
    edits("nk Option+Backspace over spaces and signs", "z\none, two  ", "rk k back a\nrk k back a\n", "z\n")
    edits("nk Option+Backspace repeats (held)", "a b c d e f", "".join("rk k back a\n" for _ in range(4)), "a b ")
    edits("nk Cmd+Backspace: to the start of the line", "x\none two", "rk k back m\n", "x\n")
    edits("nk Cmd+Backspace at the start of a line: the line break goes", "x\nyz", "rk k home -\nrk k back m\n", "xyz")
    edits("nk Ctrl+U is the same", "x\none two", "rk k u c\n", "x\n")
    edits("nk Ctrl+W: the word before", "one two three", "rk k w c\n", "one two ")
    # undo and redo (apps/undo.h): every change of the note, whoever made it
    edits("nk Cmd+Z: the word typed last", "", "rk t one\nrk t  \nrk t two\nrk k z m\n", "one ")
    edits("nk Cmd+Z and Cmd+Shift+Z", "a ", "rk t b\nrk k back a\nrk k z m\nrk k z m\nrk k z sm\n", "a b")
    edits("nk Cmd+Z brings a deleted line back", "x\none two", "rk k back m\nrk k z m\n", "x\none two")
    edits("nk Cmd+Z brings a deleted word back where it was", "one two three", "rk k left a\nrk k back a\nrk k z m\nrk t X\n", "one two Xthree")
    edits("nk Cmd+Z after a paste in pieces: the whole paste goes", "a ", "rk k v m\nrk t one two\nrk k enter -\nrk t three four\nrk k v cm\nrk k z m\n", "a ")
    edits("nk Cmd+Shift+Z brings the paste back", "a ", "rk k v m\nrk t one two\nrk k enter -\nrk t three four\nrk k v cm\nrk k z m\nrk k z sm\n", "a one two\nthree four")
    edits("nk Cmd+Z after an interrupted paste (off): only the later typing goes", "a ", "rk k v m\nrk t hello\nrk off\nrk on\nrk t world\nrk k z m\n", "a hello")
    edits("nk Cmd+Z after an interrupted paste (pause): only the later typing goes", "a ", "rk k v m\nrk t hello\nwait 2000\nrk t world\nrk k z m\n", "a hello")
    edits("nk Cmd+Z with nothing to undo", "abc", "rk k z m\nrk k z sm\nrk k z m\n", "abc")
    edits("nk Cmd+Z ends at the note as it was opened", "abc", "rk t  def\nrk k back m\n" + "rk k z m\n" * 9, "abc")
    edits("nk Ctrl+H is Backspace", "abc", "rk k h c\n", "ab")
    edits("nk Ctrl+D is Del", "abc", "rk k home -\nrk k d c\n", "bc")
    edits("nk Ctrl+B, Ctrl+F", "abc", "rk k b c\nrk k b c\nrk t X\nrk k f c\nrk t Y\n", "aXbYc")
    edits("nk Ctrl+K: to the end of the line", "one two three", "rk k left a\nrk k left a\nrk k k c\n", "one ")
    edits("nk Ctrl+K at the line's end takes the line break", "ab\ncd", "rk k up -\nrk k end -\nrk k k c\n", "abcd")
    edits("nk Cmd+Del: to the end of the line", "one two three", "rk k left a\nrk k left a\nrk k del m\n", "one ")
    edits("nk Option+Del: the word after", "one two three", "rk k left a\nrk k left a\nrk k del a\n", "one  three")
    edits("nk Option+Del with spaces before the word", "one  two", "rk k left a\nrk k left a\nrk k right -\nrk k right -\nrk k right -\nrk k del a\n", "one")
    edits("nk Option+Left, Option+Right", "one two three", "rk k left a\nrk t X\nrk k left a\nrk k left a\nrk t Y\nrk k right a\nrk t Z\n", "one YtwoZ Xthree")
    edits("nk Option+B, Option+F, Option+D", "one two three", "rk k b a\nrk k b a\nrk k d a\nrk t X\nrk k f a\nrk t Y\n", "one X threeY")
    edits("nk words of other languages", "caf\u00e9 \u043f\u0440\u0438\u0432\u0435\u0442", "rk k back a\n", "caf\u00e9 ")
    edits("nk Shift with an arrow only moves", "abc", "rk k left s\nrk t X\n", "abXc")
    # a paste: pieces of text and line breaks (the Mac half sends them so): no autocorrect, drawn once
    edits("nk paste: text and a line break", "A", "rk t hello world\nrk k enter -\nrk t second line\n", "Ahello world\nsecond line")
    big = "".join(f"word{i} " for i in range(400))
    chunks = [big[i:i + 60] for i in range(0, len(big), 60)]
    edits("nk paste of 3,000 letters in pieces", "x", "".join("rk t " + c + "\n" for c in chunks), "x" + big)
    edits("nk paste then Option+Backspace", "x", "rk t one two three\nrk k back a\n", "xone two ")
    # no on-screen keys while the Mac's keys come; a tap in the text brings them back
    td, p = note("hello")
    lines, _ = run_notes(OPEN + "keys\nrk t a\nwait 300\nkeys\ntap 300 250\nwait 600\nkeys\n", td.name)
    blocks = sn.parse_key_blocks(lines)
    check("nk keys: ours are there before, gone after the Mac's key, back after a tap", len(blocks) == 3 and blocks[0] and not blocks[1] and blocks[2], None, [len(b) for b in blocks])
    td.cleanup()
    # Esc is Back: the note is saved; a second Esc in the list ends the app
    td, p = note("hello")
    run_notes(OPEN + "rk t !\nrk k esc -\nwait 400\nrk k esc -\nwait 400\n", td.name)
    check("nk esc: saved, back in the list, Esc again leaves", open(p).read() == "hello!")
    td.cleanup()
    # wheel: the text goes by lines, the same way back
    td, p = note(long)
    shots = os.path.join(td.name, "tmp")
    script = OPEN + "rk m 5 5\nrk b 0\nwait 300\ndump %s/d0.pgm\nrk w -100\nwait 1500\ndump %s/d1.pgm\nrk w 100\nwait 1500\ndump %s/d2.pgm\nrk w 900\nwait 1000\ndump %s/d3.pgm\n" % ((shots,) * 4)
    run_notes(script, td.name)
    d = [load_pgm(os.path.join(shots, f"d{i}.pgm")) for i in range(4)]
    ok = all(d)
    check("nk wheel: dumps there", ok)
    if ok:
        check("nk wheel: the text moved down and came back to the same picture", d[0][2] != d[1][2] and d[2][2] == d[0][2], None, None)
        check("nk wheel: not past the end", d[3][2] == d[0][2])
    td.cleanup()
    # the note list scrolls with the wheel too (twenty notes)
    td = tempfile.TemporaryDirectory(prefix="st-nk-")
    ndir = make_root(td.name)
    for i in range(30):
        open(os.path.join(ndir, f"n{i:02d}.txt"), "w").write(f"note {i}\n")
    shots = os.path.join(td.name, "tmp")
    script = "wait 300\nrk on\nrk m 3 3\nwait 100\ndump %s/l0.pgm\nrk w 200\nwait 1500\ndump %s/l1.pgm\nrk w -200\nwait 1500\ndump %s/l2.pgm\n" % ((shots,) * 3)
    run_notes(script, td.name)
    l = [load_pgm(os.path.join(shots, f"l{i}.pgm")) for i in range(3)]
    if all(l):
        check("nk list wheel: the list moved and came back", l[0][2] != l[1][2] and l[2][2][100 * sn.W:] == l[0][2][100 * sn.W:], None, None)
    else:
        check("nk list wheel: dumps there", False)
    td.cleanup()
    print(f"{sn.CHECKS} checks, {len(sn.FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if sn.FAILS else 0)


if __name__ == "__main__":
    main()
