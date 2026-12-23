"""The messages between the two halves of Web, as PROTOCOL.md has them: words and bytes on one side, names and numbers on the other. Knows nothing of what they are about."""
import struct

NUMBERS, TEXT = range(2)
FROM_KINDLE = {16: ("here", 7), 17: ("away", 0), 18: ("at", 4), 19: ("want", 3), 20: ("touch", 4), 21: ("tap", 4), 22: ("hold", 4), 23: ("hold_to", 4), 24: ("hold_off", 0), 25: ("words", 0), 26: ("go", 0, TEXT), 27: ("do", 1),
               28: ("type", 1, TEXT), 29: ("key", 1, TEXT), 30: ("replace", 2, TEXT), 31: ("move", 3), 32: ("grab", 6), 33: ("larger", 5), 34: ("got", 1)}


def heard(type, m):
    """A message of the Kindle as (name, values), or None: unknown, or it makes no sense."""
    if type not in FROM_KINDLE: return None
    name, n, *more = FROM_KINDLE[type]; m = m.rstrip(b"\0").decode("utf-8", "replace"); values = []
    try:
        for _ in range(n): number, _, m = m.partition(" "); values.append(int(number))
    except ValueError: return None
    return name, values + [m] if more else values


class Talk:
    """send(type, bytes) puts it on the line."""
    PAGE, ROWS, LAYERS, MARKED, WORDS, FIELD, SAY, PRESSED, SAVED, FILM, GRABS, WHO, MOVED, LEAVE, LOADING, SHARED = range(16, 32)
    BACK, FORWARD, UNDER_WAY, BOOK, FLAT, ALONG = 1, 2, 4, 8, 16, 32
    STAYS = 0xffff
    def __init__(self, send): self.send = send
    def page(self, edition, rows, place, wide, aside, size, flags, address, title): self.send(self.PAGE, struct.pack("<IIiHHHH", edition, rows, place, wide, aside, size, flags) + text(address) + text(title))
    def rows(self, edition, layer, number, first, count, packed): self.send(self.ROWS, struct.pack("<IIBIH", number, edition, layer, first, count) + packed)
    def layers(self, all): self.send(self.LAYERS, bytes([len(all)]) + b"".join(struct.pack("<BBHHHH", i + 1, l.kind, l.x, l.y, l.w, l.h) for i, l in enumerate(all)))
    def grabs(self, all): self.send(self.GRABS, bytes([len(all)]) + b"".join(struct.pack("<HIHIB", *a) for a in all))
    def who(self): self.send(self.WHO, b"")
    def loading(self, share): self.send(self.LOADING, bytes([share]))
    def saved(self, name): self.send(self.SAVED, text(name))
    def shared(self, title): self.send(self.SHARED, text(title))
    def moved(self, old, new, pieces): self.send(self.MOVED, struct.pack("<IIH", old, new, len(pieces)) + b"".join(struct.pack("<III", p.first, p.many, p.to) for p in pieces))
    def leave(self): self.send(self.LEAVE, b"")
    def pressed(self, where, box): self.send(self.PRESSED, struct.pack("<BHIHH", where, *box))
    def marked(self, in_field=0, boxes=(), link=""): self.send(self.MARKED, struct.pack("<BH", in_field, len(boxes)) + b"".join(struct.pack("<BHIHH", *b) for b in boxes) + text(link))
    def words(self, words, before, after): self.send(self.WORDS, text(words, 60000) + text(before, 16000) + text(after, 16000))
    def field(self, number, tapped, f=None):
        """f: as page.py has it, None: no field has the cursor."""
        if f: self.send(self.FIELD, struct.pack("<BBI", f.kind, tapped, number) + struct.pack("<BHIHH", *(f.cursor or (0, 0, 0, 0, 0))) + struct.pack("<BHIHH", *f.box) + text(f.before) + text(f.after))
        else: self.send(self.FIELD, struct.pack("<BBI", 0, 0, number))
    def say(self, sentence, stays=False): self.send(self.SAY, bytes([stays]) + text(sentence))


def text(words, most=4000): return words.replace("\0", " ").encode("utf-8", "replace")[:most].decode("utf-8", "ignore").encode() + b"\0"
