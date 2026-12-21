#!/usr/bin/env python3
"""
brick.py — Self-contained 1-bit e-ink toy-brick sculpture renderer.

Renders voxel brick sculptures (standing brick letters, Compact Macintosh,
lighthouse on a rock with waves) at 2x supersampled grayscale with three face
tones, corner ambient darkening, localized cavity & directional shadows, soft
ground contact shadow, and round studs, then downsamples to 1072x756, dithers
to 1-bit (Bayer 8x8, void-and-cluster 64x64 blue noise, or serpentine Atkinson),
and overlays hidden-line-removed crisp 1px brick joints and edges.

Dependencies: Python 3 standard library only (optional numpy not required).
"""

import argparse
import array
import concurrent.futures
import math
import os
import random
import struct
import sys
import zlib

# Canvas dimensions (300 dpi e-ink picture area)
WIDTH = 1072
HEIGHT = 756
SS = 2
W2 = WIDTH * SS
H2 = HEIGHT * SS

# Projection geometry: rational-slope orthographic ("slightly lower isometric")
# Azimuth a = atan(1/sqrt(2)) = 35.264 deg, Elevation p = asin(sqrt(2)/3) = 28.126 deg
# Yields exact 3:1 front slope and 3:2 depth slope with zero jagged stepping.
AZIMUTH = math.atan(1.0 / math.sqrt(2.0))
PITCH = math.asin(math.sqrt(2.0) / 3.0)
COS_A, SIN_A = math.cos(AZIMUTH), math.sin(AZIMUTH)
COS_P, SIN_P = math.cos(PITCH), math.sin(PITCH)

# Brick proportions (real LEGO brick: H/W = 1.2, stud D = 0.60, stud H = 0.21)
BRICK_H = 1.12
STUD_R = 0.30
STUD_H = 0.22

# Projected basis vectors per unit voxel (screen y points DOWN)
# +x: left-to-right across front (down-right at exact 3:1)
# +y: back-to-front toward viewer (down-left at exact 3:2)
# +z: bottom-to-top (straight up)
VX_X = COS_A
VX_Y = SIN_A * SIN_P
VY_X = -SIN_A
VY_Y = COS_A * SIN_P
VZ_Y = -COS_P * BRICK_H

# ---------------------------------------------------------------------------
# Letter Bitmaps (7x9 bold buildable font + 5x7 compact font)
# ---------------------------------------------------------------------------

FONT_7X9 = {
    "K": [
        "##...##",
        "##..##.",
        "##.##..",
        "####...",
        "###....",
        "####...",
        "##.##..",
        "##..##.",
        "##...##",
    ],
    "T": [
        "#######",
        "#######",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
    ],
    "H": [
        "##...##",
        "##...##",
        "##...##",
        "#######",
        "#######",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
    ],
    "A": [
        "..###..",
        ".#####.",
        "##...##",
        "##...##",
        "#######",
        "#######",
        "##...##",
        "##...##",
        "##...##",
    ],
    "B": [
        "######.",
        "#######",
        "##...##",
        "######.",
        "######.",
        "##...##",
        "##...##",
        "#######",
        "######.",
    ],
    "C": [
        ".#####.",
        "#######",
        "##...##",
        "##.....",
        "##.....",
        "##.....",
        "##...##",
        "#######",
        ".#####.",
    ],
    "D": [
        "#####..",
        "######.",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "######.",
        "#####..",
    ],
    "E": [
        "#######",
        "#######",
        "##.....",
        "######.",
        "######.",
        "##.....",
        "##.....",
        "#######",
        "#######",
    ],
    "F": [
        "#######",
        "#######",
        "##.....",
        "######.",
        "######.",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
    ],
    "I": [
        ".#####.",
        ".#####.",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
        "..###..",
        ".#####.",
        ".#####.",
    ],
    "L": [
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
        "#######",
        "#######",
    ],
    "M": [
        "##...##",
        "###.###",
        "#######",
        "##.#.##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
    ],
    "N": [
        "##...##",
        "###..##",
        "####.##",
        "##.####",
        "##..###",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
    ],
    "O": [
        ".#####.",
        "#######",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "#######",
        ".#####.",
    ],
    "P": [
        "######.",
        "#######",
        "##...##",
        "#######",
        "######.",
        "##.....",
        "##.....",
        "##.....",
        "##.....",
    ],
    "R": [
        "######.",
        "#######",
        "##...##",
        "#######",
        "######.",
        "##.##..",
        "##..##.",
        "##...##",
        "##...##",
    ],
    "S": [
        ".#####.",
        "#######",
        "##...##",
        ".####..",
        "..####.",
        "....###",
        "##...##",
        "#######",
        ".#####.",
    ],
    "U": [
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "##...##",
        "#######",
        ".#####.",
    ],
    "2": [
        ".#####.",
        "#######",
        "##...##",
        "....###",
        "..####.",
        ".####..",
        "####...",
        "#######",
        "#######",
    ],
    " ": [
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
        "...",
    ],
}

FONT_5X7 = {
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "2": [".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"],
    " ": ["...", "...", "...", "...", "...", "...", "..."],
}


def parse_layers(layers):
    """Parse a bottom-to-top list of layer strings into a sorted list of (x, y, z)."""
    voxels = []
    for z, layer in enumerate(layers):
        rows = [r for r in layer.strip("\n").splitlines() if r.strip()]
        for y, row in enumerate(rows):
            s = row.strip()
            for x, ch in enumerate(s):
                if ch not in (".", " "):
                    voxels.append((x, y, z))
    return voxels


def build_text_model(text, font="7x9", depth=2, gap=2, base_pad=(2, 2, 3)):
    """Build standing brick letters from a pixel bitmap on a studded brick base plate.

    base_pad = (side_margin, back_margin, front_margin).
    """
    glyphs = FONT_7X9 if font == "7x9" else FONT_5X7
    text = text.upper()
    side_m, back_m, front_m = base_pad

    cur_x = side_m
    letter_voxels = []
    for idx, ch in enumerate(text):
        bm = glyphs.get(ch, glyphs.get(" "))
        gh = len(bm)
        gw = len(bm[0])
        for row_i, row in enumerate(bm):
            z = 1 + (gh - 1 - row_i)
            for col_i, c in enumerate(row):
                if c != ".":
                    for dy in range(depth):
                        letter_voxels.append((cur_x + col_i, back_m + dy, z))
        cur_x += gw + (gap if idx + 1 < len(text) else 0)

    total_x = cur_x + side_m
    total_y = back_m + depth + front_m

    voxels = []
    # Studded brick base plate (z = 0)
    for y in range(total_y):
        for x in range(total_x):
            voxels.append((x, y, 0))
    voxels.extend(letter_voxels)
    return voxels


# ---------------------------------------------------------------------------
# Compact Macintosh Model (128K / Classic + angled keyboard + boxy mouse)
# Layers from z = 0 (bottom) to z = 14 (top).
# X: 0..15 (Mac: 0..11, Mouse: 13..15)
# Y: 0..16 (Mac: 0..10, gap: 11..12, Keyboard: 13..16)
# ---------------------------------------------------------------------------

def _make_mac_layers():
    W, D = 16, 17
    layers = []

    def blank():
        return [["."] * W for _ in range(D)]

    def fill(g, x0, x1, y0, y1, ch="#"):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                g[y][x] = ch

    # z = 0: Recessed Mac foot + keyboard base + Apple M0100 mouse base
    g = blank()
    fill(g, 1, 10, 1, 9)       # Recessed Mac chin/foot
    fill(g, 0, 11, 13, 16)     # Compact keyboard base (12x4)
    fill(g, 13, 15, 13, 16)    # Classic boxy mouse base (3x4)
    layers.append(g)

    # z = 1: Recessed Mac foot + slanted keyboard rear key rows + mouse palm hump
    g = blank()
    fill(g, 1, 10, 1, 9)       # Recessed Mac chin/foot
    fill(g, 0, 11, 13, 14)     # Slanted keyboard upper key rows
    fill(g, 13, 15, 13, 14)    # Mouse rear body (front button stepped lower!)
    layers.append(g)

    # z = 2: Lower Mac chin overhanging the recessed foot
    g = blank()
    fill(g, 0, 11, 0, 10)
    layers.append(g)

    # z = 3: Lower front bezel with recessed Apple logo badge on front-left
    g = blank()
    fill(g, 0, 11, 0, 10)
    g[10][1] = "."             # Crisp 1-brick recessed Mac logo square on front-left
    layers.append(g)

    # z = 4: 3.5" Sony floppy drive slot (front-right, 1 brick deep so fully visible!)
    g = blank()
    fill(g, 0, 11, 0, 10)
    fill(g, 6, 9, 10, 10, ".") # 4-brick wide floppy drive slot (1 brick deep, crisp shadow!)
    layers.append(g)

    # z = 5: Solid bezel divider between floppy slot and CRT screen
    g = blank()
    fill(g, 0, 11, 0, 10)
    layers.append(g)

    # z = 6..11: Iconic recessed 4:3 CRT screen (8 wide x 6 tall, 2 bricks deep)
    for z in range(6, 12):
        g = blank()
        fill(g, 0, 11, 0, 10)
        fill(g, 2, 9, 9, 10, ".")  # Deep 2-brick recessed CRT cavity
        # Side cooling vent slot on upper side panels (z = 10..11)
        if z in (10, 11):
            fill(g, 11, 11, 2, 6, ".")
            fill(g, 0, 0, 2, 6, ".")
        layers.append(g)

    # z = 12: Upper bezel above CRT, rear starts sloping inward
    g = blank()
    fill(g, 0, 11, 1, 10)
    layers.append(g)

    # z = 13: Sloped top shell with subtle recessed rear carry-handle pocket
    g = blank()
    fill(g, 0, 11, 2, 10)
    fill(g, 3, 8, 2, 3, ".")   # Recessed top carry handle slot
    layers.append(g)

    # z = 14: Crown deck (beveled inward for classic Compact Mac silhouette)
    g = blank()
    fill(g, 0, 11, 3, 9)
    layers.append(g)

    return ["\n".join("".join(row) for row in g) for g in layers]


