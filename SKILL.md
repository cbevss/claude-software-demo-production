---
name: software-demo-production
description: "Produce software demo videos end to end: demo script with timing, seed data, scripted Playwright capture with a click log, automatic zooms, callouts, captions and narration timing, FFmpeg screen capture and crops. Use for walkthroughs, screen recordings that look soft, jittery, slow or hard to follow. Not for animating a rebuilt UI (ui-motion-design), delivery encoding (ffmpeg-production) or writing the narration (commercial-copywriting)."
license: MIT
compatibility: "Scripts need Python 3.10+, FFmpeg, and for recording Node.js 22+, playwright-core 1.66.1 and Google Chrome. Rendering needs Pillow 10.1+; the sync check needs numpy."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: software-video
---

# Software demo production

Make a demo that proves one promise on screen: script it, record it from code against seeded data, let the click log drive the camera, and check timing and sharpness with numbers. Core principle: **the take is a build artefact**. If a number, a name or a button changes, re-run the script; never re-perform it by hand.

## Settle first

Inspect: how the app starts locally, whether seed or fixture data exists, stable selectors (test ids, roles), which features are really shippable. Ask only what changes the result: who watches and where (aspect, length, sound on or off), the one proof moment, and whether the app runs in a browser (scripted capture) or only on a desktop (screen capture). Fill `templates/demo-brief.md` when the answers are not already known.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Web app you can run | `scripts/record.mjs`: headless Chrome, click log, exact retakes | Hand-performed screen recording |
| Desktop or native app, system dialogs | `scripts/capture_cmd.py` for FFmpeg capture, pointer off where you have a log | Capturing a lived-in desktop |
| Mobile app | The platform's simulator recorder, then crop and zoom (outside these scripts) | Filming a phone with a camera |
| Interface that does not exist yet, or needs impossible motion | Rebuild it: `ui-motion-design` | Faking states in the real app |
| 16:9 and 9:16 from one script | Record the narrow cut at `scale` 3; prefer a responsive narrow viewport if the app has one | Upscaling a 16:9 render into vertical |
| Camera follows the action | `scripts/zoom.py` from the event log | Keyframing by eye, `zoompan` without supersampling |

## Workflow

1. **Script.** Copy `templates/demo-script.json`. Order: promise in the first 3 s, shortest path to the payoff (`"value": true`, `first_value_by` 10-15 s), one close. One idea per step, narration on the step it describes. Exit: `python "${CLAUDE_SKILL_DIR}/scripts/check_script.py" demo.json` has no FAIL.
2. **Stage.** Seed data with fictional names and `example.com` addresses, fixed `clock`, local or staging build. Signed-in app: `storage_state`. Live services: stub them in a `setup` module (both in `references/workflows.md`). Copy `templates/pre-capture-checklist.json` beside the script. Exit: `python "${CLAUDE_SKILL_DIR}/scripts/preflight.py" demo.json --data seed.js --checklist pre-capture-checklist.json` has no FAIL. Checklist items are ticked by the person, not assumed. For a screen capture use `--desktop --checklist ...` without a script.
3. **Record.** `node "${CLAUDE_SKILL_DIR}/scripts/record.mjs" demo.json --out out/take` from a folder where `playwright-core` is installed. Exit: it ends with a duration and a frame size equal to viewport x scale, with no "off screen" warning (add a `scroll` step before that target).
4. **Verify the take.** `python "${CLAUDE_SKILL_DIR}/scripts/sync_check.py" out/take/capture.mp4 out/take/events.json`. Exit: every measured click changes the picture between -0.05 and +0.25 s. Hover styles on the target are ignored; an early result means something else moved, so look at the frames.
5. **Camera.** `python "${CLAUDE_SKILL_DIR}/scripts/zoom.py" out/take/events.json --out out/take/zoom.json --plot out/take/zoom.png`. Exit: read the warnings; in the plot, no zoom lasts under 1 s and there are no more than about one move per 3 s.
6. **Render.** `python "${CLAUDE_SKILL_DIR}/scripts/render.py" out/take/capture.mp4 out/take/events.json out/take/zoom.json --out out/take/demo.mp4`. Exit: extract frames at every click and callout and **look at them**: target and its consequence both in frame, no half-cut words that matter, callout not covering what it names.
7. **Words and sound.** `check_script.py demo.json --events out/take/events.json --srt out/take/demo.srt`; place recorded narration with `capture_cmd.py voiceover`. Exit: no FAIL on real timings; no overlap warning from the narration files; captions under 20 characters per second.

## Rules and reasons

