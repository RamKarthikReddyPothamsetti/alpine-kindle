#!/usr/bin/env python3
# sheets.py -> out/sheet-stills.png and out/sheet-clips.png. ffmpeg shrinks the pictures (area average), Chrome sets them with their labels.
import os, subprocess, shutil, tempfile, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ART = os.path.dirname(HERE); OUT = os.path.join(ART, "out"); T = os.path.join(ART, "work", "sheet"); os.makedirs(T, exist_ok=True)
STILLS = [("01-great-wave", "The Great Wave", "Hokusai, about 1831"), ("02-owl-moon", "Owl before the moon", "after Soga Nichokuan, early 1600s; the moon is moved behind it"),
    ("03-sudden-shower", "Sudden shower over the bridge", "Hiroshige, 1857"), ("04-kajikazawa", "Fisherman at Kajikazawa", "Hokusai, about 1831"), ("05-dore-boat", "The Ancient Mariner's boat", "Gustave Dor&eacute;, 1866"),
    ("06-haeckel", "Jellyfish", "Ernst Haeckel, 1904"), ("07-eight-bells", "Eight Bells", "Winslow Homer, 1887"), ("08-three-trees", "The Three Trees", "Rembrandt, 1643"),
    ("09-dore-ship", "The ship in the storm", "Gustave Dor&eacute;, 1866"), ("10-earthrise", "Earthrise", "Apollo 8, NASA, 1968")]
CLIPS = [("wave", "C1", "The wave draws itself", "White paper; the print grows the way the water runs, then spray and Mount Fuji. 7 s, ends on still 1.", (7, 11, 18, 27)),
    ("owl", "C2", "The owl and the moth", "Eyes and head follow a moth; it comes too close; the owl swallows and blinks. 8 s, ends on still 2.", (5, 13, 19, 31)),
    ("lighthouse", "C3", "The lamp is lit", "An original scene, drawn by code. The beam goes round twice and rests. 7.5 s.", (0, 9, 11, 29)),
    ("earthrise", "C4", "Earthrise", "The Earth comes up behind the moon's edge. 7 s, ends on still 10.", (2, 5, 12, 27))]
def ff(*a): subprocess.check_call(["ffmpeg", "-v", "error", "-y", *a])
def shot(name, html, w, h):
    p = os.path.join(T, name + ".html"); open(p, "w").write(html); d = tempfile.mkdtemp()
    subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--disable-gpu", "--no-first-run", "--allow-file-access-from-files", f"--user-data-dir={d}", "--force-device-scale-factor=1",
        "--hide-scrollbars", f"--window-size={w},{h}", f"--screenshot={os.path.join(OUT, name + '.png')}", "file://" + p.replace(" ", "%20")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=50)
    shutil.rmtree(d, ignore_errors=True)
CSS = "<meta charset=utf-8><style>*{margin:0;box-sizing:border-box}body{background:#fff;color:#000;font:22px Krungthep,sans-serif;padding:24px}img{display:block;border:2px solid #000}.t{display:flex;align-items:baseline;gap:12px;margin:0 0 8px;white-space:nowrap}b{background:#000;color:#fff;padding:2px 12px;font-weight:400;font-size:28px}small{font:17px Helvetica,sans-serif}"
for n, *_ in STILLS: ff("-i", os.path.join(OUT, "full", n + ".png"), "-vf", "format=gray,scale=536:378:flags=area", os.path.join(T, n + ".png"))
cells = "".join(f"<div><div class=t><b>{int(n[:2])}</b>{t}</div><img src='{n}.png' width=540 height=382><small>{w}</small></div>" for n, t, w in STILLS)
shot("sheet-stills", f"{CSS}.g{{display:grid;grid-template-columns:repeat(3,540px);gap:30px 36px}}</style><div class=g>{cells}</div>", 1740, 2010)
rows = ""
for n, c, t, w, ks in CLIPS:
    im = ""
    for k in ks:
        o = f"{n}-{k:02d}.png"; ff("-f", "rawvideo", "-pix_fmt", "monow", "-s", "1072x756", "-i", os.path.join(OUT, "packs", n, "frames", f"{k:03d}.bit"), "-vf", "format=gray,scale=536:378:flags=area,scale=474:334:flags=bicubic", os.path.join(T, o))
        im += f"<img src='{o}' width=478 height=338>"
    rows += f"<div class=t><b>{c}</b>{t}<small>{w}</small></div><div class=r>{im}</div>"
shot("sheet-clips", f"{CSS}.r{{display:flex;gap:10px;margin:0 0 30px}}</style>{rows}", 1992, 1720)
