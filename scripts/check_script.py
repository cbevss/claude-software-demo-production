#!/usr/bin/env python3
"""Check a demo script's timing and text before recording, or a finished take after it.

Before recording it uses planned durations; with --events it uses the recorded ones.
Exit codes: 0 no failures, 1 failures, 2 unreadable input.

Examples:
    python check_script.py demo.json
    python check_script.py demo.json --events out/events.json --srt out/demo.srt
"""
from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path

from demo_core import (DemoError, load_json, narration_seconds, planned_timeline, schema_errors,
                       srt_time, steps, with_defaults, word_count)

MAX_CPS = 20.0       # Netflix English timed text, adult programmes
LINE_CHARS = 42      # same source
CALLOUT_CPS = 15.0   # craft default: a callout competes with the moving interface
CALLOUT_MIN = 1.5    # seconds
MAX_STILL = 3.0      # seconds with neither narration nor interaction


def timeline(script: dict, log: dict | None) -> list[dict]:
    if log is None:
        return planned_timeline(script)
    wpm = with_defaults(script)["narration_wpm"]
    rows = []
    for event in log["events"]:
        if event["kind"] != "step":
            continue
        rows.append({"id": event["step"], "start": event["t"], "end": event["t_end"],
                     "narration_s": round(narration_seconds(event.get("narration", ""), wpm), 3)})
    return rows


def captions(script: dict, rows: list[dict]) -> list[dict]:
    """One caption per narrated step, lasting until the speech or the step ends."""
    wpm = with_defaults(script)["narration_wpm"]
    by_id = {s.get("id"): s for s in steps(script)}
    result = []
    for row in rows:
        text = by_id.get(row["id"], {}).get("narration", "").strip()
        if not text:
            continue
        spoken = narration_seconds(text, wpm, pause=0.0)
        end = min(row["end"], row["start"] + max(spoken + 0.3, 1.0, len(text) / MAX_CPS))
        lines = textwrap.wrap(text, LINE_CHARS)
        result.append({"id": row["id"], "start": row["start"], "end": end, "lines": lines,
                       "cps": len(text) / max(end - row["start"], 0.001)})
    return result


def to_srt(items: list[dict]) -> str:
    return "".join(f"{n}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n" + "\n".join(c["lines"]) + "\n\n"
                   for n, c in enumerate(items, 1))


def check(script: dict, log: dict | None = None) -> dict:
    fails = schema_errors(script)
    warns: list[str] = []
    if fails:
        return {"fail": fails, "warn": [], "timeline": [], "duration": 0.0}
    script = with_defaults(script)
    rows = timeline(script, log)
    duration = log["duration"] if log else (rows[-1]["end"] + float(script.get("tail", 1.5)) if rows else 0.0)
    by_id = {s["id"]: s for s in steps(script)}

    budget = script.get("budget_seconds")
    if budget and duration > budget:
        fails.append(f"runs {duration:.1f} s, over the {budget} s budget")
    value_by = script.get("first_value_by")
    if value_by:
        value = next((r for r in rows if by_id.get(r["id"], {}).get("value")), None)
        if value is None:
            warns.append("first_value_by is set but no step has 'value': true")
        elif value["end"] > value_by:
            fails.append(f"first payoff ({value['id']}) lands at {value['end']:.1f} s, later than {value_by} s")

    still = 0.0
    for row in rows:
        step = by_id.get(row["id"], {})
        length = row["end"] - row["start"]
        if row["narration_s"] > length + 0.05:
            fails.append(f"{row['id']}: narration needs {row['narration_s']:.1f} s but the step lasts {length:.1f} s")
        idle = step.get("action") in ("wait", "waitFor") and not step.get("narration") and not step.get("callout")
        still = still + length if idle else 0.0
        if still > MAX_STILL:
            warns.append(f"{row['id']}: {still:.1f} s with nothing said or done; cut or speed this up")
        callout = step.get("callout")
        if callout:
            need = max(CALLOUT_MIN, len(callout["text"]) / CALLOUT_CPS)
            shown = float(callout.get("seconds", 2))
            if shown + 1e-9 < need:
                fails.append(f"{row['id']}: callout needs at least {need:.1f} s on screen, has {shown:.1f} s")
            if word_count(callout["text"]) > 6:
                warns.append(f"{row['id']}: callout is over six words; say it in the narration instead")
    for caption in captions(script, rows):
        if len(caption["lines"]) > 2:
            fails.append(f"{caption['id']}: narration wraps to {len(caption['lines'])} caption lines; split the step")
        if caption["cps"] > MAX_CPS + 0.05:
            fails.append(f"{caption['id']}: caption reads at {caption['cps']:.1f} characters per second "
                         f"(limit {MAX_CPS:.0f}); shorten the line or lengthen the step")
    return {"fail": fails, "warn": warns, "timeline": rows, "duration": round(duration, 2)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check demo script timing, narration fit and caption speed.")
    parser.add_argument("script", help="demo.json")
    parser.add_argument("--events", help="events.json from a recording; uses real timings")
    parser.add_argument("--srt", help="write captions from the narration to this SRT file")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    try:
        script = load_json(args.script)
        log = load_json(args.events) if args.events else None
        report = check(script, log)
        if args.srt and report["timeline"]:
            Path(args.srt).write_text(to_srt(captions(script, report["timeline"])), encoding="utf-8")
    except DemoError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for row in report["timeline"]:
            print(f"{row['start']:7.2f} - {row['end']:6.2f}  {row['id']:<14} narration {row['narration_s']:.2f} s")
        for line in report["fail"]:
            print(f"FAIL  {line}")
        for line in report["warn"]:
            print(f"warn  {line}")
        source = "recorded" if args.events else "planned"
        print(f"{source} duration {report['duration']:.1f} s, {len(report['fail'])} failure(s), "
              f"{len(report['warn'])} warning(s)")
    return 1 if report["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
