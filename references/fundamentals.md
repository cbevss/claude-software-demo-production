# Fundamentals

## Pixels and zoom

- Capture size = viewport (CSS px) x `scale`.
- Base crop = the largest rectangle of the output aspect inside the capture.
- Sharp zoom limit = base crop width / output width. Beyond it the render enlarges pixels.

| Viewport, scale | Capture | 1280x720 | 1920x1080 | 720x1280 (vertical) |
|---|---|---|---|---|
| 1280x720, 2 | 2560x1440 | 2.00x | 1.33x | 1.13x |
| 1280x720, 3 | 3840x2160 | 3.00x | 2.00x | 1.69x |
| 1440x810, 2 | 2880x1620 | 2.25x | 1.50x | 1.27x |

Text size in the output = CSS px x zoom x output width / (base crop width / `scale`). At 16:9 the divisor is the viewport width; 16:9 reframed to 9:16 from a 1280x720 viewport it is 405. Keep the words being discussed at 24 px or more in a 1080p frame (a craft threshold, not a standard).

## Script format (`demo.json`)

Top level: `serve` (folder of static files, relative to the script) or `url`; `ready` (selector to wait for); `viewport`, `scale`, `fps`, `output`, `max_zoom` (written to the log; `zoom.py --max-zoom` overrides it); `clock` (ISO time, applied with Playwright `clock.setFixedTime`, which freezes `Date` but lets timers run); `locale`, `timezone`, `color_scheme`; `storage_state` (Playwright storage-state JSON, for a signed-in session) and `setup` (an `.mjs` file whose default export receives `{ context, page }` before the first navigation), both relative to the script; `seed` (pointer arcs and typing rhythm); `narration_wpm`, `budget_seconds`, `first_value_by`; `lead_in`, `tail`; `scenes[].steps[]`.

Step fields: `id` (unique), `action`, `selector` (any Playwright selector), `narration`, `hold` (seconds after the action), `zoom` (`false` or a number), `value` (marks the payoff), `callout` (`text`, `seconds`, optional `selector`, optional `zoom` like the step field).

| action | Extra fields | What the recorder does |
|---|---|---|
| `wait` | `seconds` | Holds |
| `waitFor` | | Waits for the selector (use after network work) |
| `move` | | Moves the pointer to the target |
| `click` | | Actionability check (`click({trial:true})`), move, 180 ms dwell, press, 70 ms, release |
| `type` | `text` | Clicks the field, types with 45-105 ms gaps |
| `press` | `key` | Keyboard key, for example `Enter` |
| `scroll` | `dy`, `seconds` | Eased wheel scroll; the camera goes wide |

## Event log (`events.json`)

Times are seconds from the first captured frame; positions are CSS pixels (multiply by `scale` for capture pixels). Top level: `frame` (capture size), `scale`, `output`, `fps`, `duration`, `events`, `cursor`; `rect` is `[x, y, width, height]`. `events[]` has `kind` `click` (`x`, `y`, `rect`), `type` (`rect`, `t_end`), `scroll`, `callout` (`rect`, `text`, `t_end`) and `step` (`t`, `t_end`, `narration`). `cursor[]` is `[t, x, y]` samples. `zoom.json` holds `keyframes[]` of `{t, rect:[x,y,w,h]}` in capture pixels.

## Motion

- Progress uses the minimum-jerk profile s = 10u^3 - 15u^4 + 6u^5 (the same polynomial as smootherstep): zero velocity and acceleration at both ends.
- Zoom width is interpolated as w = wa (wb/wa)^s; position is linear in w. That keeps one screen point fixed, so the move is a straight push.
- Pointer move time = min(1.1, 0.2 + 0.13 log2(D/W + 1)) s, the Shannon form of Fitts's law with D the distance and W the target's short side. The constants are chosen for watching, not measured from users.

## Timing

| Quantity | Value | Basis |
|---|---|---|
| Narration pace | 140-150 wpm | Craft default; BBC radio news averages about 168 wpm, demos need slack for looking |
| Speech time | words / wpm x 60 + 0.3 s | |
| Caption limits | 42 characters, 2 lines, 20 characters per second | Netflix English timed text, adult programmes |
| Zoom move | 0.7 s (never under 0.35 s) | Craft default |
| Settle before action | 0.2 s | Craft default |
| Hold after action | 1.2 s before zooming out | Craft default |
| Wide time worth zooming out for | 1.5 s | Craft default |

Auto-zoom parameters and their flags: `--max-zoom 2 --max-upscale 1 --min-zoom 1.2 --padding 3 --ease 0.7 --min-ease 0.35 --settle 0.2 --tail 1.2 --merge-gap 2.5 --min-wide 1.5`.
