# Ordering one high-resolution capture for Bahir Dar

Purpose: replace the estimated heights in `bahir-dar-3d` with heights measured from shadows. That needs **one cloud-free optical capture with a known timestamp**, 0.5 m or better.

## What to order

| Parameter | Value | Why |
|---|---|---|
| Area | `docs/aoi-bahir-dar-3km.geojson` — 3 × 3 km around the centre (≈9 km²) | Small enough to be cheap, dense enough to validate thousands of buildings |
| Resolution | **≤ 0.5 m** GSD (Pléiades Neo 0.3 m, WorldView-3 0.31 m, SkySat 0.5 m, Pléiades 0.5 m) | A 6 m building casts a 6–12 m shadow; at 1.5 m you get 4–8 pixels, at 0.5 m you get 12–24 |
| Off-nadir | **< 15°**, ideally < 10° | Oblique views foreshorten the shadow and rotate its azimuth — both corrupt the height |
| Sun elevation at capture | **25°–50°** | Shadow length = h / tan θ, so 25° gives a 2.1× shadow, 50° gives 0.84×. Above 60° the measurement gets noisy |
| Cloud | < 10%, and check the actual scene preview | Metadata lies; haze is worse than cloud here |
| Season | **October – March** | Bahir Dar's rains run June–September; the dry season is the only reliable window |
| Bands | Panchromatic + RGB (NIR if you also want vegetation) | Pan sharpens edges; RGB/NIR separates shadow from dark roofs |
| Product | Orthorectified GeoTIFF, **UTM 37N (EPSG:32637)**, with metadata: UTC timestamp, off-nadir, sun azimuth/elevation, GSD | The timestamp alone determines θ — without it the heights are unrecoverable |
| Extras | 8- or 16-bit; no aggressive tone mapping | Shadow masks need linear-ish radiometry |

## How to buy it

**1. Archive first.** Sign in at app.skyfi.com, search the AOI with a date range over past dry seasons, filter to ≤0.5 m. Archive imagery is delivered in hours to days and costs far less than tasking. Many cities already have suitable collections.

**2. Tasking only if the archive is empty.** You specify a capture window (e.g. "any day 1 Dec – 31 Jan, cloud < 10%"), and the provider programmes a satellite. Lead time is typically weeks, and the price is roughly an order of magnitude above archive. If a first image is only needed to prove the method, tasking is not worth it — use any high-resolution city capture, even of a different city.

**3. Budget.** High-resolution archive is usually priced per km² in the low tens of USD, with a minimum order area that can dominate the total for a 9 km² AOI. Confirm the quote in the app before paying; do not rely on a number from a blog post.

## What to send back

- The GeoTIFF (or a link that stays valid) — no need to convert it first
- The capture timestamp in UTC, from the metadata
- Off-nadir angle and the sun angles if the provider supplies them

## What happens next

`scripts/shadow_heights.py` already computes solar position from the timestamp and converts a shadow length to a height. With the capture:

1. Rasterise the building footprints and subtract them from the shadow mask.
2. For each building, measure the shadow run from the wall facing away from the sun, along the sun azimuth, at 0.5 m steps.
3. Compute `h = L · tan θ` per building; reject cases where the shadow leaves the image, lands on another roof, or is occluded.
4. Validate against the 12 OSM-tagged heights already in the model and report the error distribution.
5. Write the measured heights back into `data/buildings.geojson` as `height_source: "shadow"`, which the viewer already counts separately.

## Cheaper alternatives, honestly compared

| Source | Resolution | Verdict |
|---|---|---|
| Sentinel-2 | 10 m | Useless for 6 m buildings — a shadow shorter than one pixel |
| Google/Bing basemaps | ~0.3–0.5 m | Tempting, but the terms do not permit measurement or redistribution; fine for a visual sanity check only |
| Drone (DJI-class) | 2–5 cm | Far better and cheaper per km², but needs flight permission in Ethiopia and only covers what you fly — right choice for a single neighbourhood case study |
| Planet SkySat archive | 0.5 m | Good alternative if you already have Planet access |
| Umbra / ICEYE SAR | 0.25–1 m | No optical shadows; height extraction needs interferometry or stereo — different project |

**Recommendation:** buy the cheapest archive scene over the AOI with off-nadir < 15° and a 25–50° sun angle. One scene is enough to validate the method across thousands of buildings.
