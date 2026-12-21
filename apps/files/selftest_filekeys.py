#!/usr/bin/env python3
"""The Mac's keyboard in the text entry (apps/keys.patch text_entry, apps/editkeys.h), tried in Files' Rename (self-written).
Uses selftest_files.py's helpers.   apps/build.sh simapp files && python3 apps/files/selftest_filekeys.py"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import selftest_files as sf  # noqa: E402
os.environ["SIM_PIPE"] = "1"  # the stand-in makes the Mac's pipe only then

NAME = "alpha beta gamma"


def rename(name, rk, want, esc=False):
    """Opens Rename on a file called NAME, plays the Mac's lines (rk), and looks at the folder."""
    with tempfile.TemporaryDirectory(prefix="sim-filekeys-") as td:
        sf.make_base_root(td)
        docs = os.path.join(td, "mnt/us/documents")
        open(os.path.join(docs, NAME), "wb").write(b"x")
        hx, hy = sf.home_row_xy(0)
        script = (f"wait 100\ntap {hx} {hy}\nwait 100\ntap {sf.DOTS_X} {sf.fold_row_y(0)}\nwait 100\ntap {sf.MENU_X} {sf.MENU_REN_Y}\nwait 200\nrk on\n"
                  + rk + ("rk k esc -\nwait 600\n" if esc else "rk k enter -\n") + "wait 1500\n")
        sf.run_files(script, td, tag=name)
        got = sorted(os.listdir(docs))
        sf.check(name, got == [want], [want], got)


def main():
    if not os.path.isfile(sf.SIM_BIN):
        sys.exit("build first: apps/build.sh simapp files")
    rename("fk text then Enter renames", "rk k back c\nrk t Z\n", NAME[:-1] + "Z")
    rename("fk Option+Backspace: the word before", "rk k back a\nrk t Z\n", "alpha beta Z")
    rename("fk Option+Backspace twice", "rk k back a\nrk k back a\nrk t Z\n", "alpha Z")
    rename("fk Cmd+Backspace: all of the line", "rk k back m\nrk t new\n", "new")
    rename("fk Ctrl+U the same", "rk k u c\nrk t new\n", "new")
    rename("fk Ctrl+W", "rk k w c\nrk t Z\n", "alpha beta Z")
    rename("fk Ctrl+A, Ctrl+E", "rk k a c\nrk t X\nrk k e c\nrk t Y\n", "Xalpha beta gammaY")
    rename("fk Cmd+Left, Cmd+Right", "rk k left m\nrk t X\nrk k right m\nrk t Y\n", "Xalpha beta gammaY")
    rename("fk Option+Left, Option+Del", "rk k left a\nrk k left a\nrk k del a\n", "alpha  gamma")
    rename("fk Ctrl+K", "rk k left a\nrk k left a\nrk k k c\nrk t Z\n", "alpha Z")
    rename("fk Option+Right and Ctrl+D", "rk k home -\nrk k right a\nrk k d c\n", "alphabeta gamma")
    rename("fk Del at the end does nothing", "rk k del -\nrk t Z\n", NAME + "Z")
    rename("fk Shift with an arrow only moves", "rk k left s\nrk t Z\n", "alpha beta gammZa")
    rename("fk a paste", "rk k back m\nrk t pasted name here\nrk t , and more\n", "pasted name here, and more")
    rename("fk Esc: Back, nothing changes", "rk k back m\n", NAME, esc=True)
    rename("fk letters of other languages", "rk k back m\nrk t \u043f\u0440\u0438\u0432\u0435\u0442 caf\u00e9\nrk k back a\nrk t Z\n", "\u043f\u0440\u0438\u0432\u0435\u0442 Z")
    rename("fk Cmd+Z after Cmd+Backspace, then typing", "rk k back m\nrk k z m\nrk t Z\n", NAME + "Z")
    rename("fk Cmd+Z takes a paste back as a whole", "rk k v m\nrk t  one two\nrk t  three\nrk k v cm\nrk k z m\nrk t Z\n", NAME + "Z")
    rename("fk Cmd+Shift+Z", "rk k back a\nrk k z m\nrk k z sm\nrk t Z\n", "alpha beta Z")
    print(f"{sf.CHECKS} checks, {len(sf.FAILS)} failed (self-written)", flush=True)
    sys.exit(1 if sf.FAILS else 0)


if __name__ == "__main__":
    main()