MAC_LAYERS = _make_mac_layers()


# ---------------------------------------------------------------------------
# Lighthouse on a Rock with Waves
# Layers from z = 0 (sea base) to z = 22 (spire finial).
# Sculpted rolling sea waves with trough + craggy rock cliff + tiny keeper's
# cottage + tapering octagonal tower + flared gallery deck + 3-brick open
# glass lantern room + cupola dome + slender spire.
# ---------------------------------------------------------------------------

LIGHTHOUSE_LAYERS = [
    # z = 0: Sculpted organic ocean base with wavy shoreline
    """
    .....##########.....
    ...##############...
    ..################..
    .##################.
    .##################.
    ####################
    ####################
    ####################
    ####################
    ####################
    ####################
    ####################
    ####################
    .##################.
    .##################.
    ..################..
    ...##############...
    .....##########.....
    ....................
    ....................
    """,
    # z = 1: Distinct rolling wave ridges separated by a water trough from the rock
    """
    ....................
    ....................
    .......######.......
    .....##########.....
    ....############....
    ...##############...
    ...##############...
    ..###############...
    ..###############...
    ..###############...
    ...#############....
    ....###########.....
    .....#########....#.
    ..##.............##.
    .###............###.
    .####...#####..###..
    ...#####....#####...
    ......########......
    ....................
    ....................
    """,
    # z = 2: Breaking wave whitecaps curling along front sea + craggy lower cliff
    """
    ....................
    ....................
    ....................
    ......########......
    .....##########.....
    ....############....
    ...#############....
    ...#############....
    ...#############....
    ...############.....
    ....###########.....
    .....#########......
    .......######.......
    ....................
    ..##.............##.
    ..###...........##..
    ........####........
    ....................
    ....................
    ....................
    """,
    # z = 3: Craggy stepped coastal rock outcrop
    """
    ....................
    ....................
    ....................
    .......######.......
    ......#########.....
    .....###########....
    ....############....
    ....############....
    ....############....
    .....##########.....
    ......########......
    .......######.......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 4: Upper rocky plateau + lower front-left ledge for keeper's cottage
    """
    ....................
    ....................
    ....................
    ........#####.......
    .......########.....
    ......##########....
    ....############....
    ...#############....
    ...#############....
    ....###########.....
    .....#########......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 5: Lighthouse lower 7x7 octagonal base (center x=10, y=7) + keeper's cottage
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    ...###.#######......
    ...###.#######......
    ...###.#######......
    ...###..#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 6: Lower tower with recessed front doorway + cottage walls with doorway
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    ...###.#######......
    ...###.#######......
    ...###.#######......
    ...#.#..#####.......
    .........#.#........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 7: Lower tower doorway arch + cottage upper walls
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    ...###.#######......
    ...###.#######......
    ...###.#######......
    ...###..#####.......
    .........#.#........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 8: Lower tower + cottage pitched roof ridge
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    ....##.#######......
    ....##.#######......
    ....##.#######......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 9: Lower tower top course + cottage tiny chimney
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    ....#..#######......
    .......#######......
    .......#######......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 10: Lighthouse tapers cleanly to 5x5 octagon (x=8..12, y=5..9)
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    ........#####.......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 11: Mid tower 5x5 octagon
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    ........#####.......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 12: Mid tower with small recessed lookout window on front & right
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    ........####........
    ........#####.......
    .........#.#........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 13: Upper tower 5x5 octagon
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    ........#####.......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 14: Upper tower neck right below gallery deck
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    ........#####.......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 15: Bold flared 7x7 octagonal gallery deck / balcony
    """
    ....................
    ....................
    ....................
    ....................
    .........###........
    ........#####.......
    .......#######......
    .......#######......
    .......#######......
    .......#######......
    ........#####.......
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 16: Open glass lantern room (4 thin corner pillars + slender central lamp)
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ........#...#.......
    ....................
    ..........#.........
    ....................
    ........#...#.......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 17: Open glass lantern room middle level
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ........#...#.......
    ....................
    ..........#.........
    ....................
    ........#...#.......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 18: Open glass lantern room upper level
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ........#...#.......
    ....................
    ..........#.........
    ....................
    ........#...#.......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 19: Cupola eaves capping the lantern room (5x5 full square/octagon)
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ........#####.......
    ........#####.......
    ........#####.......
    ........#####.......
    ........#####.......
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 20: Stepped cupola dome (3x3)
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    .........###........
    .........###........
    .........###........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 21: Tall slender lightning-rod spire lower
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ..........#.........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
    # z = 22: Tall slender lightning-rod spire finial
    """
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ..........#.........
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    ....................
    """,
]


def load_model(name):
    """Return (voxels_list, model_kind) for the given model specifier."""
    key = name.strip().lower()
    if key == "kthk":
        return build_text_model("KTHK", font="7x9", depth=2, gap=2, base_pad=(2, 2, 3)), "text"
    if key in ("mac", "macintosh"):
        return parse_layers(MAC_LAYERS), "mac"
    if key == "lighthouse":
        return parse_layers(LIGHTHOUSE_LAYERS), "lighthouse"
    if key == "2":
        return build_text_model("2", font="7x9", depth=2, gap=2, base_pad=(3, 2, 3)), "text"
    if key.startswith("text:"):
        raw = name[5:]
        return build_text_model(raw or "KTHK", font="7x9", depth=2, gap=2, base_pad=(2, 2, 3)), "text"
    if key.startswith("text5:"):
        raw = name[6:]
        return build_text_model(raw or "KTHK", font="5x7", depth=2, gap=2, base_pad=(2, 2, 3)), "text"
    raise ValueError(f"Unknown model '{name}'. Choose: kthk, mac, lighthouse, 2, or text:WORD")


# ---------------------------------------------------------------------------
# Running-Bond Multi-Stud Brick Decomposer & Deterministic Assembly Order
# ---------------------------------------------------------------------------

def decompose_bricks(voxels, model_kind="general"):
    """Group voxels per layer into staggered running-bond multi-stud bricks.

    Returns:
      brick_id_map: dict[(x, y, z)] -> brick_id (0..B-1)
      bricks: list[list[(x, y, z)]] in deterministic assembly order
    """
    by_z = {}
    for v in voxels:
        by_z.setdefault(v[2], set()).add(v)

    raw_bricks = []
    even_shapes = [(3, 2), (2, 2), (4, 1), (3, 1), (2, 1), (1, 3), (1, 2), (1, 1)]
    odd_shapes = [(2, 3), (2, 2), (1, 4), (1, 3), (1, 2), (3, 1), (2, 1), (1, 1)]

    for z in sorted(by_z):
        rem = set(by_z[z])
        shapes = even_shapes if (z % 2 == 0) else odd_shapes
        ordered = sorted(rem, key=lambda p: (p[1], p[0]))
        if z % 2 == 1:
            ordered = sorted(rem, key=lambda p: (p[1], (p[0] + 1) % 2, p[0]))

        for (x, y, _) in ordered:
            if (x, y, z) not in rem:
                continue
            placed = None
            for dx, dy in shapes:
                ok = True
                cells = []
                for iy in range(dy):
                    for ix in range(dx):
                        c = (x + ix, y + iy, z)
                        if c not in rem:
                            ok = False
                            break
                        cells.append(c)
                    if not ok:
                        break
                if ok:
                    placed = cells
                    break
            for c in placed:
                rem.remove(c)
            raw_bricks.append(placed)

    # Deterministic assembly order:
    # For standing text on a baseplate: assemble z=0 baseplate left-to-right first,
    # then each standing letter (connected component in z>=1) left-to-right, bottom-to-top.
    if model_kind == "text":
        upper = {v for v in voxels if v[2] >= 1}
        comp_id = {}
        comp_min_x = {}
        cid = 0
        for v in sorted(upper):
            if v in comp_id:
                continue
            stack = [v]
            comp_id[v] = cid
            min_x = v[0]
            while stack:
                cx, cy, cz = stack.pop()
                if cx < min_x:
                    min_x = cx
                for dx, dy, dz in ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)):
                    nb = (cx + dx, cy + dy, cz + dz)
                    if nb in upper and nb not in comp_id:
                        comp_id[nb] = cid
                        stack.append(nb)
            comp_min_x[cid] = min_x
            cid += 1

        def brick_sort_key(cells):
            z0 = cells[0][2]
            avg_x = sum(c[0] for c in cells) / len(cells)
            avg_y = sum(c[1] for c in cells) / len(cells)
            if z0 == 0:
                return (0, 0, 0, avg_x, avg_y)
            c = comp_id[cells[0]]
            return (1, comp_min_x[c], z0, avg_x, avg_y)
    else:
        def brick_sort_key(cells):
            z0 = cells[0][2]
            avg_x = sum(c[0] for c in cells) / len(cells)
            avg_y = sum(c[1] for c in cells) / len(cells)
            return (z0, avg_x + avg_y, avg_x, avg_y)

    bricks = sorted(raw_bricks, key=brick_sort_key)
    brick_id_map = {}
    for bid, cells in enumerate(bricks):
        for c in cells:
            brick_id_map[c] = bid
    return brick_id_map, bricks


# ---------------------------------------------------------------------------
# Light Parsing, Studio 3-Tone Model, Hemispherical Cavity AO & Local Shadows
# ---------------------------------------------------------------------------

def parse_light(spec):
    """Parse --light parameter into a normalized 3D light vector (lx, ly, lz) pointing TO light."""
    presets = {
        "top-left": (-0.36, 0.56, 0.745),
        "left": (-0.48, 0.50, 0.721),
        "top-right": (0.58, -0.32, 0.748),
        "right": (0.64, -0.22, 0.736),
        "front": (0.12, 0.68, 0.723),
        "high": (-0.24, 0.40, 0.884),
        "low": (-0.42, 0.68, 0.600),
    }
    s = spec.strip().lower()
    if s in presets:
        lx, ly, lz = presets[s]
    elif "," in s:
        parts = [float(p) for p in s.split(",")]
        if len(parts) == 2:
            az_d, el_d = parts
            az = math.radians(az_d)
            el = math.radians(max(10.0, min(85.0, el_d)))
            lx = math.sin(az) * math.cos(el)
            ly = math.cos(az) * math.cos(el)
            lz = math.sin(el)
        elif len(parts) == 3:
            lx, ly, lz = parts
            if lz < 0.15:
                lz = 0.15
        else:
            raise ValueError(f"Invalid --light '{spec}'")
    else:
        az = math.radians(float(s))
        el = math.radians(50.0)
        lx = math.sin(az) * math.cos(el)
        ly = math.cos(az) * math.cos(el)
        lz = math.sin(el)

    n = math.sqrt(lx * lx + ly * ly + lz * lz)
    return (lx / n, ly / n, lz / n)


def face_base_tone(normal, light, ground):
    """Compute crisp 3-tone studio grayscale level (0..255) for a brick face normal.

    Default top-left light produces ~245 (top) / ~205 (front) / ~134 (right) on white ground,
    and ~248 / ~213 / ~148 on black ground for dramatic, calm, sculptural readability.
    """
    nx, ny, nz = normal
    lx, ly, lz = light
    ndotl = nx * lx + ny * ly + nz * lz
    sky = 0.5 + 0.5 * nz
    direct = max(0.0, ndotl)
    wrap = max(0.0, (ndotl + 0.48) / 1.48)

    if ground == "black":
        val = 118.0 + 54.0 * sky + 60.0 * wrap + 38.0 * direct
    else:
        val = 102.0 + 60.0 * sky + 66.0 * wrap + 38.0 * direct

    return max(98.0, min(250.0, val))


# Precompute 12 well-distributed local hemisphere ray directions per face normal
def _build_hemi_rays(normal):
    nx, ny, nz = normal
    # Build orthonormal tangent frame (T, B, N)
    if abs(nz) < 0.9:
        tx, ty, tz = -ny, nx, 0.0
    else:
        tx, ty, tz = 1.0, 0.0, 0.0
    tn = math.sqrt(tx * tx + ty * ty + tz * tz)
    tx, ty, tz = tx / tn, ty / tn, tz / tn
    bx = ny * tz - nz * ty
    by = nz * tx - nx * tz
    bz = nx * ty - ny * tx

    rays = []
    # 8 grazing/mid hemisphere rays + 4 steeper rays (12 total)
    ring_specs = (
        (0.28, 8, 0.0),    # shallow grazing ring (catches wide recessed cavities like Mac CRT!)
        (0.76, 4, 0.39),   # steeper ring (catches overhangs & ledges!)
    )
    for cos_t, count, phi0 in ring_specs:
        sin_t = math.sqrt(1.0 - cos_t * cos_t)
        for k in range(count):
            phi = phi0 + 2.0 * math.pi * k / count
            cu, cv = math.cos(phi) * sin_t, math.sin(phi) * sin_t
            dx = nx * cos_t + tx * cu + bx * cv
            dy = ny * cos_t + ty * cu + by * cv
            dz = nz * cos_t + tz * cu + bz * cv
            rays.append((dx, dy, dz))
    return tuple(rays)


_HEMI_RAYS = {
    "top": _build_hemi_rays((0.0, 0.0, 1.0)),
    "front": _build_hemi_rays((0.0, 1.0, 0.0)),
    "right": _build_hemi_rays((1.0, 0.0, 0.0)),
}
_FACE_NORMALS = {
    "top": (0.0, 0.0, 1.0),
    "front": (0.0, 1.0, 0.0),
    "right": (1.0, 0.0, 0.0),
}


def make_ao_evaluator(occ_set, light):
    """Create a memoized corner AO + local cavity/directional shadow evaluator.

    Ray radius is strictly bounded to 4.5 voxels so shading stays local, fast,
    and rock-solid during brick-by-brick assembly animations.
    """
    lx, ly, lz = light
    hemi_cache = {}
    floor_val = math.floor

    def eval_vertex_hemi_and_shadow(vx, vy, vz, face):
        key = (vx, vy, vz, face)
        cached = hemi_cache.get(key)
        if cached is not None:
            return cached

        nx, ny, nz = _FACE_NORMALS[face]
        # Offset origin slightly outside the face plane along N
        ox = vx + 0.14 * nx
        oy = vy + 0.14 * ny
        oz = vz + 0.14 * nz

        # 1. Local hemispherical cavity occlusion
        # Front faces (+y) scan up to 5.5 voxels to richly shade deep front recesses
        # (Mac CRT screen, floppy slot, lighthouse lantern); top/right stay tightly
        # localized (<= 1.6 voxels) so neighboring elements never cross-flicker.
        occ_sum = 0.0
        if face == "front":
            steps = (0.75, 1.5, 2.35, 3.3, 4.35, 5.45)
            for dx, dy, dz in _HEMI_RAYS[face]:
                for step in steps:
                    ix = floor_val(ox + dx * step)
                    iy = floor_val(oy + dy * step)
                    iz = floor_val(oz + dz * step)
                    if (ix, iy, iz) in occ_set:
                        occ_sum += 1.0 / (0.50 + 0.32 * step)
                        break
            hemi = min(1.0, occ_sum / 5.4)
            # Local directional shadow cast by bezels/overhangs (radius <= 5.5 voxels)
            sh = 0.0
            if (nx * lx + ny * ly + nz * lz) > 0.05:
                for step in (0.65, 1.25, 1.9, 2.6, 3.35, 4.2, 5.1):
                    ix = floor_val(ox + lx * step)
                    iy = floor_val(oy + ly * step)
                    iz = floor_val(oz + lz * step)
                    if (ix, iy, iz) in occ_set:
                        sh = 1.0 - 0.09 * step
                        break
            val = hemi * 72.0 + sh * 40.0
        else:
            steps = (0.65, 1.35)
            for dx, dy, dz in _HEMI_RAYS[face]:
                for step in steps:
                    ix = floor_val(ox + dx * step)
                    iy = floor_val(oy + dy * step)
                    iz = floor_val(oz + dz * step)
                    if (ix, iy, iz) in occ_set:
                        occ_sum += 1.0 / (0.60 + 0.50 * step)
                        break
            hemi = min(1.0, occ_sum / 5.5)
            sh = 0.0
            if (nx * lx + ny * ly + nz * lz) > 0.05:
                for step in (0.65, 1.25):
                    ix = floor_val(ox + lx * step)
                    iy = floor_val(oy + ly * step)
                    iz = floor_val(oz + lz * step)
                    if (ix, iy, iz) in occ_set:
                        sh = 1.0 - 0.18 * step
                        break
            val = hemi * 46.0 + sh * 26.0

        hemi_cache[key] = val
        return val

    def eval_face_corners(v, face):
        x, y, z = v
        if face == "top":
            # corners: (0,0), (1,0), (0,1), (1,1) on z+1 plane
            pts = ((x, y, z + 1, -1, -1), (x + 1, y, z + 1, 1, -1),
                   (x, y + 1, z + 1, -1, 1), (x + 1, y + 1, z + 1, 1, 1))
            out = []
            for vx, vy, vz, du, dv in pts:
                s1 = 1 if (x + du, y, z + 1) in occ_set else 0
                s2 = 1 if (x, y + dv, z + 1) in occ_set else 0
                dg = 1 if (x + du, y + dv, z + 1) in occ_set else 0
                ao1 = 3 if (s1 and s2) else (s1 + s2 + dg)
                out.append(ao1 * 12.0 + eval_vertex_hemi_and_shadow(vx, vy, vz, "top"))
            return out

        if face == "front":
            # +y face: (0,0)=bot-left, (1,0)=bot-right, (0,1)=top-left, (1,1)=top-right
            pts = ((x, y + 1, z, -1, -1), (x + 1, y + 1, z, 1, -1),
                   (x, y + 1, z + 1, -1, 1), (x + 1, y + 1, z + 1, 1, 1))
            out = []
            for vx, vy, vz, du, dv in pts:
                s1 = 1 if (x + du, y + 1, z) in occ_set else 0
                s2 = 1 if (x, y + 1, z + dv) in occ_set else 0
                dg = 1 if (x + du, y + 1, z + dv) in occ_set else 0
                ao1 = 3 if (s1 and s2) else (s1 + s2 + dg)
                out.append(ao1 * 13.0 + eval_vertex_hemi_and_shadow(vx, vy, vz, "front"))
            return out

        # face == "right": +x face: (0,0)=bot-back, (1,0)=bot-front, (0,1)=top-back, (1,1)=top-front
        pts = ((x + 1, y, z, -1, -1), (x + 1, y + 1, z, 1, -1),
               (x + 1, y, z + 1, -1, 1), (x + 1, y + 1, z + 1, 1, 1))
        out = []
        for vx, vy, vz, du, dv in pts:
            s1 = 1 if (x + 1, y + du, z) in occ_set else 0
            s2 = 1 if (x + 1, y, z + dv) in occ_set else 0
            dg = 1 if (x + 1, y + du, z + dv) in occ_set else 0
            ao1 = 3 if (s1 and s2) else (s1 + s2 + dg)
            out.append(ao1 * 12.0 + eval_vertex_hemi_and_shadow(vx, vy, vz, "right"))
        return out

    return eval_face_corners


# ---------------------------------------------------------------------------
# Camera Framing (Fixed from Complete Model!)
# ---------------------------------------------------------------------------

def compute_camera(voxels, scale_arg=1.0):
    """Compute (S, ox, oy) in 1x pixel coordinates centered in 1072x756."""
    tu_min, tu_max = 1e9, -1e9
    tv_min, tv_max = 1e9, -1e9
    for x, y, z in voxels:
        for dx, dy, dz in (
            (0, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 0),
            (0, 1, 1 + STUD_H), (1, 0, 1 + STUD_H),
            (0, 0, 1 + STUD_H), (1, 1, 1 + STUD_H),
        ):
            px = (x + dx) * VX_X + (y + dy) * VY_X
            py = (x + dx) * VX_Y + (y + dy) * VY_Y + (z + dz) * VZ_Y
            if px < tu_min:
                tu_min = px
            if px > tu_max:
                tu_max = px
            if py < tv_min:
                tv_min = py
            if py > tv_max:
                tv_max = py

    span_w = max(1e-3, tu_max - tu_min)
    span_h = max(1e-3, tv_max - tv_min)

    # Balanced wall-art framing margins with breathing room for ground contact shadow
    usable_w = WIDTH * 0.86
    usable_h = HEIGHT * 0.84
    auto_s = min(usable_w / span_w, usable_h / span_h)

    if scale_arg > 4.0:
        S = float(scale_arg)
    else:
        S = auto_s * float(scale_arg)

    cx_mid = 0.5 * (tu_min + tu_max)
    cy_mid = 0.5 * (tv_min + tv_max)
    ox = WIDTH * 0.5 - cx_mid * S
    oy = HEIGHT * 0.490 - cy_mid * S
    return S, ox, oy


# ---------------------------------------------------------------------------
# Soft Contact Shadow on Ground (White Ground)
# ---------------------------------------------------------------------------

def render_ground_shadow(buf2x, landed_voxels, S2, ox2, oy2, light):
    """Render a smooth, velvety directional contact shadow on z = 0 onto buf2x."""
    if not landed_voxels:
        return

    # Ground-contacting bricks (z == 0) plus overhanging lower chin bricks (z in 1..2 with air below)
    near_ground = [
        v for v in landed_voxels
        if v[2] == 0 or (v[2] <= 2 and (v[0], v[1], 0) not in landed_voxels)
    ]
    if not near_ground:
        return

    lx, ly, lz = light
    inv_lz = 1.0 / max(lz, 0.55)
    # Directional offset on ground plane (shifts gently away from light)
    sh_dx = -lx * inv_lz * 0.58
    sh_dy = -ly * inv_lz * 0.58

    xs = [v[0] for v in near_ground]
    ys = [v[1] for v in near_ground]
    pad = 3
    gx0 = min(xs) - pad
    gy0 = min(ys) - pad
    gx1 = max(xs) + 1 + pad
    gy1 = max(ys) + 1 + pad

    sub = 6
    gw = (gx1 - gx0) * sub
    gh = (gy1 - gy0) * sub
    grid_core = [0.0] * (gw * gh)
    grid_soft = [0.0] * (gw * gh)

    for x, y, z in near_ground:
        w_core = 1.0 if z == 0 else (0.55 if z == 1 else 0.25)
        # Tight ambient contact directly around base (z=0), plus directional cast
        if z == 0:
            ax0 = max(0, int((x - 0.18 - gx0) * sub))
            ax1 = min(gw, int((x + 1.18 - gx0) * sub + 0.999))
            ay0 = max(0, int((y - 0.18 - gy0) * sub))
            ay1 = min(gh, int((y + 1.18 - gy0) * sub + 0.999))
            for iy in range(ay0, ay1):
                ro = iy * gw
                for ix in range(ax0, ax1):
                    grid_core[ro + ix] = 1.0

        shift_x = sh_dx * (z + 0.85)
        shift_y = sh_dy * (z + 0.85)
        sx0 = max(0, int((x + shift_x - gx0) * sub))
        sx1 = min(gw, int((x + 1.0 + shift_x - gx0) * sub + 0.999))
        sy0 = max(0, int((y + shift_y - gy0) * sub))
        sy1 = min(gh, int((y + 1.0 + shift_y - gy0) * sub + 0.999))
        for iy in range(sy0, sy1):
            ro = iy * gw
            for ix in range(sx0, sx1):
                if w_core > grid_soft[ro + ix]:
                    grid_soft[ro + ix] = w_core

    def box_blur(src, w, h, rad):
        tmp = [0.0] * (w * h)
        inv = 1.0 / (2 * rad + 1)
        for y in range(h):
            off = y * w
            acc = 0.0
            for dx in range(-rad, rad + 1):
                cx = 0 if dx < 0 else (w - 1 if dx >= w else dx)
                acc += src[off + cx]
            tmp[off] = acc * inv
            for x in range(1, w):
                xo = x - rad - 1
                xn = x + rad
                acc -= src[off + (0 if xo < 0 else xo)]
                acc += src[off + (w - 1 if xn >= w else xn)]
                tmp[off + x] = acc * inv
        dst = [0.0] * (w * h)
        for x in range(w):
            acc = 0.0
            for dy in range(-rad, rad + 1):
                cy = 0 if dy < 0 else (h - 1 if dy >= h else dy)
                acc += tmp[cy * w + x]
            dst[x] = acc * inv
            for y in range(1, h):
                yo = y - rad - 1
                yn = y + rad
                acc -= tmp[(0 if yo < 0 else yo) * w + x]
                acc += tmp[(h - 1 if yn >= h else yn) * w + x]
                dst[y * w + x] = acc * inv
        return dst

    tight = box_blur(box_blur(grid_core, gw, gh, 2), gw, gh, 2)
    penumbra = box_blur(box_blur(box_blur(grid_soft, gw, gh, 3), gw, gh, 3), gw, gh, 3)

    shad_tbl = bytearray(gw * gh)
    for i in range(gw * gh):
        d = min(1.0, 0.58 * tight[i] + 0.62 * penumbra[i])
        if d < 0.02:
            shad_tbl[i] = 255
        else:
            d_eff = (d - 0.02) / 0.98
            val = int(255.0 - 134.0 * (d_eff ** 0.85))
            shad_tbl[i] = 118 if val < 118 else (255 if val > 255 else val)

    corners = ((gx0, gy0), (gx1, gy0), (gx1, gy1), (gx0, gy1))
    sc = [(ox2 + (cx * VX_X + cy * VY_X) * S2, oy2 + (cx * VX_Y + cy * VY_Y) * S2) for cx, cy in corners]
    py_min = max(0, int(min(p[1] for p in sc)))
    py_max = min(H2 - 1, int(max(p[1] for p in sc)) + 1)
    px_min = max(0, int(min(p[0] for p in sc)))
    px_max = min(W2 - 1, int(max(p[0] for p in sc)) + 1)

    det = (VX_X * VY_Y - VY_X * VX_Y) * S2
    inv_det = 1.0 / det
    dgx_dx = VY_Y * inv_det * sub
    dgy_dx = -VX_Y * inv_det * sub

    base_dx = px_min + 0.5 - ox2
    for py in range(py_min, py_max + 1):
        dy = py + 0.5 - oy2
        u0 = (VY_Y * base_dx - VY_X * dy) * inv_det * sub - gx0 * sub
        v0 = (-VX_Y * base_dx + VX_X * dy) * inv_det * sub - gy0 * sub
        t_lo = 0.0
        t_hi = float(px_max - px_min)
        for p0, dp, limit in ((u0, dgx_dx, gw - 1e-4), (v0, dgy_dx, gh - 1e-4)):
            if abs(dp) < 1e-9:
                if p0 < 0.0 or p0 >= limit:
                    t_hi = -1.0
                    break
            elif dp > 0.0:
                t_lo = max(t_lo, -p0 / dp)
                t_hi = min(t_hi, (limit - p0) / dp)
            else:
                t_lo = max(t_lo, (limit - p0) / dp)
                t_hi = min(t_hi, -p0 / dp)
        ix0 = int(math.ceil(t_lo))
        ix1 = int(math.floor(t_hi))
        if ix0 > ix1:
            continue

        row_off = py * W2 + px_min
        u = u0 + ix0 * dgx_dx
        v = v0 + ix0 * dgy_dx
        for t in range(ix0, ix1 + 1):
            val = shad_tbl[int(v) * gw + int(u)]
            if val < 255:
                buf2x[row_off + t] = val
            u += dgx_dx
            v += dgy_dx


# ---------------------------------------------------------------------------
# Fast 2x Parallelogram & Stud Rasterizers + 1x Crisp Edge Buffer
# ---------------------------------------------------------------------------

_SOLID_BYTES = [bytes([c]) * 512 for c in range(256)]


def fill_parallelogram_2x(buf2x, x0, y0, e1x, e1y, e2x, e2y, g00, g10, g01, g11, min_gray):
    """Rasterize a bilinear-shaded parallelogram onto buf2x (W2 x H2)."""
    p0x, p0y = x0, y0
    p1x, p1y = x0 + e1x, y0 + e1y
    p2x, p2y = x0 + e1x + e2x, y0 + e1y + e2y
    p3x, p3y = x0 + e2x, y0 + e2y

    ymin = max(0, int(math.floor(min(p0y, p1y, p2y, p3y))))
    ymax = min(H2 - 1, int(math.ceil(max(p0y, p1y, p2y, p3y))))
    if ymin > ymax:
        return

    det = e1x * e2y - e1y * e2x
    if abs(det) < 1e-9:
        return
    inv_det = 1.0 / det

    # Clamp corner values cleanly
    g00 = min_gray if g00 < min_gray else (252.0 if g00 > 252.0 else g00)
    g10 = min_gray if g10 < min_gray else (252.0 if g10 > 252.0 else g10)
    g01 = min_gray if g01 < min_gray else (252.0 if g01 > 252.0 else g01)
    g11 = min_gray if g11 < min_gray else (252.0 if g11 > 252.0 else g11)

    gmin = min(g00, g10, g01, g11)
    gmax = max(g00, g10, g01, g11)
    is_flat = (gmax - gmin) < 1.2
    flat_c = int(round(0.25 * (g00 + g10 + g01 + g11))) if is_flat else 0
    flat_row = _SOLID_BYTES[flat_c] if is_flat else None

    edges = ((p0x, p0y, p1x, p1y), (p1x, p1y, p2x, p2y), (p2x, p2y, p3x, p3y), (p3x, p3y, p0x, p0y))
    ga = g10 - g00
    gb = g01 - g00
    gc = g00 - g10 - g01 + g11

    du_dx = e2y * inv_det
    dv_dx = -e1y * inv_det
    lo_int = int(min_gray)

    for py in range(ymin, ymax + 1):
        sy = py + 0.5
        xl = 1e9
        xr = -1e9
        for ax, ay, bx, by in edges:
            if (ay <= sy < by) or (by <= sy < ay):
                t = (sy - ay) / (by - ay)
                ix = ax + t * (bx - ax)
                if ix < xl:
                    xl = ix
                if ix > xr:
                    xr = ix
        if xl > xr:
            continue
        ix0 = max(0, int(math.floor(xl)))
        ix1 = min(W2, int(math.floor(xr)) + 1)
        span = ix1 - ix0
        if span <= 0:
            continue
        off = py * W2 + ix0
        if is_flat:
            buf2x[off:off + span] = flat_row[:span] if span <= 512 else bytes([flat_c]) * span
        else:
            dx_l = ix0 + 0.5 - x0
            dy_l = sy - y0
            ul = (dx_l * e2y - dy_l * e2x) * inv_det
            vl = (-dx_l * e1y + dy_l * e1x) * inv_det
            ul = 0.0 if ul < 0.0 else (1.0 if ul > 1.0 else ul)
            vl = 0.0 if vl < 0.0 else (1.0 if vl > 1.0 else vl)
            gl = g00 + ga * ul + gb * vl + gc * ul * vl

            if span == 1:
                c = int(gl + 0.5)
                buf2x[off] = lo_int if c < lo_int else (252 if c > 252 else c)
                continue

            ur = ul + (span - 1) * du_dx
            vr = vl + (span - 1) * dv_dx
            ur = 0.0 if ur < 0.0 else (1.0 if ur > 1.0 else ur)
            vr = 0.0 if vr < 0.0 else (1.0 if vr > 1.0 else vr)
            gr = g00 + ga * ur + gb * vr + gc * ur * vr

            if abs(gr - gl) < 1.0:
                c = int(0.5 * (gl + gr) + 0.5)
                c = lo_int if c < lo_int else (252 if c > 252 else c)
                buf2x[off:off + span] = _SOLID_BYTES[c][:span] if span <= 512 else bytes([c]) * span
            else:
                step = (gr - gl) / (span - 1)
                cur = gl + 0.5
                for i in range(span):
                    c = int(cur)
                    buf2x[off + i] = lo_int if c < lo_int else (252 if c > 252 else c)
                    cur += step


def draw_stud_2x(buf2x, cx, cy_bot, S2, top_tone, top_ao_center, light, ground,
                 top_x0, top_y0, e1x, e1y, e2x, e2y):
    """Render a round brick stud at 2x: cast shade on top face, shaded side wall, lit top ellipse."""
    rx = STUD_R * S2
    ry = STUD_R * SIN_P * S2
    sh_h = STUD_H * COS_P * S2
    cy_top = cy_bot - sh_h

    lx, ly, lz = light
    # 1. Stud's own soft cast shade on the brick top face (clamped inside top parallelogram!)
    inv_lz = 1.0 / max(lz, 0.55)
    sdx3 = -lx * inv_lz * STUD_H * 1.15
    sdy3 = -ly * inv_lz * STUD_H * 1.15
    sh_cx = cx + (sdx3 * VX_X + sdy3 * VY_X) * S2
    sh_cy = cy_bot + (sdx3 * VX_Y + sdy3 * VY_Y) * S2
    sh_rx = rx * 1.16
    sh_ry = ry * 1.16

    det = e1x * e2y - e1y * e2x
    inv_det = 1.0 / det if abs(det) > 1e-9 else 0.0
    inv_srx2 = 1.0 / max(1e-6, sh_rx * sh_rx)
    inv_sry2 = 1.0 / max(1e-6, sh_ry * sh_ry)

    sy0 = max(0, int(math.floor(sh_cy - sh_ry)))
    sy1 = min(H2 - 1, int(math.ceil(sh_cy + sh_ry)))
    sx0 = max(0, int(math.floor(sh_cx - sh_rx)))
    sx1 = min(W2 - 1, int(math.ceil(sh_cx + sh_rx)))

    sh_strength = 62.0 if ground == "white" else 52.0
    for py in range(sy0, sy1 + 1):
        dy = py + 0.5 - sh_cy
        dy2 = dy * dy * inv_sry2
        if dy2 >= 1.0:
            continue
        row_off = py * W2
        dty = py + 0.5 - top_y0
        for px in range(sx0, sx1 + 1):
            dx = px + 0.5 - sh_cx
            r2 = dx * dx * inv_srx2 + dy2
            if r2 >= 1.0:
                continue
            dtx = px + 0.5 - top_x0
            u = (dtx * e2y - dty * e2x) * inv_det
            v = (-dtx * e1y + dty * e1x) * inv_det
            if 0.01 <= u <= 0.99 and 0.01 <= v <= 0.99:
                fall = (1.0 - r2) ** 0.72
                dark = int(sh_strength * fall)
                nv = buf2x[row_off + px] - dark
                buf2x[row_off + px] = 88 if nv < 88 else nv

    # 2. Short cylindrical side wall with smooth horizontal Lambertian shading
    ix0 = max(0, int(math.floor(cx - rx)))
    ix1 = min(W2 - 1, int(math.ceil(cx + rx)))
    inv_rx = 1.0 / max(1e-6, rx)

    for px in range(ix0, ix1 + 1):
        nx = (px + 0.5 - cx) * inv_rx
        if nx <= -1.0 or nx >= 1.0:
            continue
        ny_cam = math.sqrt(1.0 - nx * nx)
        wnx = nx * COS_A + ny_cam * SIN_A
        wny = -nx * SIN_A + ny_cam * COS_A
        ndotl = wnx * lx + wny * ly
        wrap = max(0.0, (ndotl + 0.52) / 1.52)
        direct = max(0.0, ndotl)
        if ground == "black":
            col = 122.0 + 76.0 * wrap + 38.0 * direct - top_ao_center * 0.48
        else:
            col = 104.0 + 84.0 * wrap + 44.0 * direct - top_ao_center * 0.48
        c_int = max(76, min(246, int(col + 0.5)))

        y_off = ry * ny_cam
        yt = max(0, int(math.floor(cy_top + y_off)))
        yb = min(H2 - 1, int(math.ceil(cy_bot + y_off)))
        for py in range(yt, yb + 1):
            buf2x[py * W2 + px] = c_int

    # 3. Flat elliptical top of the stud (crisp bright highlight!)
    stud_top_col = max(118, min(253, int(top_tone + 7.0 - top_ao_center * 0.65 + 0.5)))
    inv_ry2 = 1.0 / max(1e-6, ry * ry)
    ty0 = max(0, int(math.floor(cy_top - ry)))
    ty1 = min(H2 - 1, int(math.ceil(cy_top + ry)))
    for py in range(ty0, ty1 + 1):
        dy = py + 0.5 - cy_top
        rem = 1.0 - dy * dy * inv_ry2
        if rem <= 0.0:
            continue
        dx_max = rx * math.sqrt(rem)
        lx0 = max(0, int(math.ceil(cx - dx_max - 0.5)))
        lx1 = min(W2, int(math.floor(cx + dx_max + 0.5)) + 1)
        span = lx1 - lx0
        if span > 0:
            off = py * W2 + lx0
            buf2x[off:off + span] = _SOLID_BYTES[stud_top_col][:span]


# --- 1x Crisp Edge / Hidden-Line Buffer Helpers ---

def clear_quad_1x(edge_buf, fg_mask, p0, p1, p2, p3):
    """Clear previously drawn hidden edges inside a 1x convex quad and mark fg_mask."""
    ymin = max(0, int(math.floor(min(p0[1], p1[1], p2[1], p3[1]))))
    ymax = min(HEIGHT - 1, int(math.ceil(max(p0[1], p1[1], p2[1], p3[1]))))
    if ymin > ymax:
        return
    edges = ((p0[0], p0[1], p1[0], p1[1]),
             (p1[0], p1[1], p2[0], p2[1]),
             (p2[0], p2[1], p3[0], p3[1]),
             (p3[0], p3[1], p0[0], p0[1]))
    z_bytes = _SOLID_BYTES[0]
    o_bytes = _SOLID_BYTES[1]
    for py in range(ymin, ymax + 1):
        sy = py + 0.5
        xl = 1e9
        xr = -1e9
        for ax, ay, bx, by in edges:
            if (ay <= sy < by) or (by <= sy < ay):
                t = (sy - ay) / (by - ay)
                ix = ax + t * (bx - ax)
                if ix < xl:
                    xl = ix
                if ix > xr:
                    xr = ix
        if xl > xr:
            continue
        ix0 = max(0, int(math.ceil(xl - 0.5)))
        ix1 = min(WIDTH, int(math.floor(xr + 0.5)) + 1)
        span = ix1 - ix0
        if span > 0:
            off = py * WIDTH + ix0
            edge_buf[off:off + span] = z_bytes[:span]
            fg_mask[off:off + span] = o_bytes[:span]


def draw_line_1x(edge_buf, p0, p1, val=1):
    """Canonicalized 1px Bresenham line so shared edges align to the exact same pixels."""
    x0 = int(round(p0[0]))
    y0 = int(round(p0[1]))
    x1 = int(round(p1[0]))
    y1 = int(round(p1[1]))
    if (x0, y0) > (x1, y1):
        x0, y0, x1, y1 = x1, y1, x0, y0

    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy

    while True:
        if 0 <= x0 < WIDTH and 0 <= y0 < HEIGHT:
            edge_buf[y0 * WIDTH + x0] = val
        if x0 == x1 and y0 == y1:
            break
        e2 = err << 1
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy


def draw_stud_edges_1x(edge_buf, fg_mask, cx, cy_bot, S1):
    """Clear hidden lines behind a 1x stud and draw crisp thin stud contours."""
    rx = STUD_R * S1
    ry = STUD_R * SIN_P * S1
    sh_h = STUD_H * COS_P * S1
    cy_top = cy_bot - sh_h

    ix0 = max(0, int(math.floor(cx - rx)))
    ix1 = min(WIDTH - 1, int(math.ceil(cx + rx)))
    inv_rx = 1.0 / max(1e-6, rx)
    for px in range(ix0, ix1 + 1):
        nx = (px + 0.5 - cx) * inv_rx
        if nx <= -1.0 or nx >= 1.0:
            continue
        dy_e = ry * math.sqrt(1.0 - nx * nx)
        yt = max(0, int(math.ceil(cy_top - dy_e - 0.5)))
        yb = min(HEIGHT - 1, int(math.floor(cy_bot + dy_e + 0.5)))
        for py in range(yt, yb + 1):
            idx = py * WIDTH + px
            edge_buf[idx] = 0
            fg_mask[idx] = 1

    if rx < 3.6:
        return

    steps = max(16, int(rx * 5.0))
    # Full crisp top ellipse
    prev = None
    for i in range(steps + 1):
        ang = 2.0 * math.pi * i / steps
        pt = (cx + rx * math.cos(ang), cy_top + ry * math.sin(ang))
        if prev is not None:
            draw_line_1x(edge_buf, prev, pt, 1)
        prev = pt

    # Front/lower half of base ellipse
    half_steps = steps // 2
    prev = None
    for i in range(half_steps + 1):
        ang = math.pi * i / half_steps
        pt = (cx + rx * math.cos(ang), cy_bot + ry * math.sin(ang))
        if prev is not None:
            draw_line_1x(edge_buf, prev, pt, 1)
        prev = pt

    # Vertical side tangents
    draw_line_1x(edge_buf, (cx - rx, cy_top), (cx - rx, cy_bot), 1)
    draw_line_1x(edge_buf, (cx + rx, cy_top), (cx + rx, cy_bot), 1)


# ---------------------------------------------------------------------------
# Full Scene Render (2x Grayscale -> 1x Downsample -> Dither -> Crisp Edges)
# ---------------------------------------------------------------------------

def render_scene_gray_and_edges(active_voxels, landed_set, brick_id_map, S, ox, oy, light, ground):
    """Render 2x grayscale + 1x crisp edge buffer, then downsample to 1x grayscale."""
    bg_val = 255 if ground == "white" else 0
    buf2x = bytearray([bg_val]) * (W2 * H2)
    edge_buf = bytearray(WIDTH * HEIGHT)
    fg_mask = bytearray(WIDTH * HEIGHT)

    S2 = S * SS
    ox2 = ox * SS
    oy2 = oy * SS

    # 1. Soft directional contact shadow on white ground
    if ground == "white":
        render_ground_shadow(buf2x, landed_set, S2, ox2, oy2, light)

    tone_top = face_base_tone((0.0, 0.0, 1.0), light, ground)
    tone_front = face_base_tone((0.0, 1.0, 0.0), light, ground)
    tone_right = face_base_tone((1.0, 0.0, 0.0), light, ground)
    min_gray = 68.0 if ground == "black" else 52.0

    eval_ao = make_ao_evaluator(landed_set, light)

    ex2_x, ex2_y = VX_X * S2, VX_Y * S2
    ey2_x, ey2_y = VY_X * S2, VY_Y * S2
    ez2_y = VZ_Y * S2

    ex1_x, ex1_y = VX_X * S, VX_Y * S
    ey1_x, ey1_y = VY_X * S, VY_Y * S
    ez1_y = VZ_Y * S

    # Exact back-to-front painter's order: lexicographic (x, y, z_cur) ascending
    ordered = sorted(active_voxels, key=lambda item: (item[0], item[1], item[3]))

    for x, y, z_fin, z_cur, is_landed in ordered:
        v = (x, y, z_fin)
        bid = brick_id_map[v]

        if is_landed:
            vis_top = (x, y, z_fin + 1) not in landed_set
            vis_front = (x, y + 1, z_fin) not in landed_set
            vis_right = (x + 1, y, z_fin) not in landed_set
            if not (vis_top or vis_front or vis_right):
                continue
        else:
            vis_top = vis_front = vis_right = True

        bx2 = ox2 + (x * VX_X + y * VY_X) * S2
        by2 = oy2 + (x * VX_Y + y * VY_Y + z_cur * VZ_Y) * S2

        bx1 = ox + (x * VX_X + y * VY_X) * S
        by1 = oy + (x * VX_Y + y * VY_Y + z_cur * VZ_Y) * S

        c000 = (bx1, by1)
        c100 = (bx1 + ex1_x, by1 + ex1_y)
        c010 = (bx1 + ey1_x, by1 + ey1_y)
        c110 = (bx1 + ex1_x + ey1_x, by1 + ex1_y + ey1_y)
        c001 = (bx1, by1 + ez1_y)
        c101 = (bx1 + ex1_x, by1 + ex1_y + ez1_y)
        c011 = (bx1 + ey1_x, by1 + ey1_y + ez1_y)
        c111 = (bx1 + ex1_x + ey1_x, by1 + ex1_y + ey1_y + ez1_y)

        # --- Draw FRONT face (+y) ---
        if vis_front:
            ao = eval_ao(v, "front") if is_landed else (0.0, 0.0, 0.0, 0.0)
            fx2 = bx2 + ey2_x
            fy2 = by2 + ey2_y
            fill_parallelogram_2x(
                buf2x, fx2, fy2, ex2_x, ex2_y, 0.0, ez2_y,
                tone_front - ao[0], tone_front - ao[1],
                tone_front - ao[2], tone_front - ao[3],
                min_gray,
            )
            clear_quad_1x(edge_buf, fg_mask, c010, c110, c111, c011)
            draw_line_1x(edge_buf, c011, c111, 1)
            draw_line_1x(edge_buf, c010, c110, 1)
            if (not is_landed) or brick_id_map.get((x - 1, y, z_fin)) != bid or (x - 1, y + 1, z_fin) in landed_set:
                draw_line_1x(edge_buf, c010, c011, 1)
            if (not is_landed) or brick_id_map.get((x + 1, y, z_fin)) != bid or (x + 1, y + 1, z_fin) in landed_set:
                draw_line_1x(edge_buf, c110, c111, 1)

        # --- Draw RIGHT face (+x) ---
        if vis_right:
            ao = eval_ao(v, "right") if is_landed else (0.0, 0.0, 0.0, 0.0)
            rx2 = bx2 + ex2_x
            ry2 = by2 + ex2_y
            fill_parallelogram_2x(
                buf2x, rx2, ry2, ey2_x, ey2_y, 0.0, ez2_y,
                tone_right - ao[0], tone_right - ao[1],
                tone_right - ao[2], tone_right - ao[3],
                min_gray,
            )
            clear_quad_1x(edge_buf, fg_mask, c100, c110, c111, c101)
            draw_line_1x(edge_buf, c101, c111, 1)
            draw_line_1x(edge_buf, c100, c110, 1)
            if (not is_landed) or brick_id_map.get((x, y - 1, z_fin)) != bid or (x + 1, y - 1, z_fin) in landed_set:
                draw_line_1x(edge_buf, c100, c101, 1)
            if (not is_landed) or brick_id_map.get((x, y + 1, z_fin)) != bid or (x + 1, y + 1, z_fin) in landed_set:
                draw_line_1x(edge_buf, c110, c111, 1)

        # --- Draw TOP face (+z) + Round Stud ---
        if vis_top:
            ao = eval_ao(v, "top") if is_landed else (0.0, 0.0, 0.0, 0.0)
            tx2 = bx2
            ty2 = by2 + ez2_y
            fill_parallelogram_2x(
                buf2x, tx2, ty2, ex2_x, ex2_y, ey2_x, ey2_y,
                tone_top - ao[0], tone_top - ao[1],
                tone_top - ao[2], tone_top - ao[3],
                min_gray,
            )
            clear_quad_1x(edge_buf, fg_mask, c001, c101, c111, c011)
            if (not is_landed) or brick_id_map.get((x, y - 1, z_fin)) != bid or (x, y - 1, z_fin + 1) in landed_set:
                draw_line_1x(edge_buf, c001, c101, 1)
            if (not is_landed) or brick_id_map.get((x, y + 1, z_fin)) != bid or (x, y + 1, z_fin + 1) in landed_set:
                draw_line_1x(edge_buf, c011, c111, 1)
            if (not is_landed) or brick_id_map.get((x - 1, y, z_fin)) != bid or (x - 1, y, z_fin + 1) in landed_set:
                draw_line_1x(edge_buf, c001, c011, 1)
            if (not is_landed) or brick_id_map.get((x + 1, y, z_fin)) != bid or (x + 1, y, z_fin + 1) in landed_set:
                draw_line_1x(edge_buf, c101, c111, 1)

            scx2 = tx2 + 0.5 * (ex2_x + ey2_x)
            scy2 = ty2 + 0.5 * (ex2_y + ey2_y)
            ao_mid = 0.25 * (ao[0] + ao[1] + ao[2] + ao[3])
            draw_stud_2x(
                buf2x, scx2, scy2, S2, tone_top, ao_mid, light, ground,
                tx2, ty2, ex2_x, ex2_y, ey2_x, ey2_y,
            )
            scx1 = bx1 + 0.5 * (ex1_x + ey1_x)
            scy1 = by1 + ez1_y + 0.5 * (ex1_y + ey1_y)
            draw_stud_edges_1x(edge_buf, fg_mask, scx1, scy1, S)

    # 2x -> 1x exact box downsample (1072 x 756)
    gray1x = bytearray(WIDTH * HEIGHT)
    for y in range(HEIGHT):
        r0 = (2 * y) * W2
        r1 = r0 + W2
        row0 = buf2x[r0:r0 + W2]
        row1 = buf2x[r1:r1 + W2]
        o = y * WIDTH
        gray1x[o:o + WIDTH] = bytes(
            (a + b + c + d + 2) >> 2
            for a, b, c, d in zip(row0[0::2], row0[1::2], row1[0::2], row1[1::2])
        )

    return gray1x, edge_buf, fg_mask


# ---------------------------------------------------------------------------
# Dithering Algorithms: Ordered 8x8 Bayer, 64x64 Void-and-Cluster Blue Noise,
# and Serpentine Bill Atkinson
# ---------------------------------------------------------------------------

def make_bayer_8x8():
    """Return 8x8 Bayer threshold matrix scaled to 0..255 (unbiased)."""
    M = [[0]]
    while len(M) < 8:
        n = len(M)
        nxt = [[0] * (2 * n) for _ in range(2 * n)]
        for y in range(n):
            for x in range(n):
                v = 4 * M[y][x]
                nxt[y][x] = v
                nxt[y][x + n] = v + 2
                nxt[y + n][x] = v + 3
                nxt[y + n][x + n] = v + 1
        M = nxt
    return [int((M[y][x] + 0.5) * 255.0 / 64.0) for y in range(8) for x in range(8)]


def _generate_void_and_cluster_64(sigma=1.9, seed=2026):
    """Generate a 64x64 toroidal blue-noise rank matrix via Ulichney's
    Void-and-Cluster algorithm (initial relaxation + Phases 1, 2, 3).
    """
    N = 64
    SIZE = N * N
    RAD = 7

    stencil = []
    inv2s2 = 1.0 / (2.0 * sigma * sigma)
    for dy in range(-RAD, RAD + 1):
        for dx in range(-RAD, RAD + 1):
            d2 = dx * dx + dy * dy
            if d2 <= RAD * RAD:
                stencil.append((dy, dx, math.exp(-d2 * inv2s2)))

    def add_point(energy, idx, sign):
        y = idx >> 6
        x = idx & 63
        for dy, dx, w in stencil:
            ny = (y + dy) & 63
            nx = (x + dx) & 63
            energy[(ny << 6) | nx] += sign * w

    M = 410
    rng = random.Random(seed)
    ones_list = rng.sample(range(SIZE), M)
    pat = bytearray(SIZE)
    energy = array.array("d", [0.0]) * SIZE
    for idx in ones_list:
        pat[idx] = 1
        add_point(energy, idx, 1.0)

    # Initial relaxation
    for _ in range(1500):
        max_e = -1.0
        max_i = -1
        for i in range(SIZE):
            if pat[i]:
                e = energy[i]
                if e > max_e:
                    max_e = e
                    max_i = i
        pat[max_i] = 0
        add_point(energy, max_i, -1.0)

        min_e = 1e9
        min_i = -1
        for i in range(SIZE):
            if not pat[i]:
                e = energy[i]
                if e < min_e:
                    min_e = e
                    min_i = i
        pat[min_i] = 1
        add_point(energy, min_i, 1.0)
        if min_i == max_i:
            break

    proto_pat = bytearray(pat)
    proto_energy = array.array("d", energy)
    ranks = [0] * SIZE

    # Phase 1: ranks M-1 down to 0
    p1_pat = bytearray(proto_pat)
    p1_e = array.array("d", proto_energy)
    for r in range(M - 1, -1, -1):
        max_e = -1.0
        max_i = -1
        for i in range(SIZE):
            if p1_pat[i]:
                e = p1_e[i]
                if e > max_e:
                    max_e = e
                    max_i = i
        p1_pat[max_i] = 0
        add_point(p1_e, max_i, -1.0)
        ranks[max_i] = r

    # Phase 2: ranks M up to SIZE//2 - 1
    p2_pat = bytearray(proto_pat)
    p2_e = array.array("d", proto_energy)
    half = SIZE >> 1
    for r in range(M, half):
        min_e = 1e9
        min_i = -1
        for i in range(SIZE):
            if not p2_pat[i]:
                e = p2_e[i]
                if e < min_e:
                    min_e = e
                    min_i = i
        p2_pat[min_i] = 1
        add_point(p2_e, min_i, 1.0)
        ranks[min_i] = r

    # Phase 3: inverted pattern for exact dark/light symmetry (ranks SIZE//2 .. SIZE-1)
    p3_e = array.array("d", [0.0]) * SIZE
    for i in range(SIZE):
        if not p2_pat[i]:
            add_point(p3_e, i, 1.0)
    for r in range(half, SIZE):
        max_e = -1.0
        max_i = -1
        for i in range(SIZE):
            if not p2_pat[i]:
                e = p3_e[i]
                if e > max_e:
                    max_e = e
                    max_i = i
        p2_pat[max_i] = 1
        add_point(p3_e, max_i, -1.0)
        ranks[max_i] = r

    return ranks


def load_blue_noise_64(cache_path=None):
    """Load or generate & cache the 64x64 void-and-cluster blue-noise rank matrix."""
    if cache_path is None:
        cache_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bluenoise_64x64.bin")
    if os.path.exists(cache_path):
        data = open(cache_path, "rb").read()
        if len(data) == 4096 * 2:
            return list(struct.unpack("<4096H", data))
    ranks = _generate_void_and_cluster_64()
    tmp_path = f"{cache_path}.{os.getpid()}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(struct.pack("<4096H", *ranks))
    os.replace(tmp_path, cache_path)
    return ranks


def dither_ordered_bayer(gray1x):
    """Ordered 8x8 Bayer dithering (fixed spatial threshold pattern)."""
    bayer = make_bayer_8x8()
    trows = [bytes(bayer[r * 8:(r + 1) * 8]) * (WIDTH // 8) for r in range(8)]
    bits = bytearray(WIDTH * HEIGHT)
    for y in range(HEIGHT):
        o = y * WIDTH
        tr = trows[y & 7]
        bits[o:o + WIDTH] = bytes(255 if g > t else 0 for g, t in zip(gray1x[o:o + WIDTH], tr))
    return bits


def dither_blue_noise(gray1x, ranks64):
    """64x64 Void-and-Cluster blue-noise dithering (fixed spatial threshold pattern)."""
    cut = [int((r * 255 + 127.5) // 4096) for r in ranks64]
    reps = (WIDTH + 63) // 64
    trows = [(bytes(cut[r * 64:(r + 1) * 64]) * reps)[:WIDTH] for r in range(64)]
    bits = bytearray(WIDTH * HEIGHT)
    for y in range(HEIGHT):
        o = y * WIDTH
        tr = trows[y & 63]
        bits[o:o + WIDTH] = bytes(255 if g > t else 0 for g, t in zip(gray1x[o:o + WIDTH], tr))
    return bits


def dither_atkinson(gray1x, ranks64=None):
    """Serpentine Bill Atkinson error diffusion with subtle blue-noise threshold
    modulation on midtones to prevent vertical/diagonal worm chains while keeping
    pure white (255) and pure black (0) completely clean.
    """
    W, H = WIDTH, HEIGHT
    buf = [float(v) for v in gray1x]
    bits = bytearray(W * H)

    # Precompute tiny zero-mean blue-noise threshold jitter (+/- 6.0 levels)
    if ranks64 is not None:
        jit = [(r / 4095.0 - 0.5) * 12.0 for r in ranks64]
    else:
        jit = None

    for y in range(H):
        row_off = y * W
        y1_off = (y + 1) * W if y + 1 < H else -1
        y2_off = (y + 2) * W if y + 2 < H else -1
        jy = (y & 63) << 6

        if (y & 1) == 0:
            for x in range(W):
                idx = row_off + x
                old = buf[idx]
                th = 127.5 + jit[jy | (x & 63)] if (jit is not None and 2.0 < old < 253.0) else 127.5
                if old >= th:
                    bits[idx] = 255
                    err = (old - 255.0) * 0.125
                else:
                    bits[idx] = 0
                    err = old * 0.125
                if err != 0.0:
                    if x + 1 < W:
                        buf[idx + 1] += err
                    if x + 2 < W:
                        buf[idx + 2] += err
                    if y1_off >= 0:
                        if x > 0:
                            buf[y1_off + x - 1] += err
                        buf[y1_off + x] += err
                        if x + 1 < W:
                            buf[y1_off + x + 1] += err
                    if y2_off >= 0:
                        buf[y2_off + x] += err
        else:
            for x in range(W - 1, -1, -1):
                idx = row_off + x
                old = buf[idx]
                th = 127.5 + jit[jy | (x & 63)] if (jit is not None and 2.0 < old < 253.0) else 127.5
                if old >= th:
                    bits[idx] = 255
                    err = (old - 255.0) * 0.125
                else:
                    bits[idx] = 0
                    err = old * 0.125
                if err != 0.0:
                    if x > 0:
                        buf[idx - 1] += err
                    if x > 1:
                        buf[idx - 2] += err
                    if y1_off >= 0:
                        if x + 1 < W:
                            buf[y1_off + x + 1] += err
                        buf[y1_off + x] += err
                        if x > 0:
                            buf[y1_off + x - 1] += err
                    if y2_off >= 0:
                        buf[y2_off + x] += err
    return bits


def apply_crisp_edges(bits, edge_buf, fg_mask, ground):
    """Overlay post-dither crisp edges and brick joints in pure black or pure white."""
    W, H = WIDTH, HEIGHT
    if ground == "white":
        for i in range(W * H):
            e = edge_buf[i]
            if e == 1:
                bits[i] = 0
            elif e == 2:
                bits[i] = 255
    else:
        for y in range(H):
            row = y * W
            for x in range(W):
                i = row + x
                if not fg_mask[i]:
                    bits[i] = 0
                    continue
                is_outer = (
                    (x == 0 or not fg_mask[i - 1])
                    or (x == W - 1 or not fg_mask[i + 1])
                    or (y == 0 or not fg_mask[i - W])
                    or (y == H - 1 or not fg_mask[i + W])
                )
                if is_outer:
                    bits[i] = 255
                elif edge_buf[i] == 1:
                    bits[i] = 0
                elif edge_buf[i] == 2:
                    bits[i] = 255


# ---------------------------------------------------------------------------
# Pure Standard-Library 1-Bit PNG Writer (color_type=0, bit_depth=1)
# ---------------------------------------------------------------------------

def _png_chunk(chunk_type, data):
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def write_png_1bit(path, bits, width=WIDTH, height=HEIGHT):
    """Write a true 1-bit grayscale PNG (bit_depth=1, color_type=0) using zlib."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    row_bytes = (width + 7) // 8
    raw = bytearray((row_bytes + 1) * height)
    dst_pos = 0
    for y in range(height):
        raw[dst_pos] = 0
        dst_pos += 1
        row = bits[y * width:(y + 1) * width]
        packed = bytes(
            (b0 & 128) | (b1 & 64) | (b2 & 32) | (b3 & 16)
            | (b4 & 8) | (b5 & 4) | (b6 & 2) | (b7 & 1)
            for b0, b1, b2, b3, b4, b5, b6, b7 in zip(
                row[0::8], row[1::8], row[2::8], row[3::8],
                row[4::8], row[5::8], row[6::8], row[7::8],
            )
        )
        raw[dst_pos:dst_pos + row_bytes] = packed
        dst_pos += row_bytes

    ihdr = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 6)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


