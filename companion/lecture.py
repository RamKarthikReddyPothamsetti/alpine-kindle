#!/usr/bin/env python3
"""Turn a recorded lecture video into still grey PNG slides and slides.json."""
import argparse
import html
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import zlib
from collections import deque

# Analysis samples 5 frames a second; everything below is in analysis pixels.
DT = 0.2
ANALYSIS_MAX = 96
BLOCK = 4
PIX = 20          # grey change of one analysis pixel that counts as changed
STILL_TOL = 0.01  # area changed between samples that still counts as still
SIG_STILL = 2.5   # mean block-brightness change per sample that counts as still
MOTION_ENTER = 0.8
MOTION_EXIT_STILL = 0.6
FADE_STREAK = 5   # five changing samples in a row (1 s) makes a slow fade
CONFIRM_TIME = 1.5
CHANGE_AREA = 0.04
CONTENT_TOL = 30
BG_TOL = 25
PRESERVE_TOL = 35
PRESERVE_RATIO = 0.85
DUP_TOL = 0.02
ABRUPT_SIG = 35.0


def probe(video):
    """Return (width, height, duration or None); raise ValueError with a clear reason."""
    if not os.path.isfile(video):
        raise ValueError(f"file not found: {video}")
    cmd = ["ffprobe", "-v", "error", "-show_entries",
           "format=duration:stream=codec_type,width,height,duration", "-of", "json", video]
    try:
        p = subprocess.run(cmd, capture_output=True)
    except OSError as e:
        raise ValueError(f"cannot run ffprobe: {e}")
    if p.returncode != 0:
        msg = p.stderr.decode(errors="replace").strip().splitlines()
        detail = msg[-1] if msg else "unreadable file"
        raise ValueError(f"broken or unreadable video: {detail}")
    try:
        info = json.loads(p.stdout.decode(errors="replace") or "{}")
    except ValueError:
        raise ValueError("broken video: ffprobe gave no usable information")
    streams = info.get("streams") or []
    vids = [s for s in streams if s.get("codec_type") == "video"]
    if not vids:
        raise ValueError("file has no video stream")
    v = vids[0]
    try:
        w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    except (TypeError, ValueError):
        w = h = 0
    if w <= 0 or h <= 0:
        raise ValueError("broken video stream: no usable frame size")
    dur = None
    for val in (v.get("duration"), (info.get("format") or {}).get("duration")):
        try:
            d = float(val)
            if d > 0 and d != float("inf"):
                dur = d
                break
        except (TypeError, ValueError):
            pass
    return w, h, dur


def srt_time(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000.0


def parse_srt(text):
    cues = []
    pat = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = [ln.strip() for ln in block.strip().split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            m = pat.search(ln)
            if m:
                a = srt_time(*m.group(1, 2, 3, 4))
                b = srt_time(*m.group(5, 6, 7, 8))
                body = " ".join(lines[i + 1:])
                body = clean_cue(body)
                if body and b > a:
                    cues.append((a, b, body))
                break
    return cues


def parse_vtt(text):
    cues = []
    pat = re.compile(r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)\s*-->\s*(?:(\d+):)?(\d+):(\d+)[.,](\d+)")
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = [ln.strip() for ln in block.strip().split("\n") if ln.strip()]
        if not lines or lines[0].upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        for i, ln in enumerate(lines):
            m = pat.search(ln)
            if m:
                h1 = int(m.group(1) or 0)
                a = h1 * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4).ljust(3, "0")[:3]) / 1000.0
                h2 = int(m.group(5) or 0)
                b = h2 * 3600 + int(m.group(6)) * 60 + int(m.group(7)) + int(m.group(8).ljust(3, "0")[:3]) / 1000.0
                body = clean_cue(" ".join(lines[i + 1:]))
                if body and b > a:
                    cues.append((a, b, body))
                break
    return cues


def clean_cue(s):
    s = re.sub(r"<[^>]*>", "", s)
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_word(w):
    return re.sub(r"[^\w']+", "", w.lower())


def clean_cues(cues):
    """Drop rolling repeats: cue N+1 that starts with the end of what is already said keeps only the news."""
    out, recent = [], []
    for a, b, s in cues:
        s = clean_cue(s)
        s = re.sub(r"^>>\s*", "", s)
        words = s.split()
        if not words:
            continue
        # the same line twice inside one cue
        half = len(words) // 2
        if half and [_norm_word(w) for w in words[:half]] == [_norm_word(w) for w in words[half:]]:
            words = words[:half]
        recent_norm = [_norm_word(w) for w in recent]
        cur_norm = [_norm_word(w) for w in words]
        overlap = 0
        for k in range(min(len(recent_norm), len(cur_norm)), 0, -1):
            if recent_norm[-k:] == cur_norm[:k]:
                overlap = k
                break
        if overlap:
            words = words[overlap:]
        if not words:
            continue
        out.append((a, b, " ".join(words)))
        recent.extend(words)
        if len(recent) > 120:
            recent = recent[-120:]
    return out


def find_subtitles(video):
    """Path of the subtitle file beside the video (.srt first, then .vtt), or None."""
    base = os.path.splitext(video)[0]
    for ext in (".srt", ".vtt"):
        for path in (base + ext, video + ext):
            if os.path.isfile(path):
                return path
    return None


def load_subtitles(video):
    path = find_subtitles(video)
    if path is None:
        return []
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            return (parse_srt if path.endswith(".srt") else parse_vtt)(f.read())
    except OSError:
        return []


_TAG_AT = re.compile(r"<(\d+):(\d+):(\d+)[.,](\d+)>")


