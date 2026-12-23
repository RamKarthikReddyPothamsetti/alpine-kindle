"""The whole chain on pages made by chance (chance.py: a number gives the same page again), with bars, stickers, columns and boxes in boxes: he reads, jumps, and the page changes in front of him in ways nobody has thought of.
Whatever happens: in the end he has every row as a second look shows it, no message is strange, and nothing falls.
  test_chance.py [FIRST LAST]"""
import json, os, random, shutil, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, os.path.dirname(here)]
from bench import Run, ends, note, ok
from chance import Maker, write
from website import Site


ANY = "(() => { const all = [...document.body.querySelectorAll('div, p, ul, li, img, button, span')], e = all[%d %% all.length]; if (!e) return 'nothing'; %s; return e.localName; })()"


def changes(r, m, k):
    """Something that a page may do at any time. Gives its name."""
    n = r.randrange(10 ** 6); what, does = r.choice((("comes in", "e.insertAdjacentHTML('beforebegin', %s)" % json.dumps(m.box(2))), ("goes", "e.remove()"), ("is another colour", "e.style.cssText += ';background:%s;color:%s'" % (m.colour(), m.colour())),
        ("is larger", "e.style.fontSize = '%dpx'" % r.randrange(8, 40)), ("is hidden", "e.style.display = 'none'"), ("moves", "e.style.transform = 'translate(%dpx,%dpx)'" % (r.randrange(-60, 60), r.randrange(-200, 200))), ("goes elsewhere", "document.body.append(e)"),
        ("other words", "e.textContent = %s" % json.dumps(m.words(r.randrange(3, 60)))), ("sticks", "e.style.cssText += ';position:sticky;top:0'"), ("stands", "e.style.cssText += ';position:fixed;left:10px;bottom:%dpx'" % r.randrange(400))))
    return what, "%s: %s" % (what, k.js(ANY % (n, does)))


def main(first, last):
    folder = tempfile.mkdtemp(); shutil.copytree(os.path.join(here, "pages/photos"), folder + "/photos"); site = Site(folder); run = Run(site); k = run.k
    try:
        for seed in range(first, last):
            write(folder, seed, plain=True); r, m, name, n = random.Random(seed), Maker(seed + 10 ** 6), "chance-%d" % seed, k.bytes
            if not run.open(name): continue
            run.right(); did = []
            for _ in range(r.randrange(2, 6)):
                what = r.random()
                if what < .3: k.swipe(r.choice((1, 1, -1)), rest=r.choice((.1, .6))); k.jump(k.place); did.append("swipe")
                elif what < .45: k.jump(r.randrange(max(1, k.rows - k.h))); did.append("jump to %d" % k.place)
                else: did.append(changes(r, m, run)[1])
                if r.random() < .3: time.sleep(r.random() * .5)
            run.name = "%s (%s)" % (name, ", ".join(did)); run.right(); note("sent for a page, kB", (k.bytes - n) / 1000, name)
            if run.pair.notes: ok(False, "%s: %s" % (run.name, run.pair.notes)); run.pair.notes.clear()
        ok(not k.strange, "%d strange messages" % k.strange)
    finally: run.pair.end(); shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__": main(*([int(v) for v in sys.argv[1:3]] or [0, 10])); ends()