# ---------------------------------------------------------------------------
# Frame Schedule & Parallel Frame Renderer
# ---------------------------------------------------------------------------

def render_single_still(voxels, brick_id_map, S, ox, oy, light, ground, dither, ranks64):
    """Render the complete stationary sculpture and return 1-bit pixel bytearray."""
    landed_set = set(voxels)
    active = [(x, y, z, float(z), True) for (x, y, z) in voxels]
    gray1x, edge_buf, fg_mask = render_scene_gray_and_edges(
        active, landed_set, brick_id_map, S, ox, oy, light, ground
    )
    if dither == "bayer":
        bits = dither_ordered_bayer(gray1x)
    elif dither == "atkinson":
        bits = dither_atkinson(gray1x, ranks64)
    else:
        bits = dither_blue_noise(gray1x, ranks64)
    apply_crisp_edges(bits, edge_buf, fg_mask, ground)
    return bits


def build_frame_schedule(bricks, num_frames):
    """Compute deterministic landing frame for each brick so last frame is complete."""
    B = len(bricks)
    if num_frames <= 1:
        return [0] * B
    return [1 + int(i * (num_frames - 2) / max(1, B - 1)) for i in range(B)]


def compute_frame_state(bricks, land_frames, frame_idx, num_frames):
    """Return (active_voxels, landed_set) for a given frame index."""
    drop_offsets = (4.2, 1.45) if num_frames >= 4 else (2.2,)
    n_drop = len(drop_offsets)

    active = []
    landed_set = set()
    for cells, t_land in zip(bricks, land_frames):
        if frame_idx >= t_land:
            for (x, y, z) in cells:
                landed_set.add((x, y, z))
                active.append((x, y, z, float(z), True))
        elif frame_idx >= t_land - n_drop:
            step = frame_idx - (t_land - n_drop)
            dz = drop_offsets[step]
            for (x, y, z) in cells:
                active.append((x, y, z, z + dz, False))
    return active, landed_set


