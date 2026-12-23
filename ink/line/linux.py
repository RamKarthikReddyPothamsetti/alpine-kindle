"""What only Linux does: Wayland's clipboard, or X11's when there is no Wayland. Needs wl-clipboard (or xclip) and libnotify."""
import os, subprocess

STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "chalk", "line")
WAYLAND = bool(os.environ.get("WAYLAND_DISPLAY"))


def copy(data):      # both programs stay behind to serve the clipboard: their output must not be a pipe of ours, or we would wait for ever
    if data: subprocess.run(["wl-copy", "--type", "text/plain;charset=utf-8"] if WAYLAND else ["xclip", "-selection", "clipboard", "-i"], input=data, check=True, timeout=10,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def picture(path, type, words):      # these two clipboards take one kind of thing at a time, so the words stay in the note
    with open(path, "rb") as f:
        return subprocess.Popen(["wl-copy", "--type", type] if WAYLAND else ["xclip", "-selection", "clipboard", "-t", type, "-i"], stdin=f, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def paste(): return subprocess.run(["wl-paste", "--no-newline"] if WAYLAND else ["xclip", "-selection", "clipboard", "-o"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10).stdout


def sound():      # whichever of the two sound players is there; a computer without sound has nobody to tell
    for play in (["paplay", "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"], ["canberra-gtk-play", "-i", "alarm-clock-elapsed"]):
        try: subprocess.Popen(play, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); return
        except OSError: pass


def notify(title, text):
    try: subprocess.Popen(["notify-send", "--", title, text], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: pass     # a computer without a screen has nobody to tell
