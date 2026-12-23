"""Where letters stand and where pictures lie, as Chrome itself has laid the page out: one question, no code in the page, no word about any site."""
import base64

WANTED = ["visibility", "opacity", "background-image", "-webkit-text-fill-color", "fill"]
SVG_WORDS = {"text", "tspan", "textPath"}
PICTURES = {"IMG", "VIDEO", "CANVAS", "image", "IMAGE", "EMBED", "OBJECT"}


def parts(chrome, page):
    """([letters: x, y, w, h, colour, signs], [pictures: x, y, w, h]) in dots, from the page's top left corner."""
    s = chrome.call("DOMSnapshot.captureSnapshot", {"computedStyles": WANTED}, page); word = s["strings"]
    letters, pictures, at, todo = [], [], {0: (0, 0)}, list(range(len(s["documents"])))
    for i in todo:
        d = s["documents"][i]; nodes, lay, boxes = d["nodes"], d["layout"], d["textBoxes"]
        if i not in at: continue                       # a frame that is not laid out anywhere
        dx, dy = at[i]
        if i: dx -= d.get("scrollOffsetX", 0); dy -= d.get("scrollOffsetY", 0)
        name = lambda n: word[nodes["nodeName"][nodes["parentIndex"][n]]]
        inner = dict(zip(nodes["contentDocumentIndex"]["index"], nodes["contentDocumentIndex"]["value"]))
        style = [[word[k] if k >= 0 else "" for k in row] for row in lay["styles"]]
        for k, (node, (x, y, w, h), look) in enumerate(zip(lay["nodeIndex"], lay["bounds"], style)):
            if node in inner: at[inner[node]] = (x + dx, y + dy)
            if w < 1 or h < 1 or (look and (look[0] == "hidden" or look[1] == "0")): continue
            if word[nodes["nodeName"][node]] in PICTURES or (look and "url(" in look[2]): pictures.append((x + dx, y + dy, w, h))
        for k, (x, y, w, h), a, n in zip(boxes["layoutIndex"], boxes["bounds"], boxes["start"], boxes["length"]):
            if w >= 1 and h >= 1 and piece(word[lay["text"][k]], a, n).strip() and (not style[k] or style[k][0] != "hidden"): letters.append((x + dx, y + dy, w, h, colour(style[k][4 if name(lay["nodeIndex"][k]) in SVG_WORDS else 3] if style[k] else ""), signs(word[lay["text"][k]], a, n)))
    return letters, pictures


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
