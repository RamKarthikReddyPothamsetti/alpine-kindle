"""The sound of a film: mpv without a picture and without a window. It is told what to do over a line that only the two of us have, so it ends when we end.
It is also the clock: nobody notices a picture that is 50 ms late, everybody hears a sound that stops."""
import json, os, socket, subprocess, time
from loop import kill, start
from system import tool


class Sound:
    """ready(): it stands at the place it was sent to. place: (ms, the moment that was true), or None."""
    def __init__(self, loop, stream, track, at, speed, mute, changed):
        self.loop, self.changed, self.place, self.ready, self.ended, self.dead, self.hungry = loop, changed, None, False, False, False, False
        self.loaded, self.wanted, self.asks, self.count, self.buffer, self.before = False, None, {}, 0, b"", None
        ours, its = socket.socketpair()
        args = [tool("mpv"), "--no-config", "--no-video", "--no-terminal", "--load-scripts=no", "--ytdl=no", "--sid=no", "--input-media-keys=no", "--input-default-bindings=no", "--keep-open=yes",
                "--hr-seek=yes", "--pause", "--start=%.3f" % (at / 1000), "--speed=%g" % speed, "--mute=%s" % ("yes" if mute else "no"), "--input-ipc-client=fd://%d" % its.fileno()]
        if track: args.append("--aid=%d" % track)
        for option, name in (("--user-agent=", "User-Agent"), ("--referrer=", "Referer")):
            if stream.get("head", {}).get(name): args.append(option + stream["head"][name])
        if os.environ.get("FILM_SILENT"): args.append("--ao=null")       # the tests
        self.p = start([*args, "--", stream["sound"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(its.fileno(),))
        its.close(); self.line = ours; loop.read(ours, self.hears)
        for i, name in enumerate(("eof-reached", "paused-for-cache")): self.say("observe_property", i + 1, name)

    def say(self, *command, id=0):
        try: self.line.sendall(json.dumps({"command": command, "request_id": id}).encode() + b"\n")
        except OSError: self.gone()
    def gone(self):
        if not self.dead: self.dead = True; self.loop.forget(self.line); self.changed()

    def ask(self):
        """Where is it? The answer comes into `place`."""
        if len(self.asks) > 4: return
        self.count += 1; self.asks[self.count] = time.monotonic(); self.say("get_property", "audio-pts", id=self.count)

    def hears(self):
        try: d = self.line.recv(1 << 16)
        except BlockingIOError: return
        except OSError: d = b""
        if not d: self.gone(); return
        *lines, self.buffer = (self.buffer + d).split(b"\n")
        for l in lines:
            try: m = json.loads(l)
            except ValueError: continue
            sent = self.asks.pop(m.get("request_id"), None)
            if sent is not None and m.get("error") == "success" and m.get("data") is not None: self.place = m["data"] * 1000, (sent + time.monotonic()) / 2
            e, was = m.get("event"), (self.ready, self.ended, self.hungry)
            if e == "property-change" and m.get("name") == "eof-reached": self.ended = m.get("data") is True
            elif e == "property-change": self.hungry = m.get("data") is True
            elif e == "playback-restart":
                self.loaded = True
                if self.wanted is not None: at, self.wanted = self.wanted, None; self.seek(at)
                else: self.ready = True
            elif e == "end-file" and m.get("reason") == "error": self.gone(); return
            if was != (self.ready, self.ended, self.hungry): self.changed()

    def seek(self, at):
        self.ready = self.ended = False; self.place = None
        if self.loaded: self.say("seek", at / 1000, "absolute+exact")
        else: self.wanted = at
    def pause(self, on): self.say("set_property", "pause", on)
    def speed(self, v): self.say("set_property", "speed", v)
    def mute(self, on): self.say("set_property", "mute", on)             # it runs on, so the clock stays
    def close(self): self.dead = True; self.loop.forget(self.line); self.line.close(); kill(self.p)
