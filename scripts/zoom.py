#!/usr/bin/env python3
"""Turn a recorder event log into auto-zoom keyframes.

A keyframe is a crop rectangle in capture pixels at a time in seconds. Between two
keyframes the crop eases with a minimum-jerk curve; its width is interpolated
geometrically (constant perceived zoom speed) and its position linearly in the width,
so one screen point stays still and the move reads as a straight push, not a drift.

Examples:
    python zoom.py events.json --out zoom.json
    python zoom.py events.json --out zoom-v.json --output 720x1280
    python zoom.py events.json --out zoom.json --emit-zoompan zoompan.txt --plot zoom.png
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from demo_core import DemoError, clamp, fit_rect, load_json, min_jerk, union

PARAMS = {
    "max_zoom": 2.0,        # relative to the widest crop of the output aspect
    "max_upscale": 1.0,     # output pixels per capture pixel; 1.0 never enlarges
    "min_zoom": 1.2,        # smaller moves are not worth making
    "padding": 3.0,         # crop size as a multiple of the target's size
    "ease": 0.7,            # seconds per zoom move
    "min_ease": 0.35,
    "settle": 0.2,          # arrive this long before the action
    "tail": 1.2,            # stay this long after the action
    "merge_gap": 2.5,       # events closer than this may share one shot
    "min_wide": 1.5,        # do not zoom out for less than this much wide time
}


def limits(log: dict, output: tuple[int, int], params: dict) -> dict:
    frame_w, frame_h = log["frame"]["width"], log["frame"]["height"]
    base_w, base_h = fit_rect(frame_w, frame_h, output[0] / output[1])
    sharp = base_w / (output[0] / params["max_upscale"])
    return {
        "frame": (frame_w, frame_h), "base": (base_w, base_h),
        "max_zoom": max(1.0, min(params["max_zoom"], sharp)),
        "sharp_limit": sharp,
    }


def focus_events(log: dict) -> list[dict]:
    """Events the camera should follow, in capture pixels, oldest first."""
    scale = log["scale"]
    found = []
    for event in log["events"]:
        kind = event.get("kind")
        if kind not in ("click", "type", "scroll", "callout"):
            continue
        item = {"t": event["t"], "t_end": event.get("t_end", event["t"]), "kind": kind,
                "wide": kind == "scroll"}
        if not item["wide"]:
            item["rect"] = [v * scale for v in event["rect"]]
            zoom = event.get("zoom")
            # false means "do not zoom" (1.0); the camera still pans there when the aspect differs.
            item["forced"] = 1.0 if zoom is False else zoom if isinstance(zoom, (int, float)) else None
        found.append(item)
    return sorted(found, key=lambda e: e["t"])


def zoom_for(rect: list[float], lim: dict, params: dict, forced: float | None = None) -> float:
    base_w, base_h = lim["base"]
    if forced:
        return clamp(float(forced), 1.0, lim["max_zoom"])
    wanted = min(base_w / (rect[2] * params["padding"]), base_h / (rect[3] * params["padding"]))
    return clamp(wanted, 1.0, lim["max_zoom"])


def crop_for(rect: list[float] | None, zoom: float, lim: dict) -> list[float]:
    """Crop [x, y, w, h] at the zoom, centred on the target and kept inside the frame."""
    frame_w, frame_h = lim["frame"]
    w, h = lim["base"][0] / zoom, lim["base"][1] / zoom
    cx, cy = (frame_w / 2, frame_h / 2) if rect is None else (rect[0] + rect[2] / 2, rect[1] + rect[3] / 2)
    return [clamp(cx - w / 2, 0.0, frame_w - w), clamp(cy - h / 2, 0.0, frame_h - h), w, h]


def shots(log: dict, lim: dict, params: dict) -> list[dict]:
    """Group events into held camera positions."""
    result: list[dict] = []
    reframing = lim["base"][0] < lim["frame"][0] - 0.5 or lim["base"][1] < lim["frame"][1] - 0.5
    for event in focus_events(log):
        previous = result[-1] if result else None
        close = previous is not None and event["t"] - previous["last"] <= params["merge_gap"]
        if event["wide"]:
            shot = {"rect": None, "zoom": 1.0}
        else:
            zoom = zoom_for(event["rect"], lim, params, event["forced"])
            if zoom < params["min_zoom"]:
                # Not worth zooming. When reframing to another aspect the camera must still pan.
                shot = {"rect": event["rect"] if reframing else None, "zoom": 1.0}
            else:
                shot = {"rect": event["rect"], "zoom": zoom}
        if close and previous["rect"] is not None and shot["rect"] is not None:
            merged = union(previous["rect"], shot["rect"])
            merged_zoom = min(previous["zoom"], shot["zoom"], zoom_for(merged, lim, {**params, "padding": 1.3}))
            fits = merged[2] <= lim["base"][0] / merged_zoom and merged[3] <= lim["base"][1] / merged_zoom
            if fits and merged_zoom >= min(previous["zoom"], shot["zoom"]) * 0.8:
                previous.update(rect=merged, zoom=merged_zoom, last=max(previous["last"], event["t_end"]))
                continue
        if close and previous["rect"] is None and shot["rect"] is None:
            previous["last"] = max(previous["last"], event["t_end"])
            continue
        shot.update(first=event["t"], last=event["t_end"], kind=event["kind"])
        result.append(shot)
    return result


def build_keyframes(log: dict, output: tuple[int, int], params: dict | None = None) -> dict:
    params = {**PARAMS, **(params or {})}
    lim = limits(log, output, params)
    wide = crop_for(None, 1.0, lim)
    frames: list[tuple[float, list[float]]] = [(0.0, wide)]
    warnings: list[str] = []
    ease, min_ease = params["ease"], params["min_ease"]

    def add(t: float, rect: list[float]) -> None:
        t = max(t, frames[-1][0])
        if t == frames[-1][0]:
            frames[-1] = (t, rect)
        else:
            frames.append((t, rect))

    held = shots(log, lim, params)
    previous = None
    for shot in held:
        rect = crop_for(shot["rect"], shot["zoom"], lim)
        arrive = max(shot["first"] - params["settle"], 0.0)
        if previous is None:
            leave_from = max(0.0, arrive - ease)
            add(leave_from, wide)
            add(max(arrive, leave_from + min_ease), rect)
        else:
            gap = arrive - (previous["last"] + params["tail"])
            if gap >= 2 * ease + params["min_wide"]:
                out_at = previous["last"] + params["tail"]
                add(out_at, frames[-1][1])
                add(out_at + ease, wide)
                add(arrive - ease, wide)
                add(arrive, rect)
            else:
                start = max(previous["last"] + min_ease, arrive - ease)
                end = max(arrive, start + min_ease)
                if end > shot["first"] + 1e-9 and shot["kind"] != "callout":
                    warnings.append(f"camera arrives {end - shot['first']:.2f} s after the action at "
                                    f"{shot['first']:.2f} s; add a longer 'hold' to the step before it")
                add(start, frames[-1][1])
                add(end, rect)
        previous = shot
    if previous is not None:
        out_at = previous["last"] + params["tail"]
        if out_at + ease <= log["duration"]:
            add(out_at, frames[-1][1])
            add(out_at + ease, wide)
    add(max(log["duration"], frames[-1][0]), frames[-1][1])

    if lim["sharp_limit"] < params["max_zoom"] - 1e-9:
        warnings.append(f"zoom limited to {lim['max_zoom']:.2f}x: the capture has {lim['base'][0]:.0f} px "
                        f"across for a {output[0]} px output; capture at a higher device scale for more")
    if lim["sharp_limit"] < 1.0 - 1e-9:
        warnings.append(f"even the widest crop is enlarged {1 / lim['sharp_limit']:.2f}x")
    return {
        "version": 1,
        "frame": {"width": lim["frame"][0], "height": lim["frame"][1]},
        "output": {"width": output[0], "height": output[1]},
        "duration": log["duration"],
        "max_zoom": round(lim["max_zoom"], 4),
        "base_width": lim["base"][0],
        "keyframes": [{"t": round(t, 4), "rect": [round(v, 3) for v in r]} for t, r in frames],
        "warnings": warnings,
    }


def lerp_rect(a: list[float], b: list[float], e: float) -> list[float]:
    wa, wb = a[2], b[2]
    if abs(wb - wa) < 1e-6:
        return [p + (q - p) * e for p, q in zip(a, b)]
    w = wa * (wb / wa) ** e
    k = (w - wa) / (wb - wa)
    return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, w, a[3] + (b[3] - a[3]) * k]


def crop_at(plan: dict, t: float) -> list[float]:
    frames = plan["keyframes"]
    if t <= frames[0]["t"]:
        return frames[0]["rect"]
    for a, b in zip(frames, frames[1:]):
        if a["t"] <= t <= b["t"]:
            return lerp_rect(a["rect"], b["rect"], min_jerk((t - a["t"]) / (b["t"] - a["t"])))
    return frames[-1]["rect"]


def zoompan_filter(plan: dict, fps: int, supersample: int = 0) -> str:
    """An FFmpeg-only equivalent for crops that keep the capture's aspect ratio.

    zoompan rounds x and y to whole input pixels, so the input is first enlarged to make
    that rounding small. By default it is enlarged to at least four times the output
    width; more costs time roughly with the square of the factor.
    """
    frame_w, frame_h = plan["frame"]["width"], plan["frame"]["height"]
    out_w, out_h = plan["output"]["width"], plan["output"]["height"]
    if abs(frame_w / frame_h - out_w / out_h) > 0.01:
        raise DemoError("zoompan cannot change aspect ratio; use render.py for vertical or square output")
    supersample = supersample or max(1, math.ceil(4 * out_w / frame_w))
    big = frame_w * supersample
    t = f"(on/{fps})"
    frames = plan["keyframes"]
    zoom_expr, x_expr, y_expr = [], [], []
    for a, b in zip(frames, frames[1:]):
        ra, rb = a["rect"], b["rect"]
        tau = f"clip(({t}-{a['t']})/{round(b['t'] - a['t'], 4)},0,1)"
        e = f"({tau}^3*({tau}*({tau}*6-15)+10))"
        window = f"gte({t},{a['t']})*lt({t},{b['t']})"
        if abs(rb[2] - ra[2]) < 1e-6:
            w = f"{ra[2]}"
            k = e
        else:
            w = f"({ra[2]}*pow({rb[2] / ra[2]:.8f},{e}))"
            k = f"(({w}-{ra[2]})/{rb[2] - ra[2]:.4f})"
        zoom_expr.append(f"{window}*{frame_w}/{w}")
        x_expr.append(f"{window}*({ra[0]}+{rb[0] - ra[0]:.3f}*{k})*{supersample}")
        y_expr.append(f"{window}*({ra[1]}+{rb[1] - ra[1]:.3f}*{k})*{supersample}")
    last = frames[-1]
    tail = f"gte({t},{last['t']})"
    zoom_expr.append(f"{tail}*{frame_w / last['rect'][2]:.6f}")
    x_expr.append(f"{tail}*{last['rect'][0] * supersample}")
    y_expr.append(f"{tail}*{last['rect'][1] * supersample}")
    return (f"scale={big}:-2:flags=lanczos,zoompan=z='{'+'.join(zoom_expr)}':x='{'+'.join(x_expr)}'"
            f":y='{'+'.join(y_expr)}':d=1:s={out_w}x{out_h}:fps={fps}")


def plot(plan: dict, log: dict, path: Path) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as problem:
        raise DemoError("--plot needs Pillow: python -m pip install pillow") from problem
    width, height, left, top = 960, 300, 60, 40
    image = Image.new("RGB", (width, height), "#0f1218")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(13)
    duration = plan["duration"] or 1.0
    top_zoom = max(1.25, plan["max_zoom"])
    x = lambda t: left + t / duration * (width - left - 20)
    y = lambda z: height - 40 - (z - 1.0) / (top_zoom - 1.0) * (height - 40 - top)
    for z in (1.0, (1.0 + top_zoom) / 2, top_zoom):
        draw.line([(left, y(z)), (width - 20, y(z))], fill="#2a3140")
        draw.text((10, y(z) - 8), f"{z:.2f}x", fill="#9aa4b8", font=font)
    for event in log["events"]:
        if event["kind"] in ("click", "type"):
            draw.line([(x(event["t"]), top), (x(event["t"]), height - 40)], fill="#ffb454")
    points = [(x(i / 30), y(plan["base_width"] / crop_at(plan, i / 30)[2])) for i in range(int(duration * 30) + 1)]
    draw.line(points, fill="#7c9cff", width=3)
    for second in range(0, int(duration) + 1, max(1, int(duration // 10))):
        draw.text((x(second) - 4, height - 32), f"{second}s", fill="#9aa4b8", font=font)
    draw.text((left, 12), "zoom level over time; orange lines are logged clicks and typing", fill="#e8ecf4", font=font)
    image.save(path, optimize=True)


def parse_size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in text.lower().split("x"))
    except ValueError as problem:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, for example 1280x720") from problem
    if w <= 0 or h <= 0 or w % 2 or h % 2:
        raise argparse.ArgumentTypeError("width and height must be positive even numbers")
    return w, h


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build auto-zoom keyframes from a recorder event log.")
    parser.add_argument("events", help="events.json written by record.mjs")
    parser.add_argument("--out", required=True, help="keyframe JSON to write")
    parser.add_argument("--output", type=parse_size, help="output size, default from the log")
    for name, value in PARAMS.items():
        if name == "max_zoom":
            parser.add_argument("--max-zoom", type=float, help=f"default: max_zoom in the log, else {value}")
            continue
        parser.add_argument("--" + name.replace("_", "-"), type=float, default=value, help=f"default {value}")
    parser.add_argument("--emit-zoompan", metavar="FILE", help="also write an FFmpeg zoompan filter script")
    parser.add_argument("--plot", metavar="PNG", help="also draw zoom level over time (needs Pillow)")
    args = parser.parse_args(argv)
    try:
        log = load_json(args.events)
        output = args.output or (log["output"]["width"], log["output"]["height"])
        params = {name: getattr(args, name) for name in PARAMS}
        if params["max_zoom"] is None:
            params["max_zoom"] = float(log.get("max_zoom") or PARAMS["max_zoom"])
        plan = build_keyframes(log, output, params)
        Path(args.out).write_text(json.dumps(plan, indent=1) + "\n", encoding="utf-8")
        if args.emit_zoompan:
            Path(args.emit_zoompan).write_text(zoompan_filter(plan, log["fps"]), encoding="utf-8")
        if args.plot:
            plot(plan, log, Path(args.plot))
    except (DemoError, KeyError) as problem:
        print(f"error: {problem!r}" if isinstance(problem, KeyError) else f"error: {problem}", file=sys.stderr)
        return 2
    for message in plan["warnings"]:
        print(f"warning: {message}", file=sys.stderr)
    widest = plan["base_width"]
    peak = max(widest / k["rect"][2] for k in plan["keyframes"])
    print(f"{len(plan['keyframes'])} keyframes, peak zoom {peak:.2f}x, {plan['duration']:.2f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
