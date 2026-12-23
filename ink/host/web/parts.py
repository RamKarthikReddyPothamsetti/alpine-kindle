"""Where letters stand, where pictures lie and what is held to the window, as Chrome itself has laid the page out: one question, no code in the page, no word about any site.
All places are dots, from the top left corner of the window, whatever scrolls."""
import collections

FREE, STICKS, FIXED = 0, 1, 2      # a box goes along with the page; it sticks to an edge of the window when it would leave it; it was placed by the window
Parts = collections.namedtuple("Parts", "letters pictures boxes frames holders")
"""letters: (x, y, w, h, colour, signs, holder); pictures: (x, y, w, h, number of the element, holder); boxes: {number: (x, y, w, h, FREE .., holder)} of all that paint something, so much of them as the frames around them (a list that scrolls) do not cut off.
holder: the number of the element that sticks or was placed by the window and in which it lies, None: it goes along with the page. holders: {number: (x, y)}, all of them. frames: {number: (x, y, FREE .., holder)}: pages of other sites in this one."""

WANTED = ["visibility", "opacity", "background-image", "-webkit-text-fill-color", "fill", "background-color", "border-top-width", "border-bottom-width", "position", "overflow-y", "clip-path", "clip", "mask-image"]
SVG_WORDS = {"text", "tspan", "textPath"}
PICTURES = {"IMG", "VIDEO", "CANVAS", "image", "IMAGE", "EMBED", "OBJECT"}
HOLDS = {"sticky": STICKS, "fixed": FIXED}


def parts(chrome, page, at=(0, 0, FREE, None), near=None, scrolled=None, lane=None):
    """at: where this page's own window lies, and what holds it there; near: (from, to), nothing above and below is wanted. scrolled: how far the page has, exactly (Chrome tells it here in whole numbers only). lane: the frame in which it scrolls, that one cuts nothing off."""
    s = chrome.call("DOMSnapshot.captureSnapshot", {"computedStyles": WANTED}, page); word = s["strings"]
    letters, pictures, boxes_of, others, holders, starts, todo = [], [], {}, {}, {}, {0: at}, list(range(len(s["documents"])))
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
        cut, fields = inherited(parent, look, frame, (None, None, False)), {n for kind in ("inputValue", "textValue") for n in nodes[kind]["index"]}      # fields: what is written in them is told nowhere else, so each counts as a line of words, but for its edge
        for k, (node, (x, y, w, h)) in enumerate(zip(lay["nodeIndex"], lay["bounds"])):
            x += dx; y += dy
            if held(node)[1] == number[node]: holders[number[node]] = x, y
            if node in inner: starts[inner[node]] = (x, y, *held(node))
            if w < 1 or h < 1 or y + h < top or y > low: continue
            l = style(k)
            if (l and l[0] == "hidden") or gone(node): continue
            name = word[names[node]]
            if name == "IFRAME" and node not in inner: others[number[node]] = (x, y, *held(node))
            if node in fields and l: edge = min(h / 8, 6); letters.append((x + edge, y + edge, w - 2 * edge, h - 2 * edge, colour(l[3]), False, held(node)[1]))
            is_picture = name in PICTURES or (l and "url(" in l[2])
            if is_picture: pictures.append((x, y, w, h, number[node], held(node)[1]))
            if is_picture or words[k] >= 0 or (l and (not l[5].endswith((", 0)", "transparent")) or l[6:8] != ["0px", "0px"])):
                scrolls, hole, behind = cut(node); a, b, c, d = overlap(overlap((x, y, x + w, y + h), scrolls), hole)
                if c > a and d > b and not behind: boxes_of[number[node]] = (a, b, c - a, d - b, *held(node))
        for k, (x, y, w, h), a, n in zip(boxes["layoutIndex"], boxes["bounds"], boxes["start"], boxes["length"]):
            y += dy; node = lay["nodeIndex"][k]
            if w < 1 or h < 1 or y + h < top or y > low or gone(node): continue
            l, line = style(k), piece(word[words[k]], a, n)
            if line.strip() and (not l or l[0] != "hidden"): letters.append((x + dx, y, w, h, colour(l[4 if word[names[parent[node]]] in SVG_WORDS else 3] if l else ""), signs(line), held(node)[1]))
    return Parts(letters, pictures, boxes_of, others, holders)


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


def piece(words, a, n):      # Chrome counts in pieces of 16 bits
    return words[a:a + n] if words.isascii() else words.encode("utf-16-le")[2 * a:2 * (a + n)].decode("utf-16-le", "replace")


def signs(line):
    """Are there coloured signs (emoji) in it?"""
    return any(c >= "\U0001f000" or "\u2600" <= c <= "\u27bf" or c in "\u2b50\u2b55\u231a\u231b\ufe0f" for c in line) if not line.isascii() else False
