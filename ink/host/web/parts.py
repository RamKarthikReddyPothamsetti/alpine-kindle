"""Where letters stand, where pictures lie and what is held to the window, as Chrome itself has laid the page out: one question, no code in the page, no word about any site.
All places are dots, from the top left corner of the window, whatever scrolls."""
import collections

FREE, STICKS, FIXED = 0, 1, 2      # a box goes along with the page; it sticks to an edge of the window when it would leave it; it was placed by the window
Parts = collections.namedtuple("Parts", "letters pictures boxes frames holders shapes signs veils")
"""letters: (x, y, w, h, colour, signs, holder); pictures: (x, y, w, h, number of the element, holder); boxes: {number: (x, y, w, h, FREE .., holder)} of all that paint something, so much of them as the frames around them (a list that scrolls) do not cut off.
holder: the number of the element that sticks or was placed by the window and in which it lies, None: it goes along with the page. holders: {number: (x, y)}, all of them. frames: {number: (x, y, FREE .., holder)}: pages of other sites in this one. shapes: (x, y, w, h, corners, holder) of all that paints a ground or a picture and is held; corners: how round they are, from the top left one clockwise, each as (share of the width, share of the height). signs: (x, y, w, h, holder) of small drawings that stand for a word. veils: (x, y, w, h, colour, share, holder) of grounds that one can see a little through (share: so much of what lies behind them they hide), and of all painted after the first of them that hides everything (share 1; a picture has None as its colour); in the order in which they are painted."""

WANTED = ["visibility", "opacity", "background-image", "-webkit-text-fill-color", "fill", "background-color", "border-top-width", "border-bottom-width", "position", "overflow-y", "clip-path", "clip", "mask-image", "border-left-width", "padding-left", "padding-top",
          "border-top-left-radius", "border-top-right-radius", "border-bottom-right-radius", "border-bottom-left-radius", "padding-right", "padding-bottom", "border-right-width"]
VEIL = .7                   # a ground that hides so much of what lies behind it is meant to be one
GROUND = 100 * 100          # so many of the page's units at least has a thing behind which others are looked for
SVG_WORDS = {"text", "tspan", "textPath"}
PICTURES = {"IMG", "VIDEO", "CANVAS", "image", "IMAGE", "EMBED", "OBJECT"}
HOLDS = {"sticky": STICKS, "fixed": FIXED}


