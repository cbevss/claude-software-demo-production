# Workflows

Paths below are relative to the skill folder; in a real project write `${CLAUDE_SKILL_DIR}/scripts/...`.

## A. Scripted web demo

1. Brief (`templates/demo-brief.md`): viewer, promise, proof moment, placement.
2. Make the app deterministic: a seed command or fixture, `clock`, feature flags, third-party widgets off. If the app calls live services, stub them in a `setup` module (below), or record against staging with a dedicated demo tenant.
3. Add `data-testid` attributes where selectors would otherwise depend on layout. Role or test-id selectors survive redesigns; CSS chains and XPath do not.
4. Write the script, then `check_script.py` and `preflight.py`.
5. Record. A target below the fold makes the page jump; put an eased `scroll` step before it. For network work add a `waitFor` step on the result, never a long `wait`.
6. `sync_check.py`, `zoom.py`, `render.py`. Extract stills: `ffmpeg -ss 5.5 -i demo.mp4 -frames:v 1 still.png`.
7. Adjust the script (not the video) and re-record until the stills pass `quality-control.md`.
8. Captions and narration; hand the MP4 to `ffmpeg-production` for platform variants.

Decision points: a step needing sign-in gets a seeded test account created by the app's own fixtures, never a personal account: sign in once in a small Playwright script, save `await context.storageState({ path: 'demo-state.json' })`, and set `"storage_state": "demo-state.json"`. That file holds live session tokens; keep it out of version control. A step that takes more than 3 s of real waiting is either cut with a visible "a minute later" label or recorded separately and joined with a cut; do not silently speed it up in a way that implies performance.

A `setup` module (`"setup": "setup.mjs"`) runs with your permissions before the first navigation, so only use one you wrote:

```js
export default async ({ context, page }) => {
  await page.route('**/api/summary', (route) => route.fulfill({ json: { total: 1250, currency: 'GBP' } }));
};
```

## B. Desktop capture

1. Fresh OS user or cleaned desktop; notifications off; fixed window size at the capture resolution; hide the taskbar or dock. Tick the checklist and run `preflight.py --desktop --checklist pre-capture-checklist.json --data <seed file>`.
2. Print the command: `python scripts/capture_cmd.py ddagrab --region 2560x1440+0+0 --out take.mkv` (Windows, Desktop Duplication), `gfxcapture --window "Tallyfern"` (one window), `gdigrab` (older Windows route), `avfoundation --device 1` (macOS; list devices with `ffmpeg -f avfoundation -list_devices true -i ""`, and grant screen-recording permission), `x11grab --display :0.0` (X11), `kmsgrab` (Linux KMS; needs `CAP_SYS_ADMIN` or DRM master).
3. Read the command before running it. Stop a take with `q` in the FFmpeg terminal. MKV survives an interrupted recording; MP4 without its index does not.
4. Regions are physical pixels; with display scaling they differ from the sizes the app reports.
5. Except `kmsgrab` (hardware 4:2:0), the commands write a near-lossless 4:4:4 mezzanine so coloured text stays clean until the final encode. If the machine drops frames, use `-preset ultrafast` or a hardware encoder.
6. There is no click log. Either copy `templates/desktop-events.json`, set `frame` and `duration` from `ffprobe`, fill in each click and callout by stepping through the take (`scale` 1 means positions are capture pixels), and run `zoom.py` and `render.py` as for a web demo, adding `--no-cursor` if the pointer was recorded; or keep the frame static and use `capture_cmd.py crop`.

## C. Vertical or square cut

1. If the app has a narrow layout, record that (for example viewport 405x720, `scale` 3). It beats any reframing.
2. Otherwise record 16:9 at `scale` 3 and set `output` to 720x1280. `zoom.py` then pans a vertical window to each target.
3. Retarget callouts to narrow elements (a cell, one card): a full-width table row cannot be shown in a third of the width.
4. Watch every wide moment: it is a centre crop. Add `move` or callout steps to aim it.

## D. Narration

1. Get the lines written (`commercial-copywriting`). One line per step, spoken after the viewer can see the thing.
2. Timing draft: `check_script.py demo.json`. Steps marked by narration longer than action will hold.
3. Record one file per step, named `<step id>.wav`.
4. `python scripts/capture_cmd.py voiceover --video demo.mp4 --events events.json --audio-dir vo --out final.mp4` prints the mux command and warns when a PCM WAV runs into the next line. Loudness targets and music ducking belong to `audio-mastering`.
