"""Tests that run the scripts, and FFmpeg or the recorder when they are available."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import ROOT, click, make_log
from demo_core import DemoError
import render
import sync_check
import zoom

SCRIPTS = ROOT / "scripts"
FFMPEG = shutil.which("ffmpeg")
NODE = shutil.which("node")
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg is not on PATH")


@pytest.mark.parametrize("name", ["zoom", "render", "check_script", "preflight", "capture_cmd", "sync_check"])
def test_python_help(name):
    done = subprocess.run([sys.executable, SCRIPTS / f"{name}.py", "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "usage" in done.stdout


@pytest.mark.skipif(NODE is None, reason="node is not on PATH")
def test_recorder_help():
    done = subprocess.run([NODE, SCRIPTS / "record.mjs", "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and "usage" in done.stdout


def ffmpeg(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], check=True, timeout=120)


def frame_count(path):
    done = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0",
                           "-show_entries", "stream=nb_read_frames,width,height,color_space", "-of", "json",
                           str(path)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)["streams"][0]


@pytest.fixture(scope="module")
def tiny_take(tmp_path_factory):
    """A 2 s synthetic capture: grey, then a white box appears 80 ms after a click at 1.0 s."""
    folder = tmp_path_factory.mktemp("take")
    capture = folder / "capture.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=640x360:r=30:d=2", "-vf",
           "drawbox=x=300:y=100:w=200:h=100:color=white:t=fill:enable='gte(t,1.08)',"
           "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", capture)
    log = make_log([{**click(1.0, 200, 60, w=40, h=20), "step": "go"},
                    {"kind": "callout", "step": "go", "t": 1.2, "t_end": 1.9, "text": "Saved", "rect": [150, 50, 100, 50]}],
                   duration=2.0, frame=(640, 360), output=(320, 180))
    log["cursor"] = [[0, 10, 10], [1.0, 220, 70]]
    return folder, capture, log


@needs_ffmpeg
def test_render_keeps_every_frame_and_tags_bt709(tiny_take):
    pytest.importorskip("PIL")
    folder, capture, log = tiny_take
    plan = zoom.build_keyframes(log, (320, 180))
    assert render.render(str(capture), log, plan, str(folder / "out.mp4")) == 60
    info = frame_count(folder / "out.mp4")
    assert (info["width"], info["height"], int(info["nb_read_frames"])) == (320, 180, 60)
    assert info["color_space"] == "bt709"


@needs_ffmpeg
def test_sync_check_measures_a_known_offset(tiny_take):
    pytest.importorskip("numpy")
    _, capture, log = tiny_take
    offset = sync_check.measure(str(capture), log)[0]["offset"]
    assert offset == pytest.approx(0.1, abs=0.001)  # the first frame at or after 1.08 s is frame 33


@needs_ffmpeg
def test_sync_check_ignores_hover_on_the_target(tmp_path):
    """The button (CSS 200,60 40x20) recolours 150 ms before the click; the result comes 80 ms after."""
    pytest.importorskip("numpy")
    capture = tmp_path / "hover.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=640x360:r=30:d=2", "-vf",
           "drawbox=x=400:y=120:w=80:h=40:color=navy:t=fill:enable='gte(t,0.85)',"
           "drawbox=x=40:y=250:w=200:h=80:color=white:t=fill:enable='gte(t,1.08)',"
           "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", capture)
    log = make_log([click(1.0, 200, 60, w=40, h=20)], duration=2.0, frame=(640, 360))
    assert sync_check.measure(str(capture), log)[0]["offset"] == pytest.approx(0.1, abs=0.001)


@needs_ffmpeg
def test_render_refuses_a_capture_of_another_size(tiny_take):
    folder, capture, log = tiny_take
    log = {**log, "frame": {"width": 320, "height": 180}}
    with pytest.raises(DemoError, match="640x360"):
        render.render(str(capture), log, zoom.build_keyframes(log, (320, 180)), str(folder / "bad.mp4"))


@needs_ffmpeg
def test_zoompan_expression_runs_in_ffmpeg(tiny_take):
    folder, capture, log = tiny_take
    graph = zoom.zoompan_filter(zoom.build_keyframes(log, (320, 180)), 30)
    ffmpeg("-i", capture, "-vf", graph, "-pix_fmt", "yuv420p", folder / "zp.mp4")
    info = frame_count(folder / "zp.mp4")
    assert (info["width"], info["height"], int(info["nb_read_frames"])) == (320, 180, 60)


@needs_ffmpeg
def test_voiceover_command_finishes_and_lasts_the_video(tiny_take):
    from capture_cmd import voiceover
    folder, capture, log = tiny_take
    log = {**log, "events": [{"kind": "step", "step": "go", "t": 1.0, "t_end": 1.8, "narration": "Saved."}]}
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:duration=0.5:sample_rate=48000", folder / "go.wav")
    command = voiceover(str(capture), log, str(folder), str(folder / "vo.mp4"))
    ffmpeg(*command[2:])
    done = subprocess.run([shutil.which("ffprobe"), "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=duration,channels", "-of", "csv=p=0", str(folder / "vo.mp4")],
                          capture_output=True, text=True, check=True)
    channels, duration = done.stdout.strip().split(",")
    assert int(channels) == 2 and float(duration) == pytest.approx(2.0, abs=0.05)


@pytest.mark.skipif(NODE is None or FFMPEG is None, reason="needs Node and FFmpeg")
def test_recorder_rejects_an_unknown_action(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"serve": ".", "scenes": [{"steps": [{"id": "x", "action": "hover"}]}]}), encoding="utf-8")
    done = subprocess.run([NODE, SCRIPTS / "record.mjs", bad, "--out", tmp_path / "o"], capture_output=True, text=True)
    assert done.returncode == 2 and "unknown action" in done.stderr


def recorder_available():
    if not (NODE and FFMPEG and (ROOT / "examples" / "node_modules" / "playwright-core").is_dir()):
        return False
    probe = ("import('playwright-core').then(async ({chromium}) => "
             "{const b = await chromium.launch({channel:'chrome'}); await b.close();})"
             ".catch(() => process.exit(1))")
    return subprocess.run([NODE, "-e", probe], cwd=ROOT / "examples", capture_output=True, timeout=60).returncode == 0


@pytest.mark.skipif(os.environ.get("CI") is not None or not recorder_available(),
                    reason="needs Node, FFmpeg, Google Chrome and npm install in examples/")
def test_record_basic_example_end_to_end(tmp_path):
    subprocess.run([NODE, SCRIPTS / "record.mjs", "basic/demo.json", "--out", tmp_path],
                   cwd=ROOT / "examples", check=True, timeout=120, capture_output=True)
    log = json.loads((tmp_path / "events.json").read_text(encoding="utf-8"))
    info = frame_count(tmp_path / "capture.mp4")
    assert (info["width"], info["height"]) == (2560, 1440)
    assert int(info["nb_read_frames"]) == round(log["duration"] * 30)
    assert sync_check.measure(str(tmp_path / "capture.mp4"), log)[0]["offset"] == pytest.approx(0.09, abs=0.15)


@pytest.mark.skipif(os.environ.get("CI") is not None or not recorder_available(),
                    reason="needs Node, FFmpeg, Google Chrome and npm install in examples/")
def test_recorder_setup_storage_and_scroll(tmp_path):
    """The page is tall, signed in through storage_state, and its API answer is stubbed by the setup hook."""
    (tmp_path / "index.html").write_text("""<!doctype html><body style="margin:0;height:3000px;background:linear-gradient(red,blue)">
