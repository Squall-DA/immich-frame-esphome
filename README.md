# Immich Frame for ESPHome

A digital photo frame for your self-hosted [Immich](https://immich.app) library, built on stock ESPHome — no custom C++ component, no extra server, no cloud.

> **Created entirely by Muse** — Meta's personal AI agent — at the request of Squall-DA. Every file in this repository was written by Muse; no human wrote the code by hand.

> **Inspired by [espframe](https://github.com/jtenniswood/espframe)** by jtenniswood — an ESPHome Immich photo frame for one specific Guition ESP32-P4 panel. This project takes espframe's *idea* (a self-hosted Immich frame on ESPHome) and generalises it to **any display ESPHome supports, any size, with or without Home Assistant.** It is written from scratch for this project; it does not copy espframe's code. Espframe's own approach needs a custom `remote_image` component with bundled libjpeg-turbo / libwebp and a P4-specific display driver. This project deliberately avoids that, by using what ESPHome already ships.

## How it works

1. **Pick photos — `http_request` + `json`.** Every batch, the frame POSTs to Immich `POST /api/search/random` with `{"size": 10, "type": "IMAGE", ...}` and optional album / person / favorites filters. Immich v3 removed `GET /assets/random` — that endpoint is not used. The response is a JSON array of assets; the frame queues their IDs (skipping the one currently shown) and shows one at a time.
2. **Download + decode — stock `online_image`.** The assets are fetched as `GET /api/assets/{id}/thumbnail?size=preview` with the API key in the `x-api-key` header, into a ring of 4 `online_image` slots (1 shown + up to 3 prefetched — see `prefetch_count`). While one photo is on screen the next ones are already downloading and decoded, so advancing is instant. ESPHome's `online_image` platform downloads and decodes the JPEG, resizes it to fit your display (`resize: WIDTHxHEIGHT`, aspect preserved), and stores it as RGB565 (or GRAYSCALE / BINARY for other displays). No custom decoder, no bundled image library.
3. **Render — your display, your way.**
   - **LVGL (recommended):** a full-screen LVGL photo widget. LVGL widgets redraw automatically when the online image changes. Works on any LVGL-capable display. The screen is black (no grey bars): the current photo is shown over a dimmed, zoomed-to-cover copy of itself as a backdrop, and when the current photo and the next cached photo are both portrait they are shown side by side as a diptych. A clock + weather overlay (Google Home photo-frame style) is available — see [Clock and weather](#clock-and-weather).
   - **Display lambda:** draw the current ring slot (`immich_current_slot` + `immich_photo_0..3`) in your display's lambda. Works on every ESPHome display, including ones LVGL does not support. New photos appear on the next display refresh (5s in the example).
4. **Control — stock ESPHome entities.** Photo source (All / Favorites / Album / Person), Album IDs, Person IDs, Slideshow interval (10 s–1 h, default 5 min), Pause, Display, Display schedule with on/off time pickers, Show clock and weather, Show photo date, Weather ZIP, Next / Refresh, and Restore YAML defaults, plus Current photo / Status / Photos shown / Photos queued sensors. Runtime values persist across reboots. The examples include the frame's own authenticated web settings page (`packages/immich_frame_web.yaml`); with `api:` the same entities also appear in Home Assistant. The frame needs Immich, not Home Assistant.

## What you need

- An ESP32 board with a display and **PSRAM strongly recommended** — an 800×480 RGB565 photo is ~768 KB, double-buffered ~1.5 MB. ESPHome itself warns online images need a fair amount of RAM and may not work without PSRAM.
- Immich reachable from the frame (usually plain HTTP on the LAN, e.g. `http://192.168.1.100:2283`).
- An Immich API key — see [Immich API key permissions](#immich-api-key-permissions) below.
- ESPHome 2025.x or newer (for current `online_image` / LVGL 9 behaviour). Validated with ESPHome 2026.11.2 — see Validation below. Note the current syntax used here: top-level `psram:`, and `api: encryption: key:` (not the old `api: encryption_key:`).

## Immich API key permissions

The frame talks to Immich through exactly two endpoints, so the key
only needs the permissions for those. Create a **scoped** key in
Immich → Account Settings → API Keys → New API Key, with:

| Permission | Used for | When |
|---|---|---|
| `asset.read` | `POST /api/search/random` — fetching a batch of random photos (with optional album / person / favorites filters in the request body) | Always |
| `asset.view` | `GET /api/assets/{id}/thumbnail?size=preview` — downloading the photo itself | Always |
| `album.read` | Filtering by album (`album_ids`) | Only if you filter by album |

Nothing else. In particular:

- **No `person.read`.** Filtering by person just puts person UUIDs
  in the search request body — the frame never calls a `/people`
  endpoint, so it needs no person permission.
- **No `asset.download`.** The frame never fetches original files,
  only the preview thumbnail (which is also how HEIC/RAW photos
  arrive as viewable JPEGs).
- **No write permissions, no `user.read`, no admin.** The key is
  read-only for your photos.
- The key is sent only as the `x-api-key` header, never in a URL,
  and it is never published as a sensor state.

If a permission is missing, Immich answers `403 Forbidden` and the
frame's Status sensor / logs show `Immich search HTTP 403` (missing
`asset.read`, or `album.read` when filtering by album) or the photo
simply fails to load (missing `asset.view`).

## Quick start

Every example is a single self-contained file: the Immich Frame
packages are pulled from this GitHub repo as ESPHome remote packages,
so there is nothing to upload to the ESPHome host. Pick an example,
paste it into a new device in the ESPHome dashboard (Home Assistant
→ ESPHome Device Builder → New Device → Edit YAML), fill in the
dashboard secrets (see [Secrets](#secrets) below), set
`immich_url` to your Immich server, and install — first install over
USB, later ones wirelessly.

## Secrets

The examples read their secrets from the dashboard's `secrets.yaml`
(Dashboard → three-dots menu → Secrets). Every `!secret <name>` in
the device YAML needs a matching entry there — if one is missing,
validation fails with `Secret '<name>' is not defined`. The secrets
are:

| Secret | What it is |
|---|---|
| `wifi_ssid`, `wifi_password` | Your WiFi network. |
| `api_encryption_key` | The 32-byte base64 key that encrypts the native API connection between the frame and Home Assistant. This is **not** an Immich or Home Assistant account password — it is a random key ESPHome generates for the device. The dashboard generates one automatically when you create a device with the New Device wizard (it stores it in `secrets.yaml`, possibly under a device-specific name — make sure there is an entry literally called `api_encryption_key` with that value, or change the `!secret` name in the YAML to match). If you pasted an example YAML into an existing device instead, the wizard never ran for it, so add the entry yourself: generate a key with `openssl rand -base64 32` (any Linux/macOS terminal, or the Home Assistant terminal) and paste the output as the value. The same key can be reused for several devices. Home Assistant asks for this same key when you add the frame under Settings → Devices & Services → ESPHome. If you do not want the Home Assistant API at all, delete the `api:` block from the device YAML — the frame and its web settings page then work standalone and `api_encryption_key` is not needed. |
| `web_username`, `web_password` | Login for the frame's own web settings page. Pick any username and password — there is no default. The page is plain HTTP on your LAN (digest auth), so do not port-forward the frame. If you remove `packages/immich_frame_web.yaml` from the device YAML, these are not needed. |
| `ota_password` | Password for wireless firmware updates. Pick any password. |
| `immich_api_key` | Your Immich API key — see [Immich API key permissions](#immich-api-key-permissions). |

To work on the packages themselves instead, clone the repo and use
the files in `packages/` directly (copy `secrets.yaml.example` to
`examples/secrets.yaml` and fill it in; secrets are git-ignored):

```bash
git clone https://github.com/Squall-DA/immich-frame-esphome
cd immich-frame-esphome
esphome run examples/waveshare-esp32-s3-touch-lcd-5b-1024x600.yaml
```

## Files

| File | What it is |
|---|---|
| `packages/immich_frame.yaml` | Core: Immich search, queue, slideshow timer, HA entities, `online_image`. Include in every device. |
| `packages/immich_frame_lvgl.yaml` | LVGL rendering: black base, dimmed zoomed backdrop, photo widgets (one per ring slot), portrait diptych, clock + weather labels. Include for LVGL displays. |
| `packages/immich_frame_web.yaml` | Optional authenticated web settings page (stock ESPHome `web_server`, embedded UI, no internet needed). Included in every example; remove it if you do not want a web page. |
| `examples/waveshare-esp32-s3-touch-lcd-5.yaml` | Complete LVGL example, 800×480, GT911 touch (tap = next). Pin map from the tested ESPHome `rpi_dpi_rgb` example for this board family — **not yet flashed on a 5B, verify against your schematic**. |
| `examples/waveshare-esp32-s3-touch-lcd-5b-1024x600.yaml` | Complete LVGL example for the upgraded 5B, 1024×600, GT911 touch (tap = next). Uses ESPHome's built-in `mipi_rgb` model `WAVESHARE-5-1024X600` (ESPHome ≥ 2025.11.0) instead of hand-written pins/timings — **flashed on hardware Dec 10, 2026, works**. Clock + weather overlay on. |
| `examples/generic-ili9341-320x240.yaml` | Complete lambda example, 320×240 SPI TFT, no HA. The pattern to copy for any display. |
| `examples/generic-800x480-lvgl.yaml` | Template for any other 800×480 LVGL panel — add your `display:` block. |
| `secrets.yaml.example` | Copy to `secrets.yaml`, never commit the real one. |

## Configuration

All of it is YAML substitutions in the device file — no C++ to edit:

| Substitution | Default | Notes |
|---|---|---|
| `immich_url` | `http://192.168.1.100:2283` | No trailing slash. |
| `immich_api_key` | (secret) | `!secret immich_api_key`. Sent only as `x-api-key` header. |
| `display_width` / `display_height` | `800` / `480` | Drives `online_image.resize`. Change per display. |
| `image_type` | `RGB565` | `GRAYSCALE` / `BINARY` for non-colour displays. `RGB111` cannot be used with LVGL. |
| `batch_size` | `10` | Random assets per Immich call. Larger = fewer calls, more RAM in the queue (IDs only, so cheap). |
| `thumbnail_size` | `preview` | `preview` is small/fast; `full` is larger/slower. |
| `album_ids` / `person_ids` | (empty) | First-boot values for the Album IDs / Person IDs text entities. Comma-separated UUIDs; find them in Immich URLs / person pages. Only used when the photo source is Album / Person. Runtime edits persist. |
| `photo_source` | `All` | The Photo source select's first-boot value: `All`, `Favorites`, `Album`, or `Person`. Runtime changes persist across reboots. |
| `immich_search_style` | `legacy` | `legacy` = flat body (`albumIds`, `type`, …). `filter` = Immich ≥ 3.2 body (`{"filter": {"albumIds": {"any": [...]}, "type": {"eq": "IMAGE"}}}`); flat fields must not be mixed with `filter`. If Immich returns HTTP 400 on search, switch to `filter`. |
| `image_double_buffer` | — | Removed: the ring gives every slot its own buffer, so the photo on screen is never disturbed by a download into another slot. The old single-image setup needed `double_buffer: true`; the ring images are fixed at `double_buffer: false`. |
| `prefetch_count` | `3` | Photos cached ahead of the one on screen (0–3). 3 = instant advance on a board with PSRAM. 0 = old behaviour (one slot, download on demand) — use on RAM-tight boards without PSRAM; see [RAM and the prefetch ring](#ram-and-the-prefetch-ring). Above 3 is clamped to 3 at runtime. |
| `show_clock_weather` | `true` | First-boot value for the Show clock and weather switch (LVGL package only). Runtime changes persist. |
| `clock_timezone` | `America/New_York` | IANA timezone for the clock overlay. |
| `weather_zip` | `"10001"` | First-boot value for the Weather ZIP text entity (default: New York City). Resolved via Open-Meteo's geocoding API — no key needed. Quote it in YAML so leading zeros survive; runtime edits persist and re-geocode immediately. If the ZIP is in a different timezone, set `clock_timezone` to match. |
| `weather_country_code` | `"US"` | Country filter for the ZIP geocoding lookup — without it, Open-Meteo can rank a same-postcode place in another country first. Set another ISO code for a non-US postal code, or `""` to search worldwide. |
| `weather_units` | `english` | `english` for Fahrenheit, `metric` for Celsius. |
| `show_photo_date` | `true` | First-boot value for the Show photo date switch. The date (Immich `localDateTime`, e.g. `Dec 11, 2026`) sits in the lower-right corner (LVGL package only); in a portrait diptych both dates stack there, the left photo's above the right photo's. Runtime changes persist. |
| `slideshow_interval_seconds` | `300` | How long each photo stays up, in seconds — the first-boot default for the Slideshow interval number entity (10 s to 1 h). Runtime changes persist. |
| `display_schedule` | `true` | First-boot value for the Display schedule switch. Runtime changes persist; turning it off returns to manual Display-switch control and turns the display on. |
| `display_on_time` | `06:00` | First-boot value for the Display on time picker, 24-hour `"HH:MM"` in `clock_timezone`. Runtime changes persist and apply within 30 s. |
| `display_off_time` | `21:00` | First-boot value for the Display off time picker. An on-time after the off-time means an overnight window (e.g. on `18:00`, off `02:00`). Runtime changes persist and apply within 30 s. |

Runtime (web settings page / HA, no reflash): Photo source, Album IDs, Person IDs, Slideshow interval, Pause, Display, Display schedule, Display on/off times, Show clock and weather, Show photo date, Weather ZIP, Next, Refresh, Restore YAML defaults. Changing the source or the active filter IDs drops queued/prefetched photos from the old filter and fetches a fresh batch immediately; the photo on screen stays until the first new-filter photo downloads. Album/Person with empty IDs reports an error in Status instead of silently showing the whole library.

### Web settings page

Open `http://<frame-ip>/` and sign in with the `web_username` / `web_password` secrets. The page is ESPHome's stock web interface, embedded in the firmware (`local: true`, ~78 KB flash), so it works with no internet and no Home Assistant. It is plain HTTP with digest authentication — keep it on your LAN and do not port-forward it. The Immich API key is never sent to the browser. Album/person selection is by UUID text field (comma-separated for several); there is no name picker, because stock ESPHome select options are compile-time only.

Runtime settings persist in flash, so editing a substitution in YAML after first boot does **not** change the frame by itself. Use the **Restore YAML defaults** button on the settings page (or in HA) to put every runtime setting back to its YAML value.

Upgrading an existing dashboard YAML: add `- packages/immich_frame_web.yaml` to the package `files:` list, add `web_username` / `web_password` to your dashboard secrets, set `refresh: 0s` for one install, then restore `refresh: 1d` if you like.

Notes and limits, honestly:

- **Immich person filter:** in `legacy` mode multiple `personIds` are ANDed by Immich (a photo must contain *every* listed person). In `filter` mode they are `any` (OR). If you list several people and get few/no photos in legacy mode, that is why — use one person, or an album.
- **Portrait photos** are shown side by side as a diptych when the current photo *and* the next cached photo are both portrait (each centred in its half of the screen). Advancing from a diptych skips both photos — neither one is shown again on its own or paired with the next photo. Otherwise a single photo is shown centred over a dimmed, zoomed-to-cover copy of itself as a backdrop — no grey bars. A nearly-square "portrait" (wider than half the screen) can overlap its partner slightly in diptych mode; the overlap is at most a few pixels either side.
- **No video / Live Photos / GIF animation.** Only still-image thumbnails (`type: IMAGE`, JPEG preview). Videos are skipped by the search filter.
- **Progressive JPEGs:** Immich previews are normally baseline JPEG. If your Immich is set to generate progressive JPEGs, ESPHome needs ~3 bytes/pixel extra RAM while decoding — on an 800×480 frame that is ~1 MB. Prefer baseline previews (Immich → Administration → Settings → Image Settings).
- **No offline cache:** if Immich is unreachable, the last downloaded photo stays on screen (thanks to `double_buffer`) and the status sensor says so, but there is no SD-card cache of past photos.
- **HTTPS:** `verify_ssl: false` in the package, because Immich is normally plain HTTP on the LAN. If yours is HTTPS with a valid cert, set it to `true` in your device file by overriding the `http_request:` block.
- **Backlight / sleep:** the schedule and black blank overlay are in the packages, but physically switching a backlight is per-board. Do not assume a board's enable pin is safe to cycle: affected Waveshare 5B boards develop a flickering white halo after the backlight has been off for a few minutes (see Troubleshooting).

## RAM and the prefetch ring

Each ring slot holds one decoded photo: width × height × 2 bytes (RGB565). At 1024×600 that is ~1.2 MB per slot, so a full ring of 4 is ~4.9 MB, plus LVGL's own buffers and the 64 KB download buffers. The Waveshare 5B has 8 MB of PSRAM, so the default `prefetch_count: 3` fits with room to spare — but only just, so keep an eye on the free-PSRAM log lines if you raise `batch_size` or run other heavy components. A slot only allocates its image buffer when it first downloads a photo, so an unfilled slot costs nothing.

| Display | Per slot | Full ring (4) | Suggested `prefetch_count` |
|---|---|---|---|
| 1024×600 (Waveshare 5B) | ~1.2 MB | ~4.9 MB | 3 (8 MB PSRAM) |
| 800×480 | ~0.75 MB | ~3.0 MB | 3 (with PSRAM) |
| 320×240 (ILI9341) | ~0.15 MB | ~0.6 MB | 0 (no PSRAM on that example board) |

Lowering `prefetch_count` shrinks the ring in use (the 4 components still exist in the firmware, they just never download). `0` is the old single-photo behaviour. If the frame reboots or photos stop advancing, check the logs for out-of-memory errors and lower the count.

## Clock and weather

The overlay is on by default (`show_clock_weather: "true"`, LVGL package only): a Google Home photo-frame style overlay in the bottom-left corner with the time in large 44px text (12-hour with AM/PM) and the current weather below it as a 44px condition icon plus 32px temperature, sized to read easily on a desk, e.g. `2:32 PM` / sun icon + `42F`. The white text and icon have a black drop shadow so they stay readable against bright photos. Turn off **Show clock and weather** on the web settings page / in HA to hide it (the `show_clock_weather` substitution is only the first-boot default).

- **Clock:** SNTP — no Home Assistant needed. Timezone from the `clock_timezone` substitution (IANA name, default `America/New_York`). The clock shows nothing until the first SNTP sync, a few seconds after WiFi connects, and refreshes every 30 seconds.
- **Weather:** [Open-Meteo](https://open-meteo.com/) (`https://api.open-meteo.com/v1/forecast?...&current=temperature_2m,weather_code,is_day&temperature_unit=...`) — no API key, no account. Location from the Weather ZIP entity (first-boot default `10001`, New York City): the ZIP is resolved to coordinates at boot and whenever it is edited via Open-Meteo's geocoding API (`https://geocoding-api.open-meteo.com/v1/search?name=...`), then the forecast is fetched for those coordinates. Units from `weather_units`: `english` (Fahrenheit, default) or `metric` (Celsius). Refreshed every 30 minutes, and once shortly after boot if no reading has landed yet. WMO weather codes are mapped to a [Weather Icons](https://erikflowers.github.io/weather-icons/) glyph (sun/moon, cloud, fog, drizzle, rain, snow, storm, … — clear and partly-cloudy icons switch between day and night variants via Open-Meteo's `is_day`) plus short text (`Clear`, `Rain`, `Snow`, `Storm`, …) for the Home Assistant weather sensor. On windy days (sustained wind ≥ 25 mph / 40 km/h, or gusts ≥ 40 mph / 65 km/h) a windy icon replaces the clear/partly/cloudy icon — precipitation and storm icons still win — and the sensor text gains ", windy". The weather row stays blank if the request fails.
- **Icon font:** ESPHome downloads the Weather Icons font (SIL OFL 1.1) at compile time and subsets it to the 16 glyphs used, so the machine building the firmware needs internet access (the download is cached afterwards). No file to upload.
- **Photo date:** the lower-right corner shows when the photo was taken (`Dec 11, 2026`), from Immich's `localDateTime` in the same search response that queues the photo — no extra request, no EXIF needed. In a portrait diptych both dates stack in the corner, the left photo's date above the right photo's. Same white text + drop shadow as the clock. `show_photo_date: "false"` hides it.
- **Display schedule:** by default the display turns on at 06:00 and off at 21:00 (`display_on_time` / `display_off_time`, `clock_timezone`). While off, the screen is blanked black and the slideshow does not advance. The **Display** switch in Home Assistant / the web UI overrides the schedule — turn it on at 10pm and it stays on until the next scheduled change (06:00, when the schedule re-applies). Turning **Display schedule** off returns to manual control only. The on/off times are time-picker entities on the settings page / in HA. The schedule needs the clock, so it applies once SNTP syncs after boot (including booting inside the off window).
- **True backlight-off (optional, device-specific):** blanking is black pixels; turning the backlight itself off depends on your board. If your backlight is a switch/light, keep it in step with the package's `immich_display_on` global:

  ```yaml
  interval:
    - interval: 1s
      then:
        - if:
            condition:
              lambda: 'return id(immich_display_on) && !id(my_backlight).state;'
            then:
              - switch.turn_on: my_backlight
        - if:
            condition:
              lambda: 'return !id(immich_display_on) && id(my_backlight).state;'
            then:
              - switch.turn_off: my_backlight
  ```

  The Waveshare 5B example includes its CH422G wiring **commented out**, because affected 5B boards have a hardware fault that produces a flickering white halo after backlight-off periods; leave it commented unless the board has Waveshare's trace-cut/jumper modification or is a confirmed fixed revision. In display-lambda mode there is no blank overlay — draw black while `immich_display_on` is false (the slideshow still pauses either way).
- The overlay is LVGL-only. The SNTP component and the weather sensor exist in the core package either way, but the weather request never fires unless the overlay is enabled.

## Validation

`tests/validate.py` checks the YAML files parse and the expected components are present, and — if ESPHome is installed — runs `esphome config` on the flashable examples:

```bash
python3 tests/validate.py
```

Status at time of writing (2026-12-11, ESPHome 2026.11.2): `python3 tests/validate.py` passes — all YAML checks plus `esphome config` on all flashable examples, including the remote-package versions. Full `esphome compile` also passes for the flashable examples:
- ILI9341 320×240: 939,323-byte firmware, 27.2% RAM, 51.2% flash (ESP32)
- Waveshare 5-inch LVGL (800×480): 1,230,667-byte firmware, 33.4% RAM, 67.1% flash (ESP32-S3)
- Waveshare 5B LVGL (1024×600, `mipi_rgb` model): 1,232,087-byte firmware, 33.4% RAM, 67.1% flash (ESP32-S3)

Compile caught and fixed two real bugs that config validation missed (`TemplateSelect` has no `.state`, use `current_option()`; `WiFi.isConnected()` is not available in lambdas, use the `wifi.connected:` condition). The 5B example has since been flashed on real hardware and run against a live Immich server — that first live run caught another real bug config validation cannot see: ESPHome's 1kB default response buffer truncated the search reply, so the queue stayed empty and the screen stayed grey (see Troubleshooting). The Waveshare display pins for the 800×480 example are from the ESPHome PR example for this board family, not yet verified on a 5B.

## Troubleshooting

**Rough / jerky transitions (Waveshare 5B).** The ESPHome
`WAVESHARE-5-1024X600` model's default pixel clock is 16 MHz —
only ~18 Hz panel refresh at 1024x600 — so each new photo tears
as it scans out. Raising `pclk_frequency` in your `display:`
block is tempting, but this board has a low ceiling, measured on
a real 5B (2026-12-11): `52MHz` (~60 Hz) caused a **boot loop**
(probably PSRAM bandwidth starvation — 60 Hz scanout alone needs
~74 MB/s) and `32MHz` (~37 Hz) flickered with artifacts. Raising
PSRAM to 120 MHz (experimental in ESPHome/ESP-IDF, even with
`CONFIG_SPIRAM_TIMING_TUNING_POINT_VIA_TEMPERATURE_SENSOR`) was
also unstable on the same board. The 16 MHz pixel clock / 80 MHz
PSRAM defaults are the known-stable settings; anything above them
is an experiment with a USB cable handy. The LVGL package also dims
the backdrop with image opacity rather than a separate
full-screen overlay layer, removing one full-screen blend pass
from every transition.

**Boot loop after changing `pclk_frequency` / device not
detected.** A boot-looping board never stays up long enough for
WiFi/OTA, so recover over USB: remove the `pclk_frequency` line
in your device YAML, plug the board into your
computer, and Install → "Plug into this computer" (Chrome/Edge
for WebSerial) or "Plug into the computer running ESPHome
Dashboard". If it keeps resetting or the serial port never
appears, hold the **BOOT** button while plugging in USB (release
after connecting) to force download mode, then install. A
charge-only USB cable also causes "not detected" — try a data
cable. Once the known-good build is on, WiFi/OTA work again.

**Whole screen goes black about every 15 minutes, then photos
return.** Check whether Home Assistant can still reach the frame.
ESPHome's `api:` component reboots the device after 15 minutes
with no API client connected, so moving the frame to another
subnet or VLAN, blocking mDNS, or taking Home Assistant down can
produce a perfectly regular black-screen reboot even though WiFi
and Immich work fine. The examples now set `reboot_timeout: 0s`
under `api:`; add that line to an older dashboard YAML yourself,
because package updates cannot change its device-side `api:` block.
Fixing HA reachability is still worthwhile if you want the
entities, but the frame should not depend on it to stay up.

**Flickering white halo around the edges (Waveshare 5B).** This is
a known board hardware fault, not WiFi, LVGL, or the photo
backdrop. On affected 1024x600 boards, switching CH422G #2
(display enable/backlight) off for roughly 3-5 minutes can make
the panel return with a soft white halo around the edges and
corners, grey blacks, and flicker; longer off periods make it
worse, and the halo fades only gradually while the backlight stays
on. Software changes such as panel reset, stopping DMA, changing
buffers, or ramping the backlight did not fix it in reported
testing. Waveshare support reportedly reproduced the issue and
supplied a delicate trace-cut/jumper modification, and another
owner confirmed it removed the halo and most flicker:
[hardware-fix write-up](https://github.com/rak3-del/Waveshare-ESP32-S3-Touch-LCD-5-Backlight-White-Halo-Fix)
and [Home Assistant Community report](https://community.home-assistant.io/t/waveshare-esp32-s3-touch-lcd-5-flicker/1030742).
Without that modification, remove or comment out any device-YAML
interval that turns `immich_backlight` off and let the schedule use
the black blank overlay with the backlight left on. Leave the
display on and avoid repeated off/on cycles while an existing halo
fades.

**White box / light border around the edge of the screen.** LVGL's
default theme gives plain objects its "card" style — a 2px grey
border drawn after children — and the frame's full-screen objects
are plain objects, so the border showed as a white box framing
the picture. Fixed in the LVGL package: the full-screen objects
(and the bottom layer) now set `border_width: 0`, `radius: 0`,
and `pad_all: 0`. Update with `refresh: 0s` + Install; no YAML
change needed.

**No clock or weather in the bottom-left corner.** Check the
**Show clock and weather** switch on the web settings page / in HA
is on (the `show_clock_weather` substitution is only its
first-boot default). If
the clock shows but the weather stays blank, the frame can't reach
Open-Meteo (or the ZIP didn't resolve): the log shows
`Geocoding request failed` / `Open-Meteo request failed`, retries
promptly a few times, then backs off to the 30-minute interval. If
neither shows and the overlay is enabled, the frame likely has no
internet at all — SNTP and Open-Meteo both need it, while Immich
on the LAN does not. Set **Weather ZIP** on the settings page to your own ZIP
(first-boot default is New York City, `10001`) and
`clock_timezone` in YAML to match.

**Vertical coloured stripes around the photo, and the log repeats
`lv_draw_sw_transform: Color format 0x12 is not enabled`.** The
zoomed backdrop needs LVGL's software image transform for RGB565
photos, and in LVGL 9 that transform is only compiled when both
`LV_DRAW_SW_SUPPORT_RGB565` and `LV_DRAW_SW_SUPPORT_RGB565A8` are
enabled — ESPHome enables only the first, so the transform draws
nothing and the backdrop area keeps stale buffer contents (the
stripes), while each redraw takes ~1.7s. Fixed in the LVGL package:
it adds the build flag `-DLV_DRAW_SW_SUPPORT_RGB565A8=1`, which
ESPHome honours by leaving that define out of its generated
`lv_conf.h`. Update with `refresh: 0s` + Install; no YAML change
needed. The foreground photo itself is unaffected — it needs no
transform, which is why it always displayed fine.

**Grey screen, no photo, log shows `Response body is larger than
max_response_buffer_size` and `json: Parse error: IncompleteInput`.**
ESPHome's `http_request` only keeps 1kB of a response by default,
but the Immich search reply for a batch of 10 assets is several KB,
so it was truncated mid-JSON and parsing failed — the queue stayed
empty and nothing ever displayed. Fixed in the core package, which
sets `max_response_buffer_size: 64kB` and stops asking Immich for
EXIF data it never uses (`withExif: false`). If it ever comes back
with a very large library, lower `batch_size` (fewer assets per
reply) instead of raising the buffer further.

**Log shows `Script 'immich_fetch_batch' is already running!`** — the
examples used to fire the first fetch twice (once from `on_boot`,
once from WiFi `on_connect`). Harmless — the second call was dropped
— but noisy. The examples now fetch only on `on_connect` (first
connect and every reconnect), and the package's own triggers skip
silently while a fetch is in flight.

**Log shows `http_request took a long time for an operation (678 ms)`.**
Harmless — the Immich search POST briefly blocks ESPHome's loop
while it waits for the server. It is a warning, not an error.

**Picking up a package fix in the dashboard.** The examples pull the
packages from GitHub as remote packages, and the dashboard caches
them for `refresh: 1d`. After a fix is pushed, your dashboard keeps
using the cached copy for up to a day. To get the fix immediately,
change `refresh: 1d` to `refresh: 0s` in the `packages:` block of
your device YAML, then Install again. You can set it back to `1d`
afterwards.

**`Immich search HTTP 403`** — the API key lacks a permission; see
[Immich API key permissions](#immich-api-key-permissions). **`Immich
search HTTP 400`** — switch `immich_search_style` to `filter`
(Immich ≥ 3.2).

**Album / person filter seems ignored — photos look random from the
whole library.** The IDs alone do not filter anything: **Photo
source** must be Album or Person, with the matching IDs in the
**Album IDs** / **Person IDs** fields on the web settings page / in
HA. Both persist across reboots. Changing the source or the active
IDs drops queued and prefetched photos from the old filter and
fetches immediately, so only the photo already on screen (and its
diptych partner) can still be from the old filter. Album/Person
with empty IDs shows an error in Status rather than falling back
to the whole library. The device log prints `Fetching batch:
source=... album_ids=... person_ids=...` on every fetch, so you
can see exactly what Immich was asked for. If the log shows
`source=Person` with your UUID and the photos are *still* random,
check that the UUID is a person UUID (Immich person page URL) and
that your Immich version matches `immich_search_style` (`filter`
for ≥ 3.2).

## Compared with espframe

| | espframe | this project |
|---|---|---|
| Hardware | Guition ESP32-P4 panels only | Any ESPHome display |
| Image download/decode | Custom `remote_image` + bundled libjpeg-turbo / libwebp | Stock ESPHome `online_image` |
| Display driver | Custom `mipi_dsi` component | Stock ESPHome display platforms |
| Rendering | Custom LVGL photo buffer / slideshow | Stock LVGL widget or display lambda |
| Photo selection | Smart playlists, portrait pairing, warm tone, schedules | Random batch + album/person/favorites filter, prefetch ring, portrait diptych, clock + weather overlay |
| Home Assistant | Optional | Optional |
| Web settings UI | Built-in | Stock ESPHome `web_server:` page with persistent settings entities (album/person by UUID, no name picker) |

If you want espframe's portrait pairing, warm-tone LUTs, or its web settings page, those are the features to port next — on top of this core, not instead of it.

## License

MIT. Not affiliated with, sponsored by, or endorsed by Immich or ESPHome. Immich and ESPHome are trademarks / projects of their respective owners.

## Attribution

- **Inspiration:** [espframe](https://github.com/jtenniswood/espframe) by jtenniswood — the idea of an ESPHome-based Immich photo frame. No espframe code was copied; this project is an original, from-scratch implementation.
- **Authorship:** this project was created entirely by **Muse** (Meta's personal AI agent).
