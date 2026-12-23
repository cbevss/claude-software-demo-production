import json
import wave

import pytest

from conftest import ROOT
from demo_core import DemoError, load_json
import capture_cmd
import check_script
import preflight
import render


def demo():
    return load_json(ROOT / "examples" / "intermediate" / "demo.json")


def test_intermediate_example_passes_both_checkers():
    assert check_script.check(demo())["fail"] == []
    assert preflight.check_script(demo()) == ([], [])


def test_budget_payoff_and_callout_failures():
    script = demo()
    script.update(budget_seconds=10, first_value_by=3)
    script["scenes"][0]["steps"][0]["callout"].update(text="A callout that stays far too briefly", seconds=1)
    text = " | ".join(check_script.check(script)["fail"])
    assert "budget" in text and "payoff" in text and "callout needs" in text


def test_captions_from_the_recorded_take(sample_log):
    report = check_script.check(demo(), sample_log)
    items = check_script.captions(demo(), report["timeline"])
    assert len(items) == 7
    assert all(c["cps"] <= check_script.MAX_CPS + 0.05 and len(c["lines"]) <= 2 for c in items)
    assert check_script.to_srt(items).startswith("1\n00:00:0")


def test_luhn():
    assert preflight.luhn("4111111111111111") and not preflight.luhn("4111111111111112")


@pytest.mark.parametrize("line, fragment", [
    ("contact: pat.lee@" + "gmail.com", "email"),
    ("card 4111 1111 1111 1111", "payment-card"),
    ("key sk_" + "live_" + "a1B2c3D4e5F6g7H8", "secret"),
])
def test_scan_finds_sensitive_data(line, fragment):
    fails, _ = preflight.scan_text("seed", line)
    assert any(fragment in f for f in fails)


def test_scan_accepts_reserved_domains_and_warns_on_filler():
    fails, warns = preflight.scan_text("seed", "ana@example.com bo@shop.test\nclient: John Doe")
    assert fails == [] and len(warns) == 1


def test_preflight_rejects_production_and_small_capture():
    script = demo()
    del script["serve"]
    script.update(url="https://app.acme-ledger.io/", scale=1, output={"width": 1920, "height": 1080})
    fails, _ = preflight.check_script(script)
    assert any("production" in f for f in fails) and any("too small" in f for f in fails)


def test_checklist_template_blocks_until_done():
    data = load_json(ROOT / "templates" / "pre-capture-checklist.json")
    fails, warns = preflight.check_checklist(data, desktop=True)
    assert len(fails) == 8 and len(warns) == 1
    for item in data["items"]:
        item["done"] = True
    assert preflight.check_checklist(data, desktop=True) == ([], [])


def test_script_template_is_runnable_and_in_budget():
    report = check_script.check(load_json(ROOT / "templates" / "demo-script.json"))
    assert report["fail"] == []


def test_region_parsing_rejects_odd_sizes():
    assert capture_cmd.parse_region("1920x1080+-1920+0") == (1920, 1080, -1920, 0)
    for bad in ("1921x1080+0+0", "1920x1080", ""):
        with pytest.raises(DemoError):
            capture_cmd.parse_region(bad)


@pytest.mark.parametrize("source, needle", [
    ("ddagrab", "offset_x=10"), ("gdigrab", "-offset_x 10"), ("x11grab", ":0.0+10,20"),
    ("avfoundation", "crop=640:360:10:20"), ("kmsgrab", "crop=640:360:10:20"),
])
def test_capture_commands_place_the_region(source, needle):
    command = " ".join(capture_cmd.capture(source, 30, "640x360+10+20", "take.mkv"))
    assert needle in command and command.endswith("take.mkv")


def test_gfxcapture_needs_a_safe_window_pattern():
    with pytest.raises(DemoError):
        capture_cmd.capture("gfxcapture", 30, None, "t.mkv")
    with pytest.raises(DemoError):
        capture_cmd.capture("gfxcapture", 30, None, "t.mkv", window="a':evil")


def test_voiceover_delays_follow_the_log(tmp_path, sample_log):
    (tmp_path / "hook.wav").write_bytes(b"x")
    (tmp_path / "paid.wav").write_bytes(b"x")
    command = capture_cmd.voiceover("v.mp4", sample_log, str(tmp_path), "out.mp4")
    graph = command[command.index("-filter_complex") + 1]
    paid = next(e for e in sample_log["events"] if e["kind"] == "step" and e["step"] == "paid")
    assert f"adelay={round(paid['t'] * 1000)}:all=1" in graph and "amix=inputs=2" in graph
    with pytest.raises(DemoError):
        capture_cmd.voiceover("v.mp4", sample_log, str(tmp_path / "none"), "out.mp4")


def test_cursor_interpolation_and_projection():
    path = [[1.0, 0.0, 0.0], [2.0, 100.0, 50.0]]
    assert render.cursor_at(path, 0.5) is None
    assert render.cursor_at(path, 1.5) == (50.0, 25.0)
    assert render.cursor_at(path, 9) == (100.0, 50.0)
    assert render.to_output(640, 360, [640, 360, 1280, 720], 2, (1280, 720)) == (640, 360)


def test_templates_are_json():
    for path in (ROOT / "templates").glob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))


def test_checklist_skips_desktop_items_unless_asked():
    data = load_json(ROOT / "templates" / "pre-capture-checklist.json")
    assert len(preflight.check_checklist(data)[0]) == 5
    with pytest.raises(SystemExit):
        preflight.main([])


def test_legibility_warning_uses_the_widest_crop():
    script = demo()
    script.update(scale=3, output={"width": 720, "height": 1280})  # 405 CSS px across 720 px
    assert not any("interface text" in w for w in preflight.check_script(script)[1])
    script.update(viewport={"width": 1920, "height": 1080}, output={"width": 1280, "height": 720})
    assert any("interface text" in w for w in preflight.check_script(script)[1])


def test_narration_overrun_is_reported(tmp_path):
    log = {"duration": 5.0, "events": [
        {"kind": "step", "step": "a", "t": 1.0, "t_end": 3.0, "narration": "One."},
        {"kind": "step", "step": "b", "t": 3.0, "t_end": 5.0, "narration": "Two."}]}
    for name, seconds in (("a", 2.5), ("b", 1.5)):
        with wave.open(str(tmp_path / f"{name}.wav"), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(bytes(int(seconds * 16000)))
    found = capture_cmd.narration_overruns(log, str(tmp_path))
    assert len(found) == 1 and "a.wav" in found[0] and "0.50 s" in found[0]
