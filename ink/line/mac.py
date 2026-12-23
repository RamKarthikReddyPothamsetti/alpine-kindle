"""What only a Mac does. linux.py has the same six names."""
import os, subprocess

STATE = os.path.expanduser("~/Library/Application Support/Chalk/line")


def copy(data): subprocess.run(["pbcopy"], input=data, check=True, timeout=10, env={**os.environ, "LC_ALL": "en_US.UTF-8"}) if data else None   # an empty text never empties his clipboard
def paste(): return subprocess.run(["pbpaste"], stdout=subprocess.PIPE, check=True, timeout=10, env={**os.environ, "LC_ALL": "en_US.UTF-8"}).stdout


PICTURE = """ObjC.import("AppKit");
function run(a) {
    const from = $.NSBitmapImageRep.imageRepWithData($.NSData.dataWithContentsOfFile(a[0]));
    if (from.isNil()) return;
    const item = $.NSPasteboardItem.alloc.init, board = a[2] ? $.NSPasteboard.pasteboardWithName(a[2]) : $.NSPasteboard.generalPasteboard;
    item.setDataForType(from.representationUsingTypeProperties(4, $()), "public.png");
    item.setStringForType(a[1], "public.utf8-plain-text");
    board.clearContents;
    board.writeObjects($([item]));
}"""


def picture(path, type, words, board=""):
    """The picture goes on his clipboard, always as PNG, which every program takes; for a place that takes no picture there are the words. It gives the program that does it,
    which opens no window. board: the name of another clipboard, for tests."""
    return subprocess.Popen(["osascript", "-l", "JavaScript", "-e", PICTURE, path, words, board], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def sound():      # a system sound, played by a program that opens no window and takes no focus
    subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def notify(title, text):      # never takes the focus; the words go as arguments, so nothing in them is run
    subprocess.Popen(["osascript", "-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run", title, text],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
