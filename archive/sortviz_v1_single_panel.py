"""
sortviz -- render a "sound of sorting"-style MP4 (bars + access sounds) for a
traced sorting algorithm.

An algorithm is visualised by running it against a `Tracer`, which records
every comparison / read / write on the displayed array into an event log.
`render()` then turns the log into frames (white bars on black, red = touched
this frame, persistent marker colours) plus a synthesized audio track, and
pipes both through ffmpeg into an H.264/AAC MP4.

Needs: numpy, Pillow, ffmpeg on PATH.
"""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

WHITE = (255, 255, 255)
RED = (255, 32, 32)
GREEN = (40, 220, 40)
BLUE = (60, 120, 255)
YELLOW = (255, 210, 0)
CYAN = (0, 210, 230)
MAGENTA = (230, 60, 230)
ORANGE = (255, 140, 0)
SAYBROOK_GOLD = (205, 160, 40)


class Tracer:
    """The array being sorted, instrumented.

    Indices refer to positions in the displayed array. Values are what the bars
    show (and what the tones are pitched by)."""

    def __init__(self, values):
        self.a = list(values)
        self.n = len(self.a)
        self.events = []
        self.comparisons = 0
        self.accesses = 0

    # -- primitive operations (each logs one event) --
    def get(self, i):
        self.events.append(("get", i))
        return self.a[i]

    def set(self, i, v):
        self.events.append(("set", i, v))
        self.a[i] = v

    def swap(self, i, j):
        self.events.append(("swap", i, j))
        self.a[i], self.a[j] = self.a[j], self.a[i]

    def cmp(self, i, j):
        """Return a[i] < a[j], counted as one comparison."""
        self.events.append(("cmp", i, j))
        return self.a[i] < self.a[j]

    def note_cmp(self, *positions):
        """Log a comparison performed on values the algorithm holds elsewhere
        (registers / buffers), highlighting the given array positions."""
        self.events.append(("ncmp",) + tuple(p for p in positions if p is not None))

    def mark(self, i, color):
        self.events.append(("mark", i, color))

    def unmark(self, i):
        self.events.append(("mark", i, None))

    def clear_marks(self):
        self.events.append(("clear",))

    def phase(self, text):
        self.events.append(("phase", text))

    def pause(self, frames):
        self.events.append(("pause", frames))


def _font(size, bold=False):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _freq(v, vmax):
    # pitch rises with bar height (quadratic map, ~120 Hz .. ~1300 Hz)
    return 120.0 + 1180.0 * (v / vmax) ** 2


