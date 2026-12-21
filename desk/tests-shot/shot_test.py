#!/usr/bin/env python3
"""Verify every PNG written by shot_test: chunks, CRCs, zlib/Adler-32, filters, pixels, and error paths."""
import os
import stat
import struct
import subprocess
import sys
import zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def decode_png(path):
    with open(path, "rb") as f:
        data = f.read()

    if len(data) < 8 or data[:8] != PNG_SIG:
        raise AssertionError(f"{path}: bad PNG signature")

    pos = 8
    chunks = []
    while pos < len(data):
        if pos + 12 > len(data):
            raise AssertionError(f"{path}: truncated chunk header at {pos}")
        clen, ctype = struct.unpack(">I4s", data[pos : pos + 8])
        pos += 8
        if pos + clen + 4 > len(data):
            raise AssertionError(f"{path}: truncated chunk {ctype!r} len={clen}")
        cdata = data[pos : pos + clen]
        pos += clen
        (crc_got,) = struct.unpack(">I", data[pos : pos + 4])
        pos += 4
        crc_exp = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if crc_got != crc_exp:
            raise AssertionError(
                f"{path}: bad CRC in {ctype!r}: got {crc_got:#010x}, exp {crc_exp:#010x}"
            )
        chunks.append((ctype, cdata))

    if pos != len(data):
        raise AssertionError(f"{path}: trailing bytes after last chunk")
    if len(chunks) < 3 or chunks[0][0] != b"IHDR" or chunks[-1][0] != b"IEND":
        raise AssertionError(f"{path}: unexpected chunk sequence {[c[0] for c in chunks]}")
    if len(chunks[0][1]) != 13 or len(chunks[-1][1]) != 0:
        raise AssertionError(f"{path}: bad IHDR/IEND length")

    w, h, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", chunks[0][1])
    if ctype != 0 or depth not in (1, 4) or comp != 0 or filt != 0 or interlace != 0:
        raise AssertionError(
            f"{path}: bad IHDR fields depth={depth} ctype={ctype} comp={comp} filt={filt} interlace={interlace}"
        )

    idat_parts = []
    seen_idat = False
    ended_idat = False
    for name, cdata in chunks[1:-1]:
        if name == b"IDAT":
            if ended_idat:
                raise AssertionError(f"{path}: non-contiguous IDAT chunks")
            seen_idat = True
            idat_parts.append(cdata)
        else:
            if seen_idat:
                ended_idat = True
    if not idat_parts:
        raise AssertionError(f"{path}: no IDAT chunks")

    zdata = b"".join(idat_parts)
    if len(zdata) < 6:
        raise AssertionError(f"{path}: zlib stream too short ({len(zdata)} bytes)")

    cmf, flg = zdata[0], zdata[1]
    if (cmf & 0x0F) != 8 or (cmf >> 4) > 7 or (flg & 0x20) != 0 or ((cmf << 8) | flg) % 31 != 0:
        raise AssertionError(f"{path}: bad zlib header {cmf:#04x} {flg:#04x}")

    decomp = zlib.decompressobj(-15)
    raw = decomp.decompress(zdata[2:-4]) + decomp.flush()
    if not decomp.eof or decomp.unused_data:
        raise AssertionError(f"{path}: deflate stream did not end cleanly")

    (adler_got,) = struct.unpack(">I", zdata[-4:])
    adler_exp = zlib.adler32(raw) & 0xFFFFFFFF
    if adler_got != adler_exp:
        raise AssertionError(
            f"{path}: bad Adler-32: got {adler_got:#010x}, exp {adler_exp:#010x}"
        )

    row_bytes = (w * depth + 7) // 8
    stride = 1 + row_bytes
    if len(raw) != h * stride:
        raise AssertionError(f"{path}: raw length {len(raw)} != {h * stride}")

    prev = bytearray(row_bytes)
    pixels = bytearray(w * h)
    filt_counts = {0: 0, 2: 0}

    for y in range(h):
        off = y * stride
        ftype = raw[off]
        if ftype not in (0, 2):
            raise AssertionError(f"{path}: unexpected filter type {ftype} on row {y}")
        filt_counts[ftype] += 1
        src = raw[off + 1 : off + stride]
        if ftype == 0:
            cur = bytearray(src)
        else:
            cur = bytearray((src[x] + prev[x]) & 0xFF for x in range(row_bytes))

        row_off = y * w
        if depth == 1:
            rem = w & 7
            if rem and (cur[-1] & ((1 << (8 - rem)) - 1)):
                raise AssertionError(f"{path}: non-zero trailing bit padding on row {y}")
            full = w >> 3
            for bx in range(full):
                b = cur[bx]
                x = bx << 3
                pixels[row_off + x] = (b >> 7) & 1
                pixels[row_off + x + 1] = (b >> 6) & 1
                pixels[row_off + x + 2] = (b >> 5) & 1
                pixels[row_off + x + 3] = (b >> 4) & 1
                pixels[row_off + x + 4] = (b >> 3) & 1
                pixels[row_off + x + 5] = (b >> 2) & 1
                pixels[row_off + x + 6] = (b >> 1) & 1
                pixels[row_off + x + 7] = b & 1
            if rem:
                b = cur[full]
                x = full << 3
                for k in range(rem):
                    pixels[row_off + x + k] = (b >> (7 - k)) & 1
        else:
            if (w & 1) and (cur[-1] & 0x0F):
                raise AssertionError(f"{path}: non-zero trailing nibble padding on row {y}")
            full = w >> 1
            for bx in range(full):
                b = cur[bx]
                x = bx << 1
                pixels[row_off + x] = b >> 4
                pixels[row_off + x + 1] = b & 0x0F
            if w & 1:
                pixels[row_off + (full << 1)] = cur[full] >> 4

        prev = cur

    return w, h, depth, bytes(pixels), len(data), filt_counts