def parse_vtt_words(text):
    """Words with their own start times from a VTT with inline time tags (YouTube's automatic captions); [] when there are none."""
    if not _TAG_AT.search(text):
        return []
    words = []
    pat = re.compile(r"(?:(\d+):)?(\d+):(\d+)[.,](\d+)\s*-->")
    for block in re.split(r"\n\n+", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = block.strip("\n").split("\n")
        m = None
        for i, ln in enumerate(lines):
            m = pat.search(ln)
            if m:
                rest = lines[i + 1:]
                break
        if not m:
            continue
        a = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4).ljust(3, "0")[:3]) / 1000.0
        for ln in rest:
            if not _TAG_AT.search(ln):
                continue
            t, pos = a, 0
            for tm in _TAG_AT.finditer(ln):
                for w in html.unescape(re.sub(r"<[^>]*>", "", ln[pos:tm.start()])).split():
                    words.append((t, w))
                t = int(tm.group(1)) * 3600 + int(tm.group(2)) * 60 + int(tm.group(3)) + int(tm.group(4).ljust(3, "0")[:3]) / 1000.0
                pos = tm.end()
            for w in html.unescape(re.sub(r"<[^>]*>", "", ln[pos:])).split():
                words.append((t, w))
    words.sort(key=lambda x: x[0])
    return words


def text_for(cues, start, end):
    if not cues:
        return ""
    out = []
    for a, b, s in cues:
        if a < end - 1e-6 and b > start + 1e-6:
            out.append(s)
    return " ".join(out)


