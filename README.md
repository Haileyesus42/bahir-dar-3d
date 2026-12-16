# Bahir Dar in 3D

An open, reproducible 3D city model of Bahir Dar, Ethiopia — built from open building footprints, viewable in the browser.

This is the **LOD1** stage of a larger plan: every building extruded from its footprint to a mapped (or estimated) height, rendered as an interactive scene. It is the layer you can build legally and cheaply today; the roadmap below takes it to LOD2/LOD3 with satellite stereo and drone photogrammetry.

![Status](https://img.shields.io/badge/status-LOD1%20working-72f4cb) ![Data](https://img.shields.io/badge/data-OSM%20%C2%B7%20Microsoft%20%C2%B7%20Google-264653)

**[Live demo →](https://haileyesus42.github.io/bahir-dar-3d/)** · 94,406 buildings, 9.01 km² of footprints, on real terrain · **[3D Tiles loader →](https://haileyesus42.github.io/bahir-dar-3d/viewer/tiles.html)**

![Bahir Dar LOD1 model](docs/preview.png)

---

## Why LOD1 first

City-scale 3D has three separable problems — footprints, heights, and appearance. Most failed projects try to solve all three at once on a budget.

- **Footprints are free and legal.** OpenStreetMap and Microsoft's GlobalMLBuildingFootprints both cover Bahir Dar; the merge here uses OSM first and tops up with Microsoft where OSM has no building.
- **Heights are the real work.** OSM carries `height`/`building:levels` for only a fraction of buildings; the rest need inference from imagery (shadows, stereo, monocular depth) or survey.
- **Appearance comes last.** Roof shape and façade texture only matter once the massing is right.

So: get the massing right first, in a format that loads fast, and treat height estimation as its own measured problem.

## What it does

```
OSM API (tiled, 50k-node limit)      Microsoft GlobalMLBuildingFootprints
        │ scripts/fetch_osm.py               │ scripts/merge_footprints.py
        ▼                                    ▼
   data/buildings_osm.geojson ─────────► data/buildings.geojson  (11,410)
                                              │
   AWS Terrain Tiles (Copernicus/SRTM)        │
        │ scripts/fetch_dem.py                 │
        ▼                                     ▼
   data/terrain.json ──────────────► viewer/index.html   Three.js, terrain-aware
                                              │
                                  scripts/export_3dtiles.py
                                              ▼
                                  data/tiles/ (tileset.json + city.glb)
                                              ▼
                                  viewer/tiles.html     independent tileset loader
```

- Footprints are projected to local metres (equirectangular around the city centre) so the scene is metric, not "degrees".
- Heights come from `height`, then `building:levels` × 3.2 m, then a low-rise model tuned to Bahir Dar: 4.6 m for the single-storey majority, 6 m for compounds above 1,200 m², 8.5 m for halls above 2,500 m². Every feature records which source was used.
- **Colour encodes footprint area, not height.** Almost no building in the city has a height tag, so a height ramp paints everything one shade — dishonest about how much is known. Area is measured from the data and separates houses, compounds, blocks and industrial halls. The legend says so.
- **Height exaggeration ×1 / ×2 / ×3** is a display control, not data: at 1:1 a 4.6 m house is a few pixels at city scale. The HUD shows the current factor, and the default adapts to the ground — ×2 over the light OSM basemap, ×3 over the darker satellite capture.
- Geometry is merged into height buckets (one mesh per 2 m band) instead of one mesh per building — a few hundred draw calls collapse to a handful, which is what keeps 11k+ buildings interactive.
- Every building is placed on sampled Copernicus terrain rather than y = 0, so hillside buildings sit where they belong.
- The same geometry is exported to a 3D Tiles tileset (glTF 2.0, unlit material, rings simplified at 1.2 m) — 212 tiles, 1.3 M triangles, 46 MB. At 12 bytes per vertex that size is geometric, not wasteful; the next step is `KHR_mesh_quantization` (int16 positions per tile), which would roughly halve it.

## Run it

```bash
python3 scripts/fetch_osm.py        # OSM tiles → data/raw (slow: OSM rate limits)
python3 scripts/build_geojson.py    # data/raw → data/buildings_osm.geojson
python3 scripts/merge_footprints.py # + Microsoft footprints → data/buildings.geojson
python3 scripts/fetch_dem.py        # terrain → data/terrain.json
python3 scripts/export_3dtiles.py   # → data/tiles/tileset.json + 133 tile GLBs
python3 -m http.server 8000
# Three.js  http://localhost:8000/viewer/
# Tiles      http://localhost:8000/viewer/tiles.html   (independent 3D Tiles loader)
```

Python dependencies: `pip install -r requirements.txt` (Pillow, NumPy, tifffile; `imagecodecs` only for the LZW-compressed multispectral COG). The scripts also look in `../.pylibs` if you install there.

Shadow heights are a separate, capture-dependent step:

```bash
python3 scripts/shadow_heights.py --selftest                    # verifies the maths
python3 scripts/shadow_heights.py --utc 2026-12-11T09:30:00Z    # sun geometry for a capture
```

The viewer must be served over HTTP — opening the HTML from the filesystem will fail on `fetch()`.

### Controls

Drag to orbit, scroll to zoom, right-drag to pan. The slider hides every building below a height threshold — the quickest way to spot the city's vertical structure (and its errors). *Auto-rotate* for a hands-off view.

## Coverage gap

![Footprints over the 2026-12-11 capture](docs/coverage-check.jpg)

The red outlines are the **94,406** footprints, drawn over the capture. Google Open Buildings filled the eastern districts that OpenStreetMap and Microsoft had left blank: the count went from 11,410 to 94,406 and footprint area from 2.32 to 9.01 km².

Remaining gaps are now sparse and local — a few blocks where even Google's model has no detection, plus the industrial edge. The honest statement is: this is what three open datasets agree exists, which is far closer to the city than any one of them alone.

## Dark mode, traffic and cinema

The viewer is now a night-time city model:

- **Procedural heights** — OSM height tags are absent, so heights come from footprint area: houses 3.5–6.5 m, compounds 6–12 m, blocks 12–28 m, halls 18–45 m (large >3,000 m² kept at 15–22 m), with a +18 % bonus within 60 m of a primary/secondary/trunk road. A deterministic hash keeps each building's height stable across reloads.
- **Height multiplier 1–5×** in the HUD (`2×` default) — geometry is rebuilt, bases stay on the terrain.
- **Dark materials** — walls `#142136` blended toward height bands, metallic roofs `#263b5e`, cyan edge highlights on buildings above 24 m; directional sun with a 1024² shadow map.
- **Dusk basemap** — the OSM raster is transformed to a dusk palette (navy land, warm roads); Carto dark tiles now require an API key, so no key-dependent tiles are used.
- **Windows** — walls are UV-mapped to a procedural facade texture (4×4 panes, ~1/3 randomly lit), with a matching emissive map so lit windows glow at dusk.
- **Labels and title** — CSS2D labels for Lake Tana, Bahir Dar, the stadium, Haile Selassie Road and the Blue Nile outlet; a `BAHIR DAR` title card appears in the corner (larger in cinema mode).
- **Traffic** — 320 instanced light capsules (cyan/amber) follow the 299 main road polylines extracted from the cached OSM tiles by `scripts/extract_roads.py`.
- **Cinema mode** — `H` hides every panel; *Cinema tour* flies a 26-second spline from Lake Tana's shore past Bahir Dar Stadium and down Haile Selassie Road, ending high above the east.

## Status and limits

| | |
|---|---|
| Level of detail | LOD1 — flat-roofed blocks, no roof shape, no textures |
| Terrain | Copernicus/SRTM-derived DEM, 192×192 over the bbox (~40 m), sampled per building |
| Heights | Estimated (6.4 m default) except 12 mapped in OSM; the HUD reports the split |
| Coverage | 11,410 buildings, 2.32 km² of footprints, 8 km × 8 km bbox |
| 3D Tiles | 212 tiles covering all 94,406 footprints · 1,314,964 triangles · 46 MB total |
| 3D Tiles check | `viewer/tiles.html` loads the tileset and reports 212 tiles / 1,314,964 triangles. The Cesium page was removed — it loaded the tileset but never rendered it, and an unverified page in a portfolio is worse than none. |

These are deliberate. Each has a known fix in the roadmap.

## Roadmap

| Stage | What it adds | Source | Cost |
|---|---|---|---|
| **LOD1** ✅ | Footprints + heights | OSM + Microsoft footprints, tag heuristics | free |
| **LOD1.5** ✅ | Real terrain | AWS Terrain Tiles (Copernicus/SRTM) | free |
| **LOD1.5** ⏳ | Better heights | Shadow length from one high-res capture + solar geometry — maths implemented and self-tested, awaiting a SkyFi/DEM capture | low |
| **Delivery** ✅ | 3D Tiles export | glTF 2.0 tileset → CesiumJS | free |
| **LOD2** | Roof shapes, setbacks | Satellite stereo DSM (Pléiades/SkyFi) or drone photogrammetry | medium |
| **LOD2.5** | Façade texture | Oblique drone captures | medium |
| **LOD3** | Windows, balconies, detail | Close-range photogrammetry / LiDAR | high |

## Shadow heights

For a building casting a shadow of length *L* under sun elevation *θ*:

```
h = L · tan θ
```

`scripts/shadow_heights.py` implements both halves of that: solar position from a UTC timestamp and coordinates (NOAA approximation), and shadow sampling along the sun's azimuth from a footprint edge. It ships with a synthetic self-test so the geometry can be verified without imagery:

```
sun: elevation 55.4°  azimuth 182.6°
true height 18.0 m → expected shadow 12.4 m
measured shadow 12.2 m → height 17.79 m (1.2% error)
PASS
```

What is missing is the input: one high-resolution capture with a known timestamp, and a shadow mask (segmentation). SkyFi imagery already used for the Durban solar work is the obvious source. Once that exists, the city's 11k estimated heights can be replaced with measured ones, validated against the 12 OSM-tagged buildings.

## Imagery (local only)

`scripts/prepare_imagery.py` takes a delivered SkyFi/Sentinel-2 scene (STAC metadata + view-ready GeoTIFF), crops it to the model bbox, and writes a texture the viewer drapes over the terrain — buildings then sit on the real city instead of a grey DEM.

```bash
python3 scripts/prepare_imagery.py ~/Downloads/SkyFi_<order>/   # unzipped delivery folder
```

The 2026-12-11 capture used here: Sentinel-2C, 10 m, cloud 5.5%, off-nadir 3.0°, **sun elevation 51.1°**, azimuth 151.7°.

**Two cautions.**

1. **Licence.** SkyFi delivers under their EULA, which does not grant public redistribution. Consequently the capture is *git-ignored* and never deployed. The public demo instead drapes an **OpenStreetMap raster basemap** (`scripts/fetch_osm_basemap.py`, ODbL, attributed in the footer) over the same Copernicus terrain, and hides the satellite/NDVI toggles that would otherwise be blank. If you want a textured public demo, pull the same Sentinel-2 scene from the Copernicus open archive, which is free to redistribute with attribution.
2. **Land cover from the same capture.** `scripts/ndvi.py` reads B04/B08 from the multispectral COG and computes true NDVI over the bbox:

   | Class | Share |
   |---|---|
   | Vegetation (NDVI > 0.30) | **28.0%** |
   | Water (NDVI < 0) | **18.5%** |
   | Bare / built | **53.5%** |
   | Mean NDVI | 0.179 |

   The map resolves Lake Tana's shoreline, the river corridor through the city, and the vegetated fringe. Requires `imagecodecs` for the LZW-compressed COG. `scripts/greenness.py` is the no-dependency fallback (Excess Green proxy, 38.7% "vegetated" — it cannot separate water, which is why the NDVI figure differs).

   With the capture loaded locally, the viewer gains a **layer switch**: Satellite → NDVI → Terrain (`viewer/?layer=ndvi`). The buttons hide themselves when the imagery is absent, which is what the public demo does.

3. **Green access per building.** `scripts/green_access.py` measures the exact Euclidean distance from each footprint centroid to the nearest vegetated pixel:

   | Metric | Value |
   |---|---|
   | Buildings measured | 11,386 |
   | Median distance to green | **28.8 m** |
   | 90th percentile | 74.3 m |
   | Within 100 m of vegetation | **95.1%** |
   | Within 200 m | 99.0% |

   The map puts a dot on every building, coloured by that distance — the western industrial edge and the denser central blocks stand out as the least green.

3. **10 m cannot measure 6 m buildings.** At a 51° sun a 6 m building casts an 8 m shadow — under one pixel. Shadow heights at this GSD only work for structures above ~25 m (a 20 m shadow is 2 px). For the full city, the sub-metre capture in `docs/imagery-order.md` remains the requirement.

## Data and licensing

- Building footprints: **© OpenStreetMap contributors**, [ODbL](https://www.openstreetmap.org/copyright), plus **Microsoft GlobalMLBuildingFootprints** (CDLA-Permissive-2.0). Attribution is rendered in the viewer and must stay if you reuse this.
- Terrain: AWS Terrain Tiles, derived from Copernicus DEM and SRTM (public domain / CC0).
- Height values derived from OSM tags inherit the same licence; estimated heights are this project's own inference and should be treated as approximate.
- A production deployment should pull from a Geofabrik extract or a self-hosted Overpass rather than tiling the public API.

## Repository layout

```
scripts/fetch_osm.py      tiled OSM download with caching and recursive subdivision
scripts/build_geojson.py  XML → GeoJSON with height resolution
viewer/index.html         Three.js scene, height filter, HUD, legend
data/raw/                 cached XML tiles (not committed)
data/buildings.geojson    generated model input
```

## Next steps

1. Replace estimated heights with shadow-based measurements over a high-resolution capture of the city centre, and publish the error distribution against the mapped subset.
2. Add the Copernicus DEM so the model sits on real terrain.
3. Export 3D Tiles and load it in Cesium to prove delivery at city scale.
4. Wire the massing to the solar-potential model from the Durban project — same footprints, same sun angles, different question.
