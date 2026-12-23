"""A page for his computer (two fingers up): a note with title, address, what he sees and the whole text, and beside it the picture of what he sees. LATEST.md is always the newest: an agent that knows nothing else finds it."""
import os, re, time
import keep


def put(folder, title, address, seen, text, png, now=None):
    """Whole or not at all, never over something else. Gives the paths of the note and of the picture."""
    now = now or time.localtime(); os.makedirs(folder, exist_ok=True); name = title.strip() or re.sub(r"^https?://", "", address) or "A page"
    stem, n, end = keep.clean(time.strftime("%Y-%m-%d %H.%M ", now) + name[:90]), 1, ""
    while any(os.path.lexists(os.path.join(folder, stem + end + kind)) for kind in (".md", ".png")): n += 1; end = " %d" % n
    note, picture = (os.path.join(folder, stem + end + kind) for kind in (".md", ".png"))
    head = "# %s\n\n- kind: web page\n- app: Web\n- source: %s\n- time: %s\n- picture: %s\n\n---\n\n" % (" ".join(name.split()), address, time.strftime("%Y-%m-%d %H:%M", now), os.path.basename(picture))
    words = (head + "## On the screen\n\n%s\n\n## The whole page\n\n%s\n" % (seen, text)).encode()
    keep.write(picture, png); keep.write(note, words); keep.write(os.path.join(folder, "LATEST.md"), words); return note, picture
