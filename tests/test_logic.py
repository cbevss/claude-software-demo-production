import json

import pytest

from conftest import ROOT, click, make_log
from demo_core import (DemoError, load_json, min_jerk, narration_seconds, planned_timeline, schema_errors,
                       srt_time, word_count)
import zoom


def test_minimum_jerk_known_values():
    assert min_jerk(0) == 0 and min_jerk(1) == 1
    assert min_jerk(0.5) == pytest.approx(0.5)
    assert min_jerk(0.25) == pytest.approx(10 * 0.25**3 - 15 * 0.25**4 + 6 * 0.25**5)


def test_narration_time_and_words():
    assert word_count("Send an invoice, then mark it paid.") == 7
    assert narration_seconds("one two three four five", 150, pause=0) == pytest.approx(2.0)
    assert narration_seconds("", 150) == 0


def test_srt_time_rounds_and_carries():
    assert srt_time(3661.0015) in ("01:01:01,001", "01:01:01,002")
    assert srt_time(59.9999) == "00:01:00,000"


def test_load_json_reports_the_line(tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text('{\n "a": ,\n}', encoding="utf-8")
    with pytest.raises(DemoError, match="line 2"):
        load_json(bad)


def test_zoom_limit_follows_capture_resolution():
    params = {**zoom.PARAMS, "max_zoom": 3.0}
    assert zoom.limits(make_log([]), (1280, 720), params)["max_zoom"] == pytest.approx(2.0)
    assert zoom.limits(make_log([]), (1920, 1080), params)["max_zoom"] == pytest.approx(4 / 3)
    vertical = zoom.limits(make_log([], frame=(3840, 2160)), (720, 1280), params)
    assert vertical["base"] == pytest.approx((1215, 2160))
    assert vertical["max_zoom"] == pytest.approx(1215 / 720)


def test_camera_arrives_before_the_click_and_returns_wide():
    plan = zoom.build_keyframes(make_log([click(4.0, 1000, 40)]), (1280, 720))
    wide = [0, 0, 2560, 1440]
    assert zoom.crop_at(plan, 0.0) == pytest.approx(wide)
    held = zoom.crop_at(plan, 3.8)
    assert held[2] == pytest.approx(1280)
    assert zoom.crop_at(plan, 4.0) == pytest.approx(held)
    assert zoom.crop_at(plan, 12.0) == pytest.approx(wide)


def test_crops_never_leave_the_frame_and_keep_aspect(sample_log):
    for output in ((1280, 720), (720, 1280), (1080, 1080)):
        plan = zoom.build_keyframes(sample_log, output)
        for i in range(int(sample_log["duration"] * 30)):
            x, y, w, h = zoom.crop_at(plan, i / 30)
            assert x >= -1e-6 and y >= -1e-6
            assert x + w <= 2560 + 1e-6 and y + h <= 1440 + 1e-6
            assert w / h == pytest.approx(output[0] / output[1], rel=1e-4)


def test_zoom_move_keeps_one_screen_point_still():
    """Geometric width with position linear in width gives a fixed point for the whole move."""
    a, b = [0.0, 0.0, 2560.0, 1440.0], [1200.0, 100.0, 1280.0, 720.0]
    fixed_x = 1200 * 2560 / (2560 - 1280)
    screen = []
    for e in (0, 0.2, 0.5, 0.8, 1):
        x, _, w, _ = zoom.lerp_rect(a, b, e)
        screen.append((fixed_x - x) / w)
    assert max(screen) - min(screen) < 1e-9
    assert zoom.lerp_rect(a, b, 0.5)[2] == pytest.approx((2560 * 1280) ** 0.5)


def test_nearby_clicks_share_a_shot_and_distant_ones_do_not():
    lim = zoom.limits(make_log([]), (1280, 720), zoom.PARAMS)
    near = make_log([click(3.0, 500, 300), click(4.0, 520, 360)])
    far_apart = make_log([click(3.0, 20, 20), click(9.0, 1100, 640)])
    assert len(zoom.shots(near, lim, zoom.PARAMS)) == 1
    assert len(zoom.shots(far_apart, lim, zoom.PARAMS)) == 2


def test_zoom_false_stays_wide_but_still_pans_when_reframing():
    log = make_log([click(4.0, 1150, 20, zoom=False)])
    assert zoom.build_keyframes(log, (1280, 720))["keyframes"][-1]["rect"] == [0, 0, 2560, 1440]
    vertical = zoom.build_keyframes(log, (720, 1280))
    x, _, w, _ = zoom.crop_at(vertical, 4.0)
    assert x <= 1150 * 2 and x + w >= 1250 * 2


def test_wide_button_is_not_zoomed():
    plan = zoom.build_keyframes(make_log([click(4.0, 100, 100, w=900, h=300)]), (1280, 720))
    assert all(k["rect"][2] == 2560 for k in plan["keyframes"])


def test_zoompan_rejects_aspect_change(sample_log):
    with pytest.raises(DemoError, match="aspect"):
        zoom.zoompan_filter(zoom.build_keyframes(sample_log, (720, 1280)), 30)


def test_schema_errors_name_the_problem():
    errors = schema_errors({"scenes": [{"steps": [{"id": "a", "action": "click"}, {"id": "a", "action": "fly"}]}]})
    text = " | ".join(errors)
    assert "url" in text and "needs 'selector'" in text and "duplicate" in text and "unknown action" in text


@pytest.mark.parametrize("name", ["basic", "intermediate", "advanced"])
def test_example_scripts_are_valid(name):
    assert schema_errors(load_json(ROOT / "examples" / name / "demo.json")) == []


def test_planned_timeline_matches_the_recorded_take(sample_log):
    planned = planned_timeline(load_json(ROOT / "examples" / "intermediate" / "demo.json"))
    recorded = [e for e in sample_log["events"] if e["kind"] == "step"]
    assert [r["id"] for r in planned] == [e["step"] for e in recorded]
    assert planned[-1]["end"] == pytest.approx(recorded[-1]["t_end"], rel=0.1)


def test_max_zoom_from_the_script_reaches_the_camera(tmp_path):
    log = {**make_log([click(4.0, 1000, 40)]), "max_zoom": 1.5}
    source, target = tmp_path / "events.json", tmp_path / "zoom.json"
    source.write_text(json.dumps(log), encoding="utf-8")
    assert zoom.main([str(source), "--out", str(target)]) == 0
    assert load_json(target)["max_zoom"] == 1.5
    assert zoom.main([str(source), "--out", str(target), "--max-zoom", "1.8"]) == 0
    assert load_json(target)["max_zoom"] == 1.8


def test_desktop_event_template_builds_a_camera_plan():
    log = load_json(ROOT / "templates" / "desktop-events.json")
    plan = zoom.build_keyframes(log, (1280, 720))
    assert plan["warnings"] == [] and zoom.crop_at(plan, 3.2)[2] == pytest.approx(1280)
