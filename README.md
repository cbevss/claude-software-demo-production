<p align="center">
  <img src="assets/banner.svg" alt="Software Demo Production: Record, polish and ship software demos that sell the product" width="100%">
</p>

# Software Demo Production

> With this skill installed, Claude can script a product demo, record it from code with a click log, zoom to each action automatically, and check timing, sharpness and captions before you publish.

[![Validate](https://github.com/cbevss/claude-software-demo-production/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-software-demo-production/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-software-demo-production?sort=semver)](https://github.com/cbevss/claude-software-demo-production/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

A demo recorded by hand is hard to retake and tends to show a stray notification, a test name or soft text. Here the demo is a JSON script: headless Chrome performs it against seeded data, every click is logged with its box and time, and the camera is computed from that log.

![A push in on the "Mark paid" button that stays wide enough to show the row change and the confirmation, then pulls out](assets/previews/push-in.webp)

*Frames from `examples/intermediate`, recorded by `scripts/record.mjs`, zoomed by `scripts/zoom.py` and rendered by `scripts/render.py` (Chrome 159, FFmpeg 9.1); animation assembled by `examples/make_previews.py`. The application is fictional.*

## What it does

- Records a scripted browser session at 2x or 3x resolution with a human-paced pointer and typing.
- Loads a saved sign-in state and runs a setup hook, so signed-in apps and stubbed services work.
- Turns the click log into zoom keyframes, for 16:9 or reframed to vertical and square.
- Draws the pointer, click rings and callouts after the zoom.
- Checks narration fit, caption speed, time to first payoff and total length, and writes SRT.
- Validates a take before it happens (resolution, clock, production URL, personal data in seeds) and after (log against picture).
- Builds FFmpeg commands for desktop capture, cropping and laying narration, with a warning when one line would run into the next.

## Use cases

- A 45 s feature walkthrough for a landing page that must be re-recorded after every redesign.
- A vertical cut of the same story for social placements.
- Documentation clips that stay identical across locales and releases.
- Rescuing a soft, jittery or slow screen recording process.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-software-demo-production --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-software-demo-production --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-software-demo-production.git ~/.claude/skills/software-demo-production
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-software-demo-production.git "$HOME\.claude\skills\software-demo-production"`. For a single project, clone into `.claude/skills/software-demo-production` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/software-demo-production`.

To update: `npx skills update software-demo-production --global`. To remove: `npx skills remove software-demo-production --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

It loads when you ask for demo or walkthrough videos, or call it with `/software-demo-production`.

```text
Record a 40 second demo of the invoicing flow on localhost:3000 with seeded data.
Our screen recording looks blurry when we zoom in. Fix the capture settings.
Add automatic zooms and callouts to this recorded session from its click log.
Write the demo script with timings for these five features and check it fits 45 seconds.
Make a 9:16 version of the onboarding demo.
Give me the FFmpeg command to capture one window on Windows without the pointer.
Check our seed data and script before we record tomorrow.
```

## Example output

![Six frames of the walkthrough: wide view, a callout on the first card, a wide click, the dialog while typing, a callout on the new row, and the zoom on Mark paid](assets/previews/intermediate-sheet.png)

*Rendered from `examples/intermediate/demo.json`.*

![Zoom level over time with click markers](assets/previews/zoom-timeline.png)

*Plot written by `scripts/zoom.py --plot`.*

![Four vertical frames from the reframed cut](assets/previews/vertical-sheet.png)

*`examples/advanced`: the same story delivered at 720x1280. Wide moments are centre crops of a desktop layout.*

Checks from one run of the intermediate example:

| Check | Result |
|---|---|
| Capture | 22.8 s, 2560x1440 |
| Click to picture change (`sync_check.py`) | +0.021 to +0.134 s on four clicks; one click had no visible effect |
| Timing and captions (`check_script.py`) | 0 failures, 7 captions |

## Compatibility

| Component | Status |
|---|---|
| Scripted recording with Chrome, zoom, render, checks | Tested: Windows 11, Chrome 159, playwright-core 1.66.1, FFmpeg 9.1, Python 3.13 |
| Voice-over and crop commands, `zoompan` export | Tested: FFmpeg 9.1 |
| Desktop capture commands (`ddagrab`, `gfxcapture`, `gdigrab`, `avfoundation`, `x11grab`, `kmsgrab`) | Documented, not tested |
| macOS and Linux for recording | Documented, not tested |

Detail: [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: nothing beyond Claude Code.

To run the scripts: Python 3.10+ (tested on 3.13), FFmpeg on PATH or in `FFMPEG`, Pillow 10.1+ for rendering and plots, numpy for the sync check, and for recording Node.js 22+, `playwright-core` 1.66.1 and Google Chrome.

## Repository structure

```text
SKILL.md              instructions Claude loads
references/           formats, workflows, quality control, troubleshooting, sources
scripts/record.mjs    scripted recorder and event log
scripts/zoom.py       keyframe builder
scripts/render.py     crop and overlay renderer
scripts/check_script.py, preflight.py, sync_check.py   checks
scripts/capture_cmd.py  FFmpeg command builder
scripts/demo_core.py  shared logic
examples/             fictional app and three tiers
templates/            demo script, brief, pre-capture checklist, desktop event log
tests/                pytest suite
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

Tests cover the zoom geometry (bounds, aspect, fixed point, arrival before the click), timing and caption rules, the pre-capture scanner, command building, narration overlaps, and, with FFmpeg present, rendering, the sync measurement on synthetic takes, the `zoompan` expression and the voice-over mux. Two tests record in Chrome (the basic example, and a scrolling page with a sign-in cookie and a stubbed API); they skip without Chrome and `npm install`, or in CI. CI runs the validator and the tests on Ubuntu with the distribution's FFmpeg.

Local result on Windows 11 with Python 3.13, FFmpeg 9.1 and Chrome 159: 59 passed, 0 failed, 0 skipped. Desktop capture was not tested. The Ubuntu CI job has not been run from this working copy.

## Troubleshooting

- `playwright-core not found`: run `npm i playwright-core@1.66.1` in the folder you record from.
- Soft zooms: the recorder prints the capture size; it must be viewport x `scale`.
- A click times out: the element is hidden or covered; add a `waitFor` step.
- A mux that never finishes on FFmpeg 9.1: add `-aac_coder twoloop`.

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Can it record my native desktop app automatically?** No. It prints FFmpeg capture commands; you perform the take, and there is no click log. Fill in `templates/desktop-events.json` by hand if you want zooms and callouts.

**Why not Playwright's built-in video?** It works for tests. This pipeline takes screencast frames itself to control resolution, timing against the log, and the intermediate encode, and so it does not need Playwright's FFmpeg download.

**Does it generate the voice?** No. It times narration and places audio files you supply.

**Can the app require sign-in?** Yes. Save a Playwright storage state for a seeded test account and name it in `storage_state`. Keep that file out of version control and never put credentials in a demo script.

## Known limitations

- Browser apps only for automated capture; one tab, one viewport.
- Frame timing follows the browser, so takes differ by tens of milliseconds.
- Headless rendering without a GPU may not reproduce heavy WebGL smoothly.
- The overlay font covers Latin text only.
- Vertical reframing of a desktop layout cuts content.
- No transitions, music or multi-take editing.

## Related skills

- [ui-motion-design](https://github.com/cbevss/claude-ui-motion-design): animating a rebuilt interface frame by frame.
- [ffmpeg-production](https://github.com/cbevss/claude-ffmpeg-production): encoding and delivery presets.
- [commercial-copywriting](https://github.com/cbevss/claude-commercial-copywriting): narration, supers and claims.
- [premium-product-commercials](https://github.com/cbevss/claude-premium-product-commercials): advert structures.
- [visual-quality-assurance](https://github.com/cbevss/claude-visual-quality-assurance): defect scanning of finished video.

The collection hub is [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party media is bundled; the demo app and data are fictional. Playwright (Apache 2.0) and FFmpeg are installed by you under their own licences.
