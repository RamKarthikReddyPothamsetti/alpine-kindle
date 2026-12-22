"""Makes data.h: the grain and the traces of the sponge (from design/chalk-os), the letters written by hand (desk/pen_font.h) and the small drawings the apps have today (apps/hand_pics.h).
uv run --no-project --with numpy --with scipy python data.py"""
import re, os
import numpy as np
os.chdir(os.path.dirname(os.path.abspath(__file__))); R = "../../"
def rows(v, n=48): return ",\n".join(",".join(map(str, v[i:i + n])) for i in range(0, len(v), n))
grain = [int(x) for x in re.findall(r"\d+", open(R + "design/chalk-os/src/chalk_grain.h").read().split("= {", 1)[1])]; assert len(grain) == 65536
# where a sponge went: as in design/chalk-os/src/compose.py, but one value for 8 x 8 dots, and without a seam (1088 x 1536 dots)
gx, gy = 136, 192; a = np.random.default_rng(3).standard_normal((gy, gx)); fy, fx = np.meshgrid(np.fft.fftfreq(gy, 8), np.fft.fftfreq(gx, 8), indexing="ij"); t = np.radians(-18); u, v = np.cos(t) * fx + np.sin(t) * fy, -np.sin(t) * fx + np.cos(t) * fy
c = np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * np.pi ** 2 * ((u * 90) ** 2 + (v * 26) ** 2))).real; c = np.clip(c / c.std() * 40 + 128, 0, 255).astype(int)
pen = open(R + "desk/pen_font.h").read(); strokes = re.search(r"pen_strokes\[\] = \{(.*?)\};", pen, re.S)[1]; at = re.search(r"pen_at\[PEN_GLYPHS\] = \{(.*?)\};", pen, re.S)[1]
pics = open(R + "apps/hand_pics.h").read(); bits = [int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\d+", pics.split("hand_bits[] = {", 1)[1].split("};", 1)[0])]
want = "folder page book film picture bin back forward address save zoom send".split(); have = "thing_folder thing_page thing_book thing_film thing_picture thing_bin icon_Back icon_Forward icon_Address icon_Save icon_Zoom icon_ToMac".split()
out, tab = [], []
for n in have:
    x, y, w, h, o = map(int, re.search(rf"hand_pic {n} PEN_U = \{{(-?\d+), (-?\d+), (\d+), (\d+), hand_bits \+ (\d+)\}}", pics).groups()); tab.append(f"{{{x}, {y}, {w}, {h}, pic_bits + {len(out)}}}"); out += bits[o:o + 2 * w * h]
open("data.h", "w").write(f"""/* Made by data.py: do not edit. */
#ifndef KIT_DATA_H
#define KIT_DATA_H
const uint8_t kit_grain[256][256] = {{
{",".join("{" + ",".join(map(str, grain[i:i + 256])) + "}" + chr(10) for i in range(0, 65536, 256))}}};
enum {{ SPONGE_W = {gx}, SPONGE_H = {gy} }}; /* 128 is the middle, 40 one deviation; a place is 8 x 8 dots */
static const uint8_t sponge[SPONGE_H][SPONGE_W] = {{
{",".join("{" + ",".join(map(str, r)) + "}" + chr(10) for r in c.tolist())}}};
#endif
""")
open("data_hand.h", "w").write(f"""/* Made by data.py: do not edit. Tenths; per letter: its room, how many strokes, per stroke how many places and x, y. */
static const short hand_strokes[] = {{{strokes}}};
static const struct {{ int c, at; }} hand_at[] = {{{at}}};
""")
open("data_pics.h", "w").write(f"""/* Made by data.py: do not edit. The drawings the apps have today; first the ink, then what they cover. */
static const uint8_t pic_bits[] = {{
{rows(out)}}};
static const kit_pic pics[] = {{ /* {" ".join(want)} */
    {", ".join(tab)}}};
""")
