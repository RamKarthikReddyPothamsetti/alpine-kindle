#!/usr/bin/env python3
"""Fake MuPDF render helper (mutool run render.js) for the Mac test harness.

Answers the line protocol used by Inkwell's books.c:
  open\t<path>\t<w>\t<h>\t<em>       -> ok\t<pages>\t<reflow>\t<title>\t<author>
  layout\t<w>\t<h>\t<em>              -> ok\t<pages>
  bounds\t<page>                      -> ok\t<pw>\t<ph>
  render\t<page>\t<scale>\t<outpath>  -> ok\t<pw>\t<ph>  (writes binary PGM P5)
  text\t<page>                        -> ok\t<snippet>
  outline                             -> o\t<depth>\t<page>\t<label> ... then ok

Each book file contains one JSON line, e.g.:
  {"pages":12,"reflow":1,"title":"Alice in Wonderland"}
Optional fields: "author", "w", "h", "columns", "outline", "texts".
Python 3 standard library only.
"""
import json
import os
import signal
import sys

MAP_PREFIXES = ("/mnt/us", "/tmp", "/usr/local/share", "/etc", "/sys", "/proc", "/run")
BASE_W, BASE_H, BASE_EM = 1072.0, 1350.0, 30.0

# 5x7 crisp bitmap digits '0'..'9'
DIGITS = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("01110", "10001", "00001", "00110", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
}


def has_prefix(path, pref):
    return bool(pref) and path.startswith(pref) and (len(path) == len(pref) or path[len(pref)] == "/")


def norm_rel(rel):
    parts = []
    for seg in rel.split("/"):
        if not seg or seg == ".":
            continue
        if seg == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(seg)
    return "/" + "/".join(parts) if parts else ""


def map_path(path, is_write):
    if not path:
        return None
    sim_root = os.environ.get("SIM_ROOT", "").rstrip("/")
    if not sim_root:
        return path
    sim_real = os.path.realpath(sim_root).rstrip("/")
    if has_prefix(path, sim_root):
        nr = norm_rel(path[len(sim_root):])
        return sim_root + nr if nr is not None else None
    if sim_real and has_prefix(path, sim_real):
        nr = norm_rel(path[len(sim_real):])
        return sim_real + nr if nr is not None else None
    for pref in MAP_PREFIXES:
        if has_prefix(path, pref):
            nr = norm_rel(path)
            return sim_root + nr if nr is not None else None
    if is_write:
        return None
    return path


def sanitize(s):
    return str(s).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def det_hash(seed):
    return (seed * 1103515245 + 12345) & 0x7FFFFFFF


def fill_rect(buf, w, h, x, y, rw, rh, val):
    x0 = max(0, int(x))
    y0 = max(0, int(y))
    x1 = min(w, int(x + rw))
    y1 = min(h, int(y + rh))
    if x1 <= x0 or y1 <= y0:
        return
    row = bytes([val]) * (x1 - x0)
    for yy in range(y0, y1):
        off = yy * w
        buf[off + x0 : off + x1] = row


def draw_digits(buf, w, h, text, cx, y0, cell, val=0x10):
    glyph_w = 5 * cell
    gap = cell
    total_w = len(text) * glyph_w + max(0, len(text) - 1) * gap
    x = cx - total_w // 2
    for ch in text:
        bm = DIGITS.get(ch)
        if bm:
            for r, row_bits in enumerate(bm):
                for c, bit in enumerate(row_bits):
                    if bit == "1":
                        fill_rect(buf, w, h, x + c * cell, y0 + r * cell, cell, cell, val)
        x += glyph_w + gap
    return y0 + 7 * cell


