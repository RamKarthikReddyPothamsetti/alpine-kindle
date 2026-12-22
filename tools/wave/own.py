"""own.py: our own pulses for the display, for text that moves (FOUNDATION.md, step 1c), and the proof that they add up to nothing.
Runs on the Mac and on the Kindle.   own.py: builds all of them, checks them, prints them.

The idea: every shade has a number, how many pushes it lies away from black. A change pushes exactly the difference of two numbers. So every way there and
back adds up to zero, whatever happens in between, and no charge stays in the ink. The numbers of the four greys are the maker's own, from DU4 at 24 to 27
degrees. A fast white (p pushes) and a fast black (21 - p) join them: that is all a dot gets while the page moves. When the page rests, the settling step
pushes what is missing, and the soft edges of the letters come in as well.

A shade's code is what the program writes into the picture (5 bits: the byte is code * 8). The driver remembers it for each dot."""
import struct
BLACK, FAST_BLACK, DARK, LIGHT, FAST_WHITE, WHITE = 0, 2, 10, 20, 28, 30
FULL = 21                      # pushes from black to white, as the maker does it
RUN = 21                       # never more pushes one way in one refresh than the maker's own tables have
def numbers(p): return {BLACK: 0, FAST_BLACK: FULL - p, DARK: 11, LIGHT: 17, FAST_WHITE: p, WHITE: FULL}
# What the program writes for a dot that shall look white or black while the page moves, by what the dot is now
TO_WHITE = {BLACK: FAST_WHITE, FAST_BLACK: WHITE, DARK: WHITE, LIGHT: WHITE, FAST_WHITE: FAST_WHITE, WHITE: WHITE}
def to_black(p): return {BLACK: BLACK, FAST_BLACK: FAST_BLACK, DARK: BLACK if p >= 11 else FAST_BLACK, LIGHT: FAST_BLACK, FAST_WHITE: BLACK, WHITE: FAST_BLACK} # 10 pushes: dark grey is as dark as fast black, it waits for the settling
# At rest a dot becomes one of the four greys; dark greys look black while the page moves, light ones white
LOOKS_WHITE = {BLACK: False, DARK: False, LIGHT: True, WHITE: True}
def frames_fast(p): return p + 1
def frames_rest(p): return max(abs(numbers(p)[g] - numbers(p)[c]) for g in LOOKS_WHITE for c in ((FAST_WHITE, WHITE) if LOOKS_WHITE[g] else (FAST_BLACK, BLACK))) + 1
def table(p, frames):
    """frames x 32 x 32 bytes, written here as [from][to], 1 = towards white. The display reads the same bytes as [to][from], 1 = towards black:
    for pushes that depend only on the difference both say the same, so nothing has to be turned round. 0 does nothing. The last frame is always empty, as in the maker's."""
    assert 10 <= p <= 17
    n, t = numbers(p), bytearray(frames * 1024)
    for a in n:
        for b in n:
            d = n[b] - n[a]
            if abs(d) < frames:
                for i in range(abs(d)): t[i * 1024 + a * 32 + b] = 1 if d > 0 else 2
    return bytes(t)
def net(t, a, b): s = t[a * 32 + b::1024]; return s.count(1) - s.count(2)
def check(p, fast, slow):
    """Follows every dot through every order of changes, also when the driver skips one (it joins changes that wait), and adds up the real pushes."""
    n = numbers(p)
    for name, t in (('fast', fast), ('settling', slow)):
        assert len(t) % 1024 == 0 and set(t) <= {0, 1, 2} and not any(t[-1024:]), name + ': form'
        for a in range(32):
            for b in range(32):
                s = t[a * 32 + b::1024]
                assert not (1 in s and 2 in s), name + ': both ways in one change'
                assert len(s) - s.count(0) <= RUN, name + ': too long one way'
                if a == b or a not in n or b not in n: assert not any(s), name + ': a dot that stays, or an unknown shade, is pushed'
    # (what the driver knows, what the program thinks it sent last, pushes the ink really got since black, does the driver still wait with one?)
    start = [(c, c, n[c]) for c in LOOKS_WHITE]
    seen, todo, ways = set(start), list(start), set()
    while todo:
        real, sent, ink = todo.pop()
        steps = []
        for step in (TO_WHITE, to_black(p)):
            new = step[sent]
            steps.append((real, new, ink))                                       # the driver has not begun with it, and the next one replaces it
            steps.append(('fast', real, new, ink))
        if real == sent:                                                         # settling is sent when everything before is done, and nothing is sent before the driver has taken it in
            for g in LOOKS_WHITE:
                if LOOKS_WHITE[g] == (real in (FAST_WHITE, WHITE)) and real not in (DARK, LIGHT): steps.append(('rest', real, g, ink))
        for s in steps:
            if s[0] in ('fast', 'rest'):
                kind, a, b, got = s; t = fast if kind == 'fast' else slow; d = net(t, a, b)
                assert d == n[b] - n[a], 'p %d, %s, %d to %d: pushes %d instead of %d' % (p, kind, a, b, d, n[b] - n[a])
                ways.add((kind, a, b)); s = (b, b, got + d)
            assert s[2] == n[s[0]] and 0 <= s[2] <= FULL, 'the ink is not where its shade says'
            if s not in seen: seen.add(s); todo.append(s)
    for a, b in ((BLACK, FAST_WHITE), (WHITE, FAST_BLACK)): assert abs(net(fast, a, b)) == p
    return len(seen), len(ways)
def build(p):
    fast, slow = table(p, frames_fast(p)), table(p, frames_rest(p))
    check(p, fast, slow)
    return fast, slow
if __name__ == '__main__':
    for p in range(10, 18):
        fast, slow = build(p); s, w = check(p, fast, slow)
        print('%2d pushes: moving %2d frames = %3d ms, settling %2d frames = %3d ms; %d states and %d changes followed, all add up to zero' % (p, len(fast) // 1024, len(fast) / 1024 * 11.76, len(slow) // 1024, len(slow) / 1024 * 11.76, s, w))
