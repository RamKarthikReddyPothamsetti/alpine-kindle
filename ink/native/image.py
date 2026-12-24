#!/usr/bin/env python3
"""Builds the browser of the Kindle itself from nothing: Alpine's own packages (WebKitGTK, an invisible X screen, a few fonts), only the files that are needed, as one read-only file.
  image.py ARCH FOLDER         ARCH armv7 (the Kindle) or aarch64 (a test machine). FOLDER keeps what was downloaded; in it: root-ARCH/ (the files), dev-ARCH/ (what the compiler needs)
  image.py ARCH FOLDER FILE    makes the image FILE of root-ARCH with mksquashfs (squashfs-tools; $MKSQUASHFS says where it is)
No package runs anything here, so it needs no root and no Linux."""
import hashlib, io, os, re, shutil, struct, subprocess, sys, tarfile, urllib.request

ALPINE = "https://dl-cdn.alpinelinux.org/alpine/v3.24/"
WANTED = ["webkit2gtk-4.1", "xvfb", "glib-networking", "ca-certificates-bundle", "busybox", "musl", "font-liberation", "font-dejavu", "font-noto-emoji", "font-noto-devanagari", "font-noto-telugu"]
BUILD = ["webkit2gtk-4.1-dev", "gtk+3.0-dev"]                         # only to compile against
STARTS = ["usr/libexec/webkit2gtk-4.1/WebKitWebProcess", "usr/libexec/webkit2gtk-4.1/WebKitNetworkProcess", "usr/bin/Xvfb", "usr/bin/xkbcomp", "bin/busybox"]       # and what they load is all that stays of programs and libraries
LOADED = ["usr/lib/gio/modules/", "usr/lib/webkit2gtk-4.1/"]          # what is loaded by name
TOOLS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))
ZIG = [f"{TOOLS}/zig-aarch64-macos-0.17.1/zig", "cc", "-target"]
COMPILES = {"armv7": [*ZIG, "arm-linux-musleabihf", "-mcpu=cortex_a9"], "aarch64": [*ZIG, "aarch64-linux-musl"]}
DATA = ["usr/share/X11/xkb/", "usr/share/fonts/", "etc/fonts/", "usr/share/fontconfig/", "etc/ssl/", "usr/share/glib-2.0/schemas/", "usr/share/mime/packages/", "usr/share/ca-certificates/", "usr/share/icu/"]


def fetch(url, to):
    if not os.path.exists(to):
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r, open(to + ".new", "wb") as f: shutil.copyfileobj(r, f)
        os.replace(to + ".new", to)
    return to


def index(arch, folder):
    """{name: package} and {what it gives: name}"""
    packages, gives = {}, {}
    for part in ("main", "community"):
        with tarfile.open(fetch(f"{ALPINE}{part}/{arch}/APKINDEX.tar.gz", f"{folder}/{arch}/{part}.tar.gz")) as t: text = t.extractfile("APKINDEX").read().decode()
        for block in text.split("\n\n"):
            p = dict(l.split(":", 1) for l in block.splitlines() if l[1:2] == ":")
            if "P" not in p or p["P"] in packages: continue
            p["part"] = part; packages[p["P"]] = p
            for g in p.get("p", "").split(): gives.setdefault(re.split("[=<>~]", g)[0], p["P"])
    return packages, gives


def needed(names, packages, gives):
    found, left = [], list(names)
    while left:
        want = re.split("[=<>~]", left.pop())[0]
        if want.startswith("!"): continue
        name = want if want in packages else gives.get(want)
        if not name: print("nobody gives", want); continue
        if name not in found: found.append(name); left += packages[name].get("D", "").split()
    return found


def unpack(names, packages, arch, folder, to):
    for name in names:
        p = packages[name]; file = f"{name}-{p['V']}.apk"
        with open(fetch(f"{ALPINE}{p['part']}/{arch}/{file}", f"{folder}/{arch}/{file}"), "rb") as f, tarfile.open(fileobj=f, mode="r:gz", ignore_zeros=True) as t:
            for m in t:
                if m.name.startswith(".") or not (m.isreg() or m.issym() or m.isdir() or m.islnk()): continue
                m.mode |= 0o700 if m.isdir() else 0o600; t.extract(m, to, filter=lambda m, _: m)


def elf(path):
    """The libraries that a program or a library loads; None: it is neither."""
    with open(path, "rb") as f: b = f.read()
    if b[:4] != b"\x7fELF": return None
    wide = b[4] == 2; head = struct.unpack_from("<QQ" if wide else "<II", b, 32 if wide else 28)[0]; size, n = struct.unpack_from("<HH", b, 54 if wide else 42); loads, dynamic = [], None
    for i in range(n):
        at = head + i * size
        if wide: kind, _, off, va, _, fs = struct.unpack_from("<IIQQQQ", b, at)
        else: kind, off, va, _, fs = struct.unpack_from("<IIIII", b, at)
        if kind == 1: loads.append((va, off, fs))
        if kind == 2: dynamic = off, fs
    if not dynamic: return []
    each, step = ("<qQ", 16) if wide else ("<iI", 8); tags = [struct.unpack_from(each, b, dynamic[0] + i) for i in range(0, dynamic[1], step)]
    strings = next(v for t, v in tags if t == 5); base = next(off + strings - va for va, off, fs in loads if va <= strings < va + fs)
    return [b[base + v:b.index(b"\0", base + v)].decode() for t, v in tags if t == 1]


