"""The computer this runs on: its folders, and where its Chrome lies. mac.py and linux.py are the only two files that know the difference."""
import importlib, os, shutil, signal, sys
_here = importlib.import_module(os.environ.get("WEB_SYSTEM") or ("mac" if sys.platform == "darwin" else "linux"))
STATE = os.environ.get("WEB_STATE") or _here.STATE
LINE = os.environ.get("LINE_STATE") or _here.LINE
FILES = os.environ.get("LINE_FILES") or _here.FILES
to_clipboard, KEYS = _here.to_clipboard, _here.KEYS
CHROME = os.environ.get("WEB_CHROME") or next((p for p in _here.CHROMES if os.path.exists(p)), None)


def write(path, data):
    """Whole or not at all, for his eyes only."""
    os.makedirs(os.path.dirname(path), 0o700, exist_ok=True)
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)


class Trouble(Exception):
    """Something he should read: a whole sentence. (../film has the same; its dots.py and source.py ask this file for what they need of the computer.)"""
def tool(name):
    path = shutil.which(name) or shutil.which(name, path=os.pathsep.join(_here.PLACES))
    if not path: raise Trouble("The program %s is missing on your computer." % name)
    return path


def stop(process):
    """Ends a program that we have started in a group of its own, and all that it has started."""
    try: os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError): pass
    process.wait()


def settings():
    """name -> value, from the file `settings` beside this one and from his own."""
    found = {}
    for folder in (os.path.dirname(os.path.abspath(__file__)), STATE):
        try:
            with open(os.path.join(folder, "settings")) as f: found.update(l.split(None, 1) for l in map(str.strip, f) if l and l[0] != "#" and " " in l)
        except OSError: pass
    return found
