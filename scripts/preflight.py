#!/usr/bin/env python3
"""Pre-capture checklist validator: find what would spoil a take before recording it.

Checks the demo script (resolution against zoom, clock, target address, selectors), scans
seed data files for personal data and credentials, and checks a manual checklist.
Exit codes: 0 no failures, 1 failures, 2 unreadable input.

Example:
    python preflight.py demo.json --data seed.js --checklist pre-capture-checklist.json
    python preflight.py --desktop --checklist pre-capture-checklist.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from demo_core import DemoError, fit_rect, load_json, planned_timeline, schema_errors, steps, with_defaults

SAFE_EMAIL_DOMAINS = re.compile(r"(?:^|\.)(?:example\.(?:com|net|org)|example|test|invalid|localhost)$", re.I)
EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
CARD = re.compile(r"(?<![\w.])(?:\d[ -]?){12,18}\d(?![\w.])")
SECRETS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "secret-style key": re.compile(r"\b(?:sk|rk)[-_](?:live[-_])?[A-Za-z0-9]{16,}"),
    "access token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,})"),
    "JSON web token": re.compile(r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"),
}
FILLER = re.compile(r"lorem[ ]ipsum|\basdf\w*|\bqwerty\b|\bfoo(?:bar)?\b|\btest (?:user|client|account|test)\b|"
                    r"\b(?:john|jane) doe\b", re.I)
BRITTLE = re.compile(r":nth-(?:child|of-type)\(|^xpath=|^//|\.[a-z]+-[0-9a-f]{5,}\b|\bcss-[0-9a-z]{5,}\b", re.I)


def luhn(digits: str) -> bool:
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char) * (2 if index % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


def scan_text(name: str, text: str) -> tuple[list[str], list[str]]:
    fails, warns = [], []
    for number, line in enumerate(text.splitlines(), 1):
        where = f"{name}:{number}"
        for found in EMAIL.finditer(line):
            if not SAFE_EMAIL_DOMAINS.search(found.group(1)):
                fails.append(f"{where}: email address on a real domain; use example.com or .test")
        for found in CARD.finditer(line):
            digits = re.sub(r"\D", "", found.group(0))
            if 13 <= len(digits) <= 19 and len(set(digits)) > 1 and luhn(digits):
                fails.append(f"{where}: number that passes the payment-card checksum")
        for label, pattern in SECRETS.items():
            if pattern.search(line):
                fails.append(f"{where}: possible {label}")
        if found := FILLER.search(line):
            warns.append(f"{where}: filler data {found.group(0)!r} will read as fake on screen")
    return fails, warns


def check_script(script: dict) -> tuple[list[str], list[str]]:
    fails, warns = schema_errors(script), []
    script = with_defaults(script)
    view, out, scale = script["viewport"], script["output"], script["scale"]
    frame = (view["width"] * scale, view["height"] * scale)
    base_w, _ = fit_rect(*frame, out["width"] / out["height"])
    native = base_w / out["width"]
    if native < 1:
        fails.append(f"capture {frame[0]}x{frame[1]} is too small for {out['width']}x{out['height']} output; raise 'scale'")
    elif script["max_zoom"] > native + 1e-9:
        warns.append(f"sharp zoom stops at {native:.2f}x, not the requested {script['max_zoom']}x")
    if abs(view["width"] / view["height"] - out["width"] / out["height"]) > 0.01:
        warns.append("viewport and output aspect differ: the render crops and pans; check every wide shot")
    css_at_wide = out["width"] * scale / base_w  # output pixels per CSS pixel in the widest crop
    if css_at_wide * 14 < 13:
        warns.append(f"in the widest shot, 14 px interface text renders {14 * css_at_wide:.0f} px tall in the output; "
                     "use a smaller viewport or zoom more")
    if "clock" not in script:
        warns.append("no 'clock': dates and relative times will change between takes")
    if "seed" not in script:
        warns.append("no 'seed': the recorder falls back to 1")
    host = urlsplit(script.get("url") or "").hostname
    if not script.get("serve") and host:
        local = host in ("localhost", "127.0.0.1", "::1") or host.endswith((".localhost", ".test"))
        if not local and not re.search(r"(?:^|[.-])(?:staging|demo|sandbox|preview|dev)(?:[.-]|$)", host):
            fails.append(f"{host} looks like production; record against a local or staging build with seed data")
    for step in steps(script):
        for selector in (step.get("selector"), (step.get("callout") or {}).get("selector")):
            if selector and BRITTLE.search(selector):
                warns.append(f"{step.get('id')}: brittle selector {selector!r}; prefer a test id or role")
    for key in ("narration", "text"):
        for step in steps(script):
            found = scan_text(f"step {step.get('id')} {key}", step.get(key, ""))
            fails += found[0]
            warns += found[1]
    return fails, warns


def check_checklist(data: dict, desktop: bool = False) -> tuple[list[str], list[str]]:
    fails, warns = [], []
    for item in data.get("items", []):
        if item.get("done") or (item.get("desktop_only") and not desktop):
            continue
        (fails if item.get("required", True) else warns).append(f"checklist: not done: {item.get('text', item.get('id'))}")
    return fails, warns


def disk_estimate_mb(script: dict) -> float:
    """Upper bound for the recorder's temporary JPEG frames: every slot a new frame at 0.6 bit/px."""
    script = with_defaults(script)
    view, scale = script["viewport"], script["scale"]
    seconds = planned_timeline(script)[-1]["end"] + float(script.get("tail", 1.5)) if steps(script) else 0.0
    return seconds * script["fps"] * view["width"] * view["height"] * scale * scale * 0.6 / 8 / 1e6


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a demo before capture.")
    parser.add_argument("script", nargs="?", help="demo.json; omit it with --desktop")
    parser.add_argument("--desktop", action="store_true",
                        help="screen capture: include the desktop-only checklist items")
    parser.add_argument("--data", action="append", default=[], help="seed or fixture file to scan (repeatable)")
    parser.add_argument("--checklist", help="manual checklist JSON; unfinished required items fail")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if not args.script and not args.desktop:
        parser.error("give a demo script, or --desktop for a screen capture")
    if args.desktop and not args.checklist:
        parser.error("--desktop needs --checklist: nothing else can be checked by the script")
    try:
        script = load_json(args.script) if args.script else {}
        fails, warns = check_script(script) if args.script else ([], [])
        for name in args.data:
            try:
                text = Path(name).read_text(encoding="utf-8", errors="replace")
            except OSError as problem:
                raise DemoError(f"cannot read {name}: {problem}") from problem
            found = scan_text(Path(name).name, text)
            fails += found[0]
            warns += found[1]
        if args.checklist:
            found = check_checklist(load_json(args.checklist), args.desktop)
            fails += found[0]
            warns += found[1]
    except DemoError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    disk = disk_estimate_mb(script) if not schema_errors(script) else 0.0
    if args.json:
        print(json.dumps({"fail": fails, "warn": warns, "temp_disk_mb_max": round(disk)}, indent=2))
    else:
        for line in fails:
            print(f"FAIL  {line}")
        for line in warns:
            print(f"warn  {line}")
        print(f"{len(fails)} failure(s), {len(warns)} warning(s); temporary frames up to about {disk:.0f} MB")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
