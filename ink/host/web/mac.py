"""What only a Mac needs. linux.py has the same names."""
import os, subprocess
STATE = os.path.expanduser("~/Library/Application Support/Chalk/web")
LINE = os.path.expanduser("~/Library/Application Support/Chalk/line")      # where `line serve` keeps its door
KEYS = ()                                                                  # Chrome locks its cookies with the keychain, as he is used to
PLACES = ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]                # a program that the system starts has no PATH of his
CHROMES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"]
FILES = os.path.expanduser("~/Kindle/From the Kindle")                      # what comes from the Kindle for him


def to_clipboard(png, words, board="general"):
    """The picture, and the words for whatever takes no pictures. No window opens and nothing takes the focus."""
    script = """ObjC.import('AppKit'); function run(a) { const b = a[2] === 'general' ? $.NSPasteboard.generalPasteboard : $.NSPasteboard.pasteboardWithName(a[2]), d = $.NSData.dataWithContentsOfFile(a[0]);
        if (d.isNil()) throw new Error('no picture'); b.clearContents; b.setDataForType(d, 'public.png'); b.setStringForType($(a[1]), 'public.utf8-plain-text'); }"""
    subprocess.run(["osascript", "-l", "JavaScript", "-e", script, png, words, board], check=True, timeout=10, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
