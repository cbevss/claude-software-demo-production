# Quality control

## Before capture
- [ ] `preflight.py` exit 0 with the seed files and the checklist.
- [ ] `check_script.py` exit 0; payoff and budget set.
- [ ] A human has read every line of seed data as if a customer would.

## The take
- [ ] `sync_check.py`: every measured click between -0.05 and +0.25 s.
- [ ] Capture size = viewport x scale; frame count = round(duration x 30).
- [ ] No spinner, skeleton or half-loaded image unless it is the subject.

## The render, at full size
- [ ] Stills at each click, 0.5 s after it, and mid-callout were looked at.
- [ ] Target and consequence both visible.
- [ ] No important word cut by the frame edge.
- [ ] Callout does not cover the value it names.
- [ ] Text under discussion is legible at the smallest playback size (check on a phone-width preview, about 390 px).
- [ ] Zoom moves finish before clicks; none shorter than 0.35 s.
- [ ] Zoom plot: no hold under 1 s.

## Words and sound
- [ ] Captions: 2 lines, 42 characters, 20 characters per second at most.
- [ ] Narration never describes something before it is on screen.
- [ ] Claims (speed, savings, "one click") are literally true in this take.
- [ ] Video understandable with sound off.

## Delivery
- [ ] H.264, `yuv420p`, BT.709 tags, `+faststart` (`ffprobe -show_streams`).
- [ ] Platform variants checked with `ffmpeg-production`; defects scanned with `visual-quality-assurance` if installed.