def names(path):
    """The names that this library gives."""
    with open(path, "rb") as f: b = f.read()
    wide = b[4] == 2; at = struct.unpack_from("<Q" if wide else "<I", b, 40 if wide else 32)[0]; size, n = struct.unpack_from("<HH", b, 58 if wide else 46)
    parts = [struct.unpack_from("<IIQQQQIIQQ" if wide else "<IIIIIIIIII", b, at + i * size) for i in range(n)]; gives = set()
    for p in parts:
        if p[1] != 11: continue                                         # the table of what is seen from outside
        base = parts[p[6]][4]
        for i in range(p[4], p[4] + p[5], p[9]):
            name, there = (lambda v: (v[0], v[3]))(struct.unpack_from("<IBBHQQ", b, i)) if wide else (lambda v: (v[0], v[5]))(struct.unpack_from("<IIIBBH", b, i))
            if name and there: gives.add(b[base + name:b.index(b"\0", base + name)].decode())
    return gives


def empty(all, arch, folder, wanted):
    """Libraries that only seem to be there: {name: file}. Every name that the real one gives does nothing, but for those in egl.c."""
    out, here = {}, os.path.dirname(os.path.abspath(__file__))
    with open(f"{here}/egl.c") as f: own = f.read()
    for name in wanted:
        gives = names(f"{all}/usr/lib/{name}"); to = f"{folder}/empty-{arch}-{name}"
        with open(f"{to}.c", "w") as f: f.write((own if "EGL" in name else "") + "".join(f"long {n}(void) {{ return 0; }}\n" for n in sorted(gives) if "EGL" not in name or f" {n}(" not in own.replace("*", " ")))
        subprocess.run([*COMPILES[arch], "-shared", "-O2", "-s", "-fno-builtin", "-w", f"-Wl,-soname,{name}", "-o", to, f"{to}.c"], check=True, env={**os.environ, "ZIG_GLOBAL_CACHE_DIR": f"{TOOLS}/zig-cache", "ZIG_LOCAL_CACHE_DIR": f"{TOOLS}/zig-cache"}); out[name] = to
    return out


def lean(all, root, instead):
    """Of all these files only what is needed, into root."""
    where, left, done = {}, list(STARTS), set()
    for folder in ("lib", "usr/lib", "usr/lib/pulseaudio"):
        if os.path.isdir(f"{all}/{folder}"):
            for f in os.listdir(f"{all}/{folder}"): where.setdefault(f, f"{folder}/{f}")
    for d, _, files in os.walk(all):
        for f in files:
            path = os.path.relpath(f"{d}/{f}", all)
            if any(path.startswith(l) for l in LOADED) and "proxy" not in f: left.append(path)      # (a proxy would have to be set somewhere)
    left += [where[l] for l in ("libwebkit2gtk-4.1.so.0", "libgtk-3.so.0") if l in where]
    shutil.rmtree(root, ignore_errors=True)
    def take(path):
        to = f"{root}/{path}"; os.makedirs(os.path.dirname(to), exist_ok=True)
        if not os.path.lexists(to): shutil.copy2(f"{all}/{path}", to, follow_symlinks=False)
    for name, file in instead.items(): os.makedirs(f"{root}/usr/lib", exist_ok=True); shutil.copy2(file, f"{root}/usr/lib/{name}"); where.pop(name)
    while left:
        path = left.pop()
        if path in done: continue
        done.add(path); take(path)
        if os.path.islink(f"{all}/{path}"):
            to = os.readlink(f"{all}/{path}"); left.append(os.path.normpath(to.lstrip("/") if to[0] == "/" else os.path.join(os.path.dirname(path), to))); continue
        for l in elf(f"{all}/{path}") or ():
            if l in where: left.append(where[l])
            elif l not in instead: print(path, "asks for", l, "and nobody has it")
    for d in DATA:
        if os.path.isdir(f"{all}/{d}"): shutil.copytree(f"{all}/{d}", f"{root}/{d}", symlinks=True, dirs_exist_ok=True)
        else: print("no", d)
    os.makedirs(f"{root}/bin", exist_ok=True)
    for d in ("dev", "proc", "sys", "tmp", "run", "etc", "home", "var", "usr/share/near"): os.makedirs(f"{root}/{d}", exist_ok=True)
    if not os.path.lexists(f"{root}/bin/sh"): os.symlink("busybox", f"{root}/bin/sh")
    if not os.path.lexists(f"{root}/etc/resolv.conf"): os.symlink("/tmp/resolv.conf", f"{root}/etc/resolv.conf")
    with open(f"{root}/etc/passwd", "w") as f: f.write("root:x:0:0::/:/bin/sh\nweb:x:4711:4711::/home:/bin/sh\n")
    with open(f"{root}/etc/group", "w") as f: f.write("root:x:0:\nweb:x:4711:\n")


def main(args):
    if len(args) not in (2, 3) or args[0] not in COMPILES: print(__doc__); return 2
    arch, folder = args[0], os.path.abspath(args[1]); all, dev, root = (f"{folder}/{part}-{arch}" for part in ("all", "dev", "root"))
    if len(args) == 3: return subprocess.run([os.environ.get("MKSQUASHFS", "mksquashfs"), root, args[2], "-noappend", "-all-root", "-comp", "gzip", "-b", "131072", "-no-xattrs", "-quiet"]).returncode
    packages, gives = index(arch, folder)
    for to, wanted in ((dev, WANTED + BUILD), (all, WANTED)):
        if not os.path.isdir(to): unpack(needed(wanted, packages, gives), packages, arch, folder, to + ".new"); os.replace(to + ".new", to)
    lean(all, root, empty(all, arch, folder, ["libEGL.so.1", "libGL.so.1", "libGLESv2.so.2"]))
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
