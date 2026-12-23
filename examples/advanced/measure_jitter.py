#!/usr/bin/env python3
"""Measure zoom jitter: FFmpeg zoompan (plain and supersampled) against float-box resizing.

A white dot is zoomed about its own centre over 90 frames, so it should not move at all.
The script reports how far its measured centre strays. Needs FFmpeg, numpy and Pillow.
"""
import json
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

WIDTH, HEIGHT, FRAMES, DOT_X, DOT_Y = 1280, 720, 90, 900.0, 200.0


def dot_image() -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), "black")
    ImageDraw.Draw(image).ellipse([DOT_X - 12, DOT_Y - 12, DOT_X + 12, DOT_Y + 12], fill="white")
    return image


def zoompan_frames(supersample: int) -> np.ndarray:
    zoom = f"1+0.5*on/{FRAMES - 1}"
    graph = (f"scale={WIDTH * supersample}:{HEIGHT * supersample}:flags=lanczos,zoompan=z='{zoom}':"
             f"x='{DOT_X * supersample}*(1-1/zoom)':y='{DOT_Y * supersample}*(1-1/zoom)':"
             f"d={FRAMES}:s={WIDTH}x{HEIGHT}:fps=30")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("error: ffmpeg is not on PATH")
    command = [ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
               "-i", "-", "-vf", graph, "-frames:v", str(FRAMES), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    done = subprocess.run(command, input=dot_image().tobytes(), capture_output=True, check=True)
    return np.frombuffer(done.stdout, np.uint8).reshape(-1, HEIGHT, WIDTH, 3)


def float_box_frames() -> list[np.ndarray]:
    source, frames = dot_image(), []
    for index in range(FRAMES):
        zoom = 1 + 0.5 * index / (FRAMES - 1)
        w, h = WIDTH / zoom, HEIGHT / zoom
        x, y = DOT_X - DOT_X / WIDTH * w, DOT_Y - DOT_Y / HEIGHT * h
        frames.append(np.asarray(source.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS,
                                               box=(x, y, x + w, y + h))))
    return frames


def measure(frames) -> dict:
    centres = []
    ys, xs = np.mgrid[0:HEIGHT, 0:WIDTH]
    for frame in frames:
        weight = frame[..., 0].astype(float)
        weight[weight < 20] = 0
        centres.append(((weight * xs).sum() / weight.sum(), (weight * ys).sum() / weight.sum()))
    steps = np.abs(np.diff(np.array(centres), axis=0))
    return {"frames": len(centres), "worst_frame_to_frame_px": round(float(steps.max()), 3),
            "mean_frame_to_frame_px": round(float(steps.mean()), 3)}


if __name__ == "__main__":
    print(json.dumps({"zoompan_1x": measure(zoompan_frames(1)), "zoompan_4x": measure(zoompan_frames(4)),
                      "float_box_resize": measure(float_box_frames())}, indent=2))