class Analyzer:
    def __init__(self, video, w, h, duration):
        self.video = video
        self.duration = duration
        s = min(ANALYSIS_MAX / float(max(w, h)), 1.0)
        self.w = max(8, int(round(w * s)))
        self.h = max(8, int(round(h * s)))
        self.N = self.w * self.h
        self.bw = (self.w + BLOCK - 1) // BLOCK
        self.bh = (self.h + BLOCK - 1) // BLOCK
        self.nb = self.bw * self.bh
        self.all_mask = (1 << self.nb) - 1
        self.blocks = []
        for by in range(self.bh):
            y0, y1 = by * BLOCK, min(self.h, (by + 1) * BLOCK)
            for bx in range(self.bw):
                x0, x1 = bx * BLOCK, min(self.w, (bx + 1) * BLOCK)
                inds = []
                for y in range(y0, y1):
                    base = y * self.w
                    inds.extend(range(base + x0, base + x1))
                self.blocks.append(inds)
        self.nlen = [len(x) for x in self.blocks]
        self.move_min = [max(1, n // 4) for n in self.nlen]
        left = 0
        right = 0
        for by in range(self.bh):
            left |= 1 << (by * self.bw)
            right |= 1 << (by * self.bw + self.bw - 1)
        self.not_left = self.all_mask & ~left
        self.not_right = self.all_mask & ~right
        self.hist = deque(maxlen=5)
        self.prev = None
        self.prev_time = 0.0
        self.prev_sig = None
        self.prev_active = 0
        self.active_mask = 0
        self.mode = "normal"
        self.entries = []
        self.current = None
        self.motion_start = 0.0
        self.ring = deque(maxlen=16)
        self.run_active = False
        self.run_confirmed = False
        self.run_start_time = 0.0
        self.run_streak = 0
        self.nonstill_streak = 0
        self.depart_time = None
        self.f_run_active = False
        self.f_run_start_time = 0.0
        self.f_run_start_frame = None
        self.last_time = 0.0
        self.last_frame = None
        self.frames = 0
        self.proc = None
        self.stderr_chunks = []
        self.err_thread = None

    def sig_of(self, frame):
        return [sum(frame[i] for i in inds) / n for inds, n in zip(self.blocks, self.nlen)]

    def feed_first(self, t, frame):
        self.frames = 1
        sig = self.sig_of(frame)
        self.current = {"start": 0.0, "final_time": 0.0, "final_frame": frame,
                        "final_mask": 0, "ref": frame, "confirmed": False}
        self.ref_ignored = False
        self.run_active = True
        self.run_confirmed = False
        self.run_start_time = 0.0
        self.nonstill_streak = 0
        self.depart_time = None
        self.last_time = t
        self.last_frame = frame
        self.ring.append((t, frame, 0))
        self.prev = frame
        self.prev_time = t
        self.prev_sig = sig
        self.prev_active = 0
        self.active_mask = 0
        self.sig_cur = sig

    def block_counts(self, a, b):
        counts = [0] * self.nb
        sig = [0.0] * self.nb
        for k, inds in enumerate(self.blocks):
            counts[k] = sum(1 for i in inds if abs(b[i] - a[i]) > PIX)
            sig[k] = sum(b[i] for i in inds) / self.nlen[k]
        return counts, sig

    def compare_masked(self, a, b, mask):
        """Pixels in unmasked blocks where a and b differ; returns (count, total_pixels)."""
        changed = 0
        for k, inds in enumerate(self.blocks):
            if (mask >> k) & 1:
                continue
            changed += sum(1 for i in inds if abs(a[i] - b[i]) > PIX)
        return changed

    def is_additive(self, old, new, mask):
        # Dominant background of old and new, then old content must still be there.
        hist_o = [0] * 256
        hist_n = [0] * 256
        for k, inds in enumerate(self.blocks):
            if (mask >> k) & 1:
                continue
            for i in inds:
                hist_o[old[i]] += 1
                hist_n[new[i]] += 1
        bg_o = max(range(256), key=hist_o.__getitem__)
        bg_n = max(range(256), key=hist_n.__getitem__)
        if abs(bg_o - bg_n) > BG_TOL:
            return False
        old_content = 0
        kept = 0
        for k, inds in enumerate(self.blocks):
            if (mask >> k) & 1:
                continue
            for i in inds:
                if abs(old[i] - bg_o) > CONTENT_TOL:
                    old_content += 1
                    if abs(new[i] - old[i]) <= PRESERVE_TOL:
                        kept += 1
        if old_content == 0:
            return True
        return kept >= PRESERVE_RATIO * old_content

    def handle_stable(self, t, frame, mask, run_start, run_streak, depart):
        cur = self.current
        changed = self.compare_masked(frame, cur["ref"], mask)
        changed_frac = changed / float(self.N)
        if changed_frac <= CHANGE_AREA:
            cur["ref"] = frame
            if not self.ref_ignored:
                cur["final_time"] = t
                cur["final_frame"] = frame
                cur["final_mask"] = mask
            cur["confirmed"] = True
            self.depart_time = None
            self.run_confirmed = True
            return
        if self.is_additive(cur["ref"], frame, mask):
            # The slide grew (one more line). The earlier state is an entry of its own, marked "grew":
            # book mode decides by the words said whether both stay; the old mode joins them.
            grow_at = depart if depart is not None else run_start
            if grow_at > cur["start"] + 1e-6 and cur["confirmed"]:
                self.entries.append({
                    "start": cur["start"], "end": grow_at,
                    "final_time": cur["final_time"], "final_frame": cur["final_frame"],
                    "final_mask": cur["final_mask"], "grew": True,
                })
                self.current = {"start": grow_at, "final_time": t, "final_frame": frame,
                                "final_mask": mask, "ref": frame, "confirmed": True}
                cur = self.current
            cur["ref"] = frame
            cur["final_time"] = t
            cur["final_frame"] = frame
            cur["final_mask"] = mask
            cur["confirmed"] = True
            self.ref_ignored = False
            self.depart_time = None
            self.run_confirmed = True
            return
        if run_streak >= FADE_STREAK:
            # A slow fade is not a slide change. A blank opening picture that
            # fades into the first real picture becomes that first slide.
            old = cur["ref"]
            blank = (max(old) - min(old)) <= 12
            if not self.entries and blank:
                cur["ref"] = frame
                cur["final_time"] = t
                cur["final_frame"] = frame
                cur["final_mask"] = mask
                cur["confirmed"] = True
                self.ref_ignored = False
            else:
                cur["ref"] = frame
                cur["confirmed"] = True
                self.ref_ignored = True
            self.depart_time = None
            self.run_confirmed = True
            return
        new_start = depart if depart is not None else run_start
        if new_start < cur["start"]:
            new_start = cur["start"]
        if not cur["confirmed"] and not self.entries:
            # Throw away a short unconfirmed opening picture.
            new_start = min(new_start, cur["start"])
        else:
            self.entries.append({
                "start": cur["start"], "end": new_start,
                "final_time": cur["final_time"], "final_frame": cur["final_frame"],
                "final_mask": cur["final_mask"],
            })
        self.current = {"start": new_start, "final_time": t, "final_frame": frame,
                        "final_mask": mask, "ref": frame, "confirmed": True}
        self.ref_ignored = False
        self.depart_time = None
        self.run_confirmed = True

    def enter_motion(self, t, frame, mask):
        cur = self.current
        start = self.depart_time
        if start is None:
            start = 0.0 if cur is not None and cur["start"] == 0.0 else t
        if cur is not None:
            if cur["start"] >= start - 1e-6:
                start = min(start, cur["start"])
            else:
                self.entries.append({
                    "start": cur["start"], "end": start,
                    "final_time": cur["final_time"], "final_frame": cur["final_frame"],
                    "final_mask": cur["final_mask"],
                })
        self.current = None
        self.mode = "motion"
        self.motion_start = start
        self.f_run_active = False
        self.f_run_start_time = 0.0
        self.f_run_start_frame = None
        self.depart_time = None
        self.ref_ignored = False

    def exit_motion(self, t, frame, mask):
        s1_time = self.f_run_start_time
        s0_time, s0_frame = None, None
        for rt, rf, _rm in reversed(self.ring):
            if rt < s1_time - 1e-9:
                s0_time, s0_frame = rt, rf
                break
        if s0_frame is None:
            s0_time, s0_frame = s1_time, self.f_run_start_frame
        self.entries.append({
            "start": self.motion_start, "end": s1_time,
            "final_time": s0_time, "final_frame": s0_frame, "final_mask": 0, "motion": True,
        })
        self.current = {"start": s1_time, "final_time": t, "final_frame": frame,
                        "final_mask": mask, "ref": self.f_run_start_frame,
                        "confirmed": True}
        self.ref_ignored = False
        self.mode = "normal"
        self.run_active = True
        self.run_confirmed = True
        self.run_start_time = s1_time
        self.run_streak = 0
        self.nonstill_streak = 0
        self.depart_time = None
        self.f_run_active = False

    def feed(self, t, frame):
        self.frames += 1
        prev = self.prev
        counts, sig = self.block_counts(prev, frame)
        moving = 0
        for k, c in enumerate(counts):
            if c >= self.move_min[k]:
                moving |= (1 << k)
        self.hist.append(moving)
        h = list(self.hist)
        while len(h) < 5:
            h.append(0)
        a, b, c, d, e = h[-5:]
        active = ((a & b & c) | (a & b & d) | (a & b & e) | (a & c & d) |
                  (a & c & e) | (a & d & e) | (b & c & d) | (b & c & e) |
                  (b & d & e) | (c & d & e))
        # One block of margin covers moving edges and codec ringing around them.
        active |= ((active & self.not_left) >> 1) | ((active & self.not_right) << 1)
        active |= ((active << self.bw) | (active >> self.bw)) & self.all_mask
        active &= self.all_mask
        active_frac = active.bit_count() / float(self.nb)
        union = self.prev_active | active

        sum_counts = sum(counts)
        full_changed = sum_counts / float(self.N)
        full_sig = sum(abs(sig[k] - self.prev_sig[k]) for k in range(self.nb)) / float(self.nb)

        sum_non = 0
        sig_non = 0.0
        n_non = 0
        for k in range(self.nb):
            if not ((union >> k) & 1):
                sum_non += counts[k]
                sig_non += abs(sig[k] - self.prev_sig[k])
                n_non += 1
        step_changed = sum_non / float(self.N)
        if n_non:
            step_sig = sig_non / n_non
        else:
            step_sig = 0.0
        step_still = (active_frac < MOTION_ENTER and n_non >= 0.2 * self.nb and
                      step_changed <= STILL_TOL and step_sig <= SIG_STILL)

        if self.mode == "normal":
            if active_frac >= MOTION_ENTER:
                self.enter_motion(t, frame, active)
            else:
                if step_still:
                    if not self.run_active:
                        self.run_active = True
                        self.run_start_time = self.prev_time
                        self.run_streak = self.nonstill_streak
                        self.run_confirmed = False
                        self.nonstill_streak = 0
                    else:
                        self.nonstill_streak = 0
                    cur = self.current
                    if cur is not None and self.run_confirmed and not self.ref_ignored:
                        cur["final_time"] = t
                        cur["final_frame"] = frame
                        cur["final_mask"] = active
                    if (cur is not None and not self.run_confirmed and
                            t - self.run_start_time >= CONFIRM_TIME - 1e-6):
                        self.run_confirmed = True
                        self.handle_stable(t, frame, active, self.run_start_time,
                                           self.run_streak, self.depart_time)
                else:
                    was_confirmed = self.run_confirmed
                    was_active = self.run_active
                    abrupt = step_changed > CHANGE_AREA and step_sig > ABRUPT_SIG
                    self.run_active = False
                    self.run_confirmed = False
                    if was_active:
                        # A still run (confirmed or still waiting) was interrupted.
                        self.nonstill_streak = 1
                        if (not was_confirmed and self.prev_time == 0.0
                                and self.run_start_time == 0.0):
                            self.depart_time = 0.0
                        else:
                            self.depart_time = t
                    elif abrupt:
                        # A hard cut ends an ongoing change, e.g. a fade to black.
                        self.nonstill_streak = 1
                        if (self.prev_time == 0.0 and self.run_start_time == 0.0
                                and self.depart_time in (None, 0.0)):
                            self.depart_time = 0.0
                        else:
                            self.depart_time = t
                    else:
                        self.nonstill_streak += 1
                        if self.depart_time is None:
                            self.depart_time = t
        else:  # mode == "motion"
            full_still = full_changed <= STILL_TOL and full_sig <= SIG_STILL
            if full_still:
                if not self.f_run_active:
                    self.f_run_active = True
                    self.f_run_start_time = self.prev_time
                    self.f_run_start_frame = prev
                if t - self.f_run_start_time >= MOTION_EXIT_STILL - 1e-6:
                    self.exit_motion(t, frame, active)
            else:
                self.f_run_active = False

        self.ring.append((t, frame, active))
        self.prev = frame
        self.prev_time = t
        self.prev_sig = sig
        self.prev_active = active
        self.active_mask = active
        self.last_time = t
        self.last_frame = frame

    def _err_reader(self, stream):
        while True:
            data = stream.read(4096)
            if not data:
                break
            self.stderr_chunks.append(data)
            if len(self.stderr_chunks) > 64:
                del self.stderr_chunks[:32]

    def run(self):
        vf = "fps=5,scale=%d:%d:flags=area,format=gray" % (self.w, self.h)
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", self.video, "-an", "-sn", "-dn",
               "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as e:
            raise ValueError(f"cannot run ffmpeg: {e}")
        self.err_thread = threading.Thread(target=self._err_reader, args=(self.proc.stderr,), daemon=True)
        self.err_thread.start()
        frame_bytes = self.N
        idx = 0
        while True:
            data = self.proc.stdout.read(frame_bytes)
            if not data:
                break
            if len(data) != frame_bytes:
                self.proc.kill()
                self.proc.wait()
                raise ValueError("video is cut or broken (partial frame at end)")
            t = idx * DT
            if idx == 0:
                self.feed_first(t, data)
            else:
                self.feed(t, data)
            idx += 1
        rc = self.proc.wait()
        self.err_thread.join(timeout=1.0)
        err = b"".join(self.stderr_chunks).decode(errors="replace").strip()
        if rc != 0:
            detail = err.splitlines()[-1] if err else f"ffmpeg exited with code {rc}"
            raise ValueError(f"video is broken or cut: {detail}")
        if err:
            detail = err.splitlines()[-1]
            raise ValueError(f"video is broken or cut: {detail}")
        if idx == 0:
            raise ValueError("no video frames could be read (broken or cut file)")
        # Reject a file whose declared video length is much longer than what decoded.
        if self.duration and idx * DT < self.duration - max(1.0, 0.1 * self.duration):
            raise ValueError("video is cut: it ends before its declared length")
        self.frame_count = idx

    def finish(self):
        total = self.duration if self.duration and self.duration > 0 else self.frames * DT
        if total < self.last_time:
            total = self.last_time + DT
        if self.mode == "motion":
            s0_time, s0_frame = self.last_time, self.last_frame
            if self.f_run_active and self.f_run_start_frame is not None:
                # Ended just as a still picture began: keep the last moving frame.
                for rt, rf, _rm in reversed(self.ring):
                    if rt < self.f_run_start_time - 1e-9:
                        s0_time, s0_frame = rt, rf
                        break
                else:
                    s0_time, s0_frame = self.f_run_start_time, self.f_run_start_frame
            self.entries.append({
                "start": self.motion_start, "end": total,
                "final_time": s0_time, "final_frame": s0_frame, "final_mask": 0, "motion": True,
            })
        elif self.current is not None:
            cur = self.current
            self.entries.append({
                "start": cur["start"], "end": total,
                "final_time": cur["final_time"], "final_frame": cur["final_frame"],
                "final_mask": cur["final_mask"],
            })
        # Keep entries ordered and within the video.
        out = []
        for e in self.entries:
            st = max(0.0, min(e["start"], total))
            en = max(st, min(e["end"], total))
            if out and st < out[-1]["end"]:
                st = out[-1]["end"]
                en = max(st, en)
            if en - st <= 1e-6 and out:
                continue
            e["start"], e["end"] = st, en
            out.append(e)
        self.entries = out
        return total


def run_ffmpeg(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode, p.stdout, p.stderr.decode(errors="replace").strip()


def extract_frame(video, t, width, height):
    vf = ("scale=%d:%d:force_original_aspect_ratio=decrease:flags=lanczos,"
          "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black,format=gray" % (width, height, width, height))
    attempts = [max(0.0, t), max(0.0, t - 0.15), max(0.0, t - 0.4)]
    last_err = ""
    for tt in attempts:
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", "%.3f" % tt,
               "-i", video, "-an", "-sn", "-dn", "-frames:v", "1", "-vf", vf,
               "-f", "rawvideo", "-pix_fmt", "gray", "-"]
        rc, out, err = run_ffmpeg(cmd)
        if rc == 0 and len(out) == width * height:
            return out
        last_err = err or f"ffmpeg code {rc}"
    raise ValueError(f"cannot read frame at {t:.2f}s: {last_err}")


def write_png(path, data, w, h, levels=16):
    # Map 0..255 to 16 evenly spaced greys for an e-ink panel.
    lut = bytes(int(round(i * (levels - 1) / 255.0) * 255.0 / (levels - 1)) for i in range(256))
    q = data.translate(lut)
    stride = w
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(q[y * stride:(y + 1) * stride])

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload +
                struct.pack(">I", zlib.crc32(tag + payload) & 0xffffffff))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".png-", suffix=".part", dir=folder)
    try:
        with os.fdopen(fd, "wb") as f: f.write(png); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path); tmp = None
    finally:
        if tmp:
            try: os.unlink(tmp)
            except OSError: pass