def render(initial, events, out_path, *, title="Saybrook Sort", fps=60,
           width=1920, height=1080, target_seconds=60.0, shuffle_events=None,
           steps_per_frame=None, sample_rate=44100, tones_per_frame=3,
           final_sweep=True, subtitle_right=""):
    """Render the event log to an MP4.

    initial        -- array contents before the first event (after shuffle_events, if any)
    events         -- Tracer.events of the sort
    shuffle_events -- optional events shown before the sort (comparisons not counted)
    """
    n = len(initial)
    vmax = max(initial) if initial else 1
    header_h = int(height * 0.075)
    plot_top = header_h + 8
    plot_h = height - plot_top - 6

    # --- column -> bar map, with a 1px black gap between bars when they are wide enough
    xs = np.arange(width)
    bar_of_col = np.minimum((xs * n) // width, n - 1)
    left_edge = (bar_of_col * width + n - 1) // n
    gap = (width / n) >= 4
    is_gap = (xs == left_edge) if gap else np.zeros(width, bool)
    rows = np.arange(plot_h)[:, None]

    font = _font(int(header_h * 0.42))
    font_small = _font(int(header_h * 0.36))

    # --- schedule events into frames
    sort_events = list(events)
    pre = list(shuffle_events or [])
    sort_frames_budget = max(1, int(target_seconds * fps))
    weighted = sum(1 for e in sort_events if e[0] not in ("mark", "clear", "phase", "pause"))
    if steps_per_frame is None:
        steps_per_frame = max(1, math.ceil(weighted / sort_frames_budget))

    a = list(initial)
    marks = [None] * n
    comps = accesses = 0
    phase_text = ""

    # audio is built as a list of (time_seconds, value) tone onsets
    tones = []

    proc = None
    tmpdir = tempfile.mkdtemp(prefix="sortviz_")
    video_tmp = os.path.join(tmpdir, "video.mp4")
    audio_tmp = os.path.join(tmpdir, "audio.wav")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
         video_tmp],
        stdin=subprocess.PIPE)

    frame_no = 0
    header_cache = {}

    def draw_frame(touched, counting=True):
        nonlocal frame_no
        hts = (np.asarray(a, dtype=np.float64) / vmax * (plot_h - 2)).astype(np.int64)
        col_h = hts[bar_of_col]
        filled = rows >= (plot_h - col_h)[None, :]
        # per-bar colour
        bar_rgb = np.empty((n, 3), np.uint8)
        bar_rgb[:] = WHITE
        for i, c in enumerate(marks):
            if c is not None:
                bar_rgb[i] = c
        for i in touched:
            bar_rgb[i] = RED
        col_rgb = bar_rgb[bar_of_col]
        col_rgb[is_gap] = 0
        frame = np.zeros((height, width, 3), np.uint8)
        frame[plot_top:plot_top + plot_h] = np.where(filled[:, :, None], col_rgb[None, :, :], 0)

        key = (comps, accesses, phase_text, counting)
        hdr = header_cache.get(key)
        if hdr is None:
            img = Image.new("RGB", (width, header_h), (0, 0, 0))
            d = ImageDraw.Draw(img)
            left = f"{title} - {comps:,} comparisons, {accesses:,} array accesses" if counting else f"{title} - shuffling"
            d.text((int(width * 0.008), int(header_h * 0.22)), left, font=font, fill=WHITE)
            right = phase_text or subtitle_right
            if right:
                tw = d.textlength(right, font=font_small)
                d.text((width - tw - int(width * 0.008), int(header_h * 0.27)), right, font=font_small, fill=SAYBROOK_GOLD)
            hdr = np.asarray(img)
            if len(header_cache) > 64:
                header_cache.clear()
            header_cache[key] = hdr
        frame[:header_h] = hdr
        proc.stdin.write(frame.tobytes())
        frame_no += 1

    def apply(e, touched, sounded):
        nonlocal comps, accesses, phase_text
        k = e[0]
        if k == "get":
            accesses += 1; touched.add(e[1]); sounded.append(a[e[1]])
        elif k == "set":
            a[e[1]] = e[2]; accesses += 1; touched.add(e[1]); sounded.append(e[2])
        elif k == "swap":
            i, j = e[1], e[2]
            a[i], a[j] = a[j], a[i]; accesses += 4; touched.update((i, j)); sounded.extend((a[i], a[j]))
        elif k == "cmp":
            comps += 1; accesses += 2; touched.update((e[1], e[2])); sounded.extend((a[e[1]], a[e[2]]))
        elif k == "ncmp":
            comps += 1
            for p in e[1:]:
                touched.add(p); sounded.append(a[p])
        elif k == "mark":
            marks[e[1]] = e[2]
        elif k == "clear":
            for i in range(n):
                marks[i] = None
        elif k == "phase":
            phase_text = e[1]

    def run(evts, spf, counting):
        nonlocal comps, accesses
        touched, sounded = set(), []
        steps = 0
        for e in evts:
            if e[0] == "pause":
                if touched or sounded:
                    _emit(touched, sounded, counting); touched, sounded = set(), []; steps = 0
                for _ in range(e[1]):
                    draw_frame((), counting)
                continue
            apply(e, touched, sounded)
            if e[0] in ("mark", "clear", "phase"):
                continue
            steps += 1
            if steps >= spf:
                _emit(touched, sounded, counting); touched, sounded = set(), []; steps = 0
        if touched or sounded:
            _emit(touched, sounded, counting)

    def _emit(touched, sounded, counting):
        t = frame_no / fps
        if sounded:
            pick = sounded[-tones_per_frame:] if len(sounded) > tones_per_frame else sounded
            for s_i, v in enumerate(pick):
                tones.append((t + s_i / (fps * len(pick)), v))
        draw_frame(touched, counting)

    # intro: sorted array shuffling (counts hidden), short hold
    if pre:
        saved = list(a)
        a[:] = sorted(saved)
        run(pre, max(1, math.ceil(len(pre) / (2.5 * fps))), counting=False)
        a[:] = saved
    for _ in range(int(0.5 * fps)):
        draw_frame((), True)

    run(sort_events, steps_per_frame, counting=True)

    for _ in range(int(0.4 * fps)):
        draw_frame((), True)

    # final verification sweep (green, rising tones) like the classic videos
    if final_sweep:
        for i in range(n):
            marks[i] = None
        per = max(1, math.ceil(n / (1.6 * fps)))
        ok = all(a[i] <= a[i + 1] for i in range(n - 1))
        sweep_col = GREEN if ok else RED
        phase_text = "Commencement: verified sorted" if ok else "NOT SORTED"
        for i in range(n):
            marks[i] = sweep_col
            if i % per == per - 1 or i == n - 1:
                tones.append((frame_no / fps, a[i]))
                draw_frame((i,), True)
        for _ in range(int(1.5 * fps)):
            draw_frame((), True)

    proc.stdin.close()
    proc.wait()

    # --- audio synthesis: short triangle-wave blips with attack/decay envelope
    total = frame_no / fps + 0.3
    ns = int(total * sample_rate)
    buf = np.zeros(ns + sample_rate, np.float32)
    dur = int(0.075 * sample_rate)
    tt = np.arange(dur) / sample_rate
    env = np.minimum(1.0, tt / 0.004) * np.exp(-tt / 0.028)
    for (t0, v) in tones:
        f = _freq(v, vmax)
        ph = (tt * f) % 1.0
        tri = 4.0 * np.abs(ph - 0.5) - 1.0
        s = int(t0 * sample_rate)
        buf[s:s + dur] += (tri * env).astype(np.float32)
    peak = np.percentile(np.abs(buf[buf != 0]), 99.5) if np.any(buf) else 1.0
    out = np.tanh(buf[:ns] / (peak * 1.2)) * 0.6
    pcm = (out * 32767).astype(np.int16)
    with wave.open(audio_tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_tmp, "-i", audio_tmp,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", out_path], check=True)
    return {"frames": frame_no, "seconds": frame_no / fps, "comparisons": comps,
            "accesses": accesses, "steps_per_frame": steps_per_frame, "path": out_path}


def shuffle_trace(n, seed=7):
    """Fisher-Yates shuffle of 1..n as events (for the intro); returns (events, shuffled)."""
    import random
    rng = random.Random(seed)
    arr = list(range(1, n + 1))
    evts = []
    for i in range(n - 1, 0, -1):
        j = rng.randint(0, i)
        arr[i], arr[j] = arr[j], arr[i]
        evts.append(("swap", i, j))
    return evts, arr
