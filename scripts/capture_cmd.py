#!/usr/bin/env python3
"""Build FFmpeg command lines for desktop capture, static crops and voice-over assembly.

It prints commands; it does not record. Run the printed command yourself once the screen
holds only what you mean to show.

Examples:
    python capture_cmd.py ddagrab --fps 30 --region 2560x1440+0+0 --out take.mkv
    python capture_cmd.py x11grab --region 1920x1080+0+0 --display :0.0 --out take.mkv
    python capture_cmd.py crop --input take.mkv --region 1280x720+320+180 --out crop.mp4
    python capture_cmd.py voiceover --video demo.mp4 --events events.json --audio-dir vo --out final.mp4
"""
from __future__ import annotations

import argparse
import re
import sys
import wave
from pathlib import Path

from demo_core import DemoError, load_json

# Lossless-enough mezzanine: full chroma keeps coloured text edges until the final encode.
TO_709 = "scale=out_color_matrix=bt709:out_range=tv"
TAGS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
MEZZANINE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12"]


def parse_region(text: str) -> tuple[int, int, int, int]:
    found = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", text or "")
    if not found:
        raise DemoError("region must look like WIDTHxHEIGHT+X+Y, for example 1920x1080+0+0")
    w, h, x, y = (int(v) for v in found.groups())
    if w < 2 or h < 2 or w % 2 or h % 2:
        raise DemoError("region width and height must be even (required by 4:2:0 delivery encodes)")
    return w, h, x, y


def chain(prefix: str, pix: str = "yuv444p") -> str:
    return ",".join(filter(None, [prefix, TO_709, f"format={pix}", TAGS]))


def capture(source: str, fps: int, region: str | None, out: str, draw_mouse: bool = False,
            display: str = ":0.0", device: str = "0", window: str | None = None) -> list[str]:
    mouse = "1" if draw_mouse else "0"
    head = ["ffmpeg", "-hide_banner"]
    box = parse_region(region) if region else None
    if source == "ddagrab":
        options = [f"framerate={fps}", f"draw_mouse={mouse}", f"output_idx={device}"]
        if box:
            options += [f"video_size={box[0]}x{box[1]}", f"offset_x={box[2]}", f"offset_y={box[3]}"]
        graph = chain("ddagrab=" + ":".join(options) + ",hwdownload,format=bgra")
        return head + ["-filter_complex", graph, *MEZZANINE, out]
    if source == "gfxcapture":
        if not window:
            raise DemoError("gfxcapture needs --window (a regular expression matched against the title)")
        if re.search(r"[':,\[\];\\]", window):
            raise DemoError("keep --window to plain characters; escape special cases by hand")
        graph = chain(f"gfxcapture=window_title='{window}':max_framerate={fps}:capture_cursor={mouse},"
                      "hwdownload,format=bgra")
        return head + ["-filter_complex", graph, *MEZZANINE, out]
    if source == "gdigrab":
        cmd = head + ["-f", "gdigrab", "-framerate", str(fps), "-draw_mouse", mouse]
        if window:
            cmd += ["-i", f"title={window}"]
        else:
            if box:
                cmd += ["-offset_x", str(box[2]), "-offset_y", str(box[3]), "-video_size", f"{box[0]}x{box[1]}"]
            cmd += ["-i", "desktop"]
        return cmd + ["-vf", chain(""), *MEZZANINE, out]
    if source == "avfoundation":
        cmd = head + ["-f", "avfoundation", "-framerate", str(fps), "-capture_cursor", mouse,
                      "-i", f"{device}:none"]
        crop = f"crop={box[0]}:{box[1]}:{box[2]}:{box[3]}" if box else ""
        return cmd + ["-vf", chain(crop), *MEZZANINE, out]
    if source == "x11grab":
        cmd = head + ["-f", "x11grab", "-framerate", str(fps), "-draw_mouse", mouse]
        target = display
        if box:
            cmd += ["-video_size", f"{box[0]}x{box[1]}"]
            target = f"{display}+{box[2]},{box[3]}"
        return cmd + ["-i", target, "-vf", chain(""), *MEZZANINE, out]
    if source == "kmsgrab":
        crop = f",crop={box[0]}:{box[1]}:{box[2]}:{box[3]}" if box else ""
        return head + ["-framerate", str(fps), "-f", "kmsgrab", "-i", "-",
                       "-vf", f"hwmap=derive_device=vaapi{crop},scale_vaapi=format=nv12", "-c:v", "h264_vaapi",
                       "-qp", "16", out]
    raise DemoError(f"unknown source {source}")


def crop_command(source: str, region: str, out: str, size: str | None = None) -> list[str]:
    w, h, x, y = parse_region(region)
    filters = f"crop={w}:{h}:{x}:{y}:exact=1"
    if size:
        match = re.fullmatch(r"(\d+)x(\d+)", size)
        if not match:
            raise DemoError("size must look like 1280x720")
        filters += f",scale={match[1]}:{match[2]}:flags=lanczos"
    return ["ffmpeg", "-hide_banner", "-i", source, "-vf", filters + ",format=yuv420p",
            "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", out]