# ---- book mode: which pictures are slides, where the bars are, what is the same slide ----------------------

BAR_TOL = 18        # grey distance that still counts as the same flat colour
BAR_SHARE = 0.93    # share of a line in the bar colour for the line to be bar
BAR_GAP = 20        # a bar must differ from the picture's own background by this much, else it is not cut
BAR_DARK = 70       # a bar deeper than the thin frame line at the edge must be this dark
BAR_FRAME = 10      # lines at the very edge may have any colour (a thin frame round the picture)
BAR_PAD = 2         # extra lines cut next to a bar (blur of the edge)
SCREEN_FLAT = 0.70  # a screen picture: its three commonest greys fill this share
SCREEN_EDGE = 0.55  # ... and at most this share of the dots lies on an edge (camera pictures of a board are low in edges too, so this is a weak test)
SLIDES_FILM = 0.20  # share of the time on screen pictures from which the film counts as one with slides
BOARD_EVERY = 100.0 # seconds: a film without slides keeps about one picture per 2 minutes
BOARD_CHANGE = 0.5  # ... or more, when this share of the picture changed
SAME_CORR = 0.93    # pictures this alike (same slide, dimmed or with a ring) are one slide
GREW_WORDS = 40     # a slide that only grew replaces the earlier one when its words are fewer than this
DIM_STEP = 60       # a spotlight makes the slide this much darker on average (grey levels)
DIM_POLARITY = 0.5  # and this share of its marks keep their side of the ground grey
DIM_LAYOUT = 0.45   # and keeps this share of its layout
BLANK_STD = 5.0     # a picture with less contrast than this (grey levels) is an empty frame, no slide
FP_W, FP_H = 96, 54
MAX_UP = 2.0        # a slide is never enlarged more than this

