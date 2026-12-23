"""The computer this runs on: its folders, its tools."""
import importlib, os, shutil, sys

_here = importlib.import_module(os.environ.get("FILM_SYSTEM") or ("mac" if sys.platform == "darwin" else "linux"))
STATE = os.environ.get("FILM_STATE") or _here.STATE
LINE = os.environ.get("LINE_STATE") or _here.LINE
FROM_KINDLE = os.environ.get("LINE_FILES") or os.path.expanduser("~/Kindle/From the Kindle")


class Trouble(Exception):
    """Something he should read: a whole sentence."""


def tool(name):
    path = shutil.which(name) or shutil.which(name, path=os.pathsep.join(_here.PLACES))
    if not path: raise Trouble("The program %s is missing on your computer." % name)
    return path


def write(path, data):
    """Whole or not at all, for his eyes only."""
    os.makedirs(os.path.dirname(path), 0o700, exist_ok=True)
    with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)
