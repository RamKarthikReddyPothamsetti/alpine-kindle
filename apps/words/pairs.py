#!/usr/bin/env python3
"""pairs.py: pairs.bin for the keyboard (ink/keys/pairs.c): which word follows which more often than by chance.
    ./pairs.py count_2w.txt [pairs.bin]      count_2w.txt: Peter Norvig's list from norvig.com/ngrams, "word word TAB count", <S> starts a sentence.
That page states no licence for the list: neither it nor pairs.bin goes into git (.gitignore keeps *.bin out) or to anybody else.
Only pairs of two words of words.txt are taken. Web lists write "dont": its pairs count for "don't" too, where the form without the sign is no word itself.
The file, all numbers little endian:
    "PAIRS 1\\n"; how many words, how many pairs (4 bytes each); for word 0, 1, ... and one more: its first pair (4 bytes each);
    for each pair the number of the second word (2 bytes each), the pairs of one word in rising order; for each pair 10 ln of how much more
    often than by chance (1 byte each); the words from number 1 on: length, then letters 0 to 25, apostrophe 26. Word 0 is the start of a sentence."""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
START = "<S>"

def words_of(name, sep=None):
    with open(os.path.join(HERE, name), encoding="utf-8-sig") as f:
        return {w: int(n) for w, n in (l.split(sep) for l in f)}

def read(path, count):
    """How often each pair was seen, in small letters."""
    listed = words_of("symspell-en-82k.txt")
    same = {w.replace("'", ""): w for w in count if "'" in w and count[w] and w.replace("'", "") not in listed}
    seen = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            pair, n = line.rstrip("\n").split("\t")
            a, b = pair.split(" ")
            a, b = a if a == START else a.lower(), b.lower()
            for u in {a, same.get(a, a)}:
                for v in {b, same.get(b, b)}:
                    if (u == START or count.get(u)) and count.get(v): seen[u, v] = seen.get((u, v), 0) + int(n)
    return seen

def rate(seen, count):
    """10 ln of how much more often than by chance; what is not above chance is left out."""
    left, right = {}, {}
    for (u, v), n in seen.items(): left[u], right[v] = left.get(u, 0) + n, right.get(v, 0) + n
    everything = sum(count.values())
    alone = lambda w: max(count.get(w, 0), left.get(w, 0), right.get(w, 0))  # the count of a word that make.py only estimated may be too low
    more = {p: round(10 * math.log(n * everything / alone(p[0]) / alone(p[1]))) for p, n in seen.items()}
    return {p: min(m, 255) for p, m in more.items() if m > 0}

def write(path, more):
    words = [START] + sorted({w for p in more for w in p} - {START})
    number = {w: i for i, w in enumerate(words)}
    pairs = sorted((number[u], number[v], m) for (u, v), m in more.items())
    first = [0] * (len(words) + 1)
    for u, _, _ in pairs: first[u + 1] += 1
    for i in range(len(words)): first[i + 1] += first[i]
    assert len(words) < 65536
    numbers = lambda code, them: struct.pack("<%d%s" % (len(them), code), *them)
    letters = b"".join(bytes([len(w)] + [26 if c == "'" else ord(c) - 97 for c in w]) for w in words[1:])
    with open(path, "wb") as f:
        f.write(b"PAIRS 1\n" + numbers("I", [len(words), len(pairs)] + first) + numbers("H", [v for _, v, _ in pairs]) + bytes(m for _, _, m in pairs) + letters)
    print(len(words), "words,", len(pairs), "pairs,", os.path.getsize(path), "bytes")

if __name__ == "__main__":
    if len(sys.argv) not in (2, 3): sys.exit(__doc__)
    count = words_of("words.txt", "\t")
    write(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "pairs.bin"), rate(read(sys.argv[1], count), count))
