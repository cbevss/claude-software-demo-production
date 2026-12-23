#!/usr/bin/env python3
"""Render a captured demo through its zoom keyframes, with cursor, click rings and callouts.

Frames are cropped with sub-pixel accuracy (Pillow resize with a float box) and piped to
FFmpeg as H.264 with BT.709 tags. Overlays are drawn after the crop, so they stay the same
size on screen at every zoom level.

Example:
    python render.py capture.mp4 events.json zoom.json --out demo.mp4
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from demo_core import DemoError, load_json
from zoom import crop_at

RING_SECONDS = 0.45
ARROW = [(0, 0), (0, 17), (4.2, 13.2), (7.2, 19.8), (10.2, 18.4), (7.3, 12.2), (12.6, 12.2)]


def find_tool(name: str) -> str:
    found = os.environ.get(name.upper()) or shutil.which(name)
    if not found:
        raise DemoError(f"{name} not found: install FFmpeg or set the {name.upper()} environment variable")
    return found


def pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as problem:
        raise DemoError("render.py needs Pillow 10.1 or newer: python -m pip install pillow") from problem
    return Image, ImageDraw, ImageFont


def cursor_at(samples: list[list[float]], t: float) -> tuple[float, float] | None:
    """Linear interpolation in the logged pointer path (seconds, CSS x, CSS y)."""
    if not samples or t < samples[0][0]:
        return None
    low, high = 0, len(samples) - 1
    if t >= samples[high][0]:
        return samples[high][1], samples[high][2]
    while high - low > 1:
        mid = (low + high) // 2
        if samples[mid][0] <= t:
            low = mid
        else:
            high = mid
    a, b = samples[low], samples[high]
    u = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
    return a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u


def to_output(x: float, y: float, crop: list[float], scale: float, size: tuple[int, int]) -> tuple[float, float]:
    """CSS pixel in the page -> pixel in the rendered frame."""
    return ((x * scale - crop[0]) * size[0] / crop[2], (y * scale - crop[1]) * size[1] / crop[3])


def overlay(frame, t: float, log: dict, crop: list[float], options: dict):
    Image, ImageDraw, ImageFont = pillow()
    size = frame.size
    unit = min(size) / 720.0
    scale = log["scale"]
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    for event in log["events"] if options["callouts"] else []:
        if event["kind"] != "callout" or not event["t"] <= t <= event["t_end"]:
            continue
        fade = min(1.0, (t - event["t"]) / 0.25, (event["t_end"] - t) / 0.25)
        x, y, w, h = event["rect"]
        x0, y0 = to_output(x, y, crop, scale, size)
        x1, y1 = to_output(x + w, y + h, crop, scale, size)
        pad = 8 * unit
        box = [x0 - pad, y0 - pad, x1 + pad, y1 + pad]
        draw.rectangle([0, 0, *size], fill=(8, 10, 16, int(110 * fade)))
        draw.rounded_rectangle(box, radius=10 * unit, fill=(0, 0, 0, 0),
                               outline=(124, 156, 255, int(255 * fade)), width=max(2, int(3 * unit)))
        font = ImageFont.load_default(22 * unit)
        left, upper, right, lower = draw.textbbox((0, 0), event["text"], font=font)
        tw, th = right - left, lower - upper
        lw, lh = tw + 28 * unit, th + 20 * unit
        lx = min(max(12 * unit, (box[0] + box[2]) / 2 - lw / 2), size[0] - lw - 12 * unit)
        ly = box[1] - lh - 12 * unit
        if ly < 12 * unit:
            ly = min(box[3] + 12 * unit, size[1] - lh - 12 * unit)
        draw.rounded_rectangle([lx, ly, lx + lw, ly + lh], radius=8 * unit, fill=(18, 22, 32, int(240 * fade)))
        draw.text((lx + 14 * unit - left, ly + 10 * unit - upper), event["text"],
                  font=font, fill=(255, 255, 255, int(255 * fade)))

    for event in log["events"]:
        if event["kind"] == "click" and 0 <= t - event["t"] <= RING_SECONDS:
            u = (t - event["t"]) / RING_SECONDS
            cx, cy = to_output(event["x"], event["y"], crop, scale, size)
            r = (8 + 26 * (1 - (1 - u) ** 3)) * unit
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(124, 156, 255, int(230 * (1 - u))),
                         width=max(2, int(4 * unit)))

    position = cursor_at(log.get("cursor", []), t) if options["cursor"] else None
    if position:
        cx, cy = to_output(*position, crop, scale, size)
        k = 1.5 * unit
        # Drawn 4x and reduced for a smooth edge.
        pointer = Image.new("RGBA", (int(20 * k * 4), int(28 * k * 4)), (0, 0, 0, 0))
        points = [(px * k * 4 + 4, py * k * 4 + 4) for px, py in ARROW]
        ImageDraw.Draw(pointer).polygon(points, fill=(20, 22, 28, 255), outline=(255, 255, 255, 255),
                                        width=max(4, int(1.4 * k * 4)))
        pointer = pointer.resize((pointer.width // 4, pointer.height // 4), Image.Resampling.LANCZOS)
        layer.alpha_composite(pointer, (int(round(cx - 1)), int(round(cy - 1)))) \
            if 0 <= cx - 1 < size[0] and 0 <= cy - 1 < size[1] else None

    return Image.alpha_composite(frame.convert("RGBA"), layer).convert("RGB")


def check_size(path: str, width: int, height: int) -> None:
    """Raw frames carry no size, so a mismatch would come out as scrambled pictures."""
    probe = subprocess.run([find_tool("ffmpeg"), "-hide_banner", "-i", path], capture_output=True)
    found = re.search(r"Video: .*?[ ,](\d{2,5})x(\d{2,5})[ ,]", probe.stderr.decode("utf-8", "replace"))
    if not found:
        raise DemoError(f"no video stream found in {path}")
    actual = (int(found[1]), int(found[2]))
    if actual != (width, height):
        raise DemoError(f"{path} is {actual[0]}x{actual[1]} but the log says {width}x{height}; "
                        "correct 'frame' in events.json and run zoom.py again")


def decode(path: str, width: int, height: int, fps: float):
    """Yield RGB frames at a constant rate; captures from this skill are BT.709 limited range."""
    check_size(path, width, height)
    command = [find_tool("ffmpeg"), "-v", "error", "-i", path,
               "-vf", f"fps={fps},scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24",
               "-f", "rawvideo", "-"]
    size = width * height * 3
    process = subprocess.Popen(command, stdout=subprocess.PIPE)
    try:
        while True:
            data = process.stdout.read(size)
            if len(data) < size:
                break
            yield data
    finally:
        process.stdout.close()
        process.kill() if process.poll() is None else None
        process.wait()


def encode_command(out: str, width: int, height: int, fps: int, crf: int) -> list[str]:
    return [find_tool("ffmpeg"), "-v", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
                   "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
            "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-profile:v", "high",
            "-movflags", "+faststart", out]


def render(capture: str, log: dict, plan: dict, out: str, crf: int = 18,
           cursor: bool = True, callouts: bool = True) -> int:
    Image, _, _ = pillow()
    fw, fh = plan["frame"]["width"], plan["frame"]["height"]
    size = (plan["output"]["width"], plan["output"]["height"])
    fps = log["fps"]
    count = 0
    with tempfile.TemporaryFile() as errors:
        sink = subprocess.Popen(encode_command(out, *size, fps, crf), stdin=subprocess.PIPE, stderr=errors)
        for index, data in enumerate(decode(capture, fw, fh, fps)):
            t = index / fps
            x, y, w, h = crop_at(plan, t)
            frame = Image.frombuffer("RGB", (fw, fh), data).resize(
                size, Image.Resampling.LANCZOS, box=(x, y, min(x + w, fw), min(y + h, fh)))
            frame = overlay(frame, t, log, [x, y, w, h], {"cursor": cursor, "callouts": callouts})
            sink.stdin.write(frame.tobytes())
            count += 1
        sink.stdin.close()
        if sink.wait():
            errors.seek(0)
            raise DemoError("ffmpeg encode failed: " + errors.read().decode("utf-8", "replace"))
    if not count:
        raise DemoError(f"no frames decoded from {capture}; does its size match the keyframe file?")
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a capture through zoom keyframes with overlays.")
    parser.add_argument("capture", help="capture.mp4 written by record.mjs")
    parser.add_argument("events", help="events.json written by record.mjs")
    parser.add_argument("plan", help="keyframes written by zoom.py")
    parser.add_argument("--out", required=True, help="MP4 to write")
    parser.add_argument("--crf", type=int, default=18, help="x264 quality, lower is better (default 18)")
    parser.add_argument("--no-cursor", action="store_true", help="do not draw the pointer")
    parser.add_argument("--no-callouts", action="store_true", help="do not draw callouts")
    args = parser.parse_args(argv)
    try:
        if not Path(args.capture).is_file():
            raise DemoError(f"file not found: {args.capture}")
        count = render(args.capture, load_json(args.events), load_json(args.plan), args.out,
                       args.crf, not args.no_cursor, not args.no_callouts)
    except DemoError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"rendered {count} frames -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
