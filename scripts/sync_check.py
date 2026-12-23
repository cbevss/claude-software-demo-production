#!/usr/bin/env python3
"""Measure how far the picture lags the event log: for each click, the first changed frame.

The log stamps a click at button-down. The recorder releases 70 ms later, so an interface
that reacts to 'click' should change about 0.07-0.15 s after the stamp. A change before the
stamp, or much later, means the capture and the log are out of step (or the app is slow).
Hover styles on the target itself are ignored; something else moving just before the click
(a row highlight, an animation) is reported as early, so look at those frames.

Example:
    python sync_check.py capture.mp4 events.json
"""
from __future__ import annotations

import argparse
import sys

from demo_core import DemoError, load_json
from render import decode

HOVER_MARGIN = 16  # CSS pixels around the target, room for a shadow or focus ring


def first_change(diffs: dict[int, float], start: int, end: int, threshold: float) -> int | None:
    return next((i for i in range(start, end + 1) if diffs.get(i, 0.0) > threshold), None)


def measure(capture: str, log: dict, threshold: float = 0.05) -> list[dict]:
    try:
        import numpy as np
    except ImportError as problem:
        raise DemoError("sync_check.py needs numpy: python -m pip install numpy") from problem
    width, height, fps, scale = log["frame"]["width"], log["frame"]["height"], log["fps"], log["scale"]
    clicks = [event for event in log["events"] if event["kind"] == "click"]
    # Frames before the click are judged with the target masked out: the pointer has just arrived
    # there, so a hover style on it is expected and says nothing about timing.
    windows = []
    for event in clicks:
        x, y, w, h = event["rect"]
        edge = lambda v: max(0, int(v * scale / 4))
        windows.append((max(1, int((event["t"] - 0.2) * fps)), int(event["t"] * fps) + 1,
                        slice(edge(y - HOVER_MARGIN), edge(y + h + HOVER_MARGIN) + 1),
                        slice(edge(x - HOVER_MARGIN), edge(x + w + HOVER_MARGIN) + 1)))
    diffs, previous = {}, None
    early: list[dict[int, float]] = [{} for _ in clicks]
    for index, data in enumerate(decode(capture, width, height, fps)):
        frame = np.frombuffer(data, np.uint8).reshape(height, width, 3)[::4, ::4].astype(np.int16)
        if previous is not None:
            # percentage of sampled pixels whose value moved by more than 12 of 255
            moved = np.abs(frame - previous).max(axis=2) > 12
            diffs[index] = float(moved.mean() * 100)
            for number, (start, hit, rows_, cols) in enumerate(windows):
                if start <= index < hit:
                    outside = moved.copy()
                    outside[rows_, cols] = False
                    early[number][index] = float(outside.mean() * 100)
        previous = frame
    rows = []
    for event, before, window in zip(clicks, early, windows):
        found = first_change({**diffs, **before}, window[0], int((event["t"] + 0.6) * fps), threshold)
        rows.append({"step": event["step"], "t": event["t"],
                     "offset": None if found is None else round(found / fps - event["t"], 3)})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check log-to-video timing on every click.")
    parser.add_argument("capture", help="capture.mp4 from record.mjs")
    parser.add_argument("events", help="events.json from record.mjs")
    parser.add_argument("--min", type=float, default=-0.05, help="earliest acceptable offset, s")
    parser.add_argument("--max", type=float, default=0.25, help="latest acceptable offset, s")
    args = parser.parse_args(argv)
    try:
        rows = measure(args.capture, load_json(args.events))
    except DemoError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    bad = 0
    if not any(row["offset"] is not None for row in rows):
        print("no click produced a visible change: nothing to measure", file=sys.stderr)
        return 1
    for row in rows:
        if row["offset"] is None:
            print(f"{row['step']:<14} click at {row['t']:.2f} s: no visible change (not measured)")
            continue
        ok = args.min <= row["offset"] <= args.max
        bad += not ok
        print(f"{row['step']:<14} click at {row['t']:.2f} s: picture changes {row['offset']:+.3f} s "
              f"{'ok' if ok else 'OUT OF RANGE'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
