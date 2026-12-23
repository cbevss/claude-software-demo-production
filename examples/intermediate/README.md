# Intermediate: raise an invoice and get paid

A 23 s walkthrough with seeded data, a fixed clock, typed input, three callouts, captions and per-step zoom decisions: `"zoom": false` keeps the dialog-opening click wide, and `"zoom": 1.4` on "Mark paid" keeps the changed row and the confirmation in frame.

```bash
cd examples && npm install
python ../scripts/preflight.py intermediate/demo.json --data app/seed.js
node ../scripts/record.mjs intermediate/demo.json --out intermediate/out
python ../scripts/sync_check.py intermediate/out/capture.mp4 intermediate/out/events.json
python ../scripts/zoom.py intermediate/out/events.json --out intermediate/out/zoom.json --plot intermediate/out/zoom.png
python ../scripts/render.py intermediate/out/capture.mp4 intermediate/out/events.json intermediate/out/zoom.json --out intermediate/out/demo.mp4
python ../scripts/check_script.py intermediate/demo.json --events intermediate/out/events.json --srt intermediate/out/demo.srt
```

Expected: about 22.7 s, no preflight or timing failures, seven captions. The click in the already focused client field reports "no visible change", which is correct. `sample/` holds the event log, keyframes and captions from one run.

Status: Tested (Chrome 159, playwright-core 1.66.1, FFmpeg 9.1, Windows 11).