<p id=who></p><button id=go>Go</button><p id=answer></p><script>
who.textContent = document.cookie; go.onclick = async () => { answer.textContent = await (await fetch('/api')).text(); answer.className = 'ready'; };
</script>""", encoding="utf-8")
    (tmp_path / "setup.mjs").write_text(
        "export default async ({ page }) => page.route('**/api', (r) => r.fulfill({ body: 'stubbed' }));", encoding="utf-8")
    (tmp_path / "state.json").write_text(json.dumps({"origins": [], "cookies": [{
        "name": "session", "value": "demo", "domain": "127.0.0.1", "path": "/", "expires": -1,
        "httpOnly": False, "secure": False, "sameSite": "Lax"}]}), encoding="utf-8")
    script = {"serve": ".", "setup": "setup.mjs", "storage_state": "state.json", "scale": 1, "max_zoom": 1.5,
              "scenes": [{"id": "s", "steps": [
                  {"id": "in", "action": "waitFor", "selector": "#who:has-text('session=demo')"},
                  {"id": "go", "action": "click", "selector": "#go"},
                  {"id": "ok", "action": "waitFor", "selector": "#answer.ready:has-text('stubbed')"},
                  {"id": "down", "action": "scroll", "dy": 1500, "seconds": 0.8, "hold": 0.3}]}]}
    (tmp_path / "demo.json").write_text(json.dumps(script), encoding="utf-8")
    subprocess.run([NODE, SCRIPTS / "record.mjs", tmp_path / "demo.json", "--out", tmp_path / "o"],
                   cwd=ROOT / "examples", check=True, timeout=120, capture_output=True)
    log = json.loads((tmp_path / "o" / "events.json").read_text(encoding="utf-8"))
    assert log["max_zoom"] == 1.5
    frames = list(render.decode(str(tmp_path / "o" / "capture.mp4"), 1280, 720, 30))
    # Red falls as the page scrolls down the red-to-blue gradient.
    middle = 3 * (1280 * 360 + 1200)
    assert frames[0][middle] - frames[-1][middle] > 80
