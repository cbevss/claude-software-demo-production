# Advanced: vertical cut with narration placement

The same story recorded at scale 3 (3840x2160) and delivered at 720x1280: the camera pans a vertical window to each target, callouts are retargeted to narrow elements, synthetic tones stand in for narration files and are placed at the logged step times.

```bash
cd examples && npm install && cd ..
python examples/advanced/run.py
python examples/advanced/measure_jitter.py
```

`run.py` runs preflight (two expected warnings about reframing), record, sync check, zoom, render, captions and the voice-over mux, and writes `examples/advanced/out/demo-vertical.mp4` (about 22.8 s, H.264 plus stereo AAC). `measure_jitter.py` prints how far a point that should stay still moves between frames; the run here gave 1.652 px for `zoompan`, 0.332 px for `zoompan` on 4x input and 0.019 px for float-box resizing.

Known weakness, visible in the output: wide moments of a desktop layout cropped to vertical are centre crops with cut columns. Record a responsive narrow layout when the product has one.

Status: Tested (Chrome 159, playwright-core 1.66.1, FFmpeg 9.1, Windows 11).
