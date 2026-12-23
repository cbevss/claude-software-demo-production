# Advanced techniques

## Direct the eye, one thing at a time
Use only one of zoom, spotlight or pointer movement as the lead at any moment. The renderer's callout dims everything else to 57% brightness; adding a zoom change on top splits attention. Let the zoom finish, then bring in the label.

## Cut on the action
A demo does not owe the viewer every second. Record one continuous take, then remove dead time on frame boundaries where the screen is static, or cut from the click to the loaded result. Keep the pointer position continuous across the cut.

## Shot budget
In a 45 s demo plan three to five camera moves. Group adjacent fields into one framing (`--merge-gap`), leave navigation wide, and reserve the tightest zoom for the proof moment so that it reads as important.

## Loops for landing pages
End in the start state (reload the seed, or finish with the reverse action) and keep the first and last frames at wide, so a muted autoplay loop has no visible seam. Put the promise in a caption: most autoplay has no sound.

## Pointer discipline
Park the pointer away from text while the viewer reads. Move in one arc per target; no circling to point at things (that is what callouts are for).

## Alternate cuts from one script
Keep one script per placement rather than one video cropped many ways: 6 s proof moment only, 15 s problem and proof, 45 s walkthrough. Shared step ids keep narration files reusable.

## Deterministic is not identical
The same script gives the same path, arcs and typing rhythm (seeded), but screencast frames arrive on the browser's schedule, so timings differ by some tens of milliseconds between takes. Re-run `zoom.py` for each take; do not reuse keyframes.

## Animation-heavy interfaces
The screencast records what headless Chrome paints. Rich WebGL or video-backed interfaces may paint unevenly without a GPU; check the distinct-frame count and watch the motion. If it stutters, record that section on screen with workflow B, or rebuild it (`ui-motion-design`).
