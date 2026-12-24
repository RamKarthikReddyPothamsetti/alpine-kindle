"""What is said in the film at an address, for a film in a page that brings no words of its own.
  said.py ADDRESS     prints {"length": ms, "lines": [[from, to, words], ...]}, in ms of the film; without lines: nobody has written down what is said, or no film is there
A program of its own, so that Web never waits for it. All the work is that of ../film (source.py, words.py), and so is the place where words are kept."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "film"))
import source, words
from loop import Loop


def said(address):
    loop, found = Loop(), {"length": 0, "lines": []}
    def film(stream, d):
        if not d: loop.ending = True; return
        found["length"] = round((d.get("duration") or 0) * 1000); source.site_texts(loop, d, lines)
    def lines(text): found["lines"] = words.parse(text); loop.ending = True
    source.ask_site(loop, address, film); loop.run(); return found


if __name__ == "__main__": print(json.dumps(said(sys.argv[1])))
