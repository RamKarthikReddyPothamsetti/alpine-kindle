"""What only a Mac does. linux.py has the same five names."""
import os, subprocess

STATE = os.path.expanduser("~/Library/Application Support/Chalk/line")


def copy(data): subprocess.run(["pbcopy"], input=data, check=True, timeout=10, env={**os.environ, "LC_ALL": "en_US.UTF-8"}) if data else None   # an empty text never empties his clipboard
def paste(): return subprocess.run(["pbpaste"], stdout=subprocess.PIPE, check=True, timeout=10, env={**os.environ, "LC_ALL": "en_US.UTF-8"}).stdout


def sound():      # a system sound, played by a program that opens no window and takes no focus
    subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def notify(title, text):      # never takes the focus; the words go as arguments, so nothing in them is run
    subprocess.Popen(["osascript", "-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run", title, text],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
