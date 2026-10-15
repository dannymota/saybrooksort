"""
"Sound of sorting"-style renderer: white bars on black, red = touched this
frame, a tone per access pitched by the bar's height, a green verification
sweep at the end. Two panels: the main array A (large) and the auxiliary
buffer B ("Old Campus", small). Frames are piped raw into ffmpeg; the audio is
synthesized with numpy and muxed in as AAC.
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
RED = (255, 30, 30)
GREEN = (40, 220, 40)
GOLD = (222, 178, 60)
GREY = (120, 120, 120)


def _font(size, bold=False):
    for c in (["/System/Library/Fonts/Supplemental/Arial Bold.ttf"] if bold else []) + [
            "/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial.ttf"]:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except OSError:
                pass
    return ImageFont.load_default()


class Panel:
    def __init__(self, n, width, top, height, vmax, gap_px=True):
        self.n, self.top, self.h, self.vmax = n, top, height, vmax
        xs = np.arange(width)
        self.bar_of_col = np.minimum((xs * n) // width, n - 1)
        left = (self.bar_of_col * width + n - 1) // n
        self.is_gap = (xs == left) if (gap_px and width / n >= 4) else np.zeros(width, bool)
        self.rows = np.arange(height)[:, None]

    def draw(self, frame, values, colors):
        """values: int array (0 = empty slot); colors: (n,3) uint8."""
        hts = (values.astype(np.float64) / self.vmax * (self.h - 2)).astype(np.int64)
        col_h = hts[self.bar_of_col]
        filled = self.rows >= (self.h - col_h)[None, :]
        col_rgb = colors[self.bar_of_col]
        col_rgb[self.is_gap] = 0
        frame[self.top:self.top + self.h] = np.where(filled[:, :, None], col_rgb[None, :, :], 0)


def render(initial, events, out_path, *, title="Saybrook Sort", legend=None, fps=60, width=1920, height=1080,
           target_seconds=75.0, shuffle_events=None, sample_rate=44100, tones_per_frame=3, crf=18):
    n = len(initial)
    vmax = max(initial)
    header_h = int(height * 0.072)
    legend_h = int(height * 0.04) if legend else 0
    gapA = 6
    b_label_h = int(height * 0.03)
    total_plot = height - header_h - legend_h - gapA - b_label_h - 6
    hA = int(total_plot * 0.80)
    hB = total_plot - hA
    topA = header_h + gapA
    topB_label = topA + hA
    topB = topB_label + b_label_h
    PA = Panel(n, width, topA, hA, vmax)
    PB = Panel(n, width, topB, hB, vmax)
    font = _font(int(header_h * 0.40))
    font_cap = _font(int(header_h * 0.31))
    font_small = _font(int(b_label_h * 0.62))
    font_leg = None
    if legend:
        size = int(legend_h * 0.52)
        while size > 6:
            font_leg = _font(size)
            probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
            sw0 = int(legend_h * 0.45)
            total = int(width * 0.008) + sum(sw0 + 6 + int(probe.textlength(nm, font=font_leg)) + 18 for nm, _ in legend)
            if total <= width:
                break
            size -= 1

    A = np.array(initial, dtype=np.int64)
    Bv = np.zeros(n, dtype=np.int64)
    Blive = np.zeros(n, dtype=bool)
    bslot = {}                     # value -> buffer slot holding it
    STALE = np.array((55, 55, 55), np.uint8)
    vcolor = np.empty((vmax + 1, 3), np.uint8); vcolor[:] = WHITE
    comps = accesses = 0
    caption = ""

    # static legend strip
    legend_img = None
    if legend:
        img = Image.new("RGB", (width, legend_h), (0, 0, 0))
        d = ImageDraw.Draw(img)
        x = int(width * 0.008)
        y = int(legend_h * 0.2)
        sw = int(legend_h * 0.45)
        for name, rgb in legend:
            d.rectangle([x, y + 2, x + sw, y + 2 + sw], fill=rgb)
            x += sw + 6
            d.text((x, y - 1), name, font=font_leg, fill=(200, 200, 200))
            x += int(d.textlength(name, font=font_leg)) + 18
        legend_img = np.asarray(img)

    label_img = Image.new("RGB", (width, b_label_h), (0, 0, 0))
    dl = ImageDraw.Draw(label_img)
    dl.line([(0, 1), (width, 1)], fill=(60, 60, 60), width=1)
    dl.text((int(width * 0.008), int(b_label_h * 0.22)), "Old Campus (auxiliary buffer)", font=font_small, fill=GREY)
    label_np = np.asarray(label_img)

    tmpdir = tempfile.mkdtemp(prefix="saybrook_video_")
    video_tmp = os.path.join(tmpdir, "v.mp4")
    audio_tmp = os.path.join(tmpdir, "a.wav")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
         "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
         "-pix_fmt", "yuv420p", video_tmp], stdin=subprocess.PIPE)

    tones = []
    frame_no = 0
    hdr_cache = {}

    def header(counting):
        key = (comps, accesses, caption, counting)
        h = hdr_cache.get(key)
        if h is None:
            img = Image.new("RGB", (width, header_h), (0, 0, 0))
            d = ImageDraw.Draw(img)
            left = (f"{title} - {comps:,} comparisons, {accesses:,} array accesses" if counting
                    else f"{title} - shuffling")
            d.text((int(width * 0.008), int(header_h * 0.10)), left, font=font, fill=WHITE)
            if caption:
                d.text((int(width * 0.008), int(header_h * 0.58)), caption, font=font_cap, fill=GOLD)
            h = np.asarray(img)
            if len(hdr_cache) > 256: hdr_cache.clear()
            hdr_cache[key] = h
        return h

    def draw(touchA, touchB, counting=True, sweep=None):
        nonlocal frame_no
        frame = np.zeros((height, width, 3), np.uint8)
        colA = vcolor[A].copy()
        if sweep is not None:
            colA[:sweep + 1] = GREEN
        if touchA: colA[list(touchA)] = RED
        PA.draw(frame, A, colA)
        colB = vcolor[Bv].copy()
        colB[~Blive] = STALE
        if touchB: colB[list(touchB)] = RED
        PB.draw(frame, Bv, colB)
        frame[:header_h] = header(counting)
        frame[topB_label:topB_label + b_label_h] = label_np
        if legend_img is not None:
            frame[height - legend_h:] = legend_img
        proc.stdin.write(frame.tobytes())
        frame_no += 1

    def emit(touchA, touchB, sounded, counting=True):
        if sounded:
            pick = sounded[-tones_per_frame:]
            for k, v in enumerate(pick):
                tones.append((frame_no / fps + k / (fps * len(pick)), v))
        draw(touchA, touchB, counting)

    def run(evts, spf, counting):
        nonlocal comps, accesses, caption
        tA, tB, snd = set(), set(), []
        steps = 0
        for e in evts:
            k = e[0]
            if k == "get":
                if counting: accesses += 1
                if e[1] == "A": tA.add(e[2]); snd.append(int(A[e[2]]))
                else:
                    tB.add(e[2])
                    if Bv[e[2]]: snd.append(int(Bv[e[2]]))
            elif k == "set":
                v = 0 if e[3] is None else int(e[3])
                if counting: accesses += 1
                if e[1] == "A":
                    A[e[2]] = v; tA.add(e[2])
                    j = bslot.get(v)
                    if j is not None and Bv[j] == v: Blive[j] = False
                else:
                    old = int(Bv[e[2]])
                    if old and bslot.get(old) == e[2]: del bslot[old]
                    Bv[e[2]] = v; tB.add(e[2]); Blive[e[2]] = v != 0
                    if v: bslot[v] = e[2]
                if v: snd.append(v)
            elif k == "swap":
                i, j = e[1], e[2]
                A[i], A[j] = A[j], A[i]; tA.update((i, j)); snd.extend((int(A[i]), int(A[j])))
            elif k == "cmp":
                comps += 1
                for (arr, i) in (e[1], e[2]):
                    if arr == "A": tA.add(i); snd.append(int(A[i]))
                    else:
                        tB.add(i)
                        if Bv[i]: snd.append(int(Bv[i]))
                if counting:
                    steps += 1  # comparisons weigh double in pacing
            elif k == "vmark":
                vcolor[int(e[1])] = WHITE if e[2] is None else e[2]
                continue
            elif k == "phase":
                caption = e[1]
                continue
            steps += 1
            if steps >= spf:
                emit(tA, tB, snd, counting); tA, tB, snd = set(), set(), []; steps = 0
        if tA or tB or snd:
            emit(tA, tB, snd, counting)

    # intro: shuffle the sorted array
    if shuffle_events:
        final = A.copy()
        A[:] = np.arange(1, n + 1)
        draw((), (), False)
        run(shuffle_events, max(1, math.ceil(len(shuffle_events) / (2.0 * fps))), counting=False)
        assert np.array_equal(A, final)
    for _ in range(int(0.6 * fps)):
        draw((), (), True)

    weight = sum(2 if e[0] == "cmp" else 1 for e in events if e[0] in ("get", "set", "cmp", "swap"))
    spf = max(1, math.ceil(weight / (target_seconds * fps)))
    run(events, spf, counting=True)

    for _ in range(int(0.5 * fps)):
        draw((), (), True)
    # verification sweep
    ok = bool(np.all(A[:-1] <= A[1:]))
    caption = "Commencement: every student in order" if ok else "NOT SORTED"
    per = max(1, math.ceil(n / (1.8 * fps)))
    for i in range(n):
        if i % per == per - 1 or i == n - 1:
            tones.append((frame_no / fps, int(A[i])))
            draw({i}, (), True, sweep=i)
    for _ in range(int(2.0 * fps)):
        draw((), (), True, sweep=n - 1)
    proc.stdin.close(); proc.wait()

    # audio: triangle-wave blips, pitch rising with value
    total = frame_no / fps + 0.3
    ns = int(total * sample_rate)
    buf = np.zeros(ns + sample_rate, np.float32)
    dur = int(0.07 * sample_rate)
    tt = np.arange(dur) / sample_rate
    env = np.minimum(1.0, tt / 0.004) * np.exp(-tt / 0.026)
    for (t0, v) in tones:
        f = 120.0 + 1180.0 * (v / vmax) ** 2
        ph = (tt * f) % 1.0
        s = int(t0 * sample_rate)
        buf[s:s + dur] += ((4.0 * np.abs(ph - 0.5) - 1.0) * env).astype(np.float32)
    nz = np.abs(buf[buf != 0])
    peak = np.percentile(nz, 99.5) if nz.size else 1.0
    pcm = (np.tanh(buf[:ns] / (peak * 1.2)) * 0.6 * 32767).astype(np.int16)
    with wave.open(audio_tmp, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sample_rate); w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video_tmp, "-i", audio_tmp, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out_path], check=True)
    return {"frames": frame_no, "seconds": round(frame_no / fps, 2), "comparisons_shown": comps,
            "accesses_shown": accesses, "steps_per_frame": spf, "path": out_path}
