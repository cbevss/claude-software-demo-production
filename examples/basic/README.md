# Basic: one click, one zoom

Records a single click on "New invoice" in the fictional Tallyfern app and pushes in on it.

```bash
cd examples && npm install
node ../scripts/record.mjs basic/demo.json --out basic/out
python ../scripts/zoom.py basic/out/events.json --out basic/out/zoom.json
python ../scripts/render.py basic/out/capture.mp4 basic/out/events.json basic/out/zoom.json --out basic/out/demo.mp4
```

Expected: a capture of about 5 s at 2560x1440, a peak zoom of 2.00x, and a 1280x720 MP4.

Status: Tested (Chrome 159, playwright-core 1.66.1, FFmpeg 9.1, Windows 11).
