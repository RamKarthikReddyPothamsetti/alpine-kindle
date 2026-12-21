#!/usr/bin/env python3
"""make.py: words.txt for apps/suggest.h ("word TAB count", commonest first) from SymSpell's English list (MIT licence, beside this
file). Its short forms (don't, it's) all have the same made-up count; here each gets a share of the count of the word it belongs to.
EXTRA: words of today that the list does not know or counts too low. Own words: one per line in own.txt (stays on the Mac).
drop.txt: words never to offer; written with count 0 so exact typing is not corrected away."""
import os, re
HERE = os.path.dirname(os.path.abspath(__file__))
EXTRA = "ok okay im ive dont cant wont isnt didnt doesnt thats whats wifi bluetooth kindle youtube claude anthropic openai gemini chatgpt reddit github google wikipedia whatsapp instagram spotify macbook iphone ipad ebook pdf epub laptop lol dude gonna wanna gotta yeah nah hmm tbh btw idk".split()
drop_path = os.path.join(HERE, "drop.txt")
DROP = set()
if os.path.exists(drop_path):
    for line in open(drop_path, encoding="utf-8"):
        for tok in line.split("#", 1)[0].lower().split():
            DROP.add(tok)
words = {}
for l in open(os.path.join(HERE, "symspell-en-82k.txt"), encoding="utf-8-sig"):
    w, n = l.split()
    words[w] = int(n)
base = dict(words)
PART = {"n't": .25, "'s": .06, "'re": .12, "'ll": .06, "'ve": .06, "'d": .03, "'m": .08}
OWN = {"don't": "do", "can't": "can", "won't": "will", "i'm": "i", "it's": "it", "that's": "that", "let's": "let", "shan't": "shall"}
for w in base:
    if "'" not in w: continue
    end = next((e for e in PART if w.endswith(e)), None)
    stem = OWN.get(w) or (w[:-len(end)] if end else None)
    if end and base.get(stem, 0) > 10 ** 7: words[w] = max(words[w], int(base[stem] * PART[end] * (2 if w in OWN else .3)))
for w in EXTRA: words[w] = max(words.get(w, 0), 20_000_000)
own = os.path.join(HERE, "own.txt")
if os.path.exists(own):
    for w in open(own, encoding="utf-8").read().split(): words[w.lower()] = max(words.get(w.lower(), 0), 20_000_000)
for w in DROP:
    words[w] = 0
good = [(w, n) for w, n in words.items() if re.fullmatch(r"[a-z][a-z']{0,29}", w) and (len(w) > 1 or w in "ai")]
good.sort(key=lambda t: (-t[1], t[0]))
with open(os.path.join(HERE, "words.txt"), "w") as f: f.writelines("%s\t%d\n" % t for t in good)
print(len(good), "words,", len(DROP), "marked")
