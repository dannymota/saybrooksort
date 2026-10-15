"""Render the Saybrook sort video.

    <venv>/bin/python video/make_video.py [out.mp4] [--preview]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from traced import run, COLLEGE_RGB  # noqa: E402
from render import render  # noqa: E402

sys.path.insert(0, os.path.dirname(HERE))
from saybrook import COLLEGES  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--preview" in sys.argv
    out = args[0] if args else os.path.join(os.path.dirname(HERE), "saybrook_sort.mp4")
    arr, shuffle_events, events, info = run(n=512, seed=2026)
    print("trace:", info)
    legend = [(name, rgb) for name, rgb in zip(COLLEGES, COLLEGE_RGB)]
    kw = dict(width=960, height=540, target_seconds=20, crf=23) if preview else dict(width=1920, height=1080, target_seconds=80)
    res = render(arr, events, out, shuffle_events=shuffle_events, legend=legend, **kw)
    print("video:", res)
