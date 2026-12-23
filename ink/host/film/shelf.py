"""The list of films, newest first: one file, which the program that shows films and the one that adds them both change under a lock."""
import contextlib, fcntl, json, os, secrets
import system


class Shelf:
    def __init__(self, folder): self.folder, self.path = folder, os.path.join(folder, "films.json"); os.makedirs(folder, 0o700, exist_ok=True)
    def stamp(self):
        try: s = os.stat(self.path); return s.st_mtime_ns, s.st_size, s.st_ino
        except OSError: return None
    def all(self):
        """What makes no sense is left out; the rest stays."""
        try:
            with open(self.path, encoding="utf-8") as f: films = json.load(f)
        except (OSError, ValueError): return []
        good = lambda f: isinstance(f, dict) and all(isinstance(f.get(k), t) for k, t in (("id", str), ("source", str), ("title", str), ("length", int), ("w", int), ("h", int), ("shape", (int, float)), ("picture", int)))
        return [{"place": 0, "seen": False, "look": "auto", **f} for f in films if good(f)] if isinstance(films, list) else []
    def get(self, id): return next((f for f in self.all() if f["id"] == id), None)

    @contextlib.contextmanager
    def change(self):
        with open(os.path.join(self.folder, "films.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX); films = self.all()
            if not films and os.path.exists(self.path) and open(self.path, "rb").read().split() != [b"[]"]: os.replace(self.path, self.path + ".unreadable-" + secrets.token_hex(3))   # never written over
            yield films
            system.write(self.path, json.dumps(films, ensure_ascii=False, indent=1).encode())
    def put(self, film):
        """To the top; a film that was here before keeps its number and his place."""
        with self.change() as films:
            old = next((f for f in films if f["source"] == film["source"]), {"id": secrets.token_hex(4), "place": 0, "seen": False, "look": "auto"})
            new = {**{k: old[k] for k in ("id", "place", "seen", "look")}, **film}; films[:] = [new, *(f for f in films if f["id"] != new["id"])]
        return new
    def note(self, id, **what):
        with self.change() as films:
            for f in films:
                if f["id"] == id: f.update(what)
    def remove(self, id):
        """Off the list. The file itself is never touched."""
        with self.change() as films: gone = [f for f in films if f["id"] == id]; films[:] = [f for f in films if f["id"] != id]
        return gone[0] if gone else None

    def by_name(self, name, size, folder):
        """A film that he opened in Files on the Kindle: does it lie here, too? A film of the list, or a file that came from the Kindle; name and size must fit."""
        for path in [f["source"] for f in self.all()] + [os.path.join(folder, name)]:
            try:
                if os.path.basename(path) == name and os.path.getsize(path) == size: return path
            except OSError: pass
        return None


def begins_at(f):
    """Where he left it; from the beginning when almost nothing was left."""
    left = f["length"] - f["place"]
    return 0 if left < max(f["length"] * .03, min(20000, f["length"] * .1)) else max(0, f["place"])
