# Fast typing on a slow touch panel

How the keyboard of InkOS keeps up with two quick thumbs on a Kindle Paperwhite 3 (2015). The code is [`ink/keys/`](../ink/keys/).
Every number here was measured with the thumbs of **one person** on **one panel**: record your own before you trust them.

## The problem: the panel joins quick taps

The panel can report two fingers. But when two thumbs type quickly, the second tap often does not come as a new finger. It comes as a **jump** of the first one:

```
down 673,1197   wait 90 ms   jump to 675,1198   ...   the "finger" is suddenly at another key
```

A usual keyboard sees one long press and loses a letter, or takes the jump for a swipe. That is why typing on such a Kindle feels hopeless, and no faster display helps.

## What we do about it

**1. A jump is a tap.** If the finger rested for at least 60 ms and then moves 48 dots or more within one report, a second thumb has landed. The first key counts at once.

**2. Unless it is a slide.** A slide that slowed down on a letter looks the same at first. So the jump is held back for a moment: a tap then rests (it moves 1 to 8 dots), a slide goes on (65 % of the jump and more).

**3. A long press in quick typing can be a double letter.** One tap takes 68 to 172 ms, two on the same key come as one press of 226 to 295 ms. In quick typing such a press counts twice, as in
"hello", but not for letters that hardly ever come twice in a row, such as h, j or q.

**4. The key where the finger landed counts,** wherever it rolled afterwards.

**5. Thumbs land low.** They do not hit the middle of a key, and each person misses it in their own way. The keyboard learns this offset, separately for upright and sideways, and uses it to tell
which letter was meant.

**6. The word decides.** When a word is finished, the list of about 83,000 words is searched for the one that fits best: how far each tap was from its letters, and what a missing, doubled or swapped letter costs.
Common words get a bonus. If you undo a correction, it is not made again.

**7. The answer is quick.** The key turns black at once in the display's fast mode (see [DISPLAY.md](DISPLAY.md)); in our terminal the key was black after 4 ms and the letter there after 76 ms.

## Sliding over the letters

You can also slide from letter to letter without lifting, as on a phone. The method is that of SHARK2 (Kristensson and Zhai, 2004): compare the path of the finger with the ideal path of every word that
begins and ends near its ends. Two things helped on this panel:

- A sliding finger passes to the right of the letters and below them, and goes sideways only about nine tenths of the way. We correct part of that.
- The panel says nothing while a finger rests. But a rest is what tells that a letter is meant, so the gaps are filled in.

The 24 best words get a second look: does the finger pass the letters in this order?

## How well it works

Recordings of real typing and sliding, played through the whole keyboard (`ink/keys/tests/replay.c`):

| | Right |
|---|---|
| Typed quickly with two thumbs | 38 of 39 words |
| Slid | 61 of 64 words; for 63 the right word is at least among the suggestions |

The rules were built with these recordings, so another hand will do worse at first. It is a small sample of one person.

## How to do it for your own panel

1. Record what the touch panel says while somebody types real sentences: time, place, down, up. [`apps/tests/real-typing.json`](../apps/tests/real-typing.json) shows the form.
2. Look at the recordings before you write a rule. Made-up fingers land in the middle of the keys and never join, so they prove nothing.
3. Play them through the whole keyboard after every change, not only through the part that finds words.
4. The keyboard is about 1,900 lines of plain C, and a look through the whole word list takes a few milliseconds.

The keyboard also uses a list of word pairs when there is one (39 of 39 above). It is not part of this project, because its source states no licence: [`apps/words/pairs.py`](../apps/words/pairs.py) says how to make it.