def check_unwritable():
    ro_dir = os.path.join("shot_out", "unwritable_dir")
    if os.path.exists(ro_dir):
        os.chmod(ro_dir, 0o755)
        for name in os.listdir(ro_dir):
            os.unlink(os.path.join(ro_dir, name))
        os.rmdir(ro_dir)
    os.mkdir(ro_dir, 0o755)
    try:
        os.chmod(ro_dir, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
        target = os.path.join(ro_dir, "fail.png")
        res = subprocess.run(["./shot_test", "--fail", target], capture_output=True, text=True, check=False)
        if res.returncode != 0 or res.stdout.strip() != "-1":
            raise AssertionError(
                f"unwritable folder check failed: rc={res.returncode} out={res.stdout!r} err={res.stderr!r}"
            )
        leftovers = os.listdir(ro_dir)
        if leftovers:
            raise AssertionError(f"unwritable folder left files behind: {leftovers}")
    finally:
        os.chmod(ro_dir, 0o755)
        for name in os.listdir(ro_dir):
            os.unlink(os.path.join(ro_dir, name))
        os.rmdir(ro_dir)


def main():
    res = subprocess.run(["./shot_test"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        sys.stderr.write(res.stdout + res.stderr)
        sys.exit(f"./shot_test exited with {res.returncode}")

    manifest_path = os.path.join("shot_out", "manifest.txt")
    with open(manifest_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    print(f"{'case':24s} {'bpp':>3s} {'png_bytes':>10s} {'raw_bytes':>10s} {'time_ms':>9s} {'none/up':>11s}")
    passed = 0
    for line in lines:
        name, ws, hs, ds, ms = line.split()
        exp_w, exp_h, exp_d, time_ms = int(ws), int(hs), int(ds), float(ms)
        png_path = os.path.join("shot_out", f"{name}.png")
        raw_path = os.path.join("shot_out", f"{name}.raw")

        w, h, depth, got_px, png_size, fcounts = decode_png(png_path)
        assert (w, h, depth) == (exp_w, exp_h, exp_d), (
            f"{name}: header mismatch got={(w, h, depth)} exp={(exp_w, exp_h, exp_d)}"
        )
        with open(raw_path, "rb") as f:
            exp_px = f.read()
        if got_px != exp_px:
            for idx, (a, b) in enumerate(zip(got_px, exp_px)):
                if a != b:
                    raise AssertionError(
                        f"{name}: pixel mismatch at ({idx % w}, {idx // w}): got {a}, exp {b}"
                    )
            raise AssertionError(f"{name}: pixel length mismatch {len(got_px)} != {len(exp_px)}")

        raw_packed = exp_h * ((exp_w * exp_d + 7) // 8)
        print(
            f"{name:24s} {depth:3d} {png_size:10d} {raw_packed:10d} {time_ms:9.2f} "
            f"{fcounts[0]:5d}/{fcounts[2]:<5d}"
        )
        passed += 1

    # Check no stray temp files in shot_out or current folder
    for folder in (".", "shot_out"):
        stray = [n for n in os.listdir(folder) if n.startswith(".shot-") and n.endswith(".tmp")]
        if stray:
            raise AssertionError(f"stray temp files in {folder}: {stray}")
    if os.path.exists(os.path.join("shot_out", "bad.png")):
        raise AssertionError("bad argument call created shot_out/bad.png")

    check_unwritable()
    print(f"PASS: {passed}/{len(lines)} PNG cases decoded dot-for-dot + unwritable/bad-arg checks ok")


if __name__ == "__main__":
    main()
