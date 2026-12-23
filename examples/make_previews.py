#!/usr/bin/env python3
"""Rebuild assets/previews/ and the committed sample log from the example renders.

Run after the three examples (see each README). Needs FFmpeg and Pillow.
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PREVIEWS = ROOT / "assets" / "previews"


def frame(video: Path, seconds: float, width: int) -> Image.Image:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("error: ffmpeg is not on PATH")
    target = video.with_name("frame.png")
    subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", str(seconds), "-i", str(video), "-frames:v", "1",
                    "-vf", f"scale={width}:-2:flags=lanczos", str(target)], check=True)
    image = Image.open(target).convert("RGB")
    target.unlink()
    return image


def sheet(video: Path, moments: list[tuple[float, str]], cell: int, columns: int, out: Path) -> None:
    frames = [frame(video, t, cell) for t, _ in moments]
    height = frames[0].height
    rows = (len(frames) + columns - 1) // columns
    gap, label = 8, 24
    canvas = Image.new("RGB", (columns * cell + (columns + 1) * gap,
                               rows * (height + label) + (rows + 1) * gap), "#0f1218")
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(13)
    for i, (image, (t, caption)) in enumerate(zip(frames, moments)):
        x = gap + (i % columns) * (cell + gap)
        y = gap + (i // columns) * (height + label + gap)
        canvas.paste(image, (x, y))
        draw.text((x + 2, y + height + 5), f"{t:.1f} s  {caption}", fill="#e8ecf4", font=font)
    canvas.save(out, optimize=True)


def main() -> None:
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    wide = HERE / "intermediate" / "out" / "demo.mp4"
    tall = HERE / "advanced" / "out" / "demo-vertical.mp4"
    sheet(wide, [(0.5, "wide"), (3.6, "callout, 1.3x"), (5.55, "click, wide"), (8.2, "typing, dialog"),
                 (12.4, "callout on the result"), (15.5, "click, 1.4x")], 466, 2,
          PREVIEWS / "intermediate-sheet.png")
    sheet(tall, [(3.6, "callout"), (5.6, "click"), (8.2, "typing"), (15.4, "result")], 228, 4,
          PREVIEWS / "vertical-sheet.png")
    stills = [frame(wide, 13.9 + i / 10, 480) for i in range(32)]
    stills[0].save(PREVIEWS / "push-in.webp", save_all=True, append_images=stills[1:], duration=100,
                   loop=0, quality=72, method=6)
    shutil.copyfile(HERE / "intermediate" / "out" / "zoom.png", PREVIEWS / "zoom-timeline.png")
    sample = HERE / "intermediate" / "sample"
    sample.mkdir(exist_ok=True)
    for name in ("events.json", "zoom.json", "demo.srt"):
        shutil.copyfile(HERE / "intermediate" / "out" / name, sample / name)
    for path in sorted(PREVIEWS.iterdir()):
        print(f"{path.stat().st_size / 1024:7.0f} kB  {path.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
