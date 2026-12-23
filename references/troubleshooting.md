# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `playwright-core not found` | Not installed where you run from | `npm i playwright-core@1.66.1`, or set `PLAYWRIGHT_CORE` to the package folder |
| `Executable doesn't exist ... ffmpeg` from Playwright | `recordVideo` or `screencast.start({path})` needs Playwright's own FFmpeg for WebM | `record.mjs` avoids it by taking JPEG frames with `onFrame`; in your own code run `npx playwright install ffmpeg` |
| Browser channel error | Google Chrome not installed | `--channel msedge`, or `npx playwright install chromium` and `--channel chromium` |
| Frames are viewport size, not doubled | Only `deviceScaleFactor` set | Launch with `--force-device-scale-factor=N` |
| `strict mode violation ... resolved to N elements` | A step selector matches several elements | Use a test id, or pick one with `>> nth=0` |
| `element has no bounding box` or a click times out | Hidden, covered or disabled element | Add a `waitFor` step; dismiss overlays in the app's demo mode |
| Click logged but nothing changes (`sync_check`) | Target already in that state, for example an autofocused field | Harmless; drop the step if it shows nothing |
| `sync_check` reports a change before the click | A neighbouring row highlights on hover, or an animation is running (hover on the target itself is ignored) | Look at the frames; if only decoration moved, accept it; otherwise add `hold` before the step |
| Page jumps before a click, "off screen" warning | The recorder scrolls the target into view instantly | Add a `scroll` step before it |
| `capture is WxH but the log says ...` | Hand-written log or a different take | Set `frame` to the real size, re-run `zoom.py` |
| Recorded video ends early | FFmpeg concat ignores the last `duration` | `tpad=stop_mode=clone` and `-frames:v N` |
| Callout measured in the wrong place | Animation still running | The recorder waits 250 ms; add `hold` before, or a `waitFor` on the end state |
| Zoom warning "arrives after the action" | Targets too close in time | Longer `hold`, or give both the same framing with `--merge-gap` |
| `zoompan` output shakes | x and y rounded to input pixels | Use `render.py`; for FFmpeg only, `--emit-zoompan` supersamples |
| Encode or mux hangs, time stuck | FFmpeg 9.1 (build n9.1-55) native AAC default coder `nmr`, mono at 192 kbit/s, when silence turns into tone. Reproduce: `anullsrc` 1 s joined to a `sine` 2 s | `-aac_coder twoloop`, or 128 kbit/s; `capture_cmd.py voiceover` uses twoloop and stereo |
| Red UI looks orange after encoding | RGB converted with BT.601, played as BT.709 | `scale=out_color_matrix=bt709:out_range=tv` plus BT.709 tags |
| Black frames from `gdigrab` or `ddagrab` | Protected or hardware-overlay content, or wrong output index | Try `gfxcapture` or another `--device`; disable the app's hardware overlay |
| macOS capture is black or fails | No screen-recording permission | Grant it to the terminal in System Settings, then restart it |
| Wayland session, `x11grab` shows nothing | x11grab only reads X11 | Use the desktop's portal recorder or `kmsgrab` |
