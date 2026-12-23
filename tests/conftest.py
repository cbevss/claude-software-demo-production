import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture
def sample_log():
    """The event log recorded from examples/intermediate (committed output of record.mjs)."""
    return json.loads((ROOT / "examples" / "intermediate" / "sample" / "events.json").read_text(encoding="utf-8"))


def make_log(events, duration=12.0, frame=(2560, 1440), scale=2, output=(1280, 720)):
    return {"version": 1, "frame": {"width": frame[0], "height": frame[1]}, "scale": scale, "fps": 30,
            "output": {"width": output[0], "height": output[1]}, "duration": duration,
            "events": events, "cursor": []}


def click(t, x, y, w=100, h=40, step="s", zoom=None):
    return {"kind": "click", "step": step, "t": t, "x": x + w / 2, "y": y + h / 2, "rect": [x, y, w, h], "zoom": zoom}
