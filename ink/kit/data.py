"""Makes data.h: the grain (from design/chalk-os), the letters written by hand (desk/pen_font.h) and the small drawings the apps have today (apps/hand_pics.h).
python3 data.py"""
import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__))); R = "../../"
def rows(v, n=48): return ",\n".join(",".join(map(str, v[i:i + n])) for i in range(0, len(v), n))
grain = [int(x) for x in re.findall(r"\d+", open(R + "design/chalk-os/src/chalk_grain.h").read().split("= {", 1)[1])]; assert len(grain) == 65536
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
