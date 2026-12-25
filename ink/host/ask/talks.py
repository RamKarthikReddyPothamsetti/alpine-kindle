"""The talks with Sonnet, in a folder of their own: one JSON file each.
  {"id", "title", "when", "turns": [{"who": "me" or "ai", "text"}, ...]}
Only in his own turns: `ask` (the number of the question, so that it is never asked twice), `passage`, `source` and `around` (what he chose, where it is from, what stands
around it), `why` (there is no answer, and this is the reason). ID.png is the page he saw. A talk that is removed goes to gone/ and can come back; nothing is ever deleted.
The talks of v1.0 have the same form without those extras. They are read once and copied over (take_over); their folder is never written to."""
import json, math, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../line"))
import keep, usage

# Live messages on the channel of the asks (ink/line/PROTOCOL.md). RENAME: "ID tab TITLE"; the answer is the list, as after REMOVE and BRING
TALKS, TALK, REMOVE, BRING, RENAME = 18, 19, 20, 21, 22
SHOWN, MOST, LISTED = 40, 200_000, 2000                     # turns and bytes of a talk that go to the Kindle; talks in the list
OLD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../companion/run/ai")


def valid(id): return isinstance(id, str) and bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", id))
def one_line(text, most): return re.sub(r"[\x00-\x20\x7f-\x9f\u2028\u2029]+", " ", text).strip()[:most]
def part(name, data): data = data.encode("utf-8", "replace") if isinstance(data, str) else data; return b"%s %d\n" % (name.encode(), len(data)) + data


def at_home(state, old=OLD):
    """The talks as the line has them: in its state folder, with those of v1.0 the first time."""
    talks = Talks(os.environ.get("LINE_TALKS") or os.path.join(state, "talks"))
    talks.usage.command = [sys.executable, usage.__file__]
    found = talks.take_over(old)
    if found: print("talks: %d copied from the old folder, %d could not be read" % found, flush=True)
    return talks