def voiceover(video: str, log: dict, audio_dir: str, out: str) -> list[str]:
    """Place <step id>.wav at each narrated step and mix them under a copied video stream."""
    folder = Path(audio_dir)
    placed = [(e["step"], e["t"]) for e in log["events"]
              if e["kind"] == "step" and e.get("narration") and (folder / f"{e['step']}.wav").is_file()]
    if not placed:
        raise DemoError(f"no <step id>.wav files in {audio_dir} match a narrated step")
    cmd = ["ffmpeg", "-hide_banner", "-i", video]
    for step, _ in placed:
        cmd += ["-i", (folder / f"{step}.wav").as_posix()]
    parts, labels = [], []
    for number, (_, start) in enumerate(placed, 1):
        delay = int(round(start * 1000))
        parts.append(f"[{number}:a]aresample=48000,adelay={delay}:all=1[a{number}]")
        labels.append(f"[a{number}]")
    parts.append(f"{''.join(labels)}amix=inputs={len(placed)}:normalize=0,"
                 f"apad=whole_dur={log['duration']:.3f}[mix]")
    return cmd + ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[mix]",
                  # twoloop: the FFmpeg 9.1 default AAC coder (nmr) can loop for ever on mono audio
                  # at 192 kbit/s when digital silence turns into a tone.
                  "-c:v", "copy", "-c:a", "aac", "-aac_coder", "twoloop", "-ac", "2", "-b:a", "192k", "-movflags", "+faststart", out]


def narration_overruns(log: dict, audio_dir: str) -> list[str]:
    """Narration files that run into the next line or past the end. Reads PCM WAV headers."""
    lines = []
    for event in log["events"]:
        path = Path(audio_dir) / f"{event.get('step')}.wav"
        if event["kind"] != "step" or not event.get("narration") or not path.is_file():
            continue
        try:
            with wave.open(str(path), "rb") as audio:
                lines.append((event["step"], event["t"], audio.getnframes() / audio.getframerate()))
        except (wave.Error, EOFError):
            lines.append((event["step"], event["t"], None))
    found = []
    for index, (step, start, length) in enumerate(lines):
        if length is None:
            found.append(f"{step}.wav: length not checked (not a PCM WAV file)")
            continue
        limit, name = (lines[index + 1][1], lines[index + 1][0]) if index + 1 < len(lines) else (log["duration"], "the end")
        if start + length > limit + 0.01:
            found.append(f"{step}.wav lasts {length:.2f} s and overlaps {name} by {start + length - limit:.2f} s; "
                         "add 'hold' to the step and record again, or re-read the line faster")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print FFmpeg capture, crop and voice-over commands.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("ddagrab", "gfxcapture", "gdigrab", "avfoundation", "x11grab", "kmsgrab"):
        p = sub.add_parser(name, help=f"desktop capture with {name}")
        p.add_argument("--fps", type=int, default=30)
        p.add_argument("--region", help="WIDTHxHEIGHT+X+Y in physical pixels")
        p.add_argument("--out", required=True)
        p.add_argument("--draw-mouse", action="store_true", help="record the pointer (default off)")
        p.add_argument("--display", default=":0.0", help="x11grab display")
        p.add_argument("--device", default="0", help="ddagrab output index or avfoundation video device")
        p.add_argument("--window", help="window title (gdigrab) or regular expression (gfxcapture)")
    p = sub.add_parser("crop", help="static crop, optional rescale")
    p.add_argument("--input", required=True)
    p.add_argument("--region", required=True)
    p.add_argument("--size", help="rescale the crop to WIDTHxHEIGHT")
    p.add_argument("--out", required=True)
    p = sub.add_parser("voiceover", help="lay per-step narration files onto a rendered demo")
    p.add_argument("--video", required=True)
    p.add_argument("--events", required=True)
    p.add_argument("--audio-dir", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "crop":
            cmd = crop_command(args.input, args.region, args.out, args.size)
        elif args.command == "voiceover":
            log = load_json(args.events)
            cmd = voiceover(args.video, log, args.audio_dir, args.out)
            for message in narration_overruns(log, args.audio_dir):
                print(f"warning: {message}", file=sys.stderr)
        else:
            cmd = capture(args.command, args.fps, args.region, args.out, args.draw_mouse,
                          args.display, args.device, args.window)
    except DemoError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    # Double quotes work in PowerShell, cmd and POSIX shells for these arguments.
    print(" ".join(a if re.fullmatch(r"[\w./:=+-]+", a) else f'"{a}"' for a in cmd))
    return 0


if __name__ == "__main__":
    sys.exit(main())
