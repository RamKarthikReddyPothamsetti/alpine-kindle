"""What only Linux needs. mac.py has the same names."""
import os, subprocess
_notes = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
STATE, LINE = os.path.join(_notes, "chalk", "web"), os.path.join(_notes, "chalk", "line")
KEYS = ("--password-store=basic",)      # nobody is there who could open a keyring for Chrome
PLACES = ["/usr/local/bin", "/usr/bin", os.path.expanduser("~/.local/bin")]
CHROMES = ["/usr/bin/" + n for n in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser")]
FILES = os.path.expanduser("~/Kindle/From the Kindle")


def to_clipboard(png, words, board="general"):
    """The picture only: here one program can offer one kind of thing."""
    program = ["wl-copy", "--type", "image/png"] if os.environ.get("WAYLAND_DISPLAY") else ["xclip", "-selection", "clipboard", "-t", "image/png"]
    with open(png, "rb") as f: subprocess.run(program, stdin=f, check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