def draw_text_bars(buf, w, h, x0, x1, y0, y1, line_h, bar_h, seed):
    col_w = x1 - x0
    if col_w < 8 or y1 <= y0:
        return
    y = y0
    line_idx = 0
    para_len = 4 + (det_hash(seed + 7) % 4)
    in_para = 0
    st = det_hash(seed)
    while y + bar_h <= y1:
        st = det_hash(st + line_idx * 31 + 17)
        indent = int(col_w * 0.06) if in_para == 0 else 0
        if in_para == para_len - 1:
            frac = 0.35 + (st % 40) / 100.0
        else:
            frac = 0.80 + (st % 19) / 100.0
        bw = max(4, int((col_w - indent) * frac))
        if x0 + indent + bw > x1:
            bw = x1 - (x0 + indent)
        # Draw segmented "words" along the line for realistic book texture
        wx = x0 + indent
        end_x = x0 + indent + bw
        word_gap = max(2, bar_h // 2)
        wst = det_hash(st + 99)
        while wx < end_x:
            wst = det_hash(wst + 13)
            ww = max(bar_h, int(bar_h * (2.2 + (wst % 60) / 10.0)))
            if wx + ww > end_x:
                ww = end_x - wx
            if ww > 0:
                fill_rect(buf, w, h, wx, y, ww, bar_h, 0x28)
            wx += ww + word_gap
        y += line_h
        in_para += 1
        line_idx += 1
        if in_para >= para_len:
            in_para = 0
            para_len = 4 + (det_hash(st + 53) % 4)
            y += max(bar_h, line_h // 2)


class Book:
    def __init__(self):
        self.opened = False
        self.base_pages = 1
        self.pages = 1
        self.reflow = 1
        self.title = ""
        self.author = ""
        self.cur_w = int(BASE_W)
        self.cur_h = int(BASE_H)
        self.cur_em = int(BASE_EM)
        self.pdf_w = 612.0
        self.pdf_h = 792.0
        self.columns = 1
        self.outline = None
        self.texts = None

    def compute_pages(self):
        if not self.reflow:
            self.pages = max(1, self.base_pages)
            return
        cap = max(1.0, float(self.cur_w)) * max(1.0, float(self.cur_h)) / float(max(1, self.cur_em) ** 2)
        base_cap = (BASE_W * BASE_H) / (BASE_EM * BASE_EM)
        self.pages = max(1, int(round(self.base_pages * (base_cap / cap))))

    def open(self, path, w, h, em):
        real = map_path(path, False)
        if not real or not os.path.isfile(real):
            return "err\tcannot open"
        try:
            with open(real, "r", encoding="utf-8") as f:
                first = f.readline().strip()
            meta = json.loads(first)
            if not isinstance(meta, dict):
                return "err\tbad book"
        except Exception:
            return "err\tbad book"
        self.base_pages = max(1, int(meta.get("pages", 10)))
        default_reflow = 0 if real.lower().endswith((".pdf", ".cbz", ".xps")) else 1
        self.reflow = 1 if int(meta.get("reflow", default_reflow)) else 0
        self.title = sanitize(meta.get("title", ""))
        self.author = sanitize(meta.get("author", ""))
        self.pdf_w = float(meta.get("w", 612.0))
        self.pdf_h = float(meta.get("h", 792.0))
        self.columns = 2 if int(meta.get("columns", 1)) == 2 else 1
        self.outline = meta.get("outline")
        self.texts = meta.get("texts")
        self.cur_w = max(1, int(w))
        self.cur_h = max(1, int(h))
        self.cur_em = max(1, int(em))
        self.compute_pages()
        self.opened = True
        return f"ok\t{self.pages}\t{self.reflow}\t{self.title}\t{self.author}"

    def layout(self, w, h, em):
        if not self.opened:
            return "err\tno book"
        self.cur_w = max(1, int(w))
        self.cur_h = max(1, int(h))
        self.cur_em = max(1, int(em))
        self.compute_pages()
        return f"ok\t{self.pages}"

    def bounds(self, page):
        if not self.opened or page < 0 or page >= self.pages:
            return "err\tbad page"
        if self.reflow:
            return f"ok\t{self.cur_w}\t{self.cur_h}"
        return f"ok\t{self.pdf_w:g}\t{self.pdf_h:g}"

    def render(self, page, scale, outpath):
        if not self.opened or page < 0 or page >= self.pages or scale <= 0:
            return "err\tbad render"
        dest = map_path(outpath, True)
        if not dest:
            return "err\tpath refused"
        base_w = float(self.cur_w) if self.reflow else self.pdf_w
        base_h = float(self.cur_h) if self.reflow else self.pdf_h
        pw = max(1, int(round(base_w * scale)))
        ph = max(1, int(round(base_h * scale)))
        buf = bytearray(b"\xff") * (pw * ph)

        mx = max(4, int(pw * 0.08))
        my = max(4, int(ph * 0.06))
        page_str = str(page + 1)
        title_seed = sum((i + 1) * ord(ch) for i, ch in enumerate(self.title))
        seed = (title_seed * 131 + (page + 1) * 9973 + self.cur_em * 37 + self.cur_h * 7) & 0x7FFFFFFF

        if not self.reflow and self.columns == 2:
            gutter = max(8, int((pw - 2 * mx) * 0.08))
            mid = pw // 2
            c1_x0, c1_x1 = mx, mid - gutter // 2
            c2_x0, c2_x1 = mid + gutter // 2, pw - mx
            cell = max(2, min((c1_x1 - c1_x0) // max(6, len(page_str) * 6), ph // 32))
            y_after = draw_digits(buf, pw, ph, page_str, (c1_x0 + c1_x1) // 2, my + cell, cell, 0x10)
            bar_h = max(2, int(round(7 * scale)))
            line_h = max(4, int(round(16 * scale)))
            draw_text_bars(buf, pw, ph, c1_x0, c1_x1, y_after + line_h, ph - my, line_h, bar_h, seed)
            draw_text_bars(buf, pw, ph, c2_x0, c2_x1, my + cell, ph - my, line_h, bar_h, seed + 4099)
        else:
            cell = max(2, min((pw - 2 * mx) // max(7, len(page_str) * 6 + 2), ph // 24))
            y_after = draw_digits(buf, pw, ph, page_str, pw // 2, my + cell, cell, 0x10)
            # Subtle divider rule beneath the page number
            rule_y = y_after + max(4, cell)
            fill_rect(buf, pw, ph, mx, rule_y, pw - 2 * mx, max(1, cell // 6), 0x80)
            if self.reflow:
                bar_h = max(3, int(round(self.cur_em * 0.42 * scale)))
                line_h = max(6, int(round(self.cur_em * 1.35 * scale)))
            else:
                bar_h = max(2, int(round(8 * scale)))
                line_h = max(5, int(round(19 * scale)))
            draw_text_bars(buf, pw, ph, mx, pw - mx, rule_y + line_h, ph - my, line_h, bar_h, seed)

        sim_root = os.environ.get("SIM_ROOT", "").rstrip("/")
        parent = os.path.dirname(dest)
        if sim_root and parent and has_prefix(parent, os.path.join(sim_root, "tmp")):
            os.makedirs(parent, exist_ok=True)
        try:
            with open(dest, "wb") as f:
                f.write(f"P5\n{pw} {ph}\n255\n".encode("ascii"))
                f.write(buf)
        except OSError:
            return "err\tcannot write"
        return f"ok\t{pw}\t{ph}"

    def text(self, page):
        if not self.opened or page < 0 or page >= self.pages:
            return "err\tbad page"
        if isinstance(self.texts, list) and page < len(self.texts):
            return "ok\t" + sanitize(self.texts[page])
        if isinstance(self.texts, dict) and str(page) in self.texts:
            return "ok\t" + sanitize(self.texts[str(page)])
        prefix = self.title if self.title else "Page"
        return f"ok\t{prefix} - page {page + 1}"

    def outline_lines(self):
        if not self.opened:
            return ["err\tno book"]
        lines = []
        if isinstance(self.outline, list):
            for entry in self.outline:
                if isinstance(entry, dict):
                    d = int(entry.get("depth", 0))
                    p = int(entry.get("page", 0))
                    t = sanitize(entry.get("title", ""))
                elif isinstance(entry, (list, tuple)) and len(entry) >= 3:
                    d, p, t = int(entry[0]), int(entry[1]), sanitize(entry[2])
                else:
                    continue
                lines.append(f"o\t{d}\t{p}\t{t}")
        else:
            chapters = [("Chapter 1", 0)]
            if self.pages >= 3:
                chapters.append(("Chapter 2", self.pages // 3))
            if self.pages >= 6:
                chapters.append(("Chapter 3", (2 * self.pages) // 3))
            for label, pg in chapters:
                lines.append(f"o\t0\t{pg}\t{label}")
        lines.append("ok")
        return lines


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    bk = Book()
    for raw in sys.stdin:
        line = raw.rstrip("\r\n")
        if not line:
            continue
        f = line.split("\t")
        cmd = f[0]
        try:
            if cmd == "open" and len(f) >= 5:
                print(bk.open(f[1], int(f[2]), int(f[3]), int(f[4])), flush=True)
            elif cmd == "layout" and len(f) >= 4:
                print(bk.layout(int(f[1]), int(f[2]), int(f[3])), flush=True)
            elif cmd == "bounds" and len(f) >= 2:
                print(bk.bounds(int(f[1])), flush=True)
            elif cmd == "render" and len(f) >= 4:
                print(bk.render(int(f[1]), float(f[2]), f[3]), flush=True)
            elif cmd == "text" and len(f) >= 2:
                print(bk.text(int(f[1])), flush=True)
            elif cmd == "outline":
                for out_line in bk.outline_lines():
                    print(out_line, flush=True)
            elif cmd == "quit":
                print("ok", flush=True)
                break
            else:
                print("err\tunknown", flush=True)
        except Exception as exc:
            print(f"err\t{sanitize(exc)}", flush=True)


if __name__ == "__main__":
    main()