def parts(chrome, page, at=(0, 0, FREE, None), near=None, scrolled=None, lane=None, scale=1):
    """at: where this page's own window lies, and what holds it there; near: (from, to), nothing above and below is wanted. scrolled: how far the page has, exactly (Chrome tells it here in whole numbers only). lane: the frame in which it scrolls, that one cuts nothing off. scale: dots for each of the page's own units."""
    s = chrome.call("DOMSnapshot.captureSnapshot", {"computedStyles": WANTED, "includePaintOrder": True}, page); word = s["strings"]
    letters, pictures, boxes_of, others, holders, shapes, drawn, veils, starts, todo = [], [], {}, {}, {}, [], [], [], {0: at}, list(range(len(s["documents"])))
    top, low = near or (-1e9, 1e9)
    for i in todo:
        d = s["documents"][i]; nodes, lay, boxes = d["nodes"], d["layout"], d["textBoxes"]
        if i not in starts: continue                   # a frame that is not laid out anywhere
        x, y = scrolled if scrolled and not i else (d.get("scrollOffsetX", 0), d.get("scrollOffsetY", 0)); dx, dy, *outer = starts[i]; dx, dy = dx - x, dy - y
        names, parent, number = nodes["nodeName"], nodes["parentIndex"], nodes["backendNodeId"]
        inner, styles, words = dict(zip(nodes["contentDocumentIndex"]["index"], nodes["contentDocumentIndex"]["value"])), lay["styles"], lay["text"]
        style = lambda k: [word[n] if n >= 0 else "" for n in styles[k]]
        look = {n: k for k, n in enumerate(lay["nodeIndex"]) if styles[k]}
        gone = inherited(parent, look, lambda k, above: above or float(word[styles[k][1]] or 1) < .05, False)
        # (in a page inside the page something can be held, too, but only by that page's own window, and that goes where the frame goes)
        held = inherited(parent, look, lambda k, above: (HOLDS[word[styles[k][8]]], number[lay["nodeIndex"][k]]) if scrolled and not i and word[styles[k][8]] in HOLDS else above, tuple(outer))
        def frame(k, above):
            """What cuts off all that lies in this element: (a frame that scrolls, a hole in the page, does the element pass by behind that hole), the first two as (x0, y0, x1, y1) or None. What was taken out of the lines leaves the frame, but not the hole."""
            scrolls, hole, behind = above; x, y, w, h = lay["bounds"][k]; own = x + dx, y + dy, x + dx + w, y + dy + h
            if word[styles[k][8]] in ("absolute", "fixed"): scrolls = None
            behind = behind or word[styles[k][8]] == "fixed" and hole is not None
            if [word[v] for v in styles[k][10:13]] != ["none", "auto", "none"]: hole = overlap(own, hole)
            is_lane = lane and abs(max(own[0], 0) - lane[0]) < 2 and abs(max(own[1], 0) - lane[1]) < 2 and own[2] > lane[2] - 2 and own[3] > lane[3] - 2      # (lane: only what of it is in the window)
            if word[styles[k][9]] != "visible" and word[names[lay["nodeIndex"][k]]] not in ("HTML", "BODY") and not is_lane: scrolls = overlap(own, scrolls)
            return scrolls, hole, behind
        def rounded(k, above):
            """The round frame that cuts off the corners of all that lies in it."""
            x, y, w, h = lay["bounds"][k]; return (x + dx, y + dy, w, h, corners(style(k)[16:20], w, h, scale)) if word[styles[k][9]] != "visible" and any(word[v] != "0px" for v in styles[k][16:20]) else above
        round_cut = inherited(parent, look, rounded, None)
        cut, fields = inherited(parent, look, frame, (None, None, False)), {n for kind in ("inputValue", "textValue") for n in nodes[kind]["index"]}      # fields: what is written in them is told nowhere else, so each counts as a line of words, but for its edge
        order, grounds, laid = lay["paintOrders"], [], []
        for k, (node, (x, y, w, h)) in enumerate(zip(lay["nodeIndex"], lay["bounds"])):
            if w * h > GROUND * scale ** 2 and styles[k] and word[styles[k][5]].startswith("rgb(") and word[styles[k][1]] == "1" and word[styles[k][0]] != "hidden" and not gone(node):
                scrolls, hole, behind = cut(node); a, b, c, d = overlap(overlap((x + dx, y + dy, x + dx + w, y + dy + h), scrolls), hole)
                if not behind: grounds.append((order[k], a, b, c, d))
        def covered(k, node, x, y, w, h): return held(node)[1] is not None and any(n > order[k] and a <= x + 1 and b <= y + 1 and c >= x + w - 1 and d >= y + h - 1 for n, a, b, c, d in grounds)      # what is held to the window, but lies behind something: a sheet that has come up over it
        for k, (node, (x, y, w, h)) in enumerate(zip(lay["nodeIndex"], lay["bounds"])):
            x += dx; y += dy
            if held(node)[1] == number[node]: holders[number[node]] = x, y
            if node in inner or word[names[node]] == "IFRAME": l = style(k); edges = [scale * float(v[:-2] or 0) if v.endswith("px") else 0 for v in (l[13], l[14], l[6], l[15])] if l else (0, 0, 0, 0); inside = x + edges[0] + edges[1], y + edges[2] + edges[3], *held(node)      # the page in it begins within its border
            if node in inner: starts[inner[node]] = inside
            if w < 1 or h < 1 or y + h < top or y > low: continue
            l = style(k)
            if (l and l[0] == "hidden") or gone(node) or covered(k, node, x, y, w, h): continue
            name = word[names[node]]
            if name == "IFRAME" and node not in inner: others[number[node]] = inside
            if node in fields and l: edge = min(h / 8, 6); letters.append((x + edge, y + edge, w - 2 * edge, h - 2 * edge, colour(l[3]), False, held(node)[1]))
            is_picture = name in PICTURES or (l and "url(" in l[2])
            if is_picture: pictures.append((*(within(x, y, w, h, l, scale) if name in PICTURES and l else (x, y, w, h)), number[node], held(node)[1]))
            if name == "svg" and w * h < GROUND * scale ** 2: drawn.append((x, y, w, h, held(node)[1]))
            paints = l and (not l[5].endswith((", 0)", "transparent")) or l[6:8] != ["0px", "0px"])
            if held(node)[1] is not None and (is_picture or paints): shapes.append((*(round_cut(node) or (x, y, w, h, corners(l[16:20], w, h, scale) if l else SQUARE)), held(node)[1]))
            if is_picture or words[k] >= 0 or paints:
                scrolls, hole, behind = cut(node); a, b, c, d = overlap(overlap((x, y, x + w, y + h), scrolls), hole)
                if c > a and d > b and not behind:
                    boxes_of[number[node]] = (a, b, c - a, d - b, *held(node)); hides = 1 if is_picture else share(l[5]) if l else 0
                    if hides == 1 or (hides >= VEIL and (c - a) * (d - b) > GROUND * scale ** 2): laid.append((order[k], (a, b, c - a, d - b, None if is_picture else colour(l[5]), hides, held(node)[1])))
        laid.sort(key=lambda v: v[0]); veils += [v for _, v in laid[next((i for i, (_, v) in enumerate(laid) if v[5] < 1), len(laid)):]]
        for k, (x, y, w, h), a, n in zip(boxes["layoutIndex"], boxes["bounds"], boxes["start"], boxes["length"]):
            y += dy; node = lay["nodeIndex"][k]
            if w < 1 or h < 1 or y + h < top or y > low or gone(node) or covered(k, node, x + dx, y, w, h): continue
            l, line = style(k), piece(word[words[k]], a, n)
            if line.strip() and (not l or l[0] != "hidden"): letters.append((x + dx, y, w, h, colour(l[4 if word[names[parent[node]]] in SVG_WORDS else 3] if l else ""), signs(line), held(node)[1]))
    return Parts(letters, pictures, boxes_of, others, holders, shapes, drawn, veils)