_NEAR = {}


def _near(c):
    t = _NEAR.get(c)
    if t is None:
        t = _NEAR[c] = bytes(1 if abs(v - c) <= BAR_TOL else 0 for v in range(256))
    return t


def grab_native(video, t, w, h):
    """One frame as it is in the film: w*h grey bytes."""
    last = ""
    for tt in (max(0.0, t), max(0.0, t - 0.15), max(0.0, t - 0.4)):
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-ss", "%.3f" % tt, "-i", video, "-an", "-sn", "-dn",
               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
        rc, out, err = run_ffmpeg(cmd)
        if rc == 0 and len(out) == w * h:
            return out
        last = err or "ffmpeg code %d" % rc
    raise ValueError("cannot read frame at %.2f s: %s" % (t, last))


def _smooth_peaks(hist, n):
    """Shares of the three commonest grey bands (5 greys wide) and the grey of the first."""
    sm = [sum(hist[max(0, g - 2):g + 3]) for g in range(256)]
    shares, first = [], None
    for _ in range(3):
        g = max(range(256), key=sm.__getitem__)
        shares.append(sm[g] / float(n))
        if first is None:
            first = g
        for k in range(max(0, g - 6), min(256, g + 7)):
            sm[k] = 0
    return shares, first


def find_box(data, w, h):
    """The picture without flat bars at its four sides: (x0, y0, x1, y1). Only bars that differ from the picture's background."""
    def background(x0, x1, y0, y1):
        mid = b"".join(data[y * w + x0:y * w + x1:2] for y in range(y0, y1, 4)) or data[:1]
        hist = [0] * 256
        for v in mid:
            hist[v] += 1
        return _smooth_peaks(hist, max(1, len(mid)))[1]

    bg = background(w // 6, 5 * w // 6, 0, h)

    def strip(get, limit, n_other):
        # lines from the edge inward: each flat in a colour of its own that is far from the background;
        # up to 3 odd lines (a blended edge) are skipped when a bar line follows
        need = BAR_SHARE * n_other
        k = miss = ok = 0
        while k < limit:
            line = get(k)
            c = max(set(line[::max(1, len(line) // 64)]), key=line.count)
            if abs(c - bg) > BAR_GAP and (c < BAR_DARK or k < BAR_FRAME) and line.translate(_near(c)).count(1) >= need:
                ok, miss = k + 1, 0
            else:
                miss += 1
                if miss > 3:
                    break
            k += 1
        return ok + BAR_PAD if ok else 0

    col = lambda x: data[x::w]
    lx = strip(col, int(w * 0.45), h)
    rx = strip(lambda k: col(w - 1 - k), int(w * 0.45), h)
    x0, x1 = lx, w - rx
    bg = background(x0, x1, 0, h)
    row = lambda y: data[y * w + x0:y * w + x1]
    ty = strip(row, int(h * 0.45), x1 - x0)
    by = strip(lambda k: row(h - 1 - k), int(h * 0.45), x1 - x0)
    y0, y1 = ty, h - by
    if x1 - x0 < w * 0.2 or y1 - y0 < h * 0.2:
        return 0, 0, w, h
    return x0, y0, x1, y1


def look_of(data, w, h, box):
    """What the picture inside box looks like: kind 'screen' (flat areas, few greys, sharp edges) or 'camera'."""
    x0, y0, x1, y1 = box
    rows = [data[y * w + x0:y * w + x1:2] for y in range(y0, y1, 3)]
    sample = b"".join(rows)
    hist = [0] * 256
    for v in sample:
        hist[v] += 1
    shares, dom = _smooth_peaks(hist, max(1, len(sample)))
    edge = tot = 0
    for r in rows:
        edge += sum(1 for a, b in zip(r, r[2:]) if a - b > 14 or b - a > 14)
        tot += max(0, len(r) - 2)
    edge = edge / float(max(1, tot))
    flat = sum(shares)
    kind = "screen" if (flat >= SCREEN_FLAT and edge <= SCREEN_EDGE) else "camera"
    return {"kind": kind, "flat": round(flat, 3), "edge": round(edge, 3), "dom": dom}


def render_picture(raw, w, h, box, out_w, out_h, invert, want_final=True):
    """Cut box out of the raw frame with ffmpeg; returns (final grey bytes or None, 96x54 fingerprint bytes)."""
    import tempfile
    x0, y0, x1, y1 = box
    fd, fp_path = tempfile.mkstemp(prefix=".fp-")
    os.close(fd)
    try:
        fc = "[0:v]crop=%d:%d:%d:%d,split=2[a][b];[b]scale=%d:%d:flags=area[o2]" % (x1 - x0, y1 - y0, x0, y0, FP_W, FP_H)
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "%dx%d" % (w, h), "-i", "-"]
        if want_final:
            fc += ";[a]scale=%d:%d:flags=lanczos[o1]" % (out_w, out_h)
            cmd += ["-filter_complex", fc, "-map", "[o1]", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
                    "-map", "[o2]", "-f", "rawvideo", "-pix_fmt", "gray", "-y", fp_path]
        else:
            fc = fc.replace("split=2[a][b]", "split=2[a][b];[a]nullsink") if False else fc
            cmd += ["-filter_complex", "[0:v]crop=%d:%d:%d:%d,scale=%d:%d:flags=area[o2]" % (x1 - x0, y1 - y0, x0, y0, FP_W, FP_H),
                    "-map", "[o2]", "-f", "rawvideo", "-pix_fmt", "gray", "-y", fp_path]
        p = subprocess.run(cmd, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode != 0:
            raise ValueError("cannot cut the picture: " + p.stderr.decode(errors="replace").strip()[-200:])
        fp = open(fp_path, "rb").read()
        final = p.stdout if want_final else None
        if final is not None and len(final) != out_w * out_h:
            raise ValueError("cut picture has a wrong size")
        if len(fp) != FP_W * FP_H:
            raise ValueError("fingerprint has a wrong size")
        if final is not None and invert:
            final = final.translate(bytes(255 - i for i in range(256)))
        return final, fp
    finally:
        try:
            os.unlink(fp_path)
        except OSError:
            pass


def correlation(a, b):
    """Pearson correlation of two equally long grey byte strings; 1.0 for the same picture up to brightness and contrast."""
    n = len(a)
    ma, mb = sum(a) / float(n), sum(b) / float(n)
    saa = sbb = sab = 0.0
    for x, y in zip(a, b):
        x -= ma
        y -= mb
        saa += x * x
        sbb += y * y
        sab += x * y
    if saa < 1e-6 or sbb < 1e-6:
        return 1.0 if saa < 1e-6 and sbb < 1e-6 else 0.0
    return sab / math.sqrt(saa * sbb)


def _hist(a):
    h = [0] * 256
    for v in a:
        h[v] += 1
    return h


def _layout(a):
    """Which 4 x 3 dot cells of the 96 x 54 fingerprint hold something, judged by the picture's own contrast."""
    cells = []
    for by in range(0, FP_H, 3):
        for bx in range(0, FP_W, 4):
            xs = []
            for y in range(by, by + 3):
                xs.extend(a[y * FP_W + bx:y * FP_W + bx + 4])
            m = sum(xs) / 12.0
            cells.append(sum((x - m) ** 2 for x in xs) / 12.0)
    top = sorted(cells)[int(len(cells) * 0.9)] + 1e-9
    return [1 if v > 0.04 * top else 0 for v in cells]


def dimmed_pair(a, b):
    """-1 when b is a dimmed version of a (a spotlight: much darker, same layout), 1 when a is the dimmed one, else 0."""
    ma, mb = sum(a) / float(len(a)), sum(b) / float(len(b))
    if abs(ma - mb) < DIM_STEP:
        return 0
    la, lb = _layout(a), _layout(b)
    union = sum(1 for x, y in zip(la, lb) if x or y)
    if not union or sum(1 for x, y in zip(la, lb) if x and y) / float(union) < DIM_LAYOUT:
        return 0
    # a dimmed slide keeps its polarity (dark marks stay darker than the ground); a slide in other colours (light on dark) does not
    bright, dark = (a, b) if mb < ma else (b, a)
    ground = [_smooth_peaks(_hist(x), len(x))[1] for x in (bright, dark)]
    pairs = [(x - ground[0], y - ground[1]) for x, y in zip(bright, dark) if abs(x - ground[0]) > 25 and abs(y - ground[1]) > 8]
    if len(pairs) < 20 or sum(1 for x, y in pairs if (x > 0) == (y > 0)) < DIM_POLARITY * len(pairs):
        return 0
    return -1 if mb < ma else 1


def changed_share(a, b):
    """Share of the fingerprint's dots that differ clearly."""
    return sum(1 for x, y in zip(a, b) if abs(x - y) > 40) / float(len(a))


def book_picture(video, t, w, h, width, path):
    """One picture of the film at t, cut free of bars, at most MAX_UP times enlarged, written as PNG; returns its size."""
    raw = grab_native(video, t, w, h)
    box = find_box(raw, w, h)
    cw, ch = box[2] - box[0], box[3] - box[1]
    out_w = max(1, min(width, int(round(cw * MAX_UP))))
    out_h = max(1, int(round(ch * out_w / float(cw))))
    data, _fp = render_picture(raw, w, h, box, out_w, out_h, False)
    write_png(path, data, out_w, out_h)
    return out_w, out_h


def _dedup_entries(analyzer, entries):
    """Entries whose final pictures are the same slide share one picture number. Returns (pic number per entry, first entry of each)."""
    unique = []  # (analysis frame, block signature, mask, first entry)
    pic_of = []
    entry_sigs = [analyzer.sig_of(e["final_frame"]) for e in entries]
    for i, e in enumerate(entries):
        esig = entry_sigs[i]
        emask = e["final_mask"]
        dup = None
        for k, (uframe, usig, umask, _first) in enumerate(unique):
            union = emask | umask
            sd = 0.0
            cnt = 0
            for j in range(analyzer.nb):
                if not ((union >> j) & 1):
                    sd += abs(esig[j] - usig[j])
                    cnt += 1
            if cnt and sd / cnt > 4.0:
                continue
            if analyzer.compare_masked(e["final_frame"], uframe, union) <= DUP_TOL * analyzer.N:
                dup = k
                break
        if dup is None:
            unique.append((e["final_frame"], esig, emask, i))
            dup = len(unique) - 1
        pic_of.append(dup)
    return pic_of, [u[3] for u in unique]


def _png_path(outdir, n):
    return os.path.join(outdir, "%04d.png" % n)


def _free_name(outdir, name, taken=()):
    stem, ext = os.path.splitext(name)
    cand, i = name, 2
    while cand in taken or os.path.lexists(os.path.join(outdir, cand)):
        cand = "%s %d%s" % (stem, i, ext); i += 1
    return cand


def _write_json_new(outdir, data):
    """Write slides.json under a free name: temporary, fsync, hard link (never over an existing file)."""
    fd, tmp = tempfile.mkstemp(prefix=".slides-", suffix=".json.part", dir=outdir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2); f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        while True:
            name = _free_name(outdir, "slides.json")
            try:
                os.link(tmp, os.path.join(outdir, name)); return name
            except FileExistsError:
                continue
    finally:
        try: os.unlink(tmp)
        except OSError: pass


def _words(cues, a, b):
    return len(text_for(cues, a, b).split())


def _build_book(video, outdir, width, w, h, analyzer, entries, total, cues):
    from concurrent.futures import ThreadPoolExecutor
    os.makedirs(outdir, exist_ok=True)
    pic_of, firsts = _dedup_entries(analyzer, entries)
    pics = [None] * len(firsts)
    created, alloc_lock = set(), threading.Lock()

    def fresh_png(k):
        with alloc_lock:
            name = _free_name(outdir, "%04d.png" % (k + 1), created)
            created.add(name); return name

    def job(k):
        e = entries[firsts[k]]
        t = e["final_time"]
        raw = grab_native(video, t, w, h)
        box = find_box(raw, w, h)
        look = look_of(raw, w, h, box)
        pic = {"box": box, "look": look, "time": t}
        if look["kind"] == "screen":
            cw, ch = box[2] - box[0], box[3] - box[1]
            out_w = max(1, min(width, int(round(cw * MAX_UP))))
            out_h = max(1, int(round(ch * out_w / float(cw))))
            data, fp = render_picture(raw, w, h, box, out_w, out_h, look["dom"] < 110)
            name = fresh_png(k)
            pic["file"] = name
            write_png(os.path.join(outdir, name), data, out_w, out_h)
        else:
            _d, fp = render_picture(raw, w, h, box, 0, 0, False, want_final=False)
            pic["file"] = None
        pic["fp"] = fp
        mean = sum(fp) / float(len(fp))
        pic["contrast"] = math.sqrt(sum((x - mean) ** 2 for x in fp) / len(fp))
        return pic

    with ThreadPoolExecutor(max_workers=4) as ex:
        for k, pic in enumerate(ex.map(job, range(len(firsts)))):
            pics[k] = pic

    rows = []
    for i, e in enumerate(entries):
        pic = pics[pic_of[i]]
        rows.append({"idx": i, "start": e["start"], "end": e["end"], "pic": pic_of[i],
                     "kind": "blank" if pic["contrast"] < BLANK_STD else
                             ("camera" if (e.get("motion") or pic["look"]["kind"] != "screen") else "slide"),
                     "grew": bool(e.get("grew"))})
    screen_time = sum(r["end"] - r["start"] for r in rows if r["kind"] == "slide")
    has_slides = total > 0 and screen_time / float(total) >= SLIDES_FILM
    film = "slides" if has_slides else "board"
    sel = [r for r in rows if r["kind"] == "slide"] if has_slides else [r for r in rows if r["kind"] != "blank"]
    if not sel:
        sel = list(rows)

    # one slide, not two: the same picture twice in a row, the same slide dimmed or with a ring on it, or one that only grew
    merged = []
    for r in sel:
        r = dict(r)
        r["last"] = r["start"]  # where the latest picture merged into this slide began (the words of that state decide about growth)
        if merged:
            q = merged[-1]
            pq, pr = pics[q["pic"]], pics[r["pic"]]
            dim = dimmed_pair(pq["fp"], pr["fp"])
            if q["pic"] == r["pic"]:
                keep = q["pic"]
            elif dim:
                keep = q["pic"] if dim < 0 else r["pic"]
            elif correlation(pq["fp"], pr["fp"]) >= SAME_CORR:
                keep = q["pic"] if pq["contrast"] > pr["contrast"] * 1.05 else r["pic"]
            elif q["grew"] and r["idx"] == q["idx"] + 1 and _words(cues, q["last"], q["end"]) < GREW_WORDS:
                keep = r["pic"]
            else:
                keep = None
            if keep is not None:
                q["last"] = r["start"]
                q["end"] = r["end"]
                q["pic"] = keep
                q["grew"] = r["grew"]
                q["idx"] = r["idx"]
                continue
        merged.append(r)

    if not has_slides:
        # a film without slides: about one picture per 2 minutes, the fullest board of the stretch, sooner when the picture changed clearly
        windows = []
        for r in merged:
            if windows:
                win = windows[-1]
                last = win[-1]
                if r["start"] - win[0]["start"] < BOARD_EVERY and changed_share(pics[last["pic"]]["fp"], pics[r["pic"]]["fp"]) < BOARD_CHANGE:
                    win.append(r)
                    continue
            windows.append([r])
        merged = []
        for win in windows:
            r = dict(win[-1])
            r["start"] = win[0]["start"]
            merged.append(r)

    if not merged:
        raise ValueError("video is broken or cut: no usable pictures found")
    # words said while the lecturer or the room was on screen go to the slide before (the first slide for the start)
    merged[0]["start"] = 0.0
    for a, b in zip(merged, merged[1:]):
        a["end"] = b["start"]
    merged[-1]["end"] = total

    # pictures of a film without slides are made now, only for those kept
    need = sorted({r["pic"] for r in merged if pics[r["pic"]]["file"] is None})
    def late(k):
        pic = pics[k]
        raw = grab_native(video, pic["time"], w, h)
        box = pic["box"]
        cw, ch = box[2] - box[0], box[3] - box[1]
        out_w = max(1, min(width, int(round(cw * MAX_UP))))
        out_h = max(1, int(round(ch * out_w / float(cw))))
        data, _fp = render_picture(raw, w, h, box, out_w, out_h, False)
        name = fresh_png(k)
        pic["file"] = name
        write_png(os.path.join(outdir, name), data, out_w, out_h)
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(late, need))
    used = {pics[r["pic"]]["file"] for r in merged}
    for pic in pics:
        if pic["file"] and pic["file"] in created and pic["file"] not in used:
            try:
                os.unlink(os.path.join(outdir, pic["file"]))
            except OSError:
                pass
    slides = []
    for i, r in enumerate(merged, 1):
        pic = pics[r["pic"]]
        slides.append({"n": i, "start": round(r["start"], 3), "end": round(r["end"], 3), "file": pic["file"],
                       "text": text_for(cues, r["start"], r["end"]), "kind": r["kind"],
                       "box": list(pic["box"])})
    return {"video": os.path.basename(video), "seconds": round(total, 3), "film": film, "slides": slides}


def build_slides(video, outdir, width, height, book=False, cues=None):
    """Find the slides. Old mode: every still picture, padded to width x height. Book mode: only slides when the film has some,
    cut free of flat bars, at most 2 times enlarged (width is then the widest, height is not used)."""
    try:
        w, h, dur = probe(video)
    except ValueError as e:
        raise ValueError(str(e))
    analyzer = Analyzer(video, w, h, dur)
    analyzer.run()
    total = analyzer.finish()
    entries = analyzer.entries
    if not entries:
        raise ValueError("video is broken or cut: no usable pictures found")
    os.makedirs(outdir, exist_ok=True)
    if cues is None:
        cues = load_subtitles(video)
        if book:
            cues = clean_cues(cues)
    if book:
        data = _build_book(video, outdir, width, w, h, analyzer, entries, total, cues)
    else:
        # the old mode joins a slide that grew with the one that follows
        joined = []
        for e in entries:
            if joined and joined[-1].get("grew"):
                e = dict(e)
                e["start"] = joined.pop()["start"]
            joined.append(e)
        entries = joined
        pic_of, firsts = _dedup_entries(analyzer, entries)
        names, created = {}, set()
        slides = []
        for i, e in enumerate(entries, 1):
            k = pic_of[i - 1]
            if k not in names:
                names[k] = _free_name(outdir, "%04d.png" % (len(names) + 1), created)
                created.add(names[k])
                img = extract_frame(video, entries[firsts[k]]["final_time"], width, height)
                write_png(os.path.join(outdir, names[k]), img, width, height)
            slides.append({
                "n": i,
                "start": round(e["start"], 3),
                "end": round(e["end"], 3),
                "file": names[k],
                "text": text_for(cues, e["start"], e["end"]),
            })
        data = {"video": os.path.basename(video), "seconds": round(total, 3), "slides": slides}
    _write_json_new(outdir, data)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="Extract still slides from a lecture video.")
    ap.add_argument("video")
    ap.add_argument("outdir")
    ap.add_argument("--width", type=int, default=1072)
    ap.add_argument("--height", type=int, default=1408)
    ap.add_argument("--book", action="store_true", help="only slides, cut free of bars (width is the widest)")
    args = ap.parse_args(argv)
    if args.width <= 0 or args.height <= 0:
        print("Error: width and height must be positive", file=sys.stderr)
        return 2
    try:
        build_slides(args.video, args.outdir, args.width, args.height, book=args.book)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
