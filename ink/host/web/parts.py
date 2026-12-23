"""Where letters stand, where pictures lie and what stays on the glass, as Chrome itself has laid the page out: one question, no code in the page, no word about any site."""
import base64, collections

Parts = collections.namedtuple("Parts", "letters pictures boxes")      # boxes: {number of the element: (x, y, w, h)} of all that paint something

WANTED = ["visibility", "opacity", "background-image", "-webkit-text-fill-color", "fill", "background-color", "border-top-width", "border-bottom-width"]
SVG_WORDS = {"text", "tspan", "textPath"}
PICTURES = {"IMG", "VIDEO", "CANVAS", "image", "IMAGE", "EMBED", "OBJECT"}


def parts(chrome, page):
    """Letters: (x, y, w, h, colour, signs); pictures: (x, y, w, h). All in dots, from the page's top left corner."""
    s = chrome.call("DOMSnapshot.captureSnapshot", {"computedStyles": WANTED}, page); word = s["strings"]
    letters, pictures, boxes_of, at, todo = [], [], {}, {0: (0, 0)}, list(range(len(s["documents"])))
    for i in todo:
        d = s["documents"][i]; nodes, lay, boxes = d["nodes"], d["layout"], d["textBoxes"]
        if i not in at: continue                       # a frame that is not laid out anywhere
        dx, dy = at[i]
        if i: dx -= d.get("scrollOffsetX", 0); dy -= d.get("scrollOffsetY", 0)
        name = lambda n: word[nodes["nodeName"][nodes["parentIndex"][n]]]
        inner = dict(zip(nodes["contentDocumentIndex"]["index"], nodes["contentDocumentIndex"]["value"]))
        style = [[word[k] if k >= 0 else "" for k in row] for row in lay["styles"]]
        gone = unseen(nodes["parentIndex"], {n: l for n, l in zip(lay["nodeIndex"], style) if l})
        for k, (node, (x, y, w, h), look) in enumerate(zip(lay["nodeIndex"], lay["bounds"], style)):
            if node in inner: at[inner[node]] = (x + dx, y + dy)
            if w < 1 or h < 1 or (look and look[0] == "hidden") or gone(node): continue
            is_picture, words = word[nodes["nodeName"][node]] in PICTURES or (look and "url(" in look[2]), lay["text"][k] >= 0
            if is_picture: pictures.append((x + dx, y + dy, w, h))
            if is_picture or words or (look and (not look[5].endswith((", 0)", "transparent")) or look[6:] != ["0px", "0px"])): boxes_of[nodes["backendNodeId"][node]] = (x + dx, y + dy, w, h)
        for k, (x, y, w, h), a, n in zip(boxes["layoutIndex"], boxes["bounds"], boxes["start"], boxes["length"]):
            if w >= 1 and h >= 1 and not gone(lay["nodeIndex"][k]) and piece(word[lay["text"][k]], a, n).strip() and (not style[k] or style[k][0] != "hidden"): letters.append((x + dx, y + dy, w, h, colour(style[k][4 if name(lay["nodeIndex"][k]) in SVG_WORDS else 3] if style[k] else ""), signs(word[lay["text"][k]], a, n)))
    return Parts(letters, pictures, boxes_of)


def unseen(parent, look):
    """Is an element see-through, by itself or because of one it lies in?"""
    known = {-1: False}
    def gone(n):
        way = []
        while n not in known: way.append(n); known[n] = None; n = parent[n]
        for m in reversed(way): known[m] = known[parent[m]] or (m in look and float(look[m][1] or 1) < .05)
        return known[way[0]] if way else known[n]
    return gone


def stands(before, now, moved, width, height, at):
    """What stays on the glass: boxes that went along when the window went `moved` dots down. Gives them as few rectangles of the window (x0, y0, x1, y1), those that touch as one."""
    found = []
    for n, (x, y, w, h) in now.boxes.items():
        old = before.boxes.get(n)
        if not old or abs(y - old[1] - moved) > 1.5 or abs(x - old[0]) > 1.5 or abs(h - old[3]) > 1.5: continue
        b = [max(x, 0), max(y - at, 0), min(x + w, width), min(y - at + h, height)]
        if b[2] - b[0] < 2 or b[3] - b[1] < 2 or (b[2] - b[0]) * (b[3] - b[1]) > .6 * width * height: continue
        while True:
            touch = next((f for f in found if f[0] <= b[2] and b[0] <= f[2] and f[1] <= b[3] and b[1] <= f[3]), None)
            if not touch: break
            found.remove(touch); b = [min(b[0], touch[0]), min(b[1], touch[1]), max(b[2], touch[2]), max(b[3], touch[3])]
        found.append(b)
    return [tuple(map(round, b)) for b in sorted(found, key=lambda b: b[1])]


def colour(css):
    n = css[css.find("(") + 1:].rstrip(")").replace(",", " ").split()
    try: return tuple(int(float(v)) for v in n[:3]) if css.startswith("rgb") else None
    except ValueError: return None


def piece(words, a, n): return words.encode("utf-16-le")[2 * a:2 * (a + n)].decode("utf-16-le", "replace")      # Chrome counts in pieces of 16 bits


def signs(words, a, n):
    """Are there coloured signs (emoji) in this piece?"""
    return any(c >= "\U0001f000" or "\u2600" <= c <= "\u27bf" or c in "\u2b50\u2b55\u231a\u231b\ufe0f" for c in piece(words, a, n))


def shot(chrome, page, clip=None):
    return base64.b64decode(chrome.call("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True, **({"clip": clip} if clip else {})}, page)["data"])
