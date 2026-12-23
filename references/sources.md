# Sources

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Playwright, Screencast class | https://playwright.dev/docs/api/class-screencast | 1.66 docs | `start`, `onFrame`, formats | 2026-12-22 |
| Playwright, Videos | https://playwright.dev/docs/videos | 1.66 docs | `recordVideo` sizing and saving | 2026-12-22 |
| Playwright, Release notes (first part of the page) | https://playwright.dev/docs/release-notes | 1.59-1.66 | Version history of screencast and video | 2026-12-22 |
| Playwright, Clock | https://playwright.dev/docs/clock | 1.66 docs | `setFixedTime` versus `install` | 2026-12-22 |
| Playwright, Actionability | https://playwright.dev/docs/actionability | 1.66 docs | Checks before a click | 2026-12-22 |
| Playwright, Locators | https://playwright.dev/docs/locators | 1.66 docs | Selector choice | 2026-12-22 |
| Playwright, Mouse | https://playwright.dev/docs/api/class-mouse | 1.66 docs | CSS pixel coordinates, `steps` | 2026-12-22 |
| FFmpeg devices documentation | https://ffmpeg.org/ffmpeg-devices.html | current | `gdigrab`, `avfoundation`, `x11grab`, `kmsgrab` options | 2026-12-22 |
| FFmpeg tool documentation | https://ffmpeg.org/ffmpeg.html | current | `-/option` reads a value from a file | 2026-12-22 |
| Netflix, English (USA) Timed Text Style Guide | https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide | current | Caption line length and reading speed | 2026-12-22 |
| Wikipedia, Speech tempo | https://en.wikipedia.org/wiki/Speech_tempo | current | Broadcast speaking rate | 2026-12-22 |
| Wikipedia, Fitts's law | https://en.wikipedia.org/wiki/Fitts%27s_law | current | Shannon formulation | 2026-12-22 |
| Wikipedia, Smoothstep | https://en.wikipedia.org/wiki/Smoothstep | current | Fifth-order easing polynomial | 2026-12-22 |
| Pillow, Image module (`resize`) | https://pillow.readthedocs.io/en/stable/reference/Image.html | stable | Floating-point `box` argument | 2026-12-22 |
| YouTube Help, recommended upload encoding | https://support.google.com/youtube/answer/1722171 | current | H.264, BT.709, fast start | 2026-12-22 |
| Playwright, Authentication | https://playwright.dev/docs/auth | 1.66 docs | Storage state for signed-in sessions | 2026-12-22 |
| FFmpeg Changelog | https://github.com/FFmpeg/FFmpeg/blob/master/Changelog | master | Versions that added `ddagrab`, `gfxcapture` and `-/option` | 2026-12-22 |

Option names for `ddagrab`, `gfxcapture`, `zoompan`, `crop` and the AAC encoder were read from `ffmpeg -h` on FFmpeg n9.1-55. Capture resolution behaviour, jitter figures, colour conversion results and the AAC hang were measured here on 2026-12-22. The minimum-jerk model is due to Flash and Hogan (Journal of Neuroscience, 1985), cited by name only.
