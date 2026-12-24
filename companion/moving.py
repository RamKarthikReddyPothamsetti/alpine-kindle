"""Pictures that move (GIFs, short videos, SVGs that are animated): which ones do, and when each plays or rests. One plays at a time, for PLAY
seconds and PACE apart, then its last dots stay. Only the engine's thread comes here; Chrome's thread only leaves the newest preview."""
import base64, time
import picture

PLAY = 20.0        # seconds a picture plays, then it rests until he taps it or scrolls it out and in again
PACE = 0.12        # seconds from one of its pictures to the next: the panel needs so long for one, and says when it is ready
KEEPS = 1.0        # seconds: after a change it is taken to go on moving for so long, without waiting for the next preview
CALM = 0.4         # after a touch nothing plays for so long: the answer to the touch goes first
PEEK = 0.2         # seconds from one look at Chrome's previews to the next
WITHIN, APART = 2.0, 0.9   # it moves when it changed twice within 2 s; a fade or a slide that only lasts a moment does not count


class Item:
    """One moving picture. at: its place in the view (x, y, w, h), None while it is off the screen; over: what lies on it; dots: the last ones (their
    box, dots); curve: (share that was seen, greys -> 0..127, its dark ground if it is shown inverted); state: play, rest, or wait (no turn yet)."""
    def __init__(self, name, at):
        self.name, self.at, self.over, self.dots, self.curve = name, at, None, None, None
        self.state, self.until, self.last, self.news, self.moved = "wait", 0, 0, False, 0
    def size(self): return self.at[2] * self.at[3] if self.at else 0


class Moving:
    def __init__(self): self.items, self.places, self.changes, self.seen, self.newest, self.cleans, self.looked, self.w, self.h = {}, {}, {}, {}, None, [], 0, 0, 0

    def playing(self): return next((i for i in self.items.values() if i.state == "play"), None)
    def due(self):   # when the playing one wants something, or None
        i = self.playing()
        return i and (min(i.until, i.last + PACE) if i.news else i.until)

    # ---- what moves ----
    def touched(self): self.changes, self.seen = {}, {}   # what changes now can come from his touch

    def peek(self):
        """Compares Chrome's newest small preview with the one before. True: something changed that is not (yet) known as a moving picture."""
        if not self.newest: return True
        width, data = self.newest
        pw, ph, bpp, px = picture.pixels(base64.b64decode(data))
        old, self.seen[width] = self.seen.get(width), px
        if not self.places or not old or len(old) != len(px): return True
        n, row, k, now = len(px), pw * bpp, self.w / pw, time.time()
        diff = bytearray((int.from_bytes(old, "big") ^ int.from_bytes(px, "big")).to_bytes(n, "big"))
        if not any(diff): return False
        new = []
        for name, (x, y, w, h) in sorted(self.places.items(), key=lambda p: p[1][2] * p[1][3]):   # small ones first: they can lie on big ones
            # A preview is drawn smaller, so an edge colours the dots beside it: 2 of them count neither as the picture nor as the page.
            x0, y0, x1, y1 = int(x / k), int(y / k), int((x + w) / k) + 1, int((y + h) / k) + 1
            if any(any(diff[r * row + (x0 + 2) * bpp:r * row + (x1 - 2) * bpp]) for r in range(y0 + 2, min(ph, y1 - 2))):
                if name in self.items: self.items[name].news, self.items[name].moved = True, now
                else: new.append(name)
            a, b = max(0, x0 - 2) * bpp, min(pw, x1 + 2) * bpp
            for r in range(max(0, y0 - 2), min(ph, y1 + 2)): diff[r * row + a:r * row + b] = bytes(b - a)
        other = any(diff)
        for name in new:
            times = self.changes[name] = [t for t in self.changes.get(name, ()) if now - t < WITHIN] + [now]
            # When the page around it changes too, perhaps all of it moved: then only if a look in between found it in the same place.
            if now - times[0] >= APART and (not other or self.looked > times[0]): self.found(name)
        return other or any(n not in self.items for n in new)

    def found(self, name):
        if len(self.items) > 100: self.items = {n: i for n, i in self.items.items() if i.at}
        self.items[name] = Item(name, self.places[name])
        self.choose()

    # ---- play and rest ----
    def choose(self):   # of those that have not had their turn the biggest plays, if it is bigger than the one that plays now
        best, now = max((i for i in self.items.values() if i.state == "wait" and i.at), key=Item.size, default=None), self.playing()
        if best and (not now or best.size() > now.size()): self.play(best)

    def play(self, i):
        now = self.playing()
        if now and now is not i: self.rest(now)
        i.state, i.until, i.news = "play", time.time() + PLAY, True

    def rest(self, i):
        for o in self.items.values(): o.state = "rest"   # also those that waited: the page comes to rest
        if i.dots: self.cleans.append(i.dots[0])

    def turn(self, i): self.rest(i) if i.state == "play" else self.play(i)   # he tapped it

    def under(self, x, y): return min((i for i in self.items.values() if i.at and i.at[0] <= x < i.at[0] + i.at[2] and i.at[1] <= y < i.at[1] + i.at[3]), key=Item.size, default=None)

    # ---- their dots ----
    def fit(self, p): return p[0], p[1], min(p[2], self.w - p[0]), min(p[3], self.h - p[1])   # rounded, a place can end beside the view

    def place(self, pictures, over):
        """The places after a look. Returns the moving ones on the screen, the biggest first."""
        places = {p[4]: self.fit(p) for p in pictures if p[6]}
        self.changes = {n: t for n, t in self.changes.items() if places.get(n) == self.places.get(n)}   # what moved over the page did not move by itself
        self.places, self.looked = places, time.time()
        for i in self.items.values():
            was, i.at = i.at, places.get(i.name)
            if not i.at: i.state, i.dots = "rest", None   # off the screen
            elif not was: i.state = "wait"   # he came (back) to it
            if i.at != was or over.get(i.name) != i.over: i.over, i.dots = over.get(i.name), None
        self.choose()
        return sorted((i for i in self.items.values() if i.at), key=Item.size, reverse=True)

    def draw(self, i, grey, bits, seen=1, verdicts=None):
        """New dots for this one, from the greys of the view. bits: the dots of the view. Returns them with the new ones in place.
        verdicts: the page's memory of which pictures are turned (picture.verdict): standing and moving use the same one."""
        some = picture.sample(grey, self.w, i.at)
        ground = picture.dark_drawing(some) if verdicts is None else picture.verdict(verdicts, i.name, some, seen)
        curve = i.curve
        if not curve or seen > curve[0] + .15 or curve[2] != ground:
            curve = (seen, *picture.curve(some, ground))
            if not picture.blank(some): i.curve = curve   # an empty picture (a film that fades in) says nothing about the rest of it
        i.dots = picture.ordered(grey, bits, self.w, i.at, curve[1])
        i.last = time.time(); i.news = i.last - i.moved < KEEPS
        return picture.paste(bits, self.w, *i.dots)