- **Capture more pixels than you deliver.** Sharp zoom = capture width / output width. 1280x720 at `scale` 2 gives 2x for 720p, 1.33x for 1080p.
- **In headless Chrome set `--force-device-scale-factor`.** With `deviceScaleFactor` alone, screencast frames came out 1280x720 although 2560x1440 was asked for (screenshots are not affected). `record.mjs` does this.
- **Keep the viewport small** (1280x720 or 1440x810). Interface text of 14 px in a 1920 px wide layout shown on a phone is unreadable.
- **Log boxes, not just points.** Zoom level comes from the size of the target; a point cannot tell a button from a panel.
- **Show the consequence.** A push onto a button that crops out the thing it changes fails the demo. Set `"zoom": 1.4` (or `false`) on that step (for a callout, inside `callout`), or add a callout on the result.
- **Arrive before the action.** The camera settles 0.2 s before a click; an editor knows the future, so never chase the pointer.
- **Ease with minimum jerk, interpolate zoom geometrically.** Linear zoom looks like it decelerates; independent x/y easing drifts.
- **Resample with float boxes.** Measured worst frame-to-frame jitter on a slow zoom: `zoompan` 1.65 px, `zoompan` on 4x input 0.33 px, Pillow float box 0.02 px.
- **Draw the pointer and callouts after the zoom** so they keep one size.
- **Type at 45-105 ms per character** and never paste: viewers need to see input happen, not wait for it.
- **Narration sets the length.** Steps stretch to fit speech at `narration_wpm` (145); if the picture drags, cut words.
- **Convert and tag BT.709.** A plain RGB to YUV conversion uses BT.601: pure red decodes as about (255, 24, 0) on an HD player.
- **Never demo what does not ship.** Sped-up waits must be labelled; claims on screen need the same proof as in an advert.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Soft text after zoom | Capture at output size, or scale switch missing | Raise `scale`; check the frame size printed by the recorder |
| Zoom "limited to 1.xx" warning | Not enough capture pixels | Same, or deliver smaller |
| Camera arrives late | Two distant targets too close in time | Add `hold` to the earlier step |
| Restless camera | Every click zoomed | `"zoom": false` on navigation clicks; raise `--merge-gap` |
| Callout label hides the heading above its target | Target is the bare value | Point the callout at the whole card or field group |
| Shimmering slow zoom | Integer-pixel cropping | Use `render.py`, or supersample `zoompan` |
| Video shorter than the log | Concat demuxer drops the last frame's duration | Pad the tail (`tpad`), as `record.mjs` does |
| Dates or totals differ between takes | Real clock or dirty database | `clock` in the script, reset seed |
| Voice-over mux never finishes on FFmpeg 9.1 | Native AAC `nmr` coder, mono 192 kbit/s | `-aac_coder twoloop` and stereo |

More in `references/troubleshooting.md`.

## Acceptance criteria

- Promise stated or shown by 3 s; first payoff by `first_value_by`; total within `budget_seconds`.
- Output frames = round(duration x fps); no crop enlarged beyond 1.0 capture pixel per output pixel unless stated.
- Every click's effect is visible in frame for at least 1 s.
- Callouts: six words or fewer, on screen at least max(1.5 s, characters / 15).
- Captions: at most 2 lines of 42 characters, 20 characters per second.
- No real personal data, credentials, notifications, or filler names in any frame.

## Scripts

| Script | Does | Command |
|---|---|---|
| `scripts/record.mjs` | Scripted headless recording, click and pointer log | `node "${CLAUDE_SKILL_DIR}/scripts/record.mjs" demo.json --out out/take` |
| `scripts/zoom.py` | Zoom keyframes, plot, `zoompan` export | `python "${CLAUDE_SKILL_DIR}/scripts/zoom.py" events.json --out zoom.json [--output 720x1280]` |
| `scripts/render.py` | Crop, pointer, click rings, callouts | `python "${CLAUDE_SKILL_DIR}/scripts/render.py" capture.mp4 events.json zoom.json --out demo.mp4` |
| `scripts/check_script.py` | Timing, narration fit, captions, SRT | `python "${CLAUDE_SKILL_DIR}/scripts/check_script.py" demo.json` |
| `scripts/preflight.py` | Pre-capture validator | `python "${CLAUDE_SKILL_DIR}/scripts/preflight.py" demo.json --data seed.js` |
| `scripts/sync_check.py` | Log against picture | `python "${CLAUDE_SKILL_DIR}/scripts/sync_check.py" capture.mp4 events.json` |
| `scripts/capture_cmd.py` | Desktop capture, crop, voice-over commands (prints them) | `python "${CLAUDE_SKILL_DIR}/scripts/capture_cmd.py" ddagrab --region 2560x1440+0+0 --out take.mkv` |

`scripts/demo_core.py` holds the shared logic. Script fields are listed in `references/fundamentals.md`.

## Read when

| File | Open when |
|---|---|
| `references/fundamentals.md` | Choosing sizes, zoom, timing; the script and log formats and formulas |
| `references/workflows.md` | Running a production from brief to hand-off, desktop capture, vertical cuts |
| `references/advanced-techniques.md` | Making a working demo look directed |
| `references/quality-control.md` | Signing off a take |
| `references/troubleshooting.md` | Something fails or looks wrong |
| `references/compatibility.md` | Versions, platforms, what was tested |
| `references/sources.md` | Checking where a rule comes from |
| `examples/basic/README.md` | First run: one click, one zoom |
| `examples/intermediate/README.md` | A narrated walkthrough with callouts and captions |
| `examples/advanced/README.md` | Vertical cut with voice-over, sync and jitter checks |
| `templates/demo-script.json` | Starting a script |
| `templates/pre-capture-checklist.json` | Before every take |
| `templates/desktop-events.json` | Zooms and callouts on a screen capture, logged by hand |

## Related skills

`ui-motion-design` animates a rebuilt interface frame by frame. `ffmpeg-production` owns delivery presets and conformity. `commercial-copywriting` writes the narration and claims. `premium-product-commercials` shapes a demo into an advert. `visual-quality-assurance` scans finished video for defects. If a neighbour is not installed, say so, do the basic version (H.264 at CRF 18 for delivery, plain factual narration) and carry on.