SQUARE = ((0, 0),) * 4
def corners(css, w, h, scale):
    """CSS says of each corner "8px", "50%", or two of them: for the width and for the height. Two that need more than a whole side share it."""
    def share(v, side): return float(v[:-1]) / 100 if v.endswith("%") else float(v[:-2]) * scale / side if v.endswith("px") else 0
    if all(v == "0px" for v in css) or w <= 0 or h <= 0: return SQUARE
    all_four = [(share(v.split()[0], w), share(v.split()[-1], h)) for v in css]; (a, b), (c, d), (e, f), (g, i) = all_four; k = max(1, a + c, g + e, b + i, d + f)
    return tuple((x / k, y / k) for x, y in all_four)


def within(x, y, w, h, l, scale):
    """Where the picture of an element lies: inside its border and what it keeps free around it."""
    size = lambda *all: sum(scale * float(l[k][:-2]) for k in all if l[k].endswith("px")); left, top = size(13, 14), size(6, 15)
    return x + left, y + top, max(1, w - left - size(20, 22)), max(1, h - top - size(7, 21))


def overlap(a, b): return a if b is None else (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def inherited(parent, look, rule, start):
    """What goes from an element to all that lie in it: rule(its number in `look`, what it has from above)."""
    known = {-1: start}
    def of(n):
        way = []
        while n not in known: way.append(n); n = parent[n]
        got = known[n]
        for m in reversed(way):
            if m in look: got = rule(look[m], got)
            known[m] = got
        return got
    return of


def colour(css):
    n = css[css.find("(") + 1:].rstrip(")").replace(",", " ").split()
    try: return tuple(int(float(v)) for v in n[:3]) if css.startswith("rgb") else None
    except ValueError: return None


def share(css):
    """How much of what lies behind a ground of this colour it hides: 0 nothing, 1 all."""
    n = css[css.find("(") + 1:].rstrip(")").replace(",", " ").replace("/", " ").split()
    try: return (float(n[3]) if len(n) > 3 else 1) if css.startswith("rgb") else 0
    except ValueError: return 0


def piece(words, a, n):      # Chrome counts in pieces of 16 bits
    return words[a:a + n] if words.isascii() else words.encode("utf-16-le")[2 * a:2 * (a + n)].decode("utf-16-le", "replace")


def signs(line):
    """Are there coloured signs (emoji) in it?"""
    return any(c >= "\U0001f000" or "\u2600" <= c <= "\u27bf" or c in "\u2b50\u2b55\u231a\u231b\ufe0f" for c in line) if not line.isascii() else False
