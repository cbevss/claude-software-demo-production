#!/usr/bin/env python3
"""One scripted session to a narrated vertical cut: preflight, record, sync check, zoom,
render, captions and voice-over placement.

The voice-over files are synthetic tones of the planned speech length, standing in for
recorded narration. Run from the repository root after `npm install` in examples/.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = ROOT / "scripts"
OUT = HERE / "out"
sys.path.insert(0, str(SCRIPTS))

from capture_cmd import voiceover  # noqa: E402
from demo_core import load_json, narration_seconds, steps, with_defaults  # noqa: E402


def run(*command) -> None:
    print("$", Path(command[0]).name, *(Path(str(c)).name if str(c).startswith(str(ROOT)) else c for c in command[1:]))
    subprocess.run([str(c) for c in command], check=True, cwd=HERE.parent)


def main() -> None:
    node, ffmpeg = shutil.which("node"), shutil.which("ffmpeg")
    if not node or not ffmpeg:
        sys.exit("error: node and ffmpeg must be on PATH")
    python, demo = sys.executable, HERE / "demo.json"
    OUT.mkdir(exist_ok=True)
    run(python, SCRIPTS / "preflight.py", demo, "--data", HERE.parent / "app" / "seed.js")
    run(node, SCRIPTS / "record.mjs", demo, "--out", OUT)
    run(python, SCRIPTS / "sync_check.py", OUT / "capture.mp4", OUT / "events.json")
    run(python, SCRIPTS / "zoom.py", OUT / "events.json", "--out", OUT / "zoom.json", "--plot", OUT / "zoom.png")
    run(python, SCRIPTS / "render.py", OUT / "capture.mp4", OUT / "events.json", OUT / "zoom.json",
        "--out", OUT / "silent.mp4")
    run(python, SCRIPTS / "check_script.py", demo, "--events", OUT / "events.json", "--srt", OUT / "demo.srt")

    script = with_defaults(load_json(demo))
    tones = OUT / "vo"
    tones.mkdir(exist_ok=True)
    for number, step in enumerate(steps(script)):
        seconds = narration_seconds(step.get("narration", ""), script["narration_wpm"], pause=0.0)
        if seconds:
            run(ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                f"sine=frequency={330 + 40 * number}:duration={seconds:.3f}:sample_rate=48000",
                "-af", "volume=-12dB", tones / f"{step['id']}.wav")
    command = voiceover(str(OUT / "silent.mp4"), json.loads((OUT / "events.json").read_text(encoding="utf-8")),
                        str(tones), str(OUT / "demo-vertical.mp4"))
    subprocess.run([ffmpeg, "-v", "error", "-y", *command[2:]], check=True)
    print("wrote", (OUT / "demo-vertical.mp4").relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()