def _render_frame_worker(args):
    (frame_idx, num_frames, bricks, land_frames, brick_id_map,
     S, ox, oy, light, ground, dither, ranks64, out_path) = args
    active, landed_set = compute_frame_state(bricks, land_frames, frame_idx, num_frames)
    gray1x, edge_buf, fg_mask = render_scene_gray_and_edges(
        active, landed_set, brick_id_map, S, ox, oy, light, ground
    )
    if dither == "bayer":
        bits = dither_ordered_bayer(gray1x)
    elif dither == "atkinson":
        bits = dither_atkinson(gray1x, ranks64)
    else:
        bits = dither_blue_noise(gray1x, ranks64)
    apply_crisp_edges(bits, edge_buf, fg_mask, ground)
    write_png_1bit(out_path, bits)
    return frame_idx, out_path


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Render studded monochrome toy-brick sculptures to 1-bit 1072x756 PNG."
    )
    parser.add_argument("model", help="Model name: kthk, mac, lighthouse, 2, or text:WORD")
    parser.add_argument("out", nargs="?", default=None, help="Output PNG path")
    parser.add_argument(
        "--dither", choices=("bayer", "blue", "atkinson"), default="blue",
        help="Dithering method (default: blue)"
    )
    parser.add_argument(
        "--light", default="top-left",
        help="Light direction: preset (top-left|left|top-right|right|front|high|low), az, az,el, or x,y,z"
    )
    parser.add_argument(
        "--ground", choices=("white", "black"), default="white",
        help="Ground tone (default: white)"
    )
    parser.add_argument(
        "--scale", type=float, default=1.0,
        help="Scale multiplier (<=4.0) or explicit pixels per brick (>4.0). Default: 1.0"
    )
    parser.add_argument("--frames", type=int, default=0, help="Number of assembly frames (4 fps)")
    parser.add_argument("--outdir", default=None, help="Output directory for --frames")

    args = parser.parse_args(argv)
    if args.frames > 0 and not args.outdir:
        parser.error("--outdir DIR is required when --frames N is specified")
    if args.frames <= 0 and not args.out:
        parser.error("OUT.png is required")

    voxels, model_kind = load_model(args.model)
    brick_id_map, bricks = decompose_bricks(voxels, model_kind)
    S, ox, oy = compute_camera(voxels, args.scale)
    light = parse_light(args.light)

    # Load/cache 64x64 blue-noise matrix (used by blue noise and subtle Atkinson anti-worm jitter)
    ranks64 = load_blue_noise_64() if args.dither in ("blue", "atkinson") else None

    if args.frames > 0:
        os.makedirs(args.outdir, exist_ok=True)
        land_frames = build_frame_schedule(bricks, args.frames)
        tasks = []
        for fidx in range(args.frames):
            fpath = os.path.join(args.outdir, f"frame_{fidx:03d}.png")
            tasks.append((
                fidx, args.frames, bricks, land_frames, brick_id_map,
                S, ox, oy, light, args.ground, args.dither, ranks64, fpath,
            ))

        workers = min(os.cpu_count() or 4, max(1, args.frames))
        if workers > 1 and args.frames > 1:
            with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
                for _ in ex.map(_render_frame_worker, tasks):
                    pass
        else:
            for t in tasks:
                _render_frame_worker(t)

        if args.out:
            last_path = os.path.join(args.outdir, f"frame_{args.frames - 1:03d}.png")
            out_dir = os.path.dirname(os.path.abspath(args.out))
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            with open(last_path, "rb") as src, open(args.out, "wb") as dst:
                dst.write(src.read())
    else:
        bits = render_single_still(
            voxels, brick_id_map, S, ox, oy, light, args.ground, args.dither, ranks64
        )
        write_png_1bit(args.out, bits)


if __name__ == "__main__":
    main()