class Reader:
    """Only looks: makes no folder and changes no file."""
    def __init__(self, folder): self.folder = folder

    def path(self, id, end=".json"): return os.path.join(self.folder, id + end)

    def load(self, id):
        """The talk, or None: it is not there, or no talk. A broken file stays as it is."""
        try:
            with open(self.path(id), encoding="utf-8") as f: t = json.load(f)
            good = isinstance(t["title"], str) and math.isfinite(t["when"]) and all(n["who"] in ("me", "ai") and isinstance(n["text"], str) for n in t["turns"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError): return None
        return {**t, "id": id} if good else None


class Talks(Reader):
    def __init__(self, folder):
        self.folder, self.gone, self.usage = folder, os.path.join(folder, "gone"), usage.Usage(folder)      # of his account; tests ask nobody
        for d in (folder, self.gone): os.makedirs(d, mode=0o700, exist_ok=True)

    def save(self, talk): keep.write(self.path(talk["id"]), json.dumps(talk, ensure_ascii=False).encode("utf-8", "replace"))

    def take_over(self, old):
        """Copies the talks of an older folder, once. Gives how many were copied and how many could not be read; None: it was done before, or there is no such folder."""
        done = os.path.join(self.folder, ".taken-over")
        if os.path.exists(done) or not os.path.isdir(old): return None
        there, good, bad = Reader(old), 0, 0
        for name in sorted(os.listdir(old)):
            id = name[:-5]
            if not name.endswith(".json") or os.path.lexists(self.path(id)): continue
            t = there.load(id) if valid(id) else None
            if t: self.save(t); good += 1
            else: bad += 1
        keep.write(done, b"%d %d\n" % (good, bad)); return good, bad

    # what answer.py does
    def ask(self, id, ask, question, more, picture=b""):
        """His question goes into the talk, a new one if need be. Gives the talk and the place of the question in it, which is the old place when it was there already."""
        talk = self.load(id)
        if not talk:
            if os.path.lexists(self.path(id)): raise ValueError("a file that is no talk")
            talk = {"id": id, "title": one_line(question + (": " + more["passage"] if more.get("passage") else ""), 60), "when": 0, "turns": []}
        for i, n in enumerate(talk["turns"]):
            if n.get("ask") != ask: continue
            if n.pop("why", None):                                                       # broken off, and nobody has got it: once more from the beginning
                if i + 1 < len(talk["turns"]) and talk["turns"][i + 1]["who"] == "ai": del talk["turns"][i + 1]
                self.save(talk)
            return talk, i
        talk["turns"].append({"who": "me", "text": question, "ask": ask, **{k: v for k, v in more.items() if v}}); talk["when"] = int(time.time())
        if picture: keep.write(self.path(id, ".png"), picture)
        self.save(talk); return talk, len(talk["turns"]) - 1

    def answer(self, id, ask, text, why):
        """The answer behind its question, as far as it came. He may have removed the talk meanwhile: then it stays removed."""
        talk = self.load(id)
        at = next((i for i, n in enumerate(talk["turns"]) if n.get("ask") == ask), None) if talk else None
        if at is None: return
        talk["turns"][at].pop("why", None)
        if why: talk["turns"][at]["why"] = why
        if text: talk["turns"].insert(at + 1, {"who": "ai", "text": text})
        talk["when"] = int(time.time()); self.save(talk)

    # what the Kindle wants to know
    def list(self):
        """A line for each talk, the newest first: id, when, title, with tabs between them."""
        rows = []
        for name in os.listdir(self.folder):
            id = name[:-5]
            t = self.load(id) if name.endswith(".json") and valid(id) else None
            if t and t["turns"]: rows.append((int(t["when"]), id, one_line(t["title"], 200)))
        return "".join("%s\t%d\t%s\n" % (id, when, title) for when, id, title in sorted(rows, reverse=True)[:LISTED]).encode("utf-8", "replace")

    def show(self, id, asking):
        """A talk in parts (NAME LENGTH, the bytes), as an ask is written; of a long one the last turns, and `left` says how many
        came before them. asking: the number of the question that is being answered."""
        t = self.load(id)
        if not t: return part("talk", id)
        out, size = [], 0
        for n in reversed(t["turns"][-SHOWN:]):
            p = b"".join(part(k, n[k]) for k in ("ask", "source", "passage") if isinstance(n.get(k), str)) + part(n["who"], n["text"]) + (part("why", n["why"]) if isinstance(n.get("why"), str) else b"")
            size += len(p)
            if size > MOST and out: break
            out.insert(0, p)
        left = len(t["turns"]) - len(out)
        return part("talk", id) + part("title", one_line(t["title"], 200)) + (part("left", str(left)) if left else b"") + (part("asking", asking) if any(n.get("ask") == asking for n in t["turns"]) else b"") + b"".join(out)

    def move(self, id, back):
        """Into gone/, or out of it. What has the name there goes aside; what is here is never replaced."""
        a, b = (self.gone, self.folder) if back else (self.folder, self.gone)
        for end in (".json", ".png"):
            old, new = os.path.join(a, id + end), os.path.join(b, id + end)
            if not os.path.exists(old) or (back and os.path.exists(new)): continue
            n = 2
            while os.path.exists(new) and os.path.exists(os.path.join(b, "%s.%d%s" % (id, n, end))): n += 1
            if os.path.exists(new): os.replace(new, os.path.join(b, "%s.%d%s" % (id, n, end)))
            os.replace(old, new)

    def rename(self, id, title):
        t = self.load(id) if valid(id) else None
        if t and title: t["title"] = title; self.save(t)

    def hear(self, type, data, asking=""):
        """A message from the Kindle; gives (type, bytes) to send back, or None."""
        id, _, title = data.decode("utf-8", "replace").partition("\t")
        if type in (REMOVE, BRING) and valid(id): self.move(id, type == BRING)
        if type == RENAME: self.rename(id, one_line(title, 120))
        if type in (TALKS, REMOVE, BRING, RENAME): return TALKS, self.list()
        if type == TALK and valid(id): return TALK, self.show(id, asking)
        if type == usage.USAGE: return self.usage.ask()
        return None
