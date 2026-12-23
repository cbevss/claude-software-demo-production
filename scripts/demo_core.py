"""Shared pure logic for the demo tools: script loading, timing, geometry and easing.

Standard library only, so it imports in any CI job.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

ACTIONS = ("wait", "move", "click", "type", "press", "scroll", "waitFor")
NEEDS_SELECTOR = ("move", "click", "type", "waitFor")
DEFAULTS = {
    "viewport": {"width": 1280, "height": 720},
    "scale": 2,
    "fps": 30,
    "output": {"width": 1280, "height": 720},
    "max_zoom": 2.0,
    "narration_wpm": 145,
}


class DemoError(Exception):
    """A problem the user can fix; the message says how."""


def load_json(path: str | Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as problem:
        raise DemoError(f"file not found: {path}") from problem
    except json.JSONDecodeError as problem:
        raise DemoError(f"{path} is not valid JSON: line {problem.lineno}: {problem.msg}") from problem


def with_defaults(script: dict) -> dict:
    merged = {**DEFAULTS, **script}
    for key in ("viewport", "output"):
        merged[key] = {**DEFAULTS[key], **script.get(key, {})}
    return merged


def steps(script: dict) -> list[dict]:
    return [step for scene in script.get("scenes", []) for step in scene.get("steps", [])]


def schema_errors(script: dict) -> list[str]:
    """Structural problems that would stop the recorder."""
    found = []
    if not script.get("url") and not script.get("serve"):
        found.append("set 'url' (a running app) or 'serve' (a folder of static files)")
    if not steps(script):
        found.append("no steps: add scenes[].steps[]")
    seen = set()
    for index, step in enumerate(steps(script)):
        name = step.get("id") or f"step {index + 1}"
        if not step.get("id"):
            found.append(f"{name}: missing 'id'")
        elif step["id"] in seen:
            found.append(f"{name}: duplicate id")
        seen.add(step.get("id"))
        action = step.get("action")
        if action not in ACTIONS:
            found.append(f"{name}: unknown action {action!r}; use one of {', '.join(ACTIONS)}")
        if action in NEEDS_SELECTOR and not step.get("selector"):
            found.append(f"{name}: action {action!r} needs 'selector'")
        if action == "type" and not step.get("text"):
            found.append(f"{name}: action 'type' needs 'text'")
        if action == "press" and not step.get("key"):
            found.append(f"{name}: action 'press' needs 'key'")
        if action == "scroll" and not step.get("dy"):
            found.append(f"{name}: action 'scroll' needs a non-zero 'dy' in CSS pixels")
    return found


def word_count(text: str) -> int:
    """Spoken words. Digit groups and symbols are counted as written tokens, so spell numbers
    out in narration ('twelve hundred') to get an honest estimate."""
    return len(re.findall(r"[^\W_]+(?:['’.,-][^\W_]+)*", text or ""))


def narration_seconds(text: str, wpm: float, pause: float = 0.3) -> float:
    words = word_count(text)
    return 0.0 if not words else words / wpm * 60.0 + pause


def action_seconds(step: dict) -> float:
    """Planning estimate of the on-screen action, before any padding for narration."""
    action = step.get("action")
    if action == "wait":
        return float(step.get("seconds", 1.0))
    if action == "click":
        return 1.0
    if action == "move":
        return 0.7
    if action == "type":
        return 1.0 + len(step.get("text", "")) * 0.075
    if action == "scroll":
        return float(step.get("seconds", 1.2))
    return 0.4


def planned_timeline(script: dict) -> list[dict]:
    """Start and end of every step if the recorder behaves as planned."""
    script = with_defaults(script)
    clock, rows = float(script.get("lead_in", 0.8)), []
    for step in steps(script):
        act = action_seconds(step) + float(step.get("hold", 0.0))
        if step.get("callout"):
            act += 0.25 + float(step["callout"].get("seconds", 2.0))
        speech = narration_seconds(step.get("narration", ""), script["narration_wpm"])
        length = max(act, speech)
        rows.append({
            "id": step.get("id"), "start": round(clock, 3), "end": round(clock + length, 3),
            "action_s": round(act, 3), "narration_s": round(speech, 3),
            "driven_by": "narration" if speech > act else "action",
        })
        clock += length
    return rows


def min_jerk(tau: float) -> float:
    """Minimum-jerk position profile (Flash and Hogan 1985), also known as smootherstep."""
    tau = min(1.0, max(0.0, tau))
    return tau * tau * tau * (tau * (tau * 6.0 - 15.0) + 10.0)


def srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def fit_rect(width: float, height: float, aspect: float) -> tuple[float, float]:
    """Largest rectangle of the given aspect (w/h) inside width x height."""
    if width / height > aspect:
        return height * aspect, height
    return width, width / aspect


def union(a: list[float], b: list[float]) -> list[float]:
    x, y = min(a[0], b[0]), min(a[1], b[1])
    return [x, y, max(a[0] + a[2], b[0] + b[2]) - x, max(a[1] + a[3], b[1] + b[3]) - y]


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def is_finite(*values: float) -> bool:
    return all(math.isfinite(v) for v in values)
