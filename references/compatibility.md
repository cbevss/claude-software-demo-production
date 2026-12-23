# Compatibility

Tested on Windows 11, Python 3.13, Pillow 13.0.0, numpy 2.5.5, Node.js 26.15.1, playwright-core 1.66.1, Google Chrome 159.0.8154.113 (headless), FFmpeg n9.1-55.

| Item | Status |
|---|---|
| `record.mjs` with `serve`, Chrome channel | Tested |
| `record.mjs` with `url` to a local server; `press`, `move`, `waitFor` actions | Tested |
| `scroll` action; `storage_state` and `setup` | Tested (a test checks the page moved, the cookie arrived and the stub answered) |
| Hand-written log (`templates/desktop-events.json`) through `zoom.py` and `render.py` | Tested on a 2560x1440, 60 fps test pattern, not on a real screen capture |
| `--channel msedge`, `--channel chromium` | Documented, not tested |
| `zoom.py`, `render.py`, `check_script.py`, `preflight.py`, `sync_check.py` | Tested |
| `zoompan` export (FFmpeg 9.1) | Tested |
| `capture_cmd.py crop` and `voiceover` | Tested |
| `capture_cmd.py ddagrab`, `gfxcapture`, `gdigrab` | Documented, not tested (option names read from this FFmpeg build's `-h`; the colour filter chain was run on a synthetic source; the desktop was not captured) |
| `capture_cmd.py avfoundation`, `x11grab`, `kmsgrab` | Documented, not tested |
| macOS and Linux for the Python and Node scripts | Documented, not tested (no platform-specific code; CI runs the Python tests on Ubuntu) |
| Playwright `recordVideo` and `screencast` WebM or MP4 output | Documented, not tested here as part of the pipeline |

## Version notes

- `page.screencast` exists from Playwright 1.59; the `fps` option and VP9 WebM from 1.64; MP4 (AV1, Chromium only) from 1.66. The recorder uses only `start({size, quality, onFrame})`, `stop()`, and the frame `timestamp` (1.61+).
- `recordVideo` scales the viewport down to fit 800x800 unless `size` is given.
- `gfxcapture` arrived in FFmpeg 8.1 and `ddagrab` in 6.0 (Changelog); older builds have only `gdigrab`.
- `-/filter_complex file` (read a filter graph from a file) needs FFmpeg 7.0 or newer; before that pass the string directly to `-vf`.
- Pillow 10.1 or newer is needed for `ImageFont.load_default(size)`. The built-in font covers Latin text; for other scripts, change `render.py` to load a licensed font.
